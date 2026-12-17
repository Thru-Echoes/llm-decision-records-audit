"""Tests for chapter1.sampling_flow.screening_check on the real worksheet and AI decisions: the worksheet holds the
seeded 5% draw, every row has a decision, and the result matches the counts the chapter reports."""

from __future__ import annotations

import pytest

from chapter1.sampling_flow.screening_check import get_ai, get_check, get_kappa, get_responses, get_result


def test_result_on_the_real_check() -> None:
    r = get_result()
    assert (r.frame, r.sample, r.agree, r.agree_pct, r.kappa) == (3340, 167, 165, 98.8, 0.93)
    assert (r.ai_excluded, r.ai_excluded_human_passed, r.ai_passed, r.ai_passed_human_excluded) == (150, 0, 17, 2)
    assert {d.record_index for d in r.disagreements} == {3529, 2541}
    assert not any(d.in_chapter for d in r.disagreements)


def test_worksheet_must_be_the_seeded_draw() -> None:
    responses = get_responses()
    shuffled = dict(reversed(list(responses.items())))
    with pytest.raises(ValueError):
        get_check(shuffled, get_ai(), set())


def test_kappa_known_values() -> None:
    assert get_kappa([True, False] * 5, [True, False] * 5) == 1.0
    # 2x2 table a=20, b=5, c=10, d=15: po 0.70, pe 0.50, kappa 0.40
    a = [True] * 25 + [False] * 25
    b = [True] * 20 + [False] * 5 + [True] * 10 + [False] * 15
    assert abs(get_kappa(a, b) - 0.4) < 1e-12
