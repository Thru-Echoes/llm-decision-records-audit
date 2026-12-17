"""The saved survey counts (data/survey/survey_answer_counts.txt), which a shared copy of the package uses in place
of the raw answers: every option is present, in instrument order, over the 44 AI users."""

from __future__ import annotations

from chapter1.survey.answer_counts import OPTIONS, get_saved_answer_counts


def test_saved_counts_cover_every_option_over_the_ai_users() -> None:
    """Every option of Q2, Q3, Q4 and Q9 is read back, in order, each a count out of 44 that does not exceed 44."""
    rows = get_saved_answer_counts()
    assert [(a.question, a.answer) for a in rows] == [(q, label) for q, opts in OPTIONS.items() for label, _ in opts]
    assert {a.users for a in rows} == {44} and all(0 <= a.count <= 44 for a in rows)
    assert next(a.count for a in rows if a.answer == "ChatGPT") == 34
