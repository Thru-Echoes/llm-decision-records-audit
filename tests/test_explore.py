"""Tests of the combined per-paper dataset (chapter1/explore/dataset.py) on the real inputs."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from chapter1.explore.dataset import VARIABLE_NAMES, get_dataset, get_score_frame
from chapter1.paths import BUNDLES, COMBINED_CELLS, MR_DATA

REAL = pytest.mark.skipif(not COMBINED_CELLS.exists(), reason="score inputs not on disk")


@pytest.mark.skipif(not BUNDLES.exists(), reason="the papers' own files (publisher text) are not shared")
def test_dataset_has_one_row_per_chapter_paper_with_every_source_joined() -> None:
    """The dataset has the 92 chapter papers once each, every source joined, and the dimension means of the combined
    scores (lower bound) as the combined-scores summary reports them."""
    df = get_dataset()
    assert len(df) == 92 and df["paper_key"].is_unique and "B2-002" not in set(df["paper_key"])
    assert bool(pd.DataFrame(df[list(VARIABLE_NAMES)]).notna().to_numpy().all())
    means = [round(float(df[f"dim_{d}"].mean()), 3) for d in "ABCDEFG"]
    assert means == [0.44, 0.766, 0.473, 0.33, 0.606, 0.562, 0.391]
    mr = json.loads((MR_DATA / "results_v4_machine_readability" / "mr_tables.json").read_text())
    assert int(df["mr_narrow"].sum()) == mr["narrow"] and int(df["mr_broad"].sum()) == mr["broad"]
    assert int(df["au_covered"].sum()) > 40 and df.loc[~df["au_covered"], "au_team_size"].isna().all()


@REAL
def test_score_frame_keeps_ranges_at_both_bounds() -> None:
    """A cell kept as a range has its lowest human score in the variable column and its highest in `_upper`."""
    s = get_score_frame(pd.read_csv(COMBINED_CELLS, dtype=str)).set_index("paper_key")
    assert s.loc["B2-005", "C2"] == 1 and s.loc["B2-005", "C2_upper"] == 2
    assert int(s["cells_kept_as_range"].sum()) == 47 and "cells_settled_by_ai" not in s.columns
