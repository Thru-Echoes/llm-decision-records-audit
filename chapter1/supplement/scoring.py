"""Chapter 1 supplement tables on the scoring: agreement for each variable with 95% intervals (plan task A5), and the
combining rule with its counts and the cells kept as a range (plan task E1). Only human scores enter.

Agreement is computed on the human scores before combining. For each variable, over the 92 chapter papers:
- percent agreement: the share of coder pairs scoring the same paper that gave the same score (every pair of human
  coders on a paper counts once);
- Krippendorff's alpha, ordinal, over all human coders (coder 3, the second coder, and the two other human coders);
- a 95% percentile interval for each, from 2,000 bootstrap resamples of papers (fixed seed).
The combining-rule table repeats the counts of the combined scores (agreed, majority, kept as a range) and gives every
dimension at both bounds.

Input (read-only): paths.COMBINED_CELLS. Outputs: data/supplement/agreement_by_variable.csv,
data/supplement/range_cells.csv, data/supplement/SUPPLEMENT_SCORING.md.
Exports: get_cells, get_agreement, get_bounds, set_tables. Side effects: set_tables writes the three outputs.
Run: python -m chapter1.supplement.scoring
"""

from __future__ import annotations

import csv
import itertools
from pathlib import Path

import krippendorff
import numpy as np
from pydantic import BaseModel, Field

from chapter1.paths import COMBINED_CELLS, DATA

OUT = DATA / "supplement"
HUMANS = ("coder_1", "coder_2", "coder_3", "coder_4")
VARS = ["A1", "A2", "A3", "B1", "B2", "C1", "C2", "D1", "D2", "D3", "E1", "E2", "F1", "F2", "G1", "G2", "G3"]
DIMS = {d: [v for v in VARS if v[0] == d] for d in "ABCDEFG"}
SEED = 20261117
N_BOOT = 2000


class Agreement(BaseModel):
    """Agreement among the human coders on one variable."""

    variable: str
    pairs: int = Field(..., ge=0, description="Coder pairs scoring the same paper")
    agree_pct: float = Field(..., description="Percent of pairs giving the same score")
    agree_ci: str = Field(..., description="95% bootstrap interval of the percent")
    alpha: float = Field(..., description="Krippendorff's alpha, ordinal")
    alpha_ci: str = Field(..., description="95% bootstrap interval of alpha")


def get_cells(path: Path = COMBINED_CELLS) -> list[dict[str, str]]:
    """Return the combined cells of the chapter papers. Reads path."""
    with path.open(newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r["in_chapter"] == "yes"]


def get_matrix(cells: list[dict[str, str]], var: str) -> tuple[list[str], np.ndarray]:
    """Return (paper keys, coders x papers matrix of 0/1/2 with nan) for one variable. Pure."""
    rows = [r for r in cells if r["variable"] == var]
    keys = [r["paper_key"] for r in rows]
    m = np.array([[float(r[h]) if r[h] in {"0", "1", "2"} else np.nan for r in rows] for h in HUMANS])
    return keys, m


def get_pair_agreement(m: np.ndarray) -> tuple[int, int]:
    """Return (agreeing pairs, pairs) over every pair of coders on each paper. Pure."""
    agree = total = 0
    for j in range(m.shape[1]):
        s = [x for x in m[:, j] if not np.isnan(x)]
        for a, b in itertools.combinations(s, 2):
            total += 1
            agree += a == b
    return agree, total


def get_alpha(m: np.ndarray) -> float:
    """Return ordinal Krippendorff's alpha, or nan when it is undefined. Pure."""
    try:
        return float(krippendorff.alpha(reliability_data=m, level_of_measurement="ordinal",
                                        value_domain=[0.0, 1.0, 2.0]))
    except (ValueError, ZeroDivisionError):
        return float("nan")


def get_agreement(cells: list[dict[str, str]], n_boot: int = N_BOOT) -> list[Agreement]:
    """Return agreement for every variable with bootstrap intervals over papers. Pure (seeded)."""
    out = []
    for v in VARS:
        _, m = get_matrix(cells, v)
        a, t = get_pair_agreement(m)
        rng = np.random.default_rng(SEED)
        pct, alp = [], []
        for _ in range(n_boot):
            s = m[:, rng.integers(0, m.shape[1], m.shape[1])]
            aa, tt = get_pair_agreement(s)
            pct.append(100 * aa / tt if tt else np.nan)
            alp.append(get_alpha(s))
        f = lambda xs: f"{np.nanpercentile(xs, 2.5):.2f} to {np.nanpercentile(xs, 97.5):.2f}"  # noqa: E731
        out.append(Agreement(variable=v, pairs=t, agree_pct=round(100 * a / t, 1),
                             agree_ci=f"{np.nanpercentile(pct, 2.5):.1f} to {np.nanpercentile(pct, 97.5):.1f}",
                             alpha=round(get_alpha(m), 3), alpha_ci=f(alp)))
    return out


