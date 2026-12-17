"""Draw a seeded 5% random sample of the AI-assisted title/abstract screening decisions for a blind human check.

Inputs (read only), in lit_review/papers/ (the parent folder):
- screening_llm_decisions.csv: the 3,340 AI screening decisions (record_index, decision, reason, confidence, rationale).
- screening_prescored.csv: the 4,255 unique records; row number = record_index; holds title, abstract and metadata.

Outputs (side effects: writes two .xlsx files next to this script). Only the completed worksheet,
SCREENING_CHECK_5pct_2026-11-24_WORKSHEET_human_responses.xlsx, is kept in the repository; the blank worksheet and the
answer key are rebuilt by running this script:
- SCREENING_CHECK_5pct_2026-11-24_WORKSHEET_blind.xlsx: the sample with no AI decision, plus columns for the human call.
- SCREENING_CHECK_5pct_2026-11-24_ANSWER_KEY_ai_decisions.xlsx: the AI decision for each sampled record. Open only after
  the worksheet is finished.

Sample: simple random sample, without replacement, of ceil(5% of 3,340) = 167 records, random.Random(SEED).sample over
record_index sorted ascending. Rerunning gives the same sample.
"""

from __future__ import annotations

import csv
import math
import random
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

PAPERS = Path(__file__).resolve().parents[1]  # lit_review/papers
OUT = Path(__file__).resolve().parent
SEED = 20261124
SHARE = 0.05
STAMP = "2026-11-24"
WORKSHEET = OUT / f"SCREENING_CHECK_5pct_{STAMP}_WORKSHEET_blind.xlsx"
KEY = OUT / f"SCREENING_CHECK_5pct_{STAMP}_ANSWER_KEY_ai_decisions.xlsx"
REASONS = ["not-env-sci", "ai-as-object", "no-llm", "no-ai-ack", "retracted", "duplicate", "not-english",
           "outside-date-range"]
HEAD = Font(bold=True, color="FFFFFF")
FILL = PatternFill("solid", fgColor="1F4E78")
INPUT = PatternFill("solid", fgColor="FFF2CC")


def get_rows(name: str) -> list[dict[str, str]]:
    """Return the rows of a CSV in PAPERS. Pure apart from reading the file."""
    with (PAPERS / name).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def get_sample(decisions: list[dict[str, str]]) -> list[int]:
    """Return the sampled record_index values, in draw order. Pure."""
    frame = sorted(int(d["record_index"]) for d in decisions)
    n = math.ceil(SHARE * len(frame))
    return random.Random(SEED).sample(frame, n)


def set_header(ws, cols: list[tuple[str, int]]) -> None:
    """Write a styled header row and column widths. Side effect: mutates ws."""
    for i, (name, width) in enumerate(cols, 1):
        c = ws.cell(row=1, column=i, value=name)
        c.font, c.fill = HEAD, FILL
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[c.column_letter].width = width
    ws.freeze_panes = "A2"


def set_readme(ws, lines: list[str]) -> None:
    """Write one line per row in column A. Side effect: mutates ws."""
    ws.column_dimensions["A"].width = 130
    for i, line in enumerate(lines, 1):
        c = ws.cell(row=i, column=1, value=line)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if i == 1:
            c.font = Font(bold=True, size=14)


