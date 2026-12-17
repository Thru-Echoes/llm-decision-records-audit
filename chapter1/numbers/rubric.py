"""Every rubric-based number in Chapter 1, from the combined human scores, with 95% intervals where they are
recommended.

Scores: the combined human scores of the 92 chapter papers (0 absent, 1 partial, 2 complete), shown on the 0 to 1
scale. In the 47 cells where the human coders were tied (no agreed or majority score), a third person settled the
score by discussion and the lower of the scores given was kept (reported by the investigator on 2026-11-26; see
data/review/HUMAN_REVIEW_REGISTER.md). Every number is therefore reported at that score, one value per key. The
`upper` column keeps the value if the higher score had been kept in those cells, and two sensitivity rows
(sens_upper_*) report mean D and the lowest dimension on that basis.

Intervals (the recommendation, in NUMBERS.md):
- dimension means, paper-type means and differences in mean D: percentile bootstrap over papers, 10,000 draws,
  fixed seed;
- the gap between D and G (and D and each other dimension): the same bootstrap, paired within papers;
- shares of papers (for example D1 full in 14 of 92): Wilson score interval.
The 92 papers are a random draw from the 547 that passed screening, so an interval describes how far the result
could move with another draw from that pool. No finite-population correction is applied, which makes the
intervals slightly conservative.

Inputs (read-only): data/explore/chapter_papers_combined.csv (chapter1.explore.dataset: combined scores joined to
paper metadata, the coders' paper types and the venue-policy answers), the venue rubric join
lit_review/venue_policies/data/library/extra_questions/out/rubric_join.csv (both bounds), the submission-only check
lit_review/venue_policies/data/library/out/chapter/submission_only_misses.csv
(venue_policies/scripts/submission_only.py),
the 5% screening check (chapter1.sampling_flow.screening_check), and the survey per-answer counts
(chapter1.survey.answer_counts).
Outputs: data/numbers/rubric_numbers.csv (one row per number) and data/numbers/NUMBERS.md (the same, grouped by
draft section, with the v15 value beside each).

Exports: Number, get_papers, get_numbers, set_numbers, get_wilson, get_boot.
Side effects: set_numbers writes the two outputs. Everything else is pure apart from reading inputs.
Run: python -m chapter1.numbers.rubric
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np
from pydantic import BaseModel, Field

from chapter1.paths import DATA, LIT
from chapter1.sampling_flow.screening_check import get_result as get_screening_check
from chapter1.survey.answer_counts import get_shared_answer_counts

DATASET = DATA / "explore" / "chapter_papers_combined.csv"
RUBRIC_JOIN = LIT / "venue_policies" / "data" / "library" / "extra_questions" / "out" / "rubric_join.csv"
SUBMISSION_ONLY = LIT / "venue_policies" / "data" / "library" / "out" / "chapter" / "submission_only_misses.csv"
TYPES = ("APPLIED", "MODEL", "SYSTEM", "APP")
OUT = DATA / "numbers"
DIMS = ["A", "B", "C", "D", "E", "F", "G"]
VARS = {"A": ["A1", "A2", "A3"], "B": ["B1", "B2"], "C": ["C1", "C2"], "D": ["D1", "D2", "D3"],
        "E": ["E1", "E2"], "F": ["F1", "F2"], "G": ["G1", "G2", "G3"]}
ALL_VARS = [v for d in DIMS for v in VARS[d]]
JOURNAL = {"Article", "Article; Early Access", "Review"}
SEED = 20261117
N_BOOT = 10000


class Number(BaseModel):
    """One reported number at both bounds, with its interval and where it sits in the draft."""

    key: str = Field(..., description="Stable identifier, used as the placeholder name")
    section: str = Field(..., description="Draft section where the number appears")
    what: str = Field(..., description="What the number is, in words")
    lower: str = Field(..., description="Value on the settled scores (lower score kept in the 47 tied cells)")
    upper: str = Field(..., description="Value had the higher score been kept in the 47 tied cells (sensitivity)")
    report: str = Field(..., description="What the text prints: the settled value")
    ci: str = Field(default="", description="95% interval at the lower bound, formatted, or blank if none is recommended")
    ci_method: str = Field(default="", description="How the interval was computed")
    ci99: str = Field(default="", description="99% interval at the lower bound, same method, for reference only")
    v15: str = Field(default="", description="The value printed in the v15 internal draft, for the update")


class Paper(BaseModel):
    """One chapter paper: scores at both bounds, metadata and the venue answers used here."""

    key: str
    paper_type: str
    finetuned: bool = Field(..., description="model_trained_or_finetuned is yes")
    weights_changed: bool
    journal: bool = Field(..., description="Journal article (article, early access or review), not a conference paper")
    lo: dict[str, int]
    hi: dict[str, int]
    compliance: str
    compliance_strict: str
    consequence: str
    venue_checks: str


def get_papers(path: Path = DATASET) -> list[Paper]:
    """Return the 92 chapter papers from the combined dataset. Reads path."""
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return [Paper(key=r["paper_key"], paper_type=r["paper_type"], finetuned=r["model_trained_or_finetuned"] == "yes",
                  weights_changed=r["weights_changed"] == "yes", journal=r["document_type"] in JOURNAL,
                  lo={v: int(float(r[v])) for v in ALL_VARS}, hi={v: int(float(r[f"{v}_upper"])) for v in ALL_VARS},
                  compliance=r["vp_C1_compliance"], compliance_strict=r["vp_C1_compliance_strict"], consequence=r["vq_consequence"],
                  venue_checks=r["vq_venue_checks"]) for r in rows]


def get_dim(p: Paper, d: str, bound: str) -> float:
    """Return a paper's dimension score on 0 to 1 at one bound. Pure."""
    s = p.lo if bound == "lower" else p.hi
    return sum(s[v] for v in VARS[d]) / len(VARS[d]) / 2


