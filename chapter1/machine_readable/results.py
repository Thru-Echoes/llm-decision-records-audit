"""Build the machine-readability results for the chapter papers from the settled (reviewed) readings. No model calls.

Every chapter paper is read under instructions and packet version 4 (full_v4_plan.json, drawn by batches.py):
- the Claude list by the Claude pipeline (Sonnet pass, Opus review) and the OpenAI list by gpt-6.1-terra (pass,
  review), both in the full run folder (FULL_RUN);
- the three papers of the version-4 check (CHECK_V4) by both pipelines in the check run folder (CHECK_RUN). Each
  counts once, with its pipeline drawn by the seeded rule get_check_assignment, so no reading is chosen by hand; the
  other pipeline's reading is kept as a cross-check and not counted. A check paper whose packet changed after the
  check (B2-058, after a link fix) is read again by both pipelines in the full run, and those readings are used.

Each settled review gives four part verdicts (prompt, output, code, settings), each with a coverage (none,
description_only, example_only, partial, likely_complete) and the form of the part's most complete version. From them:
- given under the liberal reading (example_only, partial or likely_complete) and the conservative one
  (likely_complete only), as validate.LIBERAL and validate.CONSERVATIVE;
- a part given under a reading is "not machine readable" when its most complete version is in one of
  UNREADABLE_FORMS (only in a picture, printed text that does not extract, a video or app, or behind a link that
  cannot be retrieved), and "machine readable" when it is text;
- the paper-level narrow and broad measures of validate.get_measures.
Checks per answer (validate.get_check): evidence quotes not verbatim in the packet, pictures not listed as viewed (the
API models do not list them, although every picture is in their request), and whether every packet line was read.
Per packet (get_repos_cut): the repositories whose file text was cut at the packet's per-repository cap, split into
papers where one of the paper's own repositories was cut and papers where only cited repositories were.

Two outputs, both written by set_results:
- MR_OUT (results_v4_machine_readability/), the machine-readability result as the measure defines it: for each part
  that has content to read (given under the liberal reading), the form of its fullest version, which is text or one
  of the four blocking mechanisms M1 to M4 (MECHANISM); the paper-level narrow (M1 or M2) and broad (M1 to M4)
  measures, by part. Files: mr_papers.csv, mr_tables.json, SUMMARY.md.
- FULL_OUT (results_v4_full_with_completeness/), everything the readings hold, including the completeness verdicts
  (none to likely complete), which overlap the rubric's own scoring and are kept for reference. Files: papers.csv,
  tables.json, SUMMARY.md.
set_results fails if a counted paper has no settled reading, unless allow_missing is set, in which case each summary
names the missing papers first.
Exports: UNREADABLE_FORMS, COVERAGES, AnswerSource, PaperResult, get_check_assignment, get_sources, get_repos_cut,
get_paper_result, get_fisher_two_sided, get_mr_row, get_mr_tables, get_mr_summary_lines, get_tables,
get_summary_lines, set_results.
Side effects: set_results writes the six output files.
Run: python -m chapter1.machine_readable.results [--allow-missing]
"""

from __future__ import annotations

import csv
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from chapter1.machine_readable.batches import CHECK_V4, SEED
from chapter1.machine_readable.schema import FindingsV4
from chapter1.machine_readable.validate import PARTS, get_check, get_findings, get_measures
from chapter1.paths import BUNDLES, MR_DATA

FULL_RUN = MR_DATA / "full_v4_2026-11-15"
CHECK_RUN = MR_DATA / "sample_v4_2026-11-15"
FULL_OUT = MR_DATA / "results_v4_full_with_completeness"
MR_OUT = MR_DATA / "results_v4_machine_readability"
MECHANISM = {"image": "M1", "text_not_extractable": "M2", "video_or_app": "M3", "not_retrievable": "M4"}
MECHANISM_LABEL = {"M1": "inside an image", "M2": "text that does not extract intact",
                   "M3": "only in a non-text form (video, app, binary file)", "M4": "not retrievable"}
PIPE_DIR = {"claude": "claude", "openai": "terra"}
PIPE_LABEL = {"claude": "Claude (Sonnet pass, Opus review)", "openai": "gpt-6.1-terra (pass and review)"}
UNREADABLE_FORMS = ("image", "text_not_extractable", "video_or_app", "not_retrievable")
COVERAGES = ["none", "description_only", "example_only", "partial", "likely_complete"]
FORMS = ["text", *UNREADABLE_FORMS, "not_given"]


class AnswerSource(BaseModel):
    """Where one settled reading of one paper is."""

    paper: str = Field(..., description="Paper key")
    pipeline: str = Field(..., description="claude or openai")
    review_path: str = Field(..., description="Path of the settled review answer")
    counted: bool = Field(..., description="True when this reading is the paper's counted one")