def set_worksheet(sample: list[int], records: list[dict[str, str]], n_frame: int) -> None:
    """Write the blind worksheet. Side effect: writes WORKSHEET."""
    wb = Workbook()
    rd = wb.active
    assert rd is not None
    rd.title = "README"
    set_readme(rd, [
        "Screening check: blind 5% random sample of the AI-assisted title and abstract screen (Chapter 1)",
        f"Built {STAMP}. Frame: the {n_frame} records the AI screened (after the keyword screen). "
        f"Sample: {len(sample)} records (5%, rounded up), simple random sample, seed {SEED}, "
        "script build_screening_check_5pct_sample.py in this folder.",
        "This sheet does NOT show the AI's decision. Do not open the ANSWER_KEY file until every row is filled in.",
        "For each record in the 'Sample' sheet, read the title and abstract only, and fill the yellow columns:",
        "  human_decision: include, exclude, or maybe (maybe = cannot tell from title and abstract; goes to full text).",
        "  human_reason: if exclude, the primary reason code (dropdown). Leave blank for include or maybe.",
        "  notes: optional.",
        "",
        "INCLUSION (all must hold): published January 2024 to March 2026; uses a language model or generative AI as a "
        "TOOL in environmental-science research (not the object of study); acknowledges the AI use; English.",
        "EXCLUSION (any one): AI is the object of study (ai-as-object); no LLM or generative AI, only traditional "
        "machine learning (no-llm); no acknowledgement of AI use (no-ai-ack); not environmental science "
        "(not-env-sci); retracted, withdrawn or duplicate; not English; outside the dates.",
        "EDGE CASES: writing help only = include at this stage; preprints = include; a paper that builds an AI tool and "
        "shows it on an environmental problem = include if the environmental application is the goal.",
        "DOMAIN: ecology, biodiversity, conservation, climate and atmospheric science, hydrology and water, remote "
        "sensing and GIS of land or natural resources, pollution and air or water quality, forestry, wildlife, "
        "fisheries and marine science, life-cycle assessment and industrial ecology, environmental engineering, "
        "environmental policy and sustainability or ESG text analysis, natural resource management. Not: crop yield "
        "only, biomedical or public health, pure materials science, engineering with no environmental application.",
        "Source of the criteria: manuscript/lit_review/search_queries.md (Screening protocol, Step 2b), TRACE-research.",
        "",
        "When done: compare with the ANSWER_KEY file (join on sample_no), and report agreement on "
        "include+maybe versus exclude, plus Cohen's kappa.",
    ])
    ws = wb.create_sheet("Sample")
    cols = [("sample_no", 9), ("record_index", 11), ("source_id", 22), ("year", 7), ("document_type", 14),
            ("journal", 28), ("title", 50), ("abstract", 90), ("doi", 24), ("human_decision", 14),
            ("human_reason", 18), ("notes", 30)]
    set_header(ws, cols)
    dv_dec = DataValidation(type="list", formula1='"include,exclude,maybe"', allow_blank=True)
    dv_rea = DataValidation(type="list", formula1='"' + ",".join(REASONS) + '"', allow_blank=True)
    ws.add_data_validation(dv_dec)
    ws.add_data_validation(dv_rea)
    for n, idx in enumerate(sample, 1):
        r = records[idx]
        vals = [n, idx, r["source_id"], r["year"], r["document_type"], r["journal"], r["title"], r["abstract"],
                r["doi"], None, None, None]
        for j, v in enumerate(vals, 1):
            c = ws.cell(row=n + 1, column=j, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if j >= 10:
                c.fill = INPUT
        dv_dec.add(f"J{n + 1}")
        dv_rea.add(f"K{n + 1}")
    wb.save(WORKSHEET)


def set_key(sample: list[int], by_idx: dict[int, dict[str, str]]) -> None:
    """Write the answer key with the AI decisions. Side effect: writes KEY."""
    wb = Workbook()
    rd = wb.active
    assert rd is not None
    rd.title = "README"
    set_readme(rd, [
        "ANSWER KEY: the AI screening decisions for the 5% screening-check sample. Open only after the worksheet is done.",
        f"Built {STAMP}, seed {SEED}. Rows join to the WORKSHEET file on sample_no (and record_index).",
        "Source: manuscript/lit_review/papers/screening_llm_decisions.csv, TRACE-research (decisions made 20 to 25 "
        "March 2026). include and maybe both passed screening; exclude did not.",
    ])
    ws = wb.create_sheet("AI decisions")
    set_header(ws, [("sample_no", 9), ("record_index", 11), ("ai_decision", 12), ("ai_reason", 16),
                    ("ai_confidence", 13), ("ai_rationale", 90)])
    for n, idx in enumerate(sample, 1):
        d = by_idx[idx]
        for j, v in enumerate([n, idx, d["decision"], d["reason"], d["confidence"], d["rationale"]], 1):
            ws.cell(row=n + 1, column=j, value=v).alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(KEY)


def main() -> None:
    """Build both files. Side effect: writes WORKSHEET and KEY."""
    decisions = get_rows("screening_llm_decisions.csv")
    records = get_rows("screening_prescored.csv")
    by_idx = {int(d["record_index"]): d for d in decisions}
    assert all(records[i]["title"] == d["title"] for i, d in by_idx.items()), "record_index does not match titles"
    sample = get_sample(decisions)
    set_worksheet(sample, records, len(decisions))
    set_key(sample, by_idx)
    print(len(sample), "records written")


if __name__ == "__main__":
    main()