def get_wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Return the Wilson score 95% interval for k of n. Pure."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def get_boot(groups: list[np.ndarray], stat, seed: int = SEED, n_boot: int = N_BOOT
             ) -> tuple[float, float, float, float]:
    """Return (low95, high95, low99, high99): percentile intervals of stat over the same n_boot resamples, each
    group resampled with replacement on its own. Pure (seeded)."""
    rng = np.random.default_rng(seed)
    vals = np.empty(n_boot)
    for b in range(n_boot):
        vals[b] = stat(*[g[rng.integers(0, len(g), len(g))] for g in groups])
    return (float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5)), float(np.percentile(vals, 0.5)),
            float(np.percentile(vals, 99.5)))


def get_fmt2(x: float) -> str:
    """Return x to two decimals, with a minus sign rather than a hyphen. Pure."""
    t = f"{x:.2f}"
    return "0.00" if t == "-0.00" else t.replace("-", "−")


def get_report(a: str, b: str) -> str:
    """Return the reported value: the settled (lower) score. b, the value had the higher score been kept in the
    47 tied cells, is kept in the upper column only. Pure."""
    return a


def get_count(papers: list[Paper], var: str, score: int | set[int], bound: str) -> int:
    """Return how many papers score `score` (or any of a set) on var at one bound. Pure."""
    want = score if isinstance(score, set) else {score}
    return sum((p.lo if bound == "lower" else p.hi)[var] in want for p in papers)


def get_share_number(key: str, section: str, what: str, papers: list[Paper], var: str, score: int | set[int],
                     v15: str = "") -> Number:
    """Return 'k of n (p%)' at both bounds with a Wilson interval at the lower bound. Pure."""
    n = len(papers)
    kl, ku = get_count(papers, var, score, "lower"), get_count(papers, var, score, "upper")
    fl, fu = f"{kl} of {n} ({100 * kl / n:.0f}%)", f"{ku} of {n} ({100 * ku / n:.0f}%)"
    lo, hi = get_wilson(kl, n)
    l9, h9 = get_wilson(kl, n, z=2.575829)
    return Number(key=key, section=section, what=what, lower=fl, upper=fu, report=get_report(fl, fu),
                  ci=f"{100 * lo:.0f}% to {100 * hi:.0f}%", ci_method="Wilson", v15=v15,
                  ci99=f"{100 * l9:.0f}% to {100 * h9:.0f}%")


