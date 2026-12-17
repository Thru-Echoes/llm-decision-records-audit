"""Compare pipelines on a pilot run: time, cost, validity, measures, agreement with each other and with human notes.

A run folder holds run.json (packet and instruction version, and the pipelines with a label for each stage),
expected_from_notes.json (the facts the human coder's notes state for each paper) and, per pipeline and stage
(pass, review), one <paper>.json answer and one <paper>.meta.json with timing (and, for API calls, token use and
estimated cost). This module checks every answer against its packet (validate.py) and writes comparison.csv (one row
per pipeline, stage and paper) and comparison.md (the rows, the agreement between answers, and for version 2 the
completeness of each part under the liberal and conservative readings).

Item-level agreement compares the sets of (part, source, form, own_material) of two answers' items; paper-level
agreement compares the measures (narrow, broad, own links; for version 2 also the status of each part).
Exports: get_seconds, get_note_checks, get_rows, get_agreement, get_coverage_table, set_report.
Side effects: set_report writes the two report files into the run folder.
Run: python -m chapter1.machine_readable.compare <run_folder>
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from itertools import combinations
from datetime import datetime
from pathlib import Path
from typing import Any

from chapter1.machine_readable.schema import COVERAGE_ORDER, Findings, FindingsV2, get_mechanism
from chapter1.machine_readable.validate import PARTS, get_check, get_findings, get_measures
from chapter1.paths import BUNDLES

DEFAULT_PIPELINES = {"claude": ["Sonnet pass", "Opus review"], "openai": ["gpt-6-luna pass", "gpt-6.1-sol review"]}


def get_run(run: Path) -> dict[str, Any]:
    """Return the run settings, with defaults for the first pilot. Reads run.json."""
    cfg = json.loads((run / "run.json").read_text()) if (run / "run.json").exists() else {}
    return {"packet_version": cfg.get("packet_version", 1), "pipelines": cfg.get("pipelines", DEFAULT_PIPELINES),
            "papers": cfg.get("papers", []), "split": cfg.get("split", {})}


def get_seconds(meta: dict[str, Any]) -> float | None:
    """Return the run time in seconds from a meta record: API seconds, the agent harness duration, or start and
    finish times. Pure."""
    if "seconds" in meta:
        return float(meta["seconds"])
    if "duration_ms_harness" in meta:
        return round(meta["duration_ms_harness"] / 1000, 1)
    if meta.get("started") and meta.get("finished"):
        t = [datetime.fromisoformat(meta[k].replace("Z", "+00:00")) for k in ("started", "finished")]
        return (t[1] - t[0]).total_seconds()
    return None


def get_note_checks(f: Findings | FindingsV2, expect: dict[str, Any]) -> list[tuple[str, bool]]:
    """Return (check, passed) for each fact the human notes state about a paper. Pure."""
    m = get_measures(f)
    own = [i for i in f.items if i.own_material]
    out = []
    if "narrow" in expect:
        out.append((f"narrow is {expect['narrow']}", m["narrow"] == expect["narrow"]))
    for part, mech in expect.get("part_mechanism", {}).items():
        out.append((f"{part} found as {mech}", any(i.part == part and get_mechanism(i.form) == mech for i in own)))
    if "own_links" in expect:
        out.append((f"own links are {expect['own_links'] or 'none'}", m["own_links"] == expect["own_links"]))
    for link in expect.get("own_links_include", []):
        out.append((f"{link} is the paper's own", link in m["own_links"]))
    for part in expect.get("part_text_in_repository", []):
        out.append((f"{part} found as text in a repository",
                    any(i.part == part and i.form == "text" and i.source == "repository" for i in own)))
    for part in expect.get("absent_parts_include", []):
        out.append((f"{part} absent", part in m["absent_parts"]))
    if "status" in m:
        for part, allowed in expect.get("status_in", {}).items():
            out.append((f"{part} is {' or '.join(allowed)}", m["status"][part] in allowed))
    return out


def get_rows(run: Path) -> list[dict[str, Any]]:
    """Return one row per pipeline, stage and paper with time, cost, validity, measures and note checks. Reads files."""
    cfg = get_run(run)
    v = cfg["packet_version"]
    exp_file = run / "expected_from_notes.json"
    expected = json.loads(exp_file.read_text())["papers"] if exp_file.exists() else {}
    rows = []
    for pipe, labels in cfg["pipelines"].items():
        for stage, label in zip(("pass", "review"), labels):
            # a run that splits its papers between pipelines (run.json "split") reads each paper with one pipeline
            for paper in sorted(cfg.get("split", {}).get(pipe) or cfg["papers"] or expected):
                ans, meta_p = run / pipe / stage / f"{paper}.json", run / pipe / stage / f"{paper}.meta.json"
                meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
                row: dict[str, Any] = {"pipeline": pipe, "stage": label, "paper": paper, "seconds": get_seconds(meta),
                                       "input_tokens": meta.get("input_tokens", meta.get("subagent_tokens", "")),
                                       "output_tokens": meta.get("output_tokens", ""),
                                       "cost_usd_estimate": meta.get("cost_usd_estimate", "")}
                if not ans.exists():
                    rows.append({**row, "status": meta.get("error") or "no answer"})
                    continue
                try:
                    f = get_findings(ans)
                except Exception as exc:
                    rows.append({**row, "status": f"does not parse: {str(exc)[:120]}"})
                    continue
                root = BUNDLES / paper
                packet = (root / f"packet_v{v}.md").read_text()
                images = json.loads((root / f"images_v{v}.json").read_text())
                chk, ms = get_check(f, packet, images), get_measures(f)
                notes = get_note_checks(f, expected[paper]["expect"]) if paper in expected else []
                row.update({"status": "ok", "items": chk["items"], "quotes_not_verbatim": len(chk["quotes_not_verbatim"]),
                            "links_not_answered": len(chk["links_not_answered"]), "narrow": ms["narrow"],
                            "broad": ms["broad"], "own_links": " ".join(ms["own_links"]),
                            "absent_parts": " ".join(ms["absent_parts"]),
                            "note_checks_passed": f"{sum(p for _, p in notes)} of {len(notes)}" if notes else "",
                            "note_checks_failed": "; ".join(c for c, p in notes if not p)})
                if "form" in ms:
                    row.update({f"{p}_form": ms["form"][p] for p in PARTS})
                if "status" in ms:
                    row.update({f"{p}_status": ms["status"][p] for p in PARTS})
                    row.update({"narrow_liberal": ms["narrow_liberal"], "narrow_conservative": ms["narrow_conservative"],
                                "images_not_viewed": len(chk.get("images_not_viewed", [])),
                                "packet_read_all": chk.get("packet_read_all", "")})
                rows.append(row)
    return rows


def get_agreement(run: Path, a: tuple[str, str], b: tuple[str, str], paper: str) -> dict[str, Any]:
    """Return item-level and paper-level agreement between two answers for one paper. Reads files."""
    fa, fb = (get_findings(run / p / s / f"{paper}.json") for p, s in (a, b))
    key = lambda f: {(i.part, i.source, i.form, i.own_material) for i in f.items}  # noqa: E731
    ka, kb = key(fa), key(fb)
    ma, mb = get_measures(fa), get_measures(fb)
    out = {"paper": paper, "a": "/".join(a), "b": "/".join(b), "shared_item_kinds": len(ka & kb),
           "only_a": len(ka - kb), "only_b": len(kb - ka),
           "jaccard": round(len(ka & kb) / len(ka | kb), 2) if ka | kb else 1.0,
           "same_narrow": ma["narrow"] == mb["narrow"], "same_broad": ma["broad"] == mb["broad"],
           "same_own_links": ma["own_links"] == mb["own_links"]}
    if "status" in ma and "status" in mb:
        out["same_part_status"] = sum(ma["status"][p] == mb["status"][p] for p in PARTS)
    return out


def get_coverage_table(rows: list[dict[str, Any]]) -> list[str]:
    """Return markdown lines: per pipeline, stage and part, papers by status, and counts given under each reading.
    Pure."""
    L = ["## Completeness of each part, and the two readings", "",
         "Liberal: any verbatim wording counts as given (example only, partial, likely complete). Conservative: only "
         "likely complete counts.", "", "| pipeline | stage | part | " + " | ".join(COVERAGE_ORDER) +
         " | given, liberal | given, conservative |", "|" + "---|" * (len(COVERAGE_ORDER) + 5)]
    for (pipe, stage) in dict.fromkeys((r["pipeline"], r["stage"]) for r in rows):
        sel = [r for r in rows if r["pipeline"] == pipe and r["stage"] == stage and r.get("prompt_status")]
        if not sel:
            continue
        for p in PARTS:
            c = Counter(r[f"{p}_status"] for r in sel)
            lib = sum(c[s] for s in ("example_only", "partial", "likely_complete"))
            L.append(f"| {pipe} | {stage} | {p} | " + " | ".join(str(c[s]) for s in COVERAGE_ORDER) +
                     f" | {lib} of {len(sel)} | {c['likely_complete']} of {len(sel)} |")
    return L + [""]


FORMS = ["text", "image", "text_not_extractable", "video_or_app", "not_retrievable", "not_given"]


def get_form_table(rows: list[dict[str, Any]]) -> list[str]:
    """Return markdown lines (version 4): per pipeline, stage and part, papers by the form of the part's most complete
    version, and how many cannot be read as text (image or text that does not extract). Pure."""
    L = ["## Machine readability of each part (form of its most complete version)", "",
         "| pipeline | stage | part | " + " | ".join(FORMS) + " | not readable as text |", "|" + "---|" * (len(FORMS) + 4)]
    for (pipe, stage) in dict.fromkeys((r["pipeline"], r["stage"]) for r in rows):
        sel = [r for r in rows if r["pipeline"] == pipe and r["stage"] == stage and r.get("prompt_form")]
        for p in PARTS:
            c = Counter(r[f"{p}_form"] for r in sel)
            if sel:
                L.append(f"| {pipe} | {stage} | {p} | " + " | ".join(str(c[f]) for f in FORMS) +
                         f" | {c['image'] + c['text_not_extractable']} of {len(sel)} |")
    return L + [""]


def get_totals_table(rows: list[dict[str, Any]]) -> list[str]:
    """Return markdown lines: per pipeline and stage, total time, tokens and cost, failed checks and note checks. Pure."""
    L = ["## Totals per pipeline and stage", "", "| pipeline | stage | papers | seconds | tokens | cost (USD, estimate) | "
         "quotes not verbatim | pictures not listed | note checks passed |", "|" + "---|" * 9]
    for (pipe, stage) in dict.fromkeys((r["pipeline"], r["stage"]) for r in rows):
        sel = [r for r in rows if r["pipeline"] == pipe and r["stage"] == stage and r.get("status") == "ok"]
        num = lambda k: sum(float(r[k]) for r in sel if r.get(k) not in ("", None))  # noqa: E731
        passed = [r["note_checks_passed"].split(" of ") for r in sel if r.get("note_checks_passed")]
        L.append(f"| {pipe} | {stage} | {len(sel)} | {num('seconds'):.0f} | {num('input_tokens') + num('output_tokens'):,.0f} | "
                 f"{num('cost_usd_estimate'):.3f} | {num('quotes_not_verbatim'):.0f} | {num('images_not_viewed'):.0f} | "
                 f"{sum(int(a) for a, _ in passed)} of {sum(int(b) for _, b in passed)} |")
    return L + [""]


def set_report(run: Path) -> None:
    """Write comparison.csv and comparison.md into the run folder. Side effect: writes the two files."""
    rows = get_rows(run)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (run / "comparison.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    pipes = list(get_run(run)["pipelines"])
    papers = sorted({r["paper"] for r in rows})
    pairs = ([((a, st), (b, st)) for st in ("pass", "review") for a, b in combinations(pipes, 2)] +
             [((p, "pass"), (p, "review")) for p in pipes])
    agree = [get_agreement(run, a, b, p) for a, b in pairs for p in papers
             if (run / a[0] / a[1] / f"{p}.json").exists() and (run / b[0] / b[1] / f"{p}.json").exists()]
    cols = [c for c in ["pipeline", "stage", "paper", "status", "seconds", "input_tokens", "output_tokens",
                        "cost_usd_estimate", "items", "quotes_not_verbatim", "images_not_viewed", "packet_read_all",
                        "narrow", "narrow_liberal", "narrow_conservative", "prompt_status", "output_status",
                        "code_status", "settings_status", "own_links", "note_checks_passed", "note_checks_failed"]
            if c in fields]
    L = ["# Pilot comparison", "", "Generated by chapter1/machine_readable/compare.py. Times are wall-clock. For "
         "subagents the token column is the harness's subagent token total; costs exist only for API calls and are "
         "estimates from third-party price listings.", "", "## Each answer", "", "| " + " | ".join(cols) + " |",
         "|" + "---|" * len(cols)]
    L += ["| " + " | ".join(str(r.get(c, "")) for c in cols) + " |" for r in rows]
    L += ["", *get_totals_table(rows), *get_coverage_table(rows), *get_form_table(rows), "## Agreement", ""]
    if agree:
        keys = list(agree[0])
        L += ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
        L += ["| " + " | ".join(str(g.get(k, "")) for k in keys) + " |" for g in agree]
    (run / "comparison.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    set_report(Path(sys.argv[1]))
    print((Path(sys.argv[1]) / "comparison.md").read_text())
