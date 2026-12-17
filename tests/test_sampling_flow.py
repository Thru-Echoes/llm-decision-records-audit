"""Tests of the search and sampling flow (chapter1/sampling_flow): the search and screening counts match the frozen
record, the sample record adds up and joins the screened-in pool, and the diagram shows each count."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from chapter1.sampling_flow.counts import DRAW_FILE, PAPERS, get_draw, get_flow_counts
from chapter1.sampling_flow.diagram import get_dot, get_n

REAL = pytest.mark.skipif(not (PAPERS / "merged_screening_set.csv").exists(), reason="record files not on disk")


@REAL
def test_search_and_screening_match_the_frozen_record() -> None:
    """6,733 identified, 4,255 unique, 547 passed screening (915 pre-scored out, 2,793 screened out)."""
    c = get_flow_counts()
    assert c.identified == c.wos_q1 + c.scopus_q2 + c.scopus_q2_supp == 6733
    assert c.unique == c.identified - c.duplicates == 4255
    assert c.screened_in == c.unique - c.prescore_excluded - c.screen_excluded == 547


@REAL
def test_sample_of_100_from_547_leaves_92() -> None:
    """The sample record: 100 drawn from the 547, 92 kept."""
    d = get_flow_counts().draw
    assert (d.drawn_from, d.sampled, d.final) == (547, 100, 92)


def test_sample_record_that_does_not_add_up_is_refused(tmp_path: Path) -> None:
    """Per-reason removals must sum to sampled minus final."""
    rec = json.loads(DRAW_FILE.read_text())
    rec["excluded_by_reason"] = {"not environmental science": 5, "not in English": 1}
    bad = tmp_path / "draw.json"
    bad.write_text(json.dumps(rec))
    with pytest.raises(ValueError):
        get_draw(bad)
    rec["excluded_by_reason"] = {"not environmental science": 5, "no generative language model used": 2,
                                 "not in English": 1}
    bad.write_text(json.dumps(rec))
    assert get_draw(bad).excluded_by_reason is not None


@REAL
def test_diagram_shows_every_stage_count() -> None:
    """The DOT text carries each stage's count and every exclusion criterion."""
    c = get_flow_counts()
    dot = get_dot(c)
    for n in (c.identified, c.unique, c.screened_in, c.draw.sampled, c.draw.final):
        assert f"n = {get_n(n)}" in dot
    assert all(k in dot for k in c.draw.exclusion_criteria)