class PaperResult(BaseModel):
    """The machine-readability result of one paper, from one settled reading."""

    paper: str = Field(..., description="Paper key")
    pipeline: str = Field(..., description="claude or openai")
    counted: bool = Field(..., description="True when this is the paper's counted reading")
    items: int = Field(..., description="Items in the settled reading")
    changes: int = Field(..., description="Changes the review made to the reading pass")
    quotes_not_verbatim: int = Field(..., description="Evidence quotes not found verbatim in the packet")
    images_not_viewed: int = Field(..., description="Listed pictures the reading did not list as viewed")
    packet_read_all: bool = Field(..., description="True when the reading says every packet line was read")
    status: dict[str, str] = Field(..., description="Coverage verdict per part")
    form: dict[str, str] = Field(..., description="Form of the most complete version of each part")
    given_liberal: dict[str, bool] = Field(..., description="Part given under the liberal reading")
    given_conservative: dict[str, bool] = Field(..., description="Part given under the conservative reading")
    unreadable_liberal: dict[str, bool] = Field(..., description="Part given (liberal) but not machine readable")
    unreadable_conservative: dict[str, bool] = Field(..., description="Part given (conservative) but not readable")
    narrow: bool = Field(..., description="Some own-material item is only in a picture or in text that does not extract")
    broad: bool = Field(..., description="Some own-material item is in any of the four unreadable mechanisms")
    own_links: list[str] = Field(..., description="Links the reading counts as the paper's own material")
    repos_cut: list[str] = Field(..., description="Repositories whose file text the packet cut at its cap")


def get_check_assignment() -> dict[str, str]:
    """Return {check paper: pipeline whose reading counts}, drawn with the batch seed: the sorted check papers are
    shuffled and assigned alternately, Claude first. Pure."""
    keys = sorted(CHECK_V4)
    random.Random(SEED).shuffle(keys)
    return {k: ("claude" if i % 2 == 0 else "openai") for i, k in enumerate(keys)}


def get_sources(plan: dict[str, Any] | None = None) -> list[AnswerSource]:
    """Return every settled reading of the chapter papers: one counted per paper, plus the uncounted cross-check
    readings of the check papers. Reads full_v4_plan.json unless a plan is given."""
    use = plan if plan is not None else json.loads((MR_DATA / "full_v4_plan.json").read_text())
    out = [AnswerSource(paper=k, pipeline=pipe, counted=True,
                        review_path=str(FULL_RUN / PIPE_DIR[pipe] / "review" / f"{k}.json"))
           for pipe in ("claude", "openai") for k in use[pipe]]
    chosen = get_check_assignment()
    for k in sorted(CHECK_V4):
        for pipe in ("claude", "openai"):  # a check paper read again in the full run (its packet changed) counts there
            again = FULL_RUN / PIPE_DIR[pipe] / "review" / f"{k}.json"
            path = again if again.exists() else CHECK_RUN / PIPE_DIR[pipe] / "review" / f"{k}.json"
            out.append(AnswerSource(paper=k, pipeline=pipe, counted=chosen[k] == pipe, review_path=str(path)))
    return out


CUT_MARK = "[repository text cut at "  # written by packet.py when a repository's file text reaches REPO_TEXT_CAP


def get_repos_cut(packet: str) -> list[str]:
    """Return the repositories (as named in the packet's '## repository <id>' headings) whose file text the packet
    cut at its per-repository cap, in packet order. Pure."""
    out, current = [], None
    for line in packet.splitlines():
        head = re.match(r"^## repository (\S+)", line)
        if head:
            current = head.group(1)
        elif line.startswith(CUT_MARK) and current and current not in out:
            out.append(current)
    return out


def get_paper_result(src: AnswerSource, findings: FindingsV4, packet: str, images: list[dict[str, str]],
                     changes: int) -> PaperResult:
    """Return one paper's result from its settled findings, packet text and picture list. Pure."""
    chk, ms = get_check(findings, packet, images), get_measures(findings)
    given_l, given_c, form = ms["given_liberal"], ms["given_conservative"], ms["form"]
    return PaperResult(
        paper=src.paper, pipeline=src.pipeline, counted=src.counted, items=chk["items"], changes=changes,
        quotes_not_verbatim=len(chk["quotes_not_verbatim"]), images_not_viewed=len(chk.get("images_not_viewed", [])),
        packet_read_all=bool(chk.get("packet_read_all")), status=ms["status"], form=form,
        given_liberal=given_l, given_conservative=given_c,
        unreadable_liberal={p: given_l[p] and form[p] in UNREADABLE_FORMS for p in PARTS},
        unreadable_conservative={p: given_c[p] and form[p] in UNREADABLE_FORMS for p in PARTS},
        narrow=ms["narrow"], broad=ms["broad"], own_links=ms["own_links"], repos_cut=get_repos_cut(packet))


