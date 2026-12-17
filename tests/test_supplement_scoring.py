"""Tests for chapter1.supplement.scoring on the real combined scores."""

from __future__ import annotations

from chapter1.supplement.scoring import get_agreement, get_bounds, get_cells


def test_cell_counts() -> None:
    cells = get_cells()
    assert len(cells) == 1564
    assert {r["how"] for r in cells} == {"agree", "majority", "range"}
    assert sum(r["how"] == "range" for r in cells) == 47


def test_d_lowest_at_both_bounds() -> None:
    wo = get_bounds(get_cells())
    assert round(wo["D"][0], 3) == 0.330 and round(wo["D"][1], 3) == 0.339
    for b in (0, 1):
        assert min(wo, key=lambda d: wo[d][b]) == "D"


def test_agreement_sane() -> None:
    ag = get_agreement(get_cells(), n_boot=50)
    assert len(ag) == 17
    for a in ag:
        assert 0 < a.agree_pct <= 100 and -1 <= a.alpha <= 1


def test_pair_shortfall_explains_every_low_count() -> None:
    """Every variable with fewer coder pairs than the most has a paper where one of three coders left it unscored,
    two pairs per such paper."""
    from chapter1.supplement.scoring import get_pair_shortfall
    cells = get_cells()
    ag = {a.variable: a.pairs for a in get_agreement(cells, n_boot=10)}
    most = max(ag.values())
    short = get_pair_shortfall(cells)
    for v, n in ag.items():
        assert most - n == 2 * len(short[v]), v


def test_tied_cells_keep_lower_score(tmp_path) -> None:
    import csv
    from chapter1.supplement.scoring import set_tables
    set_tables(out=tmp_path, n_boot=10)
    rows = list(csv.DictReader((tmp_path / "range_cells.csv").open()))
    assert len(rows) == 47
    assert all(r["score_kept"] == r["scores_given"].split(" / ")[0] for r in rows)