def get_mean_number(key: str, section: str, what: str, papers: list[Paper], d: str, v15: str = "") -> Number:
    """Return a dimension mean at both bounds with a bootstrap interval at the lower bound. Pure."""
    ml = float(np.mean([get_dim(p, d, "lower") for p in papers]))
    mu = float(np.mean([get_dim(p, d, "upper") for p in papers]))
    x = np.array([get_dim(p, d, "lower") for p in papers])
    lo, hi, l9, h9 = get_boot([x], lambda a: a.mean())
    return Number(key=key, section=section, what=f"{what} (n = {len(papers)})", lower=get_fmt2(ml),
                  upper=get_fmt2(mu), report=get_report(get_fmt2(ml), get_fmt2(mu)),
                  ci=f"{get_fmt2(lo)} to {get_fmt2(hi)}", ci_method="bootstrap over papers", v15=v15,
                  ci99=f"{get_fmt2(l9)} to {get_fmt2(h9)}")


def get_diff_number(key: str, section: str, what: str, a: list[Paper], b: list[Paper], v15: str = "") -> Number:
    """Return mean D of group a minus group b at both bounds, with an unpaired bootstrap interval. Pure."""
    def diff(bound: str) -> float:
        return float(np.mean([get_dim(p, "D", bound) for p in a]) - np.mean([get_dim(p, "D", bound) for p in b]))
    xa = np.array([get_dim(p, "D", "lower") for p in a])
    xb = np.array([get_dim(p, "D", "lower") for p in b])
    lo, hi, l9, h9 = get_boot([xa, xb], lambda u, w: u.mean() - w.mean())
    return Number(key=key, section=section, what=f"{what} (n = {len(a)} and {len(b)})", lower=get_fmt2(diff("lower")),
                  upper=get_fmt2(diff("upper")), report=get_report(get_fmt2(diff("lower")), get_fmt2(diff("upper"))),
                  ci=f"{get_fmt2(lo)} to {get_fmt2(hi)}", ci_method="bootstrap over papers, each group resampled",
                  ci99=f"{get_fmt2(l9)} to {get_fmt2(h9)}",
                  v15=v15)


def get_gap_number(key: str, other: str, papers: list[Paper], v15: str = "") -> Number:
    """Return mean(other) minus mean(D) with a paired bootstrap interval (positive means D is lower). Pure."""
    def gap(bound: str) -> np.ndarray:
        return np.array([get_dim(p, other, bound) - get_dim(p, "D", bound) for p in papers])
    gl, gu = gap("lower"), gap("upper")
    lo, hi, l9, h9 = get_boot([gl], lambda a: a.mean())
    return Number(key=key, section="3.3", what=f"Gap: mean {other} minus mean D (paired, n = {len(papers)})",
                  lower=get_fmt2(gl.mean()), upper=get_fmt2(gu.mean()),
                  report=get_report(get_fmt2(gl.mean()), get_fmt2(gu.mean())), ci=f"{get_fmt2(lo)} to {get_fmt2(hi)}",
                  ci99=f"{get_fmt2(l9)} to {get_fmt2(h9)}", ci_method="paired bootstrap over papers", v15=v15)


def get_lowest(papers: list[Paper], bound: str = "lower") -> str:
    """Return the lowest dimension at one bound (default: the settled scores). Pure."""
    m = {d: np.mean([get_dim(p, d, bound) for p in papers]) for d in DIMS}
    return min(m, key=lambda d: m[d])


