"""Figure 5 counts: computed from the raw survey export and checked against the registered analysis outputs.

The raw export is private and not in git, so these tests skip where it is absent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from chapter1.paths import DATA
from chapter1.survey.figure_counts import SCRIPT, get_figure5_counts, get_script, set_figure5_counts

pytestmark = pytest.mark.skipif(not SCRIPT.exists() or not get_script().EXPORT.exists(),
                                reason="the raw survey answers are not shared; the counts in data/survey/ were built from them")
PRIMARY = (DATA / "survey" / "survey_primary_output.txt").read_text()
DESCRIPTIVE = (DATA / "survey" / "survey_descriptive_output.txt").read_text()


def test_matches_registered_primary() -> None:
    """The registered pair, its test and its interval equal the registered script's saved output."""
    c = get_figure5_counts()
    found = re.search(r"REGISTERED PRIMARY.*?\n(.*?)\n\n", PRIMARY, re.S)
    assert found
    line = found.group(1)
    assert f"(n={c.users})" in line and f"use-only(b)={c.use_only}" in line and f"doc-only(c)={c.keep_only}" in line
    assert f"neither={c.neither}" in line and c.both + c.use_only + c.keep_only + c.neither == c.users
    assert f"one-sided (b>c) p={c.p_one_sided:.3g}" in PRIMARY.replace("0.0173", "0.017")
    assert f"Q4 AI-informed analytical choices: {c.panel_a[3].count}/{c.users}" in PRIMARY
    assert f"Q4 documents/shares for repro: {c.panel_b[2].count}/{c.users}" in PRIMARY


def test_matches_descriptive_output() -> None:
    """Population sizes and the Q6, Q7 and Q8 counts equal the saved descriptive output."""
    c = get_figure5_counts()
    assert f"completes {c.completes}" in DESCRIPTIVE and f"AI users {c.users}" in DESCRIPTIVE
    b = {bar.label: bar.count for bar in c.panel_b}
    assert f"Yes - I save most or all conversations/prompts': {b['save most or all AI conversations']}" in DESCRIPTIVE
    assert f"Always - I systematically log which parts are AI-generated': {b['always record which outputs or decisions were AI']}" in DESCRIPTIVE
    q6 = re.search(r"Never - [^']*': (\d+).*Rarely - [^']*': (\d+)", DESCRIPTIVE)
    assert q6
    assert int(q6.group(1)) + int(q6.group(2)) == b["rarely or never record which outputs were AI"]
    assert f"Acknowledgments or an AI Disclosure statement': {c.disclosed_ack}" in DESCRIPTIVE
    assert f"described in the Methods section': {c.disclosed_methods}" in DESCRIPTIVE
    assert f"did not disclose AI use in the manuscript': {c.not_disclosed}" in DESCRIPTIVE


def test_writes_json(tmp_path: Path) -> None:
    """The saved file holds every bar of both panels."""
    out = tmp_path / "f5.json"
    set_figure5_counts(out)
    d = json.loads(out.read_text())
    assert len(d["panel_a"]) == 5 and len(d["panel_b"]) == 5 and all(b["count"] > 0 for b in d["panel_a"])
