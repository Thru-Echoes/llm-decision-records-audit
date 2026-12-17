"""Tests for chapter1.survey.answer_counts on the real survey export: every ticked option is matched, the
denominator is the 44 AI users, and the counts the chapter prints in section 3.1 and Table A1 reproduce."""

from __future__ import annotations

import pytest

from chapter1.survey.answer_counts import get_answer_counts, get_unmatched, get_unmatched_cells
from chapter1.survey.figure_counts import SCRIPT, get_script

pytestmark = pytest.mark.skipif(not SCRIPT.exists() or not get_script().EXPORT.exists(),
                                reason="the raw survey answers are not shared; the counts in data/survey/ were built from them")


def test_every_option_matched() -> None:
    assert get_unmatched_cells() == []


def test_split_keeps_commas_inside_options() -> None:
    cell = "Generating, debugging, or refactoring analysis code,Writing or editing manuscript text,Something new"
    assert get_unmatched(cell, "Q3") == "Something new"


def test_counts_match_chapter() -> None:
    c = {(a.question, a.answer): a.count for a in get_answer_counts()}
    assert {a.users for a in get_answer_counts()} == {44}
    assert c[("Q2", "ChatGPT")] == 34 and c[("Q2", "Claude")] == 27 and c[("Q2", "Gemini")] == 26
    assert c[("Q3", "writing or fixing analysis code")] == 37 and c[("Q3", "writing or editing text")] == 20
    assert c[("Q4", "designed prompts")] == 16 and c[("Q4", "selected or compared tools")] == 14
    assert c[("Q4", "documented or shared prompts, code or logs")] == 8
    assert c[("Q9", "too minor")] == 11 and c[("Q9", "co-authors or colleagues")] == 8
