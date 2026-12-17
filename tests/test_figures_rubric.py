"""Tests for chapter1.figures.rubric on the real combined scores: the dimension means reproduce the combined-scores
summary, the labels use "decisions" and break D at its comma, and the figures are drawn on white."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from chapter1.figures.rubric import (DIM_LABEL, VAR_LABEL, get_cells, get_dimension_means, get_value_label,
                                     get_variable_shares, set_figures)


def test_dimension_means_match_combined_summary() -> None:
    m = {x.dim: x for x in get_dimension_means(get_cells(), n_boot=200)}
    assert round(m["D"].mean_lower, 3) == 0.330 and round(m["D"].mean_upper, 3) == 0.339
    assert round(m["G"].mean_lower, 3) == 0.391 and round(m["G"].mean_upper, 3) == 0.413
    assert round(m["B"].mean_lower, 3) == 0.766
    assert min(m.values(), key=lambda x: x.mean_lower).dim == "D"
    assert all(x.n_papers == 92 for x in m.values())
    assert all(" to " not in get_value_label(x) for x in m.values())
    assert get_value_label(m["D"]) == "0.33"


def test_variable_shares_sum_to_one() -> None:
    for r in get_variable_shares(get_cells()):
        assert abs(r.share0 + r.share1 + r.share2 - 1) < 1e-9


def test_labels_consistent() -> None:
    assert DIM_LABEL["D"] == "D  Which decisions were made by the AI,\nand what the researchers did with them"
    text = " ".join(DIM_LABEL.values()) + " ".join(VAR_LABEL.values())
    assert "choice" not in text.lower()


def test_figures_white(tmp_path: Path) -> None:
    set_figures(tmp_path)
    for name in ("figure2_dimensions.png", "figure3_variables.png"):
        im = np.asarray(Image.open(tmp_path / name).convert("RGB"))
        corners = [im[0, 0], im[0, -1], im[-1, 0], im[-1, -1]]
        assert all(tuple(c) == (255, 255, 255) for c in corners)


def test_figures_vector_copies(tmp_path: Path) -> None:
    """Each figure is also written as PDF (fonts embedded as TrueType, not Type 3) and SVG for journal upload."""
    set_figures(tmp_path)
    for stem in ("figure2_dimensions", "figure3_variables"):
        pdf = (tmp_path / f"{stem}.pdf").read_bytes()
        assert pdf.startswith(b"%PDF") and b"/FontFile2" in pdf and b"/Type3" not in pdf
        assert (tmp_path / f"{stem}.svg").read_text().lstrip().startswith("<?xml")
