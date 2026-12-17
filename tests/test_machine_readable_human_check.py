"""Tests of the human-check sample and workbook (human_check.py): the seeded draw, the mapping from a review's place
to a file, and the workbook's dropdowns and outcome formulas."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from chapter1.machine_readable.human_check import (get_existing_answers, get_file_for, get_options, get_sample,
                                                   set_workbook)


def test_sample_is_seeded_sorted_and_within_the_population() -> None:
    """The same population and seed give the same sorted sample; every sampled paper is in the population."""
    pop = [f"P{i:03d}" for i in range(32)]
    s = get_sample(pop)
    assert s == get_sample(list(reversed(pop))) == sorted(s) and len(s) == 8 and set(s) <= set(pop)


def test_places_map_to_files_main_supplement_and_repository(tmp_path: Path) -> None:
    """A main-text place maps to record_<n>.pdf; a named supplement in a record folder maps to that folder; a
    repository file maps to its web address."""
    folder = tmp_path / "record_1202_supp_info"
    folder.mkdir()
    supp = [folder / "mmc3.xlsx"]
    assert get_file_for("main p. 9, Figure 4", "3139", []) == ("record_3139.pdf", "manuscript/lit_review/papers/"
                                                                "fulltext/", "p. 9, Figure 4")
    name, where, place = get_file_for("supplement mmc3.xlsx sheet S17", "1202", supp)
    assert name == "mmc3.xlsx" and where.endswith("record_1202_supp_info/") and place == "sheet S17"
    name, where, _ = get_file_for("repository github:acme/tool file tree/src/run.py", "1", [])
    assert name == "src/run.py" and where == "https://github.com/acme/tool"


def test_workbook_is_one_sheet_with_descriptions_dropdowns_and_kept_answers(tmp_path: Path) -> None:
    """The workbook is one sheet: names in row 1, a description of every column in row 2, then one row per part.
    The 'what does it show' dropdown names the row's part; answers given before are written back; the outcome is a
    formula."""
    rows = [{"paper": "PX", "record": "1", "read_by": "Claude", "part": "prompt", "mechanism": "M1: inside an image",
             "files": "record_1.pdf", "folder": "f/", "where": "record_1.pdf | p. 2", "reader_saw": "a picture",
             "reader_verdict": "partial", "reader_call": "an illustrative example",
             "compare_text": "none found by the reader", "supplement": ""}]
    answers = {("PX", "prompt"): {"Only a picture or broken text?": "Yes", "Notes": "seen"}}
    path = set_workbook(rows, tmp_path / "check.xlsx", answers)
    wb = load_workbook(path)
    assert wb.sheetnames == ["Checklist"]
    ws = wb["Checklist"]
    heads = [c.value for c in ws[1]]
    assert all(ws.cell(row=2, column=j).value for j in range(1, len(heads) + 1))
    assert ws.cell(row=3, column=heads.index("Only a picture or broken text?") + 1).value == "Yes"
    assert ws.cell(row=3, column=heads.index("Notes") + 1).value == "seen"
    assert str(ws.cell(row=3, column=heads.index("Outcome") + 1).value).startswith("=IF(")
    lists = [str(dv.formula1) for dv in ws.data_validations.dataValidation]
    assert any("the prompts this study used" in x and "illustrative example prompt" in x for x in lists)
    assert get_existing_answers(path)[("PX", "prompt")]["Notes"] == "seen"


def test_options_name_the_part() -> None:
    """Each part's options say which part is meant, so 'the study's own' is never left unexplained."""
    assert get_options("code")[0] == "Own: the code this study used to run the AI step"
    assert get_options("output")[1] == "Example: an illustrative example output (not one this study used)"
    assert all("," not in o for part in ("prompt", "output", "code", "settings") for o in get_options(part))


def test_a_kept_sample_replaces_only_papers_that_left_the_population() -> None:
    """Keeping an earlier sample keeps every paper still in the population and draws only the replacements."""
    pop = [f"P{i:03d}" for i in range(32)]
    first = get_sample(pop)
    gone = first[0]
    new_pop = [p for p in pop if p != gone] + ["P999"]
    second = get_sample(new_pop, keep=first)
    assert len(second) == 8 and gone not in second and set(first) - {gone} <= set(second)
