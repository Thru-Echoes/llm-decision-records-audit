"""Tests of the supplement inventory and copies (supplements.py): cited-item detection, matching cited items in a
supplement's text, the copy that never overwrites, and the inventory on the real papers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from chapter1.paths import FULLTEXT

from chapter1.machine_readable.supplements import (STATUS_FILE, get_cited_items, get_file_text, get_inventory,
                                                   get_items_found, set_copy)


def test_cited_items_are_found_in_either_word_order() -> None:
    """Items are read from the main text in both orders; one found as 'Table S1' in the supplement counts for 'S1
    Table', and 'Figure S2' counts for 'Fig. S2'."""
    items = get_cited_items("as shown in S1 Table and Fig. S2, with code in Text\nS3.")
    assert items == ["Fig. S2", "S1 Table", "Text S3"]
    assert get_items_found(items, "Table S1. Prompts used ... Figure S2 shows ...") == ["Fig. S2", "S1 Table"]


def test_copy_names_the_file_by_record_and_never_overwrites(tmp_path: Path) -> None:
    """A copy lands as record_<n>_supp_info<ext> with its checksum logged; a second copy to the same name fails."""
    src = tmp_path / "land-x-s001.PDF"
    src.write_bytes(b"%PDF-1.4 test")
    ft, log = tmp_path / "fulltext", tmp_path / "copies.json"
    ft.mkdir()
    out = set_copy("1234", src, "test evidence", fulltext=ft, log=log)
    assert out.name == "record_1234_supp_info.pdf" and out.read_bytes() == src.read_bytes()
    assert json.loads(log.read_text())[0]["to"] == "record_1234_supp_info.pdf"
    with pytest.raises(FileExistsError):
        set_copy("1234", src, "again", fulltext=ft, log=log)


@pytest.mark.skipif(not FULLTEXT.exists(), reason="the papers' own files (publisher text) are not shared")
def test_inventory_covers_every_chapter_paper_and_uses_the_reviewed_statuses() -> None:
    """The inventory has the 92 chapter papers once; every hand-reviewed paper without files carries its reviewed
    status; the copied B2-003 supplement now shows as on file."""
    rows = {r["paper"]: r for r in get_inventory()}
    assert len(rows) == 92 and "B2-002" not in rows
    status = {k: v for k, v in json.loads(STATUS_FILE.read_text()).items() if not k.startswith("_")}
    for k, v in status.items():
        if rows[k]["n_files"] == 0:
            assert rows[k]["status"] == v["status"]
    assert rows["B2-003"]["status"] == "on file" and "record_3673_supp_info.pdf" in rows["B2-003"]["files"]
    assert rows["P028"]["status"] == "none at the publisher" and rows["P047"]["status"] == "none at the publisher"


def test_spreadsheets_and_csv_are_read_as_text(tmp_path: Path) -> None:
    """A spreadsheet's sheet names and cells, and a CSV's lines, come back as text; a picture gives no text."""
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "S17 database"
    ws.append(["Author_name", "Title"])
    ws.append(["Doe", "Plastics"])
    wb.save(tmp_path / "s.xlsx")
    (tmp_path / "s.csv").write_text("a,b\n1,2\n")
    (tmp_path / "p.png").write_bytes(b"\x89PNG")
    assert "S17 database" in get_file_text(tmp_path / "s.xlsx") and "Doe Plastics" in get_file_text(tmp_path / "s.xlsx")
    assert get_file_text(tmp_path / "s.csv").startswith("a,b") and get_file_text(tmp_path / "p.png") == ""
