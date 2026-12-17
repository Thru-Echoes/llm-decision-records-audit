"""Report agreement, timing and endpoint stability for the modular pipeline.

Reads the coder and final forms under data/library/{policy,paper}_codes/, the scored tables under
data/library/out/{coder1,coder2,final}/, and data/library/calls.jsonl. Writes data/library/out/report.json and
agreement.csv:
- slot agreement, coder1 vs coder2 and each coder vs final, by slot family (policy: text found, addressed,
  strength, uses, places, markers; paper: dates, uses, tools, reporting items, locations, other),
- endpoint agreement: each paper's category, G4a and G4b per reading when scored from coder1's forms alone,
  coder2's alone, and the final forms,
- timing and tokens per task from the call log,
- the earlier venue-level run's outcomes beside the new adjudicated categories, for the papers both cover.

Side effects: writes the files above.

Run: python3 report_library.py [setter,...]
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from typing import Any

import score
from code_items import get_items, get_paper_slots, get_policy_slots
from models import DATA

LIB = DATA / "library"
ENDPOINTS = ("category", "category_with_platform", "category_own_pages", "category_wide_scope", "category_narrow_scope",
             "category_open_list",
             "category_name_plus_version", "g4a_strict", "g4a_broad", "g4b_strict", "g4b_expectation",
             "g4b_broad", "outcome_strict", "outcome_broad")


def get_family(kind: str, slot: str) -> str:
    """Return the family a slot is reported under."""
    if kind == "policy":
        if slot.startswith("markers."):
            return "markers"
        if slot == "has_author_ai_text":
            return "text found"
        return slot.split(".")[1].replace("strength_max", "strength").replace("applies_to", "uses").replace(
            "excludes", "uses").replace("scope_names_uses", "uses")
    if slot.endswith("_date"):
        return "dates"
    if slot.startswith("use_"):
        return "uses"
    if slot.startswith("in_"):
        return "locations"
    if slot == "tools":
        return "tools"
    if slot in ("ai_listed_as_author", "ai_generated_images", "supplement_referenced_not_in_text"):
        return "other"
    return "reporting items"


def get_slots(kind: str, source: str, item: str) -> dict[str, str] | None:
    """Return the comparable slots of one item's form from a source, or None."""
    form = score.get_form(kind, source, item)
    if form is None:
        return None
    return get_policy_slots(form) if kind == "policy" else get_paper_slots(form)


def get_agreement(kind: str, items: list[str], a: str, b: str) -> list[dict[str, Any]]:
    """Return agreement rows by family for two sources over items."""
    fam: dict[str, list[bool]] = defaultdict(list)
    for i in items:
        sa, sb = get_slots(kind, a, i), get_slots(kind, b, i)
        if sa is None or sb is None:
            continue
        for k in set(sa) | set(sb):
            fam[get_family(kind, k)].append(sa.get(k) == sb.get(k))
    rows = [{"kind": kind, "comparison": f"{a} vs {b}", "family": f, "n": len(v), "agree": sum(v),
             "percent": round(100 * sum(v) / len(v), 1)} for f, v in sorted(fam.items())]
    allv = [x for v in fam.values() for x in v]
    if allv:
        rows.append({"kind": kind, "comparison": f"{a} vs {b}", "family": "ALL", "n": len(allv), "agree": sum(allv),
                     "percent": round(100 * sum(allv) / len(allv), 1)})
    return rows


def get_timing() -> list[dict[str, Any]]:
    """Return per-task call counts, seconds and tokens from the call log."""
    by: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in (LIB / "calls.jsonl").read_text().splitlines():
        r = json.loads(line)
        by[r["task"]].append(r)
    out = []
    for task, rs in sorted(by.items()):
        secs = [r["seconds"] for r in rs]
        out.append({"task": task, "calls": len(rs), "accepted": sum(r["accepted"] for r in rs),
                    "first_try": sum(r["attempts"] == 1 for r in rs),
                    "median_seconds": round(statistics.median(secs), 1), "max_seconds": max(secs),
                    "sum_minutes": round(sum(secs) / 60, 1),
                    "input_tokens": sum(r["usage"]["input"] for r in rs),
                    "output_tokens": sum(r["usage"]["output"] for r in rs)})
    return out


def main(setters: list[str] | None) -> None:
    rows: list[dict[str, Any]] = []
    for kind in ("policy", "paper"):
        items = sorted(get_items(kind, setters))
        rows += get_agreement(kind, items, "coder1", "coder2")
        rows += get_agreement(kind, items, "coder1", "final")
        rows += get_agreement(kind, items, "coder2", "final")
    tables = {}
    for src in ("coder1", "coder2", "final", "adjudicated"):
        score.main(src, setters)
        tables[src] = {r["paper_key"]: r for r in json.loads((LIB / "out" / src / "paper_outcomes.json").read_text())}
    end_rows = []
    for e in ENDPOINTS:
        for a, b in (("coder1", "coder2"), ("coder1", "final"), ("coder2", "final"), ("final", "adjudicated")):
            keys = sorted(set(tables[a]) & set(tables[b]))
            agree = sum(tables[a][k].get(e) == tables[b][k].get(e) for k in keys)
            end_rows.append({"endpoint": e, "comparison": f"{a} vs {b}", "n": len(keys), "agree": agree})
    old = {}
    old_path = DATA / "trial" / "paper_endpoints.json"
    if old_path.exists():
        for r in json.loads(old_path.read_text()):
            old[r["paper_key"]] = {"old_outcome": r.get("final:outcome_primary", ""),
                                   "old_g4b": r.get("final:g4b_rubric", "")}
    adj = tables["adjudicated"]
    beside = [{"paper_key": k, **old[k], "new_category": adj[k]["category"],
               "new_category_with_platform": adj[k]["category_with_platform"],
               "new_category_wide_scope": adj[k]["category_wide_scope"],
               "new_g4b_strict": adj[k].get("g4b_strict"), "new_g4b_broad": adj[k].get("g4b_broad"),
               "new_missed": adj[k].get("missed_items", ""),
               "new_missed_with_platform": adj[k].get("missed_items_with_platform", "")}
              for k in sorted(old) if k in adj]
    report = {"slot_agreement": rows, "endpoint_agreement": end_rows, "timing": get_timing(),
              "earlier_run_beside_new": beside}
    out = LIB / "out"
    (out / "report.json").write_text(json.dumps(report, indent=1))
    with (out / "agreement.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        if r["family"] == "ALL" or r["comparison"] == "coder1 vs coder2":
            print(f"{r['kind']:6} {r['comparison']:18} {r['family']:22} {r['agree']:>5}/{r['n']:<5} {r['percent']}%")
    for r in end_rows:
        print(f"{r['endpoint']:24} {r['comparison']:18} {r['agree']}/{r['n']}")
    for r in report["timing"]:
        print(r)
    for r in beside:
        print(r)


if __name__ == "__main__":
    main(sys.argv[1].split(",") if len(sys.argv) > 1 else None)
