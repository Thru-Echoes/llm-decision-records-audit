"""Join the eight further policy questions with the final human rubric scores of the 92 chapter papers.

For each question that maps onto a rubric variable, the papers whose venue asked (at the published date, on the
primary pages) are compared with the papers whose venue had policy text but did not ask, on the matching variable:
- which_outputs, specific outputs beyond image-only rules, and research-scope specific or any grain -> D1
- fate_of_outputs, research scope -> D2
- human_role, any scope -> B2
- records, research scope -> G1 and G2
- limitations, any scope -> E2
The three enforcement questions (consequence, venue_checks, guidance) are given with the mean D score and the
compliance category (C1, liberal reading) of the papers on each side. Everything is descriptive: counts, no test.

Reads: out/paper_answers.csv (extra_merge.py), ../out/chapter/paper_variables.csv (C1), and the combined human
scores ../../scores/final-scores-nov-2026/combined_cells.csv (scripts/build_combined_scores.py), the scores the
chapter reports. Forty-seven cells keep a range between two human scores, so every result is computed at the lower and
the upper bound. B2-002 is excluded, so the base is the 92 chapter papers, 86 of them with policy text.
Writes under data/library/extra_questions/out/: rubric_join.csv (one row per bound, comparison and side) and
RUBRIC_JOIN.md (the same as text, both bounds). No model calls. Exports: get_scores, get_rubric_join, set_rubric_join.
Run: python3 extra_questions.py merge (from scripts/), which calls set_rubric_join after the merge.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from build_chapter_variables import EXCLUDED, get_rows
from extra_merge import LIB, OUT, set_rows

VARS = ("A1", "A2", "A3", "B1", "B2", "C1", "C2", "D1", "D2", "D3", "E1", "E2", "F1", "F2", "G1", "G2", "G3")
SPECIFIC = "specific outputs or decisions"
COMPARISONS: list[tuple[str, str, Callable[[str], bool], str, str]] = [
    ("which_outputs", "which_outputs_beyond_images", lambda a: a == SPECIFIC, "D1",
     "specific outputs, beyond image-only rules"),
    ("which_outputs", "which_outputs_research_scope", lambda a: a == SPECIFIC, "D1",
     "specific outputs, research scope (image rules included)"),
    ("which_outputs", "which_outputs_research_scope", lambda a: a != "no", "D1",
     "any grain (specific or sections), research scope"),
    ("fate_of_outputs", "fate_of_outputs_research_scope", lambda a: a == "yes", "D2", "research scope"),
    ("human_role", "human_role", lambda a: a == "yes", "B2", "any scope"),
    ("records", "records_research_scope", lambda a: a == "yes", "G1", "research scope"),
    ("records", "records_research_scope", lambda a: a == "yes", "G2", "research scope"),
    ("limitations", "limitations", lambda a: a == "yes", "E2", "any scope"),
]
ENFORCEMENT = ("consequence", "venue_checks", "guidance")
LIST_UP_TO = 12


COMBINED = LIB.parents[2] / "scores" / "final-scores-nov-2026" / "combined_cells.csv"
BOUNDS = ("lower", "upper")


def get_scores(bound: str = "lower") -> dict[str, dict[str, float | None]]:
    """Return {paper_key: {variable: score or None}} from the combined human scores at one bound ("lower" or
    "upper"), chapter papers only. Read-only. A blank cell is None."""
    out: dict[str, dict[str, float | None]] = {}
    for r in get_rows(COMBINED):
        if r["in_chapter"] != "yes" or r["paper_key"] in EXCLUDED:
            continue
        v = r[bound].strip()
        out.setdefault(r["paper_key"], {x: None for x in VARS})[r["variable"]] = float(v) if v in {"0", "1", "2"} \
            else None
    return out


def get_d(score: dict[str, float | None]) -> float | None:
    """Return the paper's D score on the chapter's 0 to 1 scale: mean of the scored D1 to D3, divided by 2. Pure."""
    vals = [x for x in (score[v] for v in ("D1", "D2", "D3")) if x is not None]
    return sum(vals) / len(vals) / 2 if vals else None


def get_side(keys: list[str], var: str, scores: dict[str, dict[str, float | None]]) -> dict[str, Any]:
    """Return the 0, 1, 2 counts of var over the papers in keys, with the scored n. Pure."""
    vals = [x for x in (scores[k][var] for k in keys) if x is not None]
    n = len(vals)
    c = Counter(int(v) for v in vals)
    return {"papers": len(keys), "scored": n, "score_0": c[0], "score_1": c[1], "score_2": c[2],
            "full_pct": round(100 * c[2] / n) if n else "", "absent_pct": round(100 * c[0] / n) if n else ""}


def get_rubric_join(bound: str = "lower") -> tuple[list[dict[str, Any]], list[str]]:
    """Return (rows for rubric_join.csv, lines for RUBRIC_JOIN.md) at one bound of the combined scores. Pure apart
    from reading the inputs."""
    answers = {r["paper_key"]: r for r in get_rows(OUT / "paper_answers.csv") if r["in_chapter"] == "yes"}
    c1 = {r["paper_key"]: r["C1_compliance"] for r in get_rows(LIB / "out" / "chapter" / "paper_variables.csv")}
    scores = get_scores(bound)
    assert set(scores) == set(answers), "score sheet and paper answers hold different chapter papers"
    assert len(scores) == 92, f"expected 92 chapter papers, got {len(scores)}"
    has = sorted(k for k, r in answers.items() if r["which_outputs"] != "")
    rows: list[dict[str, Any]] = []
    L = ["# The eight further questions beside the human rubric scores", "",
         "Generated by scripts/extra_rubric_join.py. Do not edit by hand. Base: the 92 chapter papers, "
         f"{len(has)} with policy text at the published date. 'Asked' means the venue's primary pages in force at "
         "the published date answer yes (out/paper_answers.csv). Rubric scores are the combined human scores at the "
         f"{bound} bound. Counts only, no test. Which policy answers are human-checked: SUMMARY.md.", "",
         "This is not a compliance reading. The rules on the asked side for which_outputs and fate_of_outputs ask "
         "authors to identify generated content or the aspects of the work affected, not analytical decisions, and "
         "the ACM rule applies only when entire sections were generated. The comparison shows what the papers record "
         "under the rules closest to each rubric variable, not whether the papers met those rules.", "",
         "## Asked against not asked, on the matching rubric variable", "",
         "| Question | Reading | Variable | Side | Papers | Scored | 0 | 1 | 2 | Full | Absent |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for q, col, pred, var, reading in COMPARISONS:
        asked = [k for k in has if pred(answers[k][col])]
        sides = {"asked": asked, "not asked": [k for k in has if k not in asked]}
        for side, keys in sides.items():
            s = get_side(keys, var, scores)
            listed = "; ".join(f"{k} ({answers[k]['venue_id']}, {var}={scores[k][var]})" for k in keys) \
                if side == "asked" and len(keys) <= LIST_UP_TO else ""
            rows.append({"bound": bound, "question": q, "column": col, "reading": reading, "variable": var, "side": side, **s,
                         "papers_listed": listed})
            L.append(f"| {q} | {reading} | {var} | {side} | {s['papers']} | {s['scored']} | {s['score_0']} | "
                     f"{s['score_1']} | {s['score_2']} | {s['score_2']} of {s['scored']} ({s['full_pct']}%) | "
                     f"{s['score_0']} of {s['scored']} ({s['absent_pct']}%) |")
    L += ["", "Papers on the asked side, where there are at most 12:", ""]
    L += [f"- {r['question']} ({r['reading']}) -> {r['variable']}: {r['papers_listed']}" for r in rows
          if r["papers_listed"]]
    L += ["", "## Enforcement questions: D score and compliance category on each side", "",
          "| Question | Side | Papers | Mean D (0 to 1) | Compliance category (C1, liberal) |", "|---|---|---|---|---|"]
    for q in ENFORCEMENT:
        for side, keys in (("yes", [k for k in has if answers[k][q] == "yes"]),
                           ("no", [k for k in has if answers[k][q] != "yes"])):
            ds = [d for d in (get_d(scores[k]) for k in keys) if d is not None]
            mean = round(sum(ds) / len(ds), 2) if ds else ""
            cats = Counter(c1[k] for k in keys)
            rows.append({"bound": bound, "question": q, "column": q, "reading": "any scope", "variable": "D (mean)", "side": side,
                         "papers": len(keys), "scored": len(ds), "mean_d": mean,
                         "c1": "; ".join(f"{c}: {n}" for c, n in cats.most_common())})
            L.append(f"| {q} | {side} | {len(keys)} | {mean} | {'; '.join(f'{c} {n}' for c, n in cats.most_common())} |")
    d1 = get_side(list(scores), "D1", scores)
    d2 = get_side(list(scores), "D2", scores)
    L += ["", "## Anchors (must match the chapter's audit numbers)", "",
          f"- D1 full over the 92: {d1['score_2']} of {d1['scored']} ({d1['full_pct']}%).",
          f"- D2 absent over the 92: {d2['score_0']} of {d2['scored']} ({d2['absent_pct']}%)."]
    return rows, L


def set_rubric_join() -> None:
    """Write out/rubric_join.csv and out/RUBRIC_JOIN.md at both bounds. Side effects: writes those two files."""
    rows: list[dict[str, Any]] = []
    lines: list[str] = []
    for b in BOUNDS:
        r, L = get_rubric_join(b)
        rows += r
        lines += ([f"# Lower bound"] if b == "lower" else ["", "", "# Upper bound"]) + [""] + L
    fields = ["bound", "question", "column", "reading", "variable", "side", "papers", "scored", "score_0", "score_1",
              "score_2", "full_pct", "absent_pct", "mean_d", "c1", "papers_listed"]
    set_rows(OUT / "rubric_join.csv", rows, fields)
    (OUT / "RUBRIC_JOIN.md").write_text("\n".join(lines) + "\n")
