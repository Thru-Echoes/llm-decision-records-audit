"""Checks of the shared output format, the validator and the pilot comparison, on the real pilot run."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from chapter1.machine_readable.compare import get_note_checks, get_rows
from chapter1.machine_readable.schema import Findings, Item, Review, get_mechanism, get_strict_schema
from chapter1.machine_readable.validate import get_check, get_measures
from chapter1.paths import MR_DATA

RUN = MR_DATA / "pilot_2026-11-15"


def walk(node: object) -> list[dict]:
    if isinstance(node, dict):
        return [node] + [n for v in node.values() for n in walk(v)]
    if isinstance(node, list):
        return [n for v in node for n in walk(v)]
    return []


def test_strict_schema_is_closed_and_refs_stand_alone() -> None:
    for model in (Findings, Review):
        nodes = walk(get_strict_schema(model))
        for n in nodes:
            if "$ref" in n:
                assert list(n) == ["$ref"]
            if n.get("type") == "object" and "properties" in n:
                assert n["additionalProperties"] is False and set(n["required"]) == set(n["properties"])


def make(form: str, own: bool, quote: str = "", part: str = "prompt") -> Item:
    return Item(part=part, source="main", where="main p. 1", form=form, own_material=own,  # type: ignore[arg-type]
                evidence_quote=quote, evidence_note="x")


def test_measures_use_own_material_only() -> None:
    f = Findings(paper_key="X", items=[make("image", False), make("not_retrievable", True, part="code")], links=[],
                 absent_parts=[], notes="")
    m = get_measures(f)
    assert (m["narrow"], m["broad"]) == (False, True) and get_mechanism("image") == "M1"


def test_check_flags_quotes_that_are_not_verbatim() -> None:
    f = Findings(paper_key="X", items=[make("text", True, "the  prompt\nwas"), make("text", True, "not there")],
                 links=[], absent_parts=[], notes="")
    chk = get_check(f, "In short, the prompt was given in full.")
    assert chk["quotes_checked"] == 2 and chk["quotes_not_verbatim"] == ["prompt at main p. 1"]


@pytest.mark.skipif(not (RUN / "comparison.csv").exists(), reason="pilot run not present")
def test_pilot_rows_and_note_checks() -> None:
    rows = get_rows(RUN)
    assert len(rows) == 12 and all(r["status"] == "ok" for r in rows)
    expected = json.loads((RUN / "expected_from_notes.json").read_text())["papers"]
    pw13 = Findings.model_validate_json((RUN / "claude" / "pass" / "PW13.json").read_text())
    assert all(passed for _, passed in get_note_checks(pw13, expected["PW13"]["expect"]))
    assert Path(RUN / "openai" / "pass" / "PW13.meta.json").exists()


# ---------------------------------------------------------------- version 2: coverage, readings, packet rules
from chapter1.machine_readable.models import FileEntry  # noqa: E402
from chapter1.machine_readable.packet import get_cited_tool, get_order  # noqa: E402
from chapter1.machine_readable.schema import FindingsV2, ItemV2, ReviewV2  # noqa: E402


def item2(part: str, form: str, coverage: str, own: bool = True) -> ItemV2:
    return ItemV2(part=part, source="main", where="main p. 1", form=form, own_material=own,  # type: ignore[arg-type]
                  evidence_quote="", evidence_note="x", coverage=coverage, coverage_reason="y")  # type: ignore[arg-type]


def test_v2_schemas_are_strict() -> None:
    for model in (FindingsV2, ReviewV2):
        for n in walk(get_strict_schema(model)):
            if n.get("type") == "object" and "properties" in n:
                assert n["additionalProperties"] is False and set(n["required"]) == set(n["properties"])


def test_v2_readings_separate_partial_from_likely_complete() -> None:
    f = FindingsV2(paper_key="X", links=[], images_viewed=[], packet_read="all", notes="", items=[
        item2("prompt", "text", "partial"), item2("prompt", "image", "example_only"),
        item2("code", "image", "likely_complete"), item2("output", "text", "description_only"),
        item2("settings", "text", "likely_complete", own=False)])
    m = get_measures(f)
    assert m["status"] == {"prompt": "partial", "output": "description_only", "code": "likely_complete",
                           "settings": "none"}
    assert m["given_liberal"] == {"prompt": True, "output": False, "code": True, "settings": False}
    assert m["given_conservative"] == {"prompt": False, "output": False, "code": True, "settings": False}
    assert m["narrow_liberal"] and m["narrow_conservative"] and m["absent_parts"] == ["settings"]


def test_v2_check_lists_pictures_not_viewed() -> None:
    f = FindingsV2(paper_key="X", items=[], links=[], images_viewed=["main p. 2 (whole page rendered)"],
                   packet_read="all", notes="")
    chk = get_check(f, "text", [{"label": "main p. 2 (whole page rendered)", "path": "a"},
                                {"label": "main p. 5 (whole page rendered)", "path": "b"}])
    assert chk["images_not_viewed"] == ["main p. 5 (whole page rendered)"] and chk["packet_read_all"]


def test_packet_v2_rules() -> None:
    assert get_cited_tool("emulating another free add-on, BlenderGPT (Aarya, 2024). It has been prepared")
    assert get_cited_tool("Gerganov, G. (2024). Ggerganov/llama.cpp [C++]. https://github.com/ggerganov/llama.cpp")
    assert not get_cited_tool("The data and codes supporting this study are available at Figshare (Yue, 2025).")
    files = [FileEntry(path=p, size=1, kind="text") for p in ("queries/q01.sql", "experiment.py", "README.md")]
    assert [f.path for f in sorted(files, key=lambda f: get_order(f, 2))] == \
        ["experiment.py", "README.md", "queries/q01.sql"]


def test_answer_files_are_claimed_once(tmp_path: Path) -> None:
    from chapter1.machine_readable.openai_pass import get_claimed_stem
    assert [get_claimed_stem(tmp_path, "P1") for _ in range(3)] == ["P1", "P1.duplicate1", "P1.duplicate2"]


def test_footnote_tool_lists_count_as_cited_from_version_4() -> None:
    ctx = "1 https://pandas.pydata.org/ 2 https://pypi.org/x/ 3 https://www.crummy.com/bs4/ 4 https://github.com/openai/openai-python"
    assert not get_cited_tool(ctx, 3) and get_cited_tool(ctx, 4)
    assert not get_cited_tool("our code is available at https://a.org https://b.org https://c.org https://github.com/x/y", 4)


def test_v4_part_forms_and_unreadable_parts() -> None:
    from chapter1.machine_readable.schema import FindingsV4, PartVerdictV4, ReviewV4
    for model in (FindingsV4, ReviewV4):
        for n in walk(get_strict_schema(model)):
            if n.get("type") == "object" and "properties" in n:
                assert n["additionalProperties"] is False and set(n["required"]) == set(n["properties"])
    parts = [PartVerdictV4(part="prompt", coverage="likely_complete", reason="r", form="image"),  # type: ignore[arg-type]
             PartVerdictV4(part="output", coverage="partial", reason="r", form="text"),  # type: ignore[arg-type]
             PartVerdictV4(part="code", coverage="none", reason="r", form="not_given"),  # type: ignore[arg-type]
             PartVerdictV4(part="settings", coverage="partial", reason="r", form="text_not_extractable")]  # type: ignore[arg-type]
    f = FindingsV4(paper_key="X", items=[], links=[], images_viewed=[], packet_read="all", notes="", parts=parts)
    m = get_measures(f)
    assert m["status"]["prompt"] == "likely_complete" and m["form"]["code"] == "not_given"
    assert m["unreadable_part"] == {"prompt": True, "output": False, "code": False, "settings": True}


def test_image_payload_reencodes_png_as_smaller_jpeg(tmp_path):
    """A PNG sent under the image limit is re-encoded as JPEG with the same pixel size; a JPEG is left as it is."""
    import fitz

    from chapter1.machine_readable.openai_pass import get_image_payload
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 400, 300), False)
    pix.set_rect(pix.irect, (200, 120, 40))
    png = tmp_path / "page.png"
    pix.save(str(png))
    mime, raw = get_image_payload(png, as_jpeg=True)
    assert mime == "image/jpeg" and raw[:2] == b"\xff\xd8"
    back = fitz.Pixmap(raw)
    assert (back.width, back.height) == (400, 300)
    assert get_image_payload(png, as_jpeg=False) == ("image/png", png.read_bytes())
