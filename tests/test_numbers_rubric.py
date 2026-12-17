"""Tests for chapter1.numbers.rubric on the real combined scores: the anchors match the combined-scores summary,
every subset keeps D lowest, the intervals are sane, and the Wilson interval matches a known value."""

from __future__ import annotations

from pathlib import Path

import pytest

from chapter1.numbers.rubric import get_numbers, get_papers, get_wilson, set_numbers


@pytest.fixture(scope="module")
def nums() -> dict:
    return {n.key: n for n in get_numbers(get_papers())}


def test_ninety_two_papers_fully_scored() -> None:
    papers = get_papers()
    assert len(papers) == 92
    assert all(len(p.lo) == 17 and len(p.hi) == 17 for p in papers)


def test_anchors(nums: dict) -> None:
    assert nums["mean_D"].report == "0.33"
    assert nums["mean_G"].report == "0.39"
    assert nums["D1_full"].report == "14 of 92 (15%)"
    assert nums["D2_absent"].report == "51 of 92 (55%)"
    assert nums["sens_upper_mean_D"].report == "0.34"
    assert nums["sens_upper_lowest_all"].report == "D"
    assert nums["mean_C_APPLIED"].report == "0.34"
    assert nums["D1_full_compliant"].report == "11 of 59 (19%)"
    assert nums["D_points_max"].report.startswith("5: ")


def test_d_lowest_everywhere_but_applied(nums: dict) -> None:
    """On the settled scores D is the lowest dimension in every subset except the APPLIED papers, where C is lowest.
    A new exception fails this test."""
    for k, n in nums.items():
        if k.startswith("lowest_"):
            assert n.report == ("C" if k == "lowest_APPLIED" else "D"), k


def test_one_value_per_key(nums: dict) -> None:
    """Every key reports the settled (lower) value, never a range of bounds."""
    for n in nums.values():
        assert n.report == n.lower or n.key == "D_points_max", n.key


def test_gap_excludes_zero(nums: dict) -> None:
    lo = float(nums["gap_G_minus_D"].ci.split(" to ")[0].replace("−", "-"))
    assert lo > 0


def test_intervals_contain_estimate(nums: dict) -> None:
    for k in ("mean_A", "mean_B", "mean_D", "mean_G"):
        n = nums[k]
        lo, hi = (float(x.replace("−", "-")) for x in n.ci.split(" to "))
        assert lo <= float(n.lower) <= hi, k


def test_wilson_known_value() -> None:
    from scipy.stats import binomtest
    ref = binomtest(14, 92).proportion_ci(method="wilson")
    lo, hi = get_wilson(14, 92)
    assert abs(lo - ref.low) < 1e-6 and abs(hi - ref.high) < 1e-6


def test_writes_outputs(tmp_path: Path) -> None:
    set_numbers(tmp_path)
    assert (tmp_path / "rubric_numbers.csv").exists()
    assert "| mean_D |" in (tmp_path / "NUMBERS.md").read_text()


def test_99_wider_than_95(nums: dict) -> None:
    def parse(s: str) -> tuple[float, float]:
        a, b = s.replace("%", "").replace("−", "-").split(" to ")
        return float(a), float(b)
    for n in nums.values():
        if n.ci:
            lo95, hi95 = parse(n.ci)
            lo99, hi99 = parse(n.ci99)
            assert lo99 <= lo95 and hi99 >= hi95, n.key
