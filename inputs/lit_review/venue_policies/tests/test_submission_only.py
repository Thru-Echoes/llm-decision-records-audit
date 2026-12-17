"""Tests for submission_only.py on the real policy library: the seven papers that miss an obligation, where each
missed clause asks for the item, and whether any missed obligation item was asked only at submission.

Run: python3 -m pytest tests/test_submission_only.py -q (from venue_policies/).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from submission_only import CHAPTER, get_misses, get_places, get_summary  # noqa: E402


def test_seven_papers_none_missed_a_submission_only_item() -> None:
    misses = get_misses()
    with (CHAPTER / "paper_variables.csv").open(newline="", encoding="utf-8") as fh:
        seven = {r["paper_key"] for r in csv.DictReader(fh)
                 if r["in_chapter"] == "yes" and r["C1_compliance"] == "misses an obligation"}
    assert {m.paper_key for m in misses} == seven and len(seven) == 7
    n, hit, unplaced = get_summary(misses)
    assert (n, hit, unplaced) == (7, [], [])
    assert all(m.places_used for m in misses)


def test_missed_items_match_c2() -> None:
    """Every missed obligation item listed here is one C2_items_missed names for the paper."""
    with (CHAPTER / "paper_variables.csv").open(newline="", encoding="utf-8") as fh:
        c2 = {r["paper_key"]: r["C2_items_missed"] for r in csv.DictReader(fh)}
    for m in get_misses():
        if m.level == 3:
            assert f"{m.topic}(obligation)" in c2[m.paper_key], (m.paper_key, m.topic)


def test_place_taken_from_the_disclosure_clause() -> None:
    """A clause naming no place takes the places of the same version's disclose_use clause for an overlapping use,
    and a clause naming only the cover letter or submission system counts as submission-only."""
    use = {"topic": "disclose_use", "version_id": "v1", "applies_to": ["writing"], "places": ["methods"]}
    other = {"topic": "disclose_use", "version_id": "v2", "applies_to": ["writing"], "places": ["acknowledgments"]}
    item = {"topic": "disclose_version", "version_id": "v1", "applies_to": ["writing", "images"], "places": []}
    assert get_places(item, [use, other, item]) == (["methods"], "disclosure clause of the same version")
    sub = {**item, "places": ["cover_letter_or_submission"]}
    assert get_places(sub, [use]) == (["cover_letter_or_submission"], "clause")