def get_join(path: Path = RUBRIC_JOIN) -> dict[tuple[str, str, str, str, str], dict[str, str]]:
    """Return the venue rubric join rows keyed by (bound, question, reading, variable, side). Reads path."""
    with path.open(newline="", encoding="utf-8") as fh:
        return {(r["bound"], r["question"], r["reading"], r["variable"], r["side"]): r for r in csv.DictReader(fh)}


def get_fixed(key: str, section: str, what: str, value: str) -> Number:
    """Return a number that has no bound or interval (it does not depend on the rubric ranges). Pure."""
    return Number(key=key, section=section, what=what, lower=value, upper=value, report=value)


def get_screening_numbers() -> list[Number]:
    """Return the 5% screening-check rows (section 2.2). Reads the check's inputs."""
    r = get_screening_check()
    dis = "; ".join(f"record {d.record_index}: human {d.human}, AI {d.ai}, "
                    f"{'in' if d.in_chapter else 'not in'} the 92" for d in r.disagreements)
    return [get_fixed("screen_check_sample", "2.2", "5% screening check: records checked, of those the AI screened",
                      f"{r.sample} of {r.frame}"),
            get_fixed("screen_check_agree", "2.2", "5% screening check: agreement on passed against excluded",
                      f"{r.agree} of {r.sample} ({r.agree_pct}%)"),
            get_fixed("screen_check_kappa", "2.2", "5% screening check: Cohen's kappa", f"{r.kappa:.2f}"),
            get_fixed("screen_check_ai_excluded_human_passed", "2.2",
                      "5% screening check: AI exclusions the human would have passed",
                      f"{r.ai_excluded_human_passed} of {r.ai_excluded}"),
            get_fixed("screen_check_ai_passed_human_excluded", "2.2",
                      "5% screening check: AI passes the human would have excluded",
                      f"{r.ai_passed_human_excluded} of {r.ai_passed}"),
            get_fixed("screen_check_disagreements", "2.2", "5% screening check: each disagreement", dis or "none")]


def get_submission_only_number(path: Path = SUBMISSION_ONLY) -> Number:
    """Return how many of the papers that miss an obligation missed an item asked only at submission (section 3.6).
    Reads path."""
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    papers = sorted({r["paper_key"] for r in rows})
    hit = [k for k in papers if any(
        all(x["submission_only"] == "True" for x in rows if x["paper_key"] == k and x["topic"] == t)
        for t in {r["topic"] for r in rows if r["paper_key"] == k and r["level"] == "3"})]
    return get_fixed("submission_only_misses", "3.6",
                     "Papers missing an obligation whose missed item was asked only at submission",
                     f"{len(hit)} of {len(papers)}" + (f": {', '.join(hit)}" if hit else ""))


