"""Tests of refresh.py: an old packet and its answers are kept under superseded names, never overwritten, before a
paper's bundle is rebuilt."""

from __future__ import annotations

from pathlib import Path

import pytest

from chapter1.machine_readable.refresh import set_superseded_answers, set_superseded_packet


def test_old_packet_and_answers_are_kept_under_superseded_names(tmp_path: Path) -> None:
    """The packet files are copied to *.superseded-<sha8>.*; the answers move to <stage>/superseded/ with the sha8 in
    their names, and a second move of the same answers refuses to overwrite."""
    b = tmp_path / "bundles" / "PX"
    b.mkdir(parents=True)
    (b / "packet_v4.md").write_text("packet")
    (b / "packet_v4.sha256").write_text("abcdef1234\n")
    (b / "images_v4.json").write_text("[]")
    (b / "manifest.json").write_text("{}")
    sha8 = set_superseded_packet("PX", bundles=tmp_path / "bundles")
    assert sha8 == "abcdef12" and (b / "packet_v4.superseded-abcdef12.md").read_text() == "packet"
    run = tmp_path / "run"
    for stage in ("pass", "review"):
        (run / "terra" / stage).mkdir(parents=True)
        (run / "terra" / stage / "PX.json").write_text("{}")
        (run / "terra" / stage / "PX.meta.json").write_text("{}")
    moved = set_superseded_answers("PX", "terra", sha8, run=run)
    assert "terra/pass/superseded/PX.abcdef12.meta.json" in moved and not (run / "terra" / "pass" / "PX.json").exists()
    (run / "terra" / "pass" / "PX.json").write_text("{}")
    with pytest.raises(FileExistsError):
        set_superseded_answers("PX", "terra", sha8, run=run)