def get_pair_shortfall(cells: list[dict[str, str]]) -> dict[str, list[str]]:
    """Return {variable: papers} where a coder left the cell unscored on a paper that other coders scored in full,
    which is why a variable has fewer coder pairs than the most. Pure."""
    n_by_paper: dict[str, int] = {}
    for r in cells:
        n = sum(r[h] in {"0", "1", "2"} for h in HUMANS)
        n_by_paper[r["paper_key"]] = max(n_by_paper.get(r["paper_key"], 0), n)
    return {v: sorted(r["paper_key"] for r in cells if r["variable"] == v
                      and sum(r[h] in {"0", "1", "2"} for h in HUMANS) < n_by_paper[r["paper_key"]]) for v in VARS}


def get_bounds(cells: list[dict[str, str]]) -> dict[str, tuple[float, float]]:
    """Return {dimension: (lower, upper)} on 0 to 1: per paper the mean of the dimension's variables divided by 2,
    then the mean over papers, at each bound. Pure."""
    lo: dict[str, dict[str, list[int]]] = {d: {} for d in DIMS}
    hi: dict[str, dict[str, list[int]]] = {d: {} for d in DIMS}
    for r in cells:
        lo[r["variable"][0]].setdefault(r["paper_key"], []).append(int(r["lower"]))
        hi[r["variable"][0]].setdefault(r["paper_key"], []).append(int(r["upper"]))
    return {d: (float(np.mean([np.mean(x) / 2 for x in lo[d].values()])),
                float(np.mean([np.mean(x) / 2 for x in hi[d].values()]))) for d in DIMS}


def set_tables(out: Path = OUT, n_boot: int = N_BOOT) -> list[Agreement]:
    """Write the agreement table, the range cells, and SUPPLEMENT_SCORING.md. Side effect: writes three files in out."""
    out.mkdir(parents=True, exist_ok=True)
    cells = get_cells()
    ag = get_agreement(cells, n_boot)
    with (out / "agreement_by_variable.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(Agreement.model_fields))
        w.writeheader()
        for a in ag:
            w.writerow(a.model_dump())
    ranges = [r for r in cells if r["how"] == "range"]
    with (out / "range_cells.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["paper_key", "variable", *HUMANS, "scores_given", "score_kept"])
        for r in sorted(ranges, key=lambda r: (r["paper_key"], r["variable"])):
            given = sorted({r[h] for h in HUMANS if r[h] in {"0", "1", "2"}})
            w.writerow([r["paper_key"], r["variable"], *(r[h] for h in HUMANS), " / ".join(given), r["lower"]])
    how = {k: sum(r["how"] == k for r in cells) for k in ("agree", "majority", "range")}
    bounds = get_bounds(cells)
    L = ["# Supplement: scoring, agreement and the combining rule", "",
         "Generated by chapter1/supplement/scoring.py from the combined human scores. Do not edit by hand.", "",
         "## Agreement among the human coders, by variable (before combining)", "",
         "| Variable | Coder pairs | Agreement % (95% interval) | Ordinal alpha (95% interval) |", "|---|---|---|---|"]
    L += [f"| {a.variable} | {a.pairs} | {a.agree_pct} ({a.agree_ci}) | {a.alpha} ({a.alpha_ci}) |" for a in ag]
    most = max(a.pairs for a in ag)
    short = get_pair_shortfall(cells)
    n_cod: dict[str, int] = {}
    for r in cells:
        n_cod[r["paper_key"]] = max(n_cod.get(r["paper_key"], 0), sum(r[h] in {"0", "1", "2"} for h in HUMANS))
    two, three = sum(n == 2 for n in n_cod.values()), sum(n == 3 for n in n_cod.values())
    L += ["", f"Intervals: 95% percentile bootstrap over papers, {n_boot} resamples.", "",
          f"Coder pairs: {two} papers had two human coders (one pair each) and {three} had three (three pairs each), {most} "
          "pairs in all. A variable has fewer pairs where one of the three coders left that cell unscored on a "
          "three-coder paper, which removes two pairs: "
          + "; ".join(f"{v} {a.pairs} ({', '.join(short[v])})" for v, a in zip(VARS, ag) if a.pairs < most) + ".",
          "",
          "## The combining rule and its counts", "",
          "Where every human coder agreed, that score; on papers with three coders, a strict majority; otherwise the "
          "coders were tied, a third person settled the cell by discussion, and the lower of the scores given was "
          "kept.", "",
          f"Of {len(cells)} cells: agreed {how['agree']}, majority {how['majority']}, tied and settled at the lower "
          f"score {how['range']}.", "",
          "| Dimension | Mean (settled scores) |", "|---|---|"]
    L += [f"| {d} | {a:.3f} |" for d, (a, _) in bounds.items()]
    low_lo = min(bounds, key=lambda d: bounds[d][0])
    low_hi = min(bounds, key=lambda d: bounds[d][1])
    L += ["", f"Lowest dimension: {low_lo}.", "",
          f"Sensitivity: had the higher score been kept in every tied cell, mean D would be {bounds['D'][1]:.3f} and "
          f"the lowest dimension {low_hi}.", "",
          "Every tied cell, with each human score, the scores given and the score kept: range_cells.csv."]
    (out / "SUPPLEMENT_SCORING.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return ag


if __name__ == "__main__":
    for a in set_tables():
        print(a.variable, a.pairs, a.agree_pct, a.agree_ci, a.alpha, a.alpha_ci)
