"""Counts of the paper-audit search and sampling flow. Reads only; no side effects.

The flow has four stages:
1. Identification: the frozen Web of Science (Q1) and Scopus (Q2, Q2-supp) queries, run 2026-03-19, then
   deduplication by DOI and title similarity (scripts/merge_and_dedup.py).
2. Title and abstract screening: keyword pre-scoring (scripts/prescoring.py), then AI-assisted screening.
3. A simple random sample of 100 of the records that passed screening.
4. Full-text exclusions (not environmental science, no generative language model used, not in English), leaving 92.

Stages 1 and 2 are computed from the saved record files (lit_review/papers/merged_screening_set.csv,
screening_prescored.csv, screening_llm_decisions.csv). Stages 3 and 4 come from lit_review/papers/
chapter_sample_draw.json, which records the investigator-reported sample; when it lists a count per exclusion reason,
those counts are shown, otherwise only the total.

Exports: `FlowCounts` and `get_flow_counts()`.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from chapter1.paths import LIT

PAPERS = LIT / "papers"
DRAW_FILE = PAPERS / "chapter_sample_draw.json"


class SampleDraw(BaseModel):
    """The random sample and its full-text exclusions, as recorded in chapter_sample_draw.json."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    source: str = Field(..., description="Who reported the figures and what is not yet saved")
    drawn_from: int = Field(..., description="Records the sample was drawn from")
    sampled: int = Field(..., description="Papers in the random sample")
    exclusion_criteria: list[str] = Field(..., description="Reasons a sampled paper was removed")
    excluded_by_reason: dict[str, int] | None = Field(..., description="Removed papers per reason, when recorded")
    final: int = Field(..., description="Papers in the final sample")
    years: str = Field(..., description="Publication years of the final sample")


class FlowCounts(BaseModel):
    """Every count of the search and sampling flow."""

    model_config = ConfigDict(frozen=True)

    wos_q1: int = Field(..., description="Web of Science Q1 records after date, document-type and English filters")
    scopus_q2: int = Field(..., description="Scopus Q2 records after filters")
    scopus_q2_supp: int = Field(..., description="Scopus supplementary query Q2-supp records after filters")
    identified: int = Field(..., description="All records identified (Q1 + Q2 + Q2-supp)")
    duplicates: int = Field(..., description="Duplicates removed (DOI match, then title similarity of 0.90 or more)")
    unique: int = Field(..., description="Unique records after deduplication")
    prescore_excluded: int = Field(..., description="Records excluded by keyword pre-scoring")
    screen_excluded: int = Field(..., description="Records excluded at AI-assisted title and abstract screening")
    screened_in: int = Field(..., description="Records passing title and abstract screening (include + unsure)")
    draw: SampleDraw = Field(..., description="The random sample and its full-text exclusions")


def get_rows(path: Path) -> list[dict[str, str]]:
    """Read a CSV file into a list of row dicts. Input: a path. Output: the rows. Side effect: reads the file."""
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def get_draw(path: Path = DRAW_FILE) -> SampleDraw:
    """Read and check the sample record. Input: its path. Output: SampleDraw. Side effect: reads the file.
    Raises ValueError when the counts do not add up."""
    d = SampleDraw.model_validate(json.loads(path.read_text()))
    if d.excluded_by_reason is not None and sum(d.excluded_by_reason.values()) != d.sampled - d.final:
        raise ValueError("removals per reason do not add up to sampled minus final")
    if not d.final <= d.sampled <= d.drawn_from:
        raise ValueError("expected final <= sampled <= drawn_from")
    return d


def get_flow_counts() -> FlowCounts:
    """Compute every count of the flow. Output: FlowCounts. Side effect: reads the input files.
    Raises ValueError if the sample record's pool differs from the screened-in count."""
    merged = get_rows(PAPERS / "merged_screening_set.csv")
    by_query = Counter(r["source_query"] for r in merged)
    n_dup = sum(r["is_duplicate"] == "yes" for r in merged)
    screen = Counter(r["decision"] for r in get_rows(PAPERS / "screening_llm_decisions.csv"))
    screened_in = screen["include"] + screen["maybe"]
    draw = get_draw()
    if draw.drawn_from != screened_in:
        raise ValueError(f"sample drawn from {draw.drawn_from} records, but {screened_in} passed screening")
    return FlowCounts(
        wos_q1=by_query["Q1"], scopus_q2=by_query["Q2"], scopus_q2_supp=by_query["Q2-supp"],
        identified=len(merged), duplicates=n_dup, unique=len(merged) - n_dup,
        prescore_excluded=sum(r["confidence"] == "high-exclude" for r in get_rows(PAPERS / "screening_prescored.csv")),
        screen_excluded=screen["exclude"], screened_in=screened_in, draw=draw,
    )
