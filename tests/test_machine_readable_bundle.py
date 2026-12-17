"""End-to-end checks of the machine-readability bundles, on the real papers of the pilot.

The bundles are rebuilt from the papers on disk; repository snapshots already saved are reused, so the tests need no
network. Expected facts come from the second human coder's notes: PW13 prints its prompt and code as figures and links
no repository; P036 deposits its code on Figshare; B2-066 links only outside tools and has a video supplement.
"""

from __future__ import annotations

import json

import pytest

from chapter1.machine_readable.bundle import BUNDLES, get_kind, get_links, get_sha256, set_bundle
from chapter1.machine_readable.models import Manifest
from chapter1.paths import FULLTEXT

PILOT = ("PW13", "P036", "B2-066")


@pytest.fixture(scope="module")
def manifests() -> dict[str, Manifest]:
    have = [k for k in PILOT if (BUNDLES / k / "manifest.json").exists()]
    if len(have) < len(PILOT):
        pytest.skip("pilot bundles not built yet; run python -m chapter1.machine_readable.bundle PW13 P036 B2-066")
    return {k: set_bundle(k) for k in PILOT}


def test_links_join_broken_lines_and_skip_git_suffix() -> None:
    assert get_links("code at https://\ndoi.org/10.6084/m9.figshare.29399987 and github.com/a/b.git.") == \
        [("figshare", "29399987"), ("github", "a/b")]


def test_links_survive_invisible_characters_and_line_breaks() -> None:
    zw = "\u200b".join("https://github.com/jmbh/Climat") + "\neActivistCoverage.\nMaterials"
    assert get_links(zw) == [("github", "jmbh/ClimateActivistCoverage")]
    assert get_links("see github.com/a/repo\nThe code is there.") == [("github", "a/repo")]
    assert get_links("github.com/ontolex/morph\n15. Ontop is used") == [("github", "ontolex/morph")]
    assert get_links("repository: https://github.com/\nSpatialPathfinder/DGI-Corpus (accessed on 7 February 2025).") == \
        [("github", "SpatialPathfinder/DGI-Corpus")]


def test_file_kinds() -> None:
    assert [get_kind(n) for n in ("a.py", "b.PNG", "c.mp4", "d.docx", "e.bin")] == \
        ["text", "image", "video", "word", "other"]


def test_pilot_facts_match_the_human_notes(manifests: dict[str, Manifest]) -> None:
    assert manifests["PW13"].links_found == []
    assert "figshare:29399987" in manifests["P036"].links_found
    fig = next(s for s in manifests["P036"].sources if s.name == "figshare:29399987")
    assert sum(f.kind == "text" for f in fig.files) > 50
    assert {s.name.split(".")[-1] for s in manifests["B2-066"].sources if s.kind == "supplement"} == {"pdf", "mp4"}


def test_main_pdf_pages_and_checksums(manifests: dict[str, Manifest]) -> None:
    for m in manifests.values():
        main = next(s for s in m.sources if s.kind == "main")
        assert main.pages and main.sha256 == get_sha256(FULLTEXT / main.path)
        for p in main.pages:
            assert bool(p.rendered) == bool(p.render_reason)
            assert ("images" in p.render_reason) == (p.images > 0)
            if p.rendered:
                assert (BUNDLES / m.paper_key / p.rendered).exists()


def test_rebuild_is_identical_apart_from_read_times(manifests: dict[str, Manifest]) -> None:
    for k, m in manifests.items():
        again = json.loads(set_bundle(k).model_dump_json())
        first = json.loads(m.model_dump_json())
        for d in (again, first):
            for s in d["sources"]:
                if s["kind"] != "repository":
                    s["retrieved"] = ""
        assert again == first


def test_host_name_broken_after_its_dot_is_joined() -> None:
    """A host name split across a line after its dot ("https://github." then "com/owner/repo") is joined."""
    assert get_links("available at https://github.\ncom/vastuhlfauth/git_repo_sufficiency_policy.git.\nFunding") == [
        ("github", "vastuhlfauth/git_repo_sufficiency_policy")]
    assert get_links("see https://osf.\nio/abcde for data") == [("osf", "abcde")]


