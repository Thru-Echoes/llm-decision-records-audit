"""Every number shown in Chapter 1 Figure 5 (the survey figure), computed from the raw survey export.

The cohort rules (which responses count, who is an AI user) and the statistics come from the registered analysis
script, scripts/survey_primary_analysis.py at the repository root, which is imported rather than copied, so the
figure and the registered result cannot drift apart. Panel A counts tasks from Q3, plus the registered "inform
analytical choices" item of Q4. Panel B counts record keeping from Q6, Q7 and the registered Q4 sharing item.
Q8 gives the disclosure counts.

Run: python -m chapter1.survey.figure_counts
Input (read-only, not in git): manuscript/survey/ver2-all-of-ucb/<Qualtrics export>.csv
Output (side effect): data/survey/figure5_counts.json. Exports: get_users, get_figure5_counts, set_figure5_counts.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

from pydantic import BaseModel, Field

from chapter1.paths import DATA, PACKAGE

SCRIPT = PACKAGE.parents[1] / "scripts" / "survey_primary_analysis.py"
OUT = DATA / "survey" / "figure5_counts.json"

# (figure label, Qualtrics column, distinctive substring of the option text). Option texts contain commas, so cells
# are matched by substring, as in the registered script.
PANEL_A = [
    ("writing or fixing code", "Q3", "Generating, debugging"),
    ("searching the literature", "Q3", "Literature search"),
    ("analyzing or interpreting data", "Q3", "Data analysis or interpretation"),
    ("informing choices in the analysis", "Q4", "inform analytical choices"),
    ("study design decisions", "Q3", "Experimental or study design decisions"),
]
PANEL_B = [
    ("save most or all AI conversations", "Q7", ("Yes - I save most or all",)),
    ("always record which outputs or decisions were AI", "Q6", ("Always - ",)),
    ("keep prompts, code or logs to share", "Q4", ("Documenting or sharing",)),
    ("rarely or never record which outputs were AI", "Q6", ("Rarely - ", "Never - ")),
    ("did not know logs could be saved", "Q7", ("I wasn",)),
]


class Bar(BaseModel):
    """One bar of the figure."""

    label: str = Field(..., description="Text shown beside the bar")
    count: int = Field(..., ge=0, description="Respondents, out of the AI users")


class Figure5Counts(BaseModel):
    """All numbers in Figure 5 and its caption."""

    completes: int = Field(..., description="Complete, consented responses")
    users: int = Field(..., description="AI users among them (the analysis population)")
    panel_a: list[Bar] = Field(..., description="What they use AI for")
    panel_b: list[Bar] = Field(..., description="What they keep")
    both: int = Field(..., description="Registered pair: use AI to inform analysis choices and keep logs")
    use_only: int = Field(..., description="Registered pair: use only (b)")
    keep_only: int = Field(..., description="Registered pair: keep only (c)")
    neither: int = Field(..., description="Registered pair: neither")
    diff_points: int = Field(..., description="(b - c) / n in percentage points, rounded")
    ci_low_points: int = Field(..., description="Newcombe paired 95% interval, lower, percentage points")
    ci_high_points: int = Field(..., description="Newcombe paired 95% interval, upper, percentage points")
    p_one_sided: float = Field(..., description="Exact McNemar, one-sided b > c")
    p_two_sided: float = Field(..., description="Exact McNemar, two-sided")
    written_up: int = Field(..., description="Q8 respondents who had written up AI-involving work")
    disclosed_ack: int = Field(..., description="Q8 disclosed in acknowledgments or an AI statement")
    disclosed_methods: int = Field(..., description="Q8 disclosed in the methods")
    not_disclosed: int = Field(..., description="Q8 did not disclose")


def get_script() -> ModuleType:
    """Load the registered survey analysis script as a module (reads SCRIPT). Output: the module."""
    spec = importlib.util.spec_from_file_location("survey_primary_analysis", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def get_users(s: ModuleType, path: Path | None = None) -> tuple[dict[str, int], list[list[str]], list[list[str]]]:
    """Apply the registered script's cohort rules (reads the export). Inputs: the script module, optional export path.
    Output: (column index by name, consented complete responses, AI users among them)."""
    hdr, data = s.get_rows(path or s.EXPORT)
    col = {name: i for i, name in enumerate(hdr)}
    kept = [r for r in data if not (r[col["Status"]] == "Survey Preview" or r[col["DistributionChannel"]] == "preview")
            and r[col["StartDate"]] >= s.FIRST_SEND]
    consented = [r for r in kept if r[col["Finished"]] == "True" and r[col["Progress"]] == "100"
                 and r[col["Consent"]].startswith("I agree")]
    users = [r for r in consented if r[col["Q1"]].strip() == "Yes"]
    return col, consented, users


def get_figure5_counts(path: Path | None = None) -> Figure5Counts:
    """Compute every Figure 5 number (reads the export). Input: optional export path. Output: Figure5Counts."""
    s = get_script()
    col, consented, users = get_users(s, path)

    def has(r: list[str], q: str, markers: tuple[str, ...]) -> bool:
        return any(m in r[col[q]] for m in markers)

    panel_a = [Bar(label=lab, count=sum(has(r, q, (m,)) for r in users)) for lab, q, m in PANEL_A]
    panel_b = [Bar(label=lab, count=sum(has(r, q, ms) for r in users)) for lab, q, ms in PANEL_B]
    use = [s.REGISTERED_USE_MARKER in r[col["Q4"]] for r in users]
    doc = [s.Q4_DOCUMENT_MARKER in r[col["Q4"]] for r in users]
    a = sum(u and d for u, d in zip(use, doc)); b = sum(u and not d for u, d in zip(use, doc))
    c = sum(d and not u for u, d in zip(use, doc)); d_ = len(users) - a - b - c
    lo, hi = s.newcombe_paired_ci(a, b, c, d_)
    q8 = [r[col["Q8"]] for r in users]
    ack = sum(v.startswith("Yes - mentioned in Acknowledgments") for v in q8)
    methods = sum(v.startswith("Yes - described in the Methods") for v in q8)
    no = sum(v.startswith("No - I did not disclose") for v in q8)
    return Figure5Counts(completes=len(consented), users=len(users), panel_a=panel_a, panel_b=panel_b, both=a,
                         use_only=b, keep_only=c, neither=d_, diff_points=round(100 * (b - c) / len(users)),
                         ci_low_points=round(100 * lo), ci_high_points=round(100 * hi),
                         p_one_sided=round(s.mcnemar_exact_one_sided(b, c), 3),
                         p_two_sided=round(s.mcnemar_exact_two_sided(b, c), 3),
                         written_up=ack + methods + no, disclosed_ack=ack, disclosed_methods=methods, not_disclosed=no)


def set_figure5_counts(out: Path = OUT) -> Figure5Counts:
    """Compute and save the counts. Side effect: writes out (JSON). Output: the counts."""
    counts = get_figure5_counts()
    out.write_text(json.dumps(counts.model_dump(), indent=1) + "\n")
    return counts


if __name__ == "__main__":
    print(set_figure5_counts().model_dump_json(indent=1))
