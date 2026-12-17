"""The 5% check of the AI-assisted title and abstract screen: one author's blind decisions on a random 5% of the
records the AI screened, compared with the AI's decisions.

The sample is a simple random sample without replacement of ceil(5% of 3,340) = 167 records, drawn with
random.Random(20261124).sample over the screened record_index values sorted ascending
(lit_review/papers/screening_check_5pct/build_screening_check_5pct_sample.py). The author worked from the worksheet,
which does not show the AI's decision. Both decisions are compared as passed (include or maybe, which went on to
full text) against excluded.

Inputs (read-only): the human decisions in lit_review/papers/screening_check_5pct/
SCREENING_CHECK_5pct_2026-11-24_WORKSHEET_human_responses.xlsx,
lit_review/papers/screening_llm_decisions.csv (the AI decisions), and
data/explore/chapter_papers_combined.csv (the record_index of the 92 chapter papers).
Exports: CheckResult, get_responses, get_ai, get_kappa, get_check. Pure apart from reading the inputs.
Run: python -m chapter1.sampling_flow.screening_check
"""

from __future__ import annotations

import csv
import math
import random
from pathlib import Path

from pydantic import BaseModel, Field

from chapter1.paths import DATA, LIT

CHECK_DIR = LIT / "papers" / "screening_check_5pct"
RESPONSES = CHECK_DIR / "SCREENING_CHECK_5pct_2026-11-24_WORKSHEET_human_responses.xlsx"
AI_DECISIONS = LIT / "papers" / "screening_llm_decisions.csv"
DATASET = DATA / "explore" / "chapter_papers_combined.csv"
SEED = 20261124
SHARE = 0.05
PASS = {"include", "maybe"}


class Disagreement(BaseModel):
    """One sampled record on which the human and the AI decision differ."""

    record_index: int = Field(..., description="Row of screening_prescored.csv")
    human: str = Field(..., description="Human decision")
    ai: str = Field(..., description="AI decision")
    in_chapter: bool = Field(..., description="The record is one of the 92 chapter papers")


class CheckResult(BaseModel):
    """The result of the 5% screening check, on passed against excluded."""

    frame: int = Field(..., description="Records the AI screened")
    sample: int = Field(..., description="Records in the check")
    agree: int = Field(..., description="Records on which both gave the same pass or exclude call")
    agree_pct: float = Field(..., description="Percent agreement")
    kappa: float = Field(..., description="Cohen's kappa on pass against exclude")
    ai_excluded: int = Field(..., description="Sampled records the AI excluded")
    ai_excluded_human_passed: int = Field(..., description="Records the AI excluded that the human passed")
    ai_passed: int = Field(..., description="Sampled records the AI passed")
    ai_passed_human_excluded: int = Field(..., description="Records the AI passed that the human excluded")
    disagreements: list[Disagreement] = Field(..., description="Every disagreement")


def get_responses(path: Path = RESPONSES) -> dict[int, str]:
    """Return {record_index: human decision} from the completed worksheet, in sheet order. Reads path; raises if a
    row has no decision or an unknown one."""
    from openpyxl import load_workbook
    ws = load_workbook(path, read_only=True, data_only=True)["Sample"]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h) for h in rows[0]]
    ri, di = head.index("record_index"), head.index("human_decision")
    out = {int(str(r[ri])): str(r[di] or "").strip() for r in rows[1:] if r[ri] is not None}
    bad = {k: v for k, v in out.items() if v not in PASS | {"exclude"}}
    if bad:
        raise ValueError(f"rows without a valid human decision: {sorted(bad)}")
    return out


def get_ai(path: Path = AI_DECISIONS) -> dict[int, str]:
    """Return {record_index: AI decision} for every screened record. Reads path."""
    with path.open(newline="", encoding="utf-8") as fh:
        return {int(r["record_index"]): r["decision"] for r in csv.DictReader(fh)}


def get_kappa(a: list[bool], b: list[bool]) -> float:
    """Return Cohen's kappa for two binary ratings of the same items. Pure."""
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def get_check(responses: dict[int, str], ai: dict[int, str], chapter: set[int]) -> CheckResult:
    """Return the check result. Raises ValueError if the sampled records are not the seeded draw. Pure."""
    draw = random.Random(SEED).sample(sorted(ai), math.ceil(SHARE * len(ai)))
    if list(responses) != draw:
        raise ValueError("the worksheet's records are not the seeded 5% draw")
    h = [responses[k] in PASS for k in draw]
    m = [ai[k] in PASS for k in draw]
    agree = sum(x == y for x, y in zip(h, m))
    dis = [Disagreement(record_index=k, human=responses[k], ai=ai[k], in_chapter=k in chapter)
           for k, x, y in zip(draw, h, m) if x != y]
    return CheckResult(frame=len(ai), sample=len(draw), agree=agree, agree_pct=round(100 * agree / len(draw), 1),
                       kappa=round(get_kappa(h, m), 2), ai_excluded=m.count(False),
                       ai_excluded_human_passed=sum(x and not y for x, y in zip(h, m)), ai_passed=m.count(True),
                       ai_passed_human_excluded=sum(y and not x for x, y in zip(h, m)), disagreements=dis)


def get_chapter_records(path: Path = DATASET) -> set[int]:
    """Return the record_index of the 92 chapter papers. Reads path."""
    with path.open(newline="", encoding="utf-8") as fh:
        return {int(r["record_index"]) for r in csv.DictReader(fh)}


def get_result() -> CheckResult:
    """Return the check on the saved inputs. Reads the three inputs."""
    return get_check(get_responses(), get_ai(), get_chapter_records())


if __name__ == "__main__":
    print(get_result().model_dump_json(indent=1))