def get_results(sources: list[AnswerSource]) -> tuple[list[PaperResult], list[str]]:
    """Return (results for every reading on disk, papers whose counted reading is missing). Reads the answers,
    packets and picture lists."""
    results, missing = [], []
    for src in sources:
        path = Path(src.review_path)
        if not path.exists():
            if src.counted:
                missing.append(src.paper)
            continue
        f = get_findings(path)
        if not isinstance(f, FindingsV4):
            raise ValueError(f"{path} is not a version-4 reading")
        root = BUNDLES / src.paper
        changes = len(json.loads(path.read_text()).get("changes", []))
        results.append(get_paper_result(src, f, (root / "packet_v4.md").read_text(),
                                        json.loads((root / "images_v4.json").read_text()), changes))
    return results, missing


def get_fisher_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Return the two-sided Fisher exact p-value of the 2x2 table [[a, b], [c, d]]: the summed probability of every
    table with the same margins that is no more likely than the observed one. Pure."""
    from math import comb
    r1, c1, n = a + b, a + c, a + b + c + d
    def prob(x: int) -> float:
        return comb(c1, x) * comb(n - c1, r1 - x) / comb(n, r1)
    lo, hi = max(0, r1 + c1 - n), min(r1, c1)
    observed = prob(a)
    return min(1.0, sum(q for q in (prob(x) for x in range(lo, hi + 1)) if q <= observed * (1 + 1e-9)))


def get_tables(results: list[PaperResult]) -> dict[str, Any]:
    """Return every count for the summary from the counted results: per part, papers by coverage, given under each
    reading, form among given parts, and not machine readable; the same by pipeline; paper-level measures; checks;
    and the cross-check of the check papers. Pure."""
    counted = [r for r in results if r.counted]
    n = len(counted)
    t: dict[str, Any] = {"papers": n, "by_pipeline_papers": dict(Counter(r.pipeline for r in counted))}
    t["coverage"] = {p: {c: sum(r.status[p] == c for r in counted) for c in COVERAGES} for p in PARTS}
    for name in ("liberal", "conservative"):
        given = {p: [r for r in counted if getattr(r, f"given_{name}")[p]] for p in PARTS}
        t[f"given_{name}"] = {p: len(given[p]) for p in PARTS}
        t[f"form_given_{name}"] = {p: {fm: sum(r.form[p] == fm for r in given[p]) for fm in FORMS} for p in PARTS}
        t[f"unreadable_{name}"] = {p: sum(getattr(r, f"unreadable_{name}")[p] for r in counted) for p in PARTS}
        t[f"any_part_unreadable_{name}"] = sum(any(getattr(r, f"unreadable_{name}").values()) for r in counted)
        t[f"any_part_given_{name}"] = sum(any(getattr(r, f"given_{name}").values()) for r in counted)
        t[f"by_pipeline_given_{name}"] = {
            pipe: {p: sum(getattr(r, f"given_{name}")[p] for r in counted if r.pipeline == pipe) for p in PARTS}
            for pipe in sorted(t["by_pipeline_papers"])}
    pipes = sorted(t["by_pipeline_papers"])
    if len(pipes) == 2:  # does the share given differ between the two pipelines more than chance would make it?
        (x, y), g = pipes, t["by_pipeline_given_liberal"]
        t["by_pipeline_fisher_liberal"] = {
            p: get_fisher_two_sided(g[x][p], t["by_pipeline_papers"][x] - g[x][p],
                                    g[y][p], t["by_pipeline_papers"][y] - g[y][p]) for p in PARTS}
    t["narrow"], t["broad"] = sum(r.narrow for r in counted), sum(r.broad for r in counted)
    own_cut = sorted(r.paper for r in counted if set(r.repos_cut) & set(r.own_links))
    cited_cut = sorted(r.paper for r in counted if r.repos_cut and r.paper not in own_cut)
    t["repo_text_cut"] = {"papers": sum(bool(r.repos_cut) for r in counted), "papers_own_repo_cut": own_cut,
                          "papers_only_cited_cut": cited_cut}
    t["checks"] = {pipe: {"readings": sum(r.pipeline == pipe for r in counted),
                          "quotes_not_verbatim": sum(r.quotes_not_verbatim for r in counted if r.pipeline == pipe),
                          "papers_with_quotes_not_verbatim": sum(r.quotes_not_verbatim > 0 for r in counted
                                                                 if r.pipeline == pipe),
                          "papers_packet_not_read_all": sum(not r.packet_read_all for r in counted
                                                            if r.pipeline == pipe),
                          "pictures_not_listed": sum(r.images_not_viewed for r in counted if r.pipeline == pipe)}
                   for pipe in sorted(t["by_pipeline_papers"])}
    cross: dict[str, Any] = {}
    for k in sorted({r.paper for r in results if not r.counted}):
        pair = {r.pipeline: r for r in results if r.paper == k}
        if len(pair) == 2:
            a, b = pair["claude"], pair["openai"]
            cross[k] = {"status_agree": sum(a.status[p] == b.status[p] for p in PARTS),
                        "form_agree": sum(a.form[p] == b.form[p] for p in PARTS),
                        "claude": {p: f"{a.status[p]}/{a.form[p]}" for p in PARTS},
                        "openai": {p: f"{b.status[p]}/{b.form[p]}" for p in PARTS}}
    t["cross_check"] = cross
    return t


def get_pct(k: int, n: int) -> str:
    """Return 'k of n (p%)' with the percentage rounded to a whole number. Pure."""
    return f"{k} of {n} ({round(100 * k / n) if n else 0}%)"


def get_summary_lines(t: dict[str, Any], missing: list[str]) -> list[str]:
    """Return the markdown lines of SUMMARY.md from the tables. Pure."""
    n = t["papers"]
    lines = ["# Machine readability of the AI-use record, all chapter papers, version 4", ""]
    if missing:
        lines += [f"**Incomplete: {len(missing)} counted papers have no settled reading yet:** {' '.join(missing)}", ""]
    lines += [f"Papers counted: {n} ({', '.join(f'{PIPE_LABEL[p]} {c}' for p, c in t['by_pipeline_papers'].items())}).",
              "Built by `chapter1/machine_readable/results.py` from the settled review answers; every count is in "
              "`tables.json` and every paper in `papers.csv`.", "",
              "## Completeness per part (the review's overall verdict)", "",
              "| Part | " + " | ".join(c.replace("_", " ") for c in COVERAGES) + " | Given, liberal | Given, conservative |",
              "|---|" + "---|" * (len(COVERAGES) + 2)]
    for p in PARTS:
        lines.append(f"| {p} | " + " | ".join(str(t["coverage"][p][c]) for c in COVERAGES)
                     + f" | {get_pct(t['given_liberal'][p], n)} | {get_pct(t['given_conservative'][p], n)} |")
    lines += ["", "Liberal: example only, partial or likely complete. Conservative: likely complete only. A complete "
              "part can never be proven from the paper, so likely complete is the reader's reasoned judgement.", ""]
    for name in ("liberal", "conservative"):
        lines += [f"## Form of the given parts, {name} reading", "",
                  "| Part | Given | " + " | ".join(f.replace("_", " ") for f in FORMS[:-1])
                  + " | Not machine readable |", "|---|" + "---|" * (len(FORMS) + 1)]
        for p in PARTS:
            g = t[f"given_{name}"][p]
            lines.append(f"| {p} | {g} | " + " | ".join(str(t[f"form_given_{name}"][p][f]) for f in FORMS[:-1])
                         + f" | {get_pct(t[f'unreadable_{name}'][p], g)} |")
        lines += ["", f"Papers giving at least one part: {get_pct(t[f'any_part_given_{name}'], n)}. Papers with at "
                  f"least one given part only in a form software cannot read: "
                  f"{get_pct(t[f'any_part_unreadable_{name}'], n)}.", ""]
    lines += ["## Paper-level measures", "",
              f"- Narrow (some own-material item only in a picture or in text that does not extract): "
              f"{get_pct(t['narrow'], n)}.",
              f"- Broad (some own-material item in a picture, text that does not extract, a video or app, or a link "
              f"that cannot be retrieved): {get_pct(t['broad'], n)}.", ""]
    if "repo_text_cut" in t:
        c = t["repo_text_cut"]
        lines += ["## Repository text cut at the packet cap", "",
                  f"- Packets with at least one repository's text cut: {get_pct(c['papers'], n)}.",
                  f"- One of the paper's own repositories cut: {get_pct(len(c['papers_own_repo_cut']), n)} "
                  f"({' '.join(c['papers_own_repo_cut'])}).",
                  f"- Only cited repositories cut: {get_pct(len(c['papers_only_cited_cut']), n)} "
                  f"({' '.join(c['papers_only_cited_cut'])}).", ""]
    lines += ["## By pipeline (papers were assigned to pipelines by a seeded draw, not by hand)", "",
              "| Pipeline | Papers | " + " | ".join(f"{p} given, liberal" for p in PARTS) + " |",
              "|---|---|" + "---|" * len(PARTS)]
    for pipe, k in t["by_pipeline_papers"].items():
        lines.append(f"| {PIPE_LABEL[pipe]} | {k} | "
                     + " | ".join(get_pct(t["by_pipeline_given_liberal"][pipe][p], k) for p in PARTS) + " |")
    if "by_pipeline_fisher_liberal" in t:
        lines.append("| Two-sided Fisher exact p | | "
                     + " | ".join(f"{t['by_pipeline_fisher_liberal'][p]:.3f}" for p in PARTS) + " |")
        lines += ["", "Papers went to a pipeline by a seeded draw, so a small p-value points to a difference in how the "
                  "two pipelines judge a part, not in the papers they read."]
    lines += ["", "## Checks of the settled readings", "",
              "| Pipeline | Readings | Quotes not verbatim | Papers with such a quote | Packet not fully read | "
              "Pictures not listed as viewed |", "|---|---|---|---|---|---|"]
    for pipe, c in t["checks"].items():
        lines.append(f"| {PIPE_LABEL[pipe]} | {c['readings']} | {c['quotes_not_verbatim']} | "
                     f"{c['papers_with_quotes_not_verbatim']} | {c['papers_packet_not_read_all']} | "
                     f"{c['pictures_not_listed']} |")
    lines += ["", "The API model receives every picture in its request but does not list them, so its count of "
              "pictures not listed is a reporting gap, not unread pictures.", ""]
    if t["cross_check"]:
        lines += ["## Cross-check: the check papers read by both pipelines", "",
                  "| Paper | Part verdicts agreeing | Part forms agreeing | Claude | gpt-6.1-terra |", "|---|---|---|---|---|"]
        for k, c in t["cross_check"].items():
            lines.append(f"| {k} | {c['status_agree']} of 4 | {c['form_agree']} of 4 | "
                         + "; ".join(f"{p} {v}" for p, v in c["claude"].items()) + " | "
                         + "; ".join(f"{p} {v}" for p, v in c["openai"].items()) + " |")
        assigned = get_check_assignment()
        lines += ["", "Counted reading per check paper (seeded draw): "
                  + ", ".join(f"{k} {PIPE_LABEL[v]}" for k, v in sorted(assigned.items())) + ".", ""]
    return lines


HUMAN_ANSWERS = MR_DATA / "human_check" / "answers.csv"
OWN_STATUS = ("partial", "likely_complete")  # the reader judged it the study's own (part or all of it)


def get_human_answers(path: Path = HUMAN_ANSWERS) -> dict[tuple[str, str], dict[str, str]]:
    """Return the human-check answers keyed by (paper, part), or nothing when none are recorded. Reads the csv."""
    if not path.exists():
        return {}
    with path.open() as fh:
        return {(r["paper"], r["part"]): r for r in csv.DictReader(fh)}


def get_mr_row(r: PaperResult, human: dict[tuple[str, str], dict[str, str]] | None = None) -> dict[str, Any]:
    """Return one paper's machine-readability row. Per part: whether it has content to read, the form of its fullest
    version, the blocking mechanism (blank when text or no content), its role (own: the study's own prompts, outputs,
    code or settings, as the reader judged them, part or all; example: an illustrative example only; not_ai: not AI
    material, from the human check only), whether a human checked it, and whether it is a blocked own part. A human
    answer overrides the reader: its role stands, and a part the human found copyable, or given as text elsewhere, is
    not blocked. Paper level: narrow and broad (a blocked own part, M1 or M2 / any mechanism), the same including
    examples, example_only (blocked parts, none own), and the every-appearance measures. Pure."""
    human = human or {}
    row: dict[str, Any] = {"paper": r.paper, "pipeline": r.pipeline}
    for p in PARTS:
        has = r.given_liberal[p]
        mech = MECHANISM.get(r.form[p], "") if has else ""
        role = ("own" if r.status[p] in OWN_STATUS else "example") if has else ""
        h = human.get((r.paper, p)) if has else None
        if h:
            role = h.get("role") or role
            if h.get("picture_only") == "No" or h.get("text_copy") == "Yes":
                mech = ""
        row.update({f"{p}_has_content": has, f"{p}_form": r.form[p] if has else "no_content", f"{p}_mechanism": mech,
                    f"{p}_role": role, f"{p}_human_checked": bool(h), f"{p}_blocked_own": bool(mech) and role == "own"})
    own = [(row[f"{p}_mechanism"], row[f"{p}_role"]) for p in PARTS]
    row["narrow"] = any(m in ("M1", "M2") and ro == "own" for m, ro in own)
    row["broad"] = any(m and ro == "own" for m, ro in own)
    row["narrow_incl_examples"] = any(m in ("M1", "M2") and ro in ("own", "example") for m, ro in own)
    row["broad_incl_examples"] = any(m and ro in ("own", "example") for m, ro in own)
    row["example_only"] = row["broad_incl_examples"] and not row["broad"]
    row["any_place_narrow"], row["any_place_broad"] = r.narrow, r.broad
    return row


def get_human_check_tables(results: list[PaperResult], human: dict[tuple[str, str], dict[str, str]]) -> dict[str, Any]:
    """Return the human check's agreement with the readers: parts checked, parts confirmed as only a picture or broken
    text, the roles given, agreement with the reader's own-or-example call, the disagreements, and the sampled papers'
    standing on the main measure before and after the check. Pure."""
    if not human:
        return {}
    res = {r.paper: r for r in results if r.counted}
    rows = []
    for (paper, part), h in sorted(human.items()):
        reader = "own" if res[paper].status[part] in OWN_STATUS else "example"
        rows.append({"paper": paper, "part": part, "reader": reader, "human": h.get("role", ""),
                     "picture_only": h.get("picture_only", ""), "text_copy": h.get("text_copy", "")})
    papers = sorted({x["paper"] for x in rows})
    before = {k: get_mr_row(res[k])["narrow"] for k in papers}
    after = {k: get_mr_row(res[k], human)["narrow"] for k in papers}
    return {"parts_checked": len(rows), "picture_confirmed": sum(x["picture_only"] == "Yes" for x in rows),
            "text_copy_found": sum(x["text_copy"] == "Yes" for x in rows),
            "roles": {ro: sum(x["human"] == ro for x in rows) for ro in ("own", "example", "not_ai")},
            "role_agree": sum(x["reader"] == x["human"] for x in rows),
            "disagreements": [x for x in rows if x["reader"] != x["human"]],
            "papers": papers, "narrow_before_check": sorted(k for k in papers if before[k]),
            "narrow_after_check": sorted(k for k in papers if after[k])}


def get_mr_tables(results: list[PaperResult], human: dict[tuple[str, str], dict[str, str]] | None = None
                  ) -> dict[str, Any]:
    """Return the machine-readability counts from the counted results, with human answers applied: per part, the
    parts with the study's own content and the form of their fullest version, and the example-only parts; paper-level
    main measures (own parts), the same including examples, example-only papers, by mechanism and by pipeline with a
    Fisher exact test; the checks; the cross-check of form; and the human check. Pure."""
    human = human or {}
    counted = [get_mr_row(r, human) for r in results if r.counted]
    n = len(counted)
    pipes = sorted({r["pipeline"] for r in counted})
    t: dict[str, Any] = {"papers": n, "by_pipeline_papers": {pp: sum(r["pipeline"] == pp for r in counted)
                                                              for pp in pipes}}
    t["parts"] = {p: {"with_content": sum(r[f"{p}_role"] == "own" for r in counted),
                      "text": sum(r[f"{p}_role"] == "own" and not r[f"{p}_mechanism"] for r in counted),
                      **{m: sum(r[f"{p}_role"] == "own" and r[f"{p}_mechanism"] == m for r in counted)
                         for m in MECHANISM_LABEL},
                      "blocked": sum(r[f"{p}_blocked_own"] for r in counted),
                      "example_only_parts": sum(r[f"{p}_role"] == "example" for r in counted),
                      "example_blocked": sum(r[f"{p}_role"] == "example" and bool(r[f"{p}_mechanism"])
                                             for r in counted)} for p in PARTS}
    t["any_content"] = sum(any(r[f"{p}_role"] == "own" for p in PARTS) for r in counted)
    for k in ("narrow", "broad", "narrow_incl_examples", "broad_incl_examples", "example_only", "any_place_narrow",
              "any_place_broad"):
        t[k] = sum(r[k] for r in counted)
    t["papers_by_mechanism"] = {m: sum(any(r[f"{p}_blocked_own"] and r[f"{p}_mechanism"] == m for p in PARTS)
                                       for r in counted) for m in MECHANISM_LABEL}
    t["papers_broad"] = sorted(r["paper"] for r in counted if r["broad"])
    t["papers_example_only"] = sorted(r["paper"] for r in counted if r["example_only"])
    t["by_pipeline"] = {pp: {k: sum(r[k] for r in counted if r["pipeline"] == pp)
                             for k in ("narrow", "broad", "narrow_incl_examples")} for pp in pipes}
    if len(pipes) == 2:
        (x, y), bp, np_ = pipes, t["by_pipeline"], t["by_pipeline_papers"]
        t["by_pipeline_fisher"] = {k: get_fisher_two_sided(bp[x][k], np_[x] - bp[x][k], bp[y][k], np_[y] - bp[y][k])
                                   for k in ("narrow", "broad", "narrow_incl_examples")}
    t["checks"] = get_tables(results)["checks"]
    t["form_cross_check"] = {
        k: {"form_agree": sum(a.form[p] == b.form[p] for p in PARTS),
            "claude": a.form, "openai": b.form}
        for k in sorted({r.paper for r in results if not r.counted})
        for a, b in [(next(r for r in results if r.paper == k and r.pipeline == "claude"),
                      next(r for r in results if r.paper == k and r.pipeline == "openai"))]}
    t["human_check"] = get_human_check_tables(results, human)
    return t


def get_mr_summary_lines(t: dict[str, Any], missing: list[str]) -> list[str]:
    """Return the markdown lines of the machine-readability SUMMARY.md from get_mr_tables. Pure."""
    n = t["papers"]
    lines = ["# Machine readability of the AI-use record, all chapter papers", ""]
    if missing:
        lines += [f"**Incomplete: {len(missing)} counted papers have no settled reading yet:** {' '.join(missing)}", ""]
    lines += [f"Papers counted: {n} ({', '.join(f'{PIPE_LABEL[p]} {c}' for p, c in t['by_pipeline_papers'].items())}).",
              "Built by `chapter1/machine_readable/results.py` from the settled review answers and the human-check "
              "answers (`human_check/answers.csv`, which override the readers for the parts checked); every count is "
              "in `mr_tables.json` and every paper in `mr_papers.csv`.", "",
              "The question: for each part of the study's own AI-use record (the prompts, outputs, code and settings "
              "the study actually used or got), can software read its fullest version as text? A part counts when the "
              "paper gives at least an excerpt of the study's own; a part given only as an illustrative example is "
              "counted apart, and a part described in words alone has nothing to read. Mechanisms: "
              + "; ".join(f"{m} {lab}" for m, lab in MECHANISM_LABEL.items()) + ".", "",
              "## Per part: the form of the fullest version of the study's own part", "",
              "| Part | With the study's own content | Text | " + " | ".join(MECHANISM_LABEL)
              + " | Blocked | Example only (blocked) |", "|---|---|---|" + "---|" * (len(MECHANISM_LABEL) + 2)]
    for p in PARTS:
        c = t["parts"][p]
        lines.append(f"| {p} | {get_pct(c['with_content'], n)} | {c['text']} | "
                     + " | ".join(str(c[m]) for m in MECHANISM_LABEL)
                     + f" | {get_pct(c['blocked'], c['with_content'])} | {c['example_only_parts']} "
                       f"({c['example_blocked']}) |")
    lines += ["", "## Paper-level measures", "",
              f"- Papers giving at least an excerpt of the study's own record in some part: {get_pct(t['any_content'], n)}.",
              f"- **Narrow** (a part of the study's own record whose fullest version is inside an image or does not "
              f"extract intact, M1 or M2): {get_pct(t['narrow'], n)}.",
              f"- **Broad** (a part of the study's own record blocked by any mechanism, M1 to M4): {get_pct(t['broad'], n)}.",
              "- Papers with an own part blocked, by mechanism: "
              + "; ".join(f"{m} {get_pct(k, n)}" for m, k in t["papers_by_mechanism"].items()) + ".",
              f"- Secondary, examples: papers whose only blocked parts are illustrative examples "
              f"{get_pct(t['example_only'], n)}; narrow including examples {get_pct(t['narrow_incl_examples'], n)}, "
              f"broad including examples {get_pct(t['broad_incl_examples'], n)}.",
              f"- Secondary, every place a part appears (a paper counts when some appearance is blocked, even if the "
              f"same part is also given as text elsewhere; examples included): narrow "
              f"{get_pct(t['any_place_narrow'], n)}, broad {get_pct(t['any_place_broad'], n)}.", "",
              "## By pipeline (papers were assigned by a seeded draw)", "",
              "| Pipeline | Papers | Narrow | Broad | Narrow including examples |", "|---|---|---|---|---|"]
    for pp, k in t["by_pipeline_papers"].items():
        b = t["by_pipeline"][pp]
        lines.append(f"| {PIPE_LABEL[pp]} | {k} | {get_pct(b['narrow'], k)} | {get_pct(b['broad'], k)} | "
                     f"{get_pct(b['narrow_incl_examples'], k)} |")
    if "by_pipeline_fisher" in t:
        f = t["by_pipeline_fisher"]
        lines.append(f"| Two-sided Fisher exact p | | {f['narrow']:.3f} | {f['broad']:.3f} | "
                     f"{f['narrow_incl_examples']:.3f} |")
    hc = t.get("human_check") or {}
    if hc:
        lines += ["", "## Human check", "",
                  f"- Parts checked: {hc['parts_checked']}, in {len(hc['papers'])} sampled papers.",
                  f"- Confirmed as only a picture or broken text: {hc['picture_confirmed']} of {hc['parts_checked']}; "
                  f"a text copy elsewhere: {hc['text_copy_found']}.",
                  f"- What the parts show: the study's own {hc['roles']['own']}, an illustrative example "
                  f"{hc['roles']['example']}, not AI material {hc['roles']['not_ai']}.",
                  f"- The reader's own-or-example call agreed with the check on {hc['role_agree']} of "
                  f"{hc['parts_checked']} parts. Disagreements: "
                  + "; ".join(f"{d['paper']} {d['part']} (reader {d['reader']}, check {d['human']})"
                              for d in hc["disagreements"]) + ".",
                  f"- Sampled papers on the narrow measure with the readers' calls: "
                  f"{len(hc['narrow_before_check'])} of {len(hc['papers'])}; after the check: "
                  f"{len(hc['narrow_after_check'])} ({' '.join(hc['narrow_after_check'])})."]
    lines += ["", "## Checks", ""]
    for pp, c in t["checks"].items():
        lines.append(f"- {PIPE_LABEL[pp]}: {c['readings']} readings; {c['quotes_not_verbatim']} evidence quotes not "
                     f"verbatim; {c['papers_packet_not_read_all']} packets not read in full.")
    lines += ["- Check papers read by both pipelines, parts whose form agrees: "
              + "; ".join(f"{k} {c['form_agree']} of 4" for k, c in t["form_cross_check"].items()) + ".", "",
              "The completeness verdicts and every other count, kept for reference and not used by the chapter: "
              "`results_v4_full_with_completeness/`.", ""]
    return lines


def set_results(allow_missing: bool = False, out: Path = FULL_OUT, mr_out: Path = MR_OUT) -> dict[str, Any]:
    """Write the full results (papers.csv, tables.json, SUMMARY.md in out) and the machine-readability results
    (mr_papers.csv, mr_tables.json, SUMMARY.md in mr_out), and return the full tables. Side effect: writes six files.
    Raises when a counted paper has no settled reading, unless allow_missing is set."""
    results, missing = get_results(get_sources())
    if missing and not allow_missing:
        raise RuntimeError(f"{len(missing)} counted papers have no settled reading: {' '.join(missing)}")
    t = get_tables(results)
    t["missing"] = missing
    out.mkdir(parents=True, exist_ok=True)
    with (out / "papers.csv").open("w", newline="") as fh:
        cols = ["paper", "pipeline", "counted", "items", "changes", "quotes_not_verbatim", "images_not_viewed",
                "packet_read_all", "narrow", "broad", "own_links", "repos_cut"]
        cols += [f"{p}_{k}" for p in PARTS for k in ("status", "form", "given_liberal", "given_conservative",
                                                      "unreadable_liberal", "unreadable_conservative")]
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in sorted(results, key=lambda r: (r.paper, not r.counted)):
            row: dict[str, Any] = {c: getattr(r, c) for c in cols[:10]}
            row["own_links"], row["repos_cut"] = " ".join(r.own_links), " ".join(r.repos_cut)
            for p in PARTS:
                row.update({f"{p}_status": r.status[p], f"{p}_form": r.form[p],
                            f"{p}_given_liberal": r.given_liberal[p], f"{p}_given_conservative": r.given_conservative[p],
                            f"{p}_unreadable_liberal": r.unreadable_liberal[p],
                            f"{p}_unreadable_conservative": r.unreadable_conservative[p]})
            w.writerow(row)
    (out / "tables.json").write_text(json.dumps(t, indent=1))
    (out / "SUMMARY.md").write_text("\n".join(get_summary_lines(t, missing)) + "\n")
    human = get_human_answers()
    mt = get_mr_tables(results, human)
    mt["missing"] = missing
    mr_out.mkdir(parents=True, exist_ok=True)
    rows = [get_mr_row(r, human) for r in sorted(results, key=lambda r: r.paper) if r.counted]
    with (mr_out / "mr_papers.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (mr_out / "mr_tables.json").write_text(json.dumps(mt, indent=1))
    (mr_out / "SUMMARY.md").write_text("\n".join(get_mr_summary_lines(mt, missing)) + "\n")
    return t


if __name__ == "__main__":
    tables = set_results(allow_missing="--allow-missing" in sys.argv)
    print(f"{tables['papers']} papers counted; {len(tables['missing'])} missing; written to {MR_OUT} and {FULL_OUT}")
