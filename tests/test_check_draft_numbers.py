"""Tests for chapter1.checks.draft_numbers: stale values and old denominators are caught, current values pass, and
the introduction and cited sentences are skipped."""

from __future__ import annotations

from pathlib import Path

from chapter1.checks.draft_numbers import get_corpus, get_findings


def test_flags_stale_and_passes_current(tmp_path: Path) -> None:
    d = tmp_path / "draft.md"
    d.write_text("# T\n\n## 1. Introduction\n\nIn 70 of 92 papers, 0.34 everywhere.\n\n## 2. Methods\n\n"
                 "The rubric has 19 variables. D1 was full in 14 of 92 papers (15%). B1 in 77% of 91 papers.\n"
                 "B1 was full in 70 of the 92 papers (76%). Errors in 18% of papers.\n"
                 "Others found 999 of 1234 (Smith et al. 2020).\n\n## References\n\n12 of 24.\n", encoding="utf-8")
    fs = get_findings(d, get_corpus())
    kinds = {(f.kind, f.value) for f in fs}
    assert ("stale", "19 variables") in kinds
    assert ("denominator", "of 91") in kinds
    assert not any(f.value == "70 of 92" for f in fs)  # B1 full on the settled scores: current, not stale
    assert not any(f.value == "14 of 92" for f in fs)
    assert not any("999" in f.value for f in fs)
    assert all(f.line > 4 for f in fs)