def test_recorded_link_corrections_replace_the_found_link() -> None:
    """A hand-recorded correction replaces the garbled link and keeps the identifier as found for its context."""
    from chapter1.machine_readable.bundle import get_corrected_links
    table = {"PX": {"github:a/Toolunder": {"to": "github:a/Tool", "reason": "two words run together"}}}
    links, found_as = get_corrected_links("PX", [("github", "a/Toolunder"), ("zenodo", "1")], table)
    assert links == [("github", "a/Tool"), ("zenodo", "1")] and found_as == {"github:a/Tool": "a/Toolunder"}
    assert get_corrected_links("PY", [("github", "a/Toolunder")], table) == ([("github", "a/Toolunder")], {})


def test_github_pages_project_site_is_read_as_its_repository() -> None:
    """A project site <owner>.github.io/<repo> gives the GitHub repository <owner>/<repo>; a bare user site with no
    repository path, or a page file, gives none."""
    found = get_links("Source code at https://acme-lab.github.io/study-2025/ and see https://llava-vl.github.io/.")
    assert ("github", "acme-lab/study-2025") in found
    assert not any(h == "github" and i.startswith("llava-vl") for h, i in found)
    assert not any(i.endswith(".html") for _, i in get_links("https://acme.github.io/index.html"))


def test_spreadsheet_and_picture_supplements_reach_the_packet(tmp_path) -> None:
    """A spreadsheet supplement's cells are written as text, cut at the cap with the cut stated; a picture
    supplement is copied so the packet can list it as an image."""
    import openpyxl

    from chapter1.machine_readable import bundle

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "S17 records"
    for i in range(3000):
        ws.append([f"row {i}", "model output text " * 3])
    wb.save(tmp_path / "s.xlsx")
    src = bundle.get_table_source(tmp_path / "s.xlsx", "supplement", tmp_path / "b", "supplement_01")
    text = (tmp_path / "b" / "supplement_01" / "text.txt").read_text()
    assert "[sheet S17 records: 3000 rows]" in text and "[text cut at" in text
    assert len(text) < bundle.TABLE_TEXT_CAP + 200 and "3000 rows" in src.detail
    (tmp_path / "fig.png").write_bytes(b"\x89PNG\r\n")
    img = bundle.get_image_source(tmp_path / "fig.png", "supplement", tmp_path / "b", "supplement_02")
    assert (tmp_path / "b" / "supplement_02" / "fig.png").exists() and img.files[0].kind == "image"


def test_notebook_and_zip_supplements_reach_the_packet(tmp_path) -> None:
    """A notebook supplement shows its cells' code without stored outputs; a zip supplement is unpacked and each
    member read by its kind."""
    import json
    import zipfile

    from chapter1.machine_readable import bundle

    nb = {"cells": [{"cell_type": "code", "source": ["prompt = 'Summarize the project'\n"],
                     "outputs": [{"data": {"image/png": "A" * 5000}}]}]}
    (tmp_path / "pipe.ipynb").write_text(json.dumps(nb))
    src = bundle.get_table_source(tmp_path / "pipe.ipynb", "supplement", tmp_path / "b", "supplement_01")
    text = (tmp_path / "b" / "supplement_01" / "text.txt").read_text()
    assert "[cell 1, code]" in text and "Summarize the project" in text and "AAAA" not in text
    assert "1 cells" in src.detail
    with zipfile.ZipFile(tmp_path / "s.zip", "w") as z:
        z.write(tmp_path / "pipe.ipynb", "inner/pipe.ipynb")
    srcs = bundle.get_archive_sources(tmp_path / "s.zip", tmp_path / "b", "supplement_02")
    assert "zip archive, 1 files" in srcs[0].detail and len(srcs) == 2
    assert (tmp_path / "b" / "supplement_02_01" / "text.txt").exists()