def get_numbers(papers: list[Paper]) -> list[Number]:
    """Return every rubric number of the draft, in draft order. Pure apart from reading the venue join."""
    N: list[Number] = get_screening_numbers()
    # 3.1 and Table A1: every answer of the multi-select survey questions, out of the AI users
    for a in get_shared_answer_counts():
        slug = "".join(c if c.isalnum() else "_" for c in a.answer.lower()).strip("_")
        N.append(get_fixed(f"survey_{a.question}_{slug}", "3.1, Table A1", f"Survey {a.question}: {a.answer}",
                           f"{a.count} of {a.users} ({100 * a.count / a.users:.0f}%)"))
    # 3.2: paper types, from the human coders' labels
    for t in TYPES:
        k = sum(p.paper_type == t for p in papers)
        N.append(get_fixed(f"type_{t}", "3.2", f"{t} papers (coders' paper type)",
                           f"{k} of {len(papers)} ({100 * k / len(papers):.0f}%)"))
    # 3.3 and Table 4: dimension means
    v15_means = {"A": "0.45", "B": "0.77", "C": "0.49 to 0.50", "D": "0.33", "E": "0.63", "F": "0.57",
                 "G": "0.40 to 0.41"}
    for d in DIMS:
        N.append(get_mean_number(f"mean_{d}", "3.3, Table 4, Figure 2", f"Mean {d} on 0 to 1", papers, d,
                                 v15_means[d]))
    N.append(get_gap_number("gap_G_minus_D", "G", papers, "interval does not include zero"))
    N.append(get_gap_number("gap_A_minus_D", "A", papers))
    N.append(Number(key="lowest_all", section="3.3", what="Lowest dimension, all 92", lower=get_lowest(papers),
                    upper=get_lowest(papers, "upper"), report=get_lowest(papers), v15="D"))
    # Sensitivity (supplement): the higher score kept in every one of the 47 tied cells
    md_hi = get_fmt2(float(np.mean([get_dim(p, "D", "upper") for p in papers])))
    N.append(get_fixed("sens_upper_mean_D", "supplement (sensitivity)",
                       "Mean D if the higher score were kept in each of the 47 tied cells (n = 92)", md_hi))
    N.append(get_fixed("sens_upper_lowest_all", "supplement (sensitivity)",
                       "Lowest dimension if the higher score were kept in each of the 47 tied cells",
                       get_lowest(papers, "upper")))
    # 3.3: D by paper type and subsets
    for t in TYPES:
        sub = [p for p in papers if p.paper_type == t]
        N.append(get_mean_number(f"mean_D_{t}", "3.3 (supplement)", f"Mean D, {t} papers", sub, "D"))
        N.append(Number(key=f"lowest_{t}", section="3.3", what=f"Lowest dimension, {t} papers (n = {len(sub)})",
                        lower=get_lowest(sub), upper=get_lowest(sub, "upper"), report=get_lowest(sub), v15="D"))
    applied = [p for p in papers if p.paper_type == "APPLIED"]
    for d in DIMS:
        if d != "D":
            N.append(get_mean_number(f"mean_{d}_APPLIED", "3.3", f"Mean {d}, APPLIED papers", applied, d))
    subsets = {"without_finetuned": [p for p in papers if not p.finetuned],
               "without_weights_changed": [p for p in papers if not p.weights_changed],
               "journal_only": [p for p in papers if p.journal]}
    subsets.update({f"without_{t}": [p for p in papers if p.paper_type != t]
                    for t in ("APPLIED", "MODEL", "SYSTEM", "APP")})
    for name, sub in subsets.items():
        N.append(Number(key=f"lowest_{name}", section="3.3", what=f"Lowest dimension, {name} (n = {len(sub)})",
                        lower=get_lowest(sub), upper=get_lowest(sub, "upper"), report=get_lowest(sub), v15="D"))
    # 3.3: variable shares
    S = get_share_number
    N += [S("B1_full", "3.3, Table 6", "B1 tasks fully described", papers, "B1", 2, "77% of 91"),
          S("B2_full", "3.3", "B2 who did which step, full", papers, "B2", 2, "37% of 91"),
          S("D1_full", "3.3, Table 6, 4", "D1 fully documented", papers, "D1", 2, "14 of 92 (15%)"),
          S("D1_atleast_partial", "3.3", "D1 at least partly documented", papers, "D1", {1, 2}, "80%"),
          S("D2_absent", "3.3, Table 6", "D2 nothing reported", papers, "D2", 0, "49 of 92 (53%)"),
          S("D3_absent", "3.3", "D3 not reported", papers, "D3", 0, "50% of 90"),
          S("A2_absent", "3.3, Table 6", "A2 version or date absent", papers, "A2", 0, "78% of 91"),
          S("G3_absent", "3.3, 3.5", "G3 code absent", papers, "G3", 0, "59% of 92"),
          S("G2_absent", "3.3", "G2 outputs absent", papers, "G2", 0, "41% of 91"),
          S("E1_full", "3.3", "E1 checking method, full", papers, "E1", 2, "61% of 90"),
          S("E2_full", "3.3", "E2 errors described, full", papers, "E2", 2, "18% of 91"),
          S("G1_full", "3.5", "G1 prompts fully shared", papers, "G1", 2, "33% of 91"),
          S("G2_full", "3.5", "G2 outputs fully shared", papers, "G2", 2, "16% of 91")]
    e = [sum(p.lo["E1"] == 2 and p.lo["E2"] < 2 for p in papers),
         sum(p.hi["E1"] == 2 and p.hi["E2"] < 2 for p in papers)]
    N.append(Number(key="E1_full_E2_not_full", section="3.3", what="Papers with E1 full and E2 less than full",
                    lower=str(e[0]), upper=str(e[1]), report=get_report(str(e[0]), str(e[1])), v15="41"))
    # 3.4: the full-credit paper (P011)
    p11 = next(p for p in papers if p.key == "P011")
    for d in DIMS:
        a, b = sum(p11.lo[v] for v in VARS[d]), sum(p11.hi[v] for v in VARS[d])
        N.append(Number(key=f"P011_{d}_points", section="3.4", what=f"P011 points on {d} of {2 * len(VARS[d])}",
                        lower=str(a), upper=str(b), report=get_report(str(a), str(b))))
    # Supplement: every variable, full and absent, with Wilson intervals
    for v in ALL_VARS:
        N.append(S(f"supp_{v}_full", "supplement", f"{v} full", papers, v, 2))
        N.append(S(f"supp_{v}_absent", "supplement", f"{v} absent", papers, v, 0))
    dpts = sorted(((sum(p.lo[v] for v in VARS["D"]), p.key) for p in papers), reverse=True)
    top = [k for s, k in dpts if s == dpts[0][0]]
    N.append(Number(key="D_points_max", section="3.4", what="Highest D points (of 6) and the papers with it",
                    lower=f"{dpts[0][0]}: {', '.join(top)}", upper="", report=f"{dpts[0][0]}: {', '.join(top)}",
                    v15="5 of 6, P011 and one other"))
    # 3.6 and Table 6: papers with policy text
    pol = [p for p in papers if p.consequence != ""]
    N.append(get_submission_only_number())
    N += [S("B2_full_policy", "Table 6", "B2 full, papers with policy text", pol, "B2", 2, "33 of 85 (39%)"),
          S("E2_full_policy", "Table 6", "E2 full, papers with policy text", pol, "E2", 2, "15 of 85 (18%)")]
    comp = [p for p in papers if p.compliance == "meets everything asked"]
    facing = [p for p in papers if p.compliance in ("meets everything asked", "meets obligations, misses softer requests",
                                                    "misses an obligation")]
    for reading, attr, v15 in (("liberal", "compliance", "59 (76%), 12 (15%), 7 (9%) of 78"),
                               ("strict", "compliance_strict", "23 (29%) met, 35 (45%) missed of 78")):
        cnt = {c: sum(getattr(p, attr) == c for p in facing) for c in
               ("meets everything asked", "meets obligations, misses softer requests", "misses an obligation")}
        val = "; ".join(f"{c}: {k} of {len(facing)} ({100 * k / len(facing):.0f}%)" for c, k in cnt.items())
        N.append(Number(key=f"compliance_{reading}", section="3.6, 4", what=f"Papers facing a disclosure rule, {reading} reading",
                        lower=val, upper=val, report=val, v15=v15))
    rest = [p for p in papers if p.compliance in ("meets obligations, misses softer requests", "misses an obligation")]
    N.append(S("D1_full_compliant", "3.6", "D1 full among papers that met everything asked", comp, "D1", 2,
               "11 of 59 (19%)"))
    N.append(get_mean_number("mean_D_compliant", "3.6", "Mean D, papers that met everything asked", comp, "D",
                             "0.37"))
    N.append(get_mean_number("mean_D_not_compliant", "3.6", "Mean D, other papers facing a rule", rest, "D", "0.34"))
    N.append(get_diff_number("diff_D_compliant", "3.6", "Mean D, met everything minus the others facing a rule",
                             comp, rest, "0.03 (−0.07 to 0.13)"))
    for q, v15 in (("consequence", ("0.32", "0.34")), ("venue_checks", ("0.36", "0.31"))):
        yes = [p for p in pol if getattr(p, q) == "yes"]
        no = [p for p in pol if getattr(p, q) != "yes"]
        N.append(get_mean_number(f"mean_D_{q}_yes", "3.6", f"Mean D, venue {q} yes", yes, "D", v15[0]))
        N.append(get_mean_number(f"mean_D_{q}_no", "3.6", f"Mean D, venue {q} no", no, "D", v15[1]))
        N.append(get_diff_number(f"diff_D_{q}", "3.6", f"Mean D, {q} yes minus no", yes, no))
    # 3.6: the closest-rule comparisons, from the venue join
    J = get_join()
    for key, q, reading, var, col, v15 in (
            ("acm_D2_absent", "fate_of_outputs", "research scope", "D2", "score_0", ("7 of 8", "38 of 76 (50%)")),
            ("specific_D1_full", "which_outputs", "specific outputs, beyond image-only rules", "D1", "score_2",
             ("0 of 4", "13 of 82 (16%)")),
            ("records_G1_full", "records", "research scope", "G1", "score_2", ("10 of 25 (40%)", "18 of 60 (30%)")),
            ("records_G2_full", "records", "research scope", "G2", "score_2", ("3 of 25 (12%)", "11 of 60 (18%)"))):
        for side, v in zip(("asked", "not asked"), v15):
            lo_r, hi_r = J[("lower", q, reading, var, side)], J[("upper", q, reading, var, side)]
            fl = f"{lo_r[col]} of {lo_r['scored']} ({100 * int(lo_r[col]) / int(lo_r['scored']):.0f}%)"
            fu = f"{hi_r[col]} of {hi_r['scored']} ({100 * int(hi_r[col]) / int(hi_r['scored']):.0f}%)"
            N.append(Number(key=f"{key}_{side.replace(' ', '_')}", section="3.6",
                            what=f"{q} ({reading}), {var} {col}, {side}", lower=fl, upper=fu,
                            report=get_report(fl, fu), v15=v))
    return N


def set_numbers(out: Path = OUT) -> list[Number]:
    """Compute every number and write rubric_numbers.csv and NUMBERS.md. Side effect: writes two files in out."""
    out.mkdir(parents=True, exist_ok=True)
    nums = get_numbers(get_papers())
    fields = list(Number.model_fields)
    with (out / "rubric_numbers.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for n in nums:
            w.writerow(n.model_dump())
    L = ["# Chapter 1 rubric numbers from the combined human scores", "",
         "Generated by chapter1/numbers/rubric.py. Do not edit by hand. Rebuild: python -m chapter1.numbers.rubric.",
         "Scores: combined human scores, 92 papers, every variable scored for every paper. In the 47 tied cells a",
         "third person settled the score by discussion and the lower score was kept, so 'Report' is one value per",
         "key. The sens_upper_* rows give mean D and the lowest dimension had the higher score been kept instead.",
         "Intervals are 95%.",
         "99% intervals are for reference only (same method, same resamples); the chapter prints the 95% intervals.",
         "", "| Key | Section | What | Report | 95% interval | 99% interval | Method | Earlier draft value |",
         "|---|---|---|---|---|---|---|---|"]
    L += [f"| {n.key} | {n.section} | {n.what} | {n.report} | {n.ci} | {n.ci99} | {n.ci_method} | {n.v15} |"
          for n in nums]
    (out / "NUMBERS.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return nums


if __name__ == "__main__":
    for n in set_numbers():
        print(f"{n.key:32s} {n.report:28s} {n.ci:22s} {n.ci99:22s}")
