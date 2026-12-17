"""Bring chosen papers up to date after their material changes: keep the old packet and answers, rebuild the bundle
and packet. No model calls.

A paper's packet changes when a supplement is added to fulltext, a link correction is recorded, or the bundler learns
to read more (for example Hugging Face snapshots). For each paper named:
1. set_superseded_packet copies packet_v<N>.md, images_v<N>.json, packet_v<N>.sha256 and manifest.json to
   <name>.superseded-<first 8 of the old checksum>.<ext> in the bundle (never over an existing copy);
2. set_superseded_answers moves the paper's answer files (<paper>.json, .meta.json, .raw.json, .claim) in each stage of
   the run into <stage>/superseded/, renamed <paper>.<sha8>.<rest>, so the counted answers no longer stand while the
   old ones are kept;
3. set_refetch removes saved snapshots of the named hosts, so the bundler fetches them again with its current code;
4. the bundle and the packet are rebuilt (bundle.set_bundle, packet.set_packet).
The papers must then be read again by their counted pipeline (results.py fails closed until they are).

Exports: get_sha8, set_superseded_packet, set_superseded_answers, set_refetch, set_refreshed, get_unchanged.
Side effects: as each set_ function says.
Run: python -m chapter1.machine_readable.refresh <pipeline:paper> ...   (e.g. terra:B2-007 claude:B2-033)
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from chapter1.machine_readable.bundle import set_bundle
from chapter1.machine_readable.packet import get_packet, set_packet
from chapter1.paths import BUNDLES, MR_DATA

RUN = MR_DATA / "full_v4_2026-11-15"
VERSION = 4


def get_sha8(paper_key: str, version: int = VERSION, bundles: Path = BUNDLES) -> str:
    """Return the first 8 characters of the paper's current packet checksum. Reads the checksum file."""
    return (bundles / paper_key / f"packet_v{version}.sha256").read_text().strip()[:8]


def set_superseded_packet(paper_key: str, version: int = VERSION, bundles: Path = BUNDLES) -> str:
    """Copy the paper's current packet, image list, checksum and manifest to *.superseded-<sha8>.* and return sha8.
    Side effect: writes the copies (an existing copy is left as it is)."""
    root, sha8 = bundles / paper_key, get_sha8(paper_key, version, bundles)
    for name in (f"packet_v{version}.md", f"images_v{version}.json", f"packet_v{version}.sha256", "manifest.json"):
        stem, ext = name.rsplit(".", 1)
        target = root / f"{stem}.superseded-{sha8}.{ext}"
        if (root / name).exists() and not target.exists():
            shutil.copy2(root / name, target)
    return sha8


def set_superseded_answers(paper_key: str, pipe_dir: str, sha8: str, run: Path = RUN) -> list[str]:
    """Move the paper's answer files of one pipeline (pass and review) into <stage>/superseded/ as
    <paper>.<sha8>.<rest>; return the moved names. Side effect: moves files; refuses to overwrite."""
    moved = []
    for stage in ("pass", "review"):
        folder = run / pipe_dir / stage
        for f in sorted(folder.glob(f"{paper_key}.*")):
            if not f.is_file():
                continue
            target = folder / "superseded" / f"{paper_key}.{sha8}.{f.name[len(paper_key) + 1:]}"
            if target.exists():
                raise FileExistsError(f"{target} exists")
            target.parent.mkdir(exist_ok=True)
            f.rename(target)
            moved.append(f"{pipe_dir}/{stage}/superseded/{target.name}")
    return moved


def set_refetch(paper_key: str, hosts: tuple[str, ...], bundles: Path = BUNDLES) -> list[str]:
    """Remove the paper's saved snapshots of the named hosts so they are fetched again; return the removed folders.
    Side effect: deletes those snapshot folders (they are rebuilt by the next bundle run)."""
    removed = []
    for host in hosts:
        for folder in sorted((bundles / paper_key / "repos").glob(f"{host}__*")):
            shutil.rmtree(folder)
            removed.append(folder.name)
    return removed


def set_refreshed(paper_key: str, pipe_dir: str, refetch: tuple[str, ...] = ("huggingface",)) -> dict[str, object]:
    """Supersede, refetch, rebuild the bundle and the packet of one paper; return what was done. Side effects: as the
    functions it calls."""
    sha8 = set_superseded_packet(paper_key)
    moved = set_superseded_answers(paper_key, pipe_dir, sha8)
    removed = set_refetch(paper_key, refetch)
    manifest = set_bundle(paper_key)
    set_packet(paper_key, VERSION)
    return {"paper": paper_key, "old_sha8": sha8, "new_sha8": get_sha8(paper_key), "answers_moved": moved,
            "refetched": removed, "links": manifest.links_found,
            "supplements": [s.name for s in manifest.sources if s.kind == "supplement"]}


def get_unchanged(papers: list[str], version: int = VERSION, bundles: Path = BUNDLES) -> list[str]:
    """Return the papers whose packet, rebuilt from the saved bundle with the current packet code, has the same
    checksum as the saved one. Reads the bundles; writes nothing."""
    import hashlib
    import json
    out = []
    for k in papers:
        text, images = get_packet(k, version)
        digest = hashlib.sha256(text.encode() + json.dumps(images).encode()).hexdigest()
        if digest == (bundles / k / f"packet_v{version}.sha256").read_text().strip():
            out.append(k)
    return out


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        pipe, key = arg.split(":")
        print(set_refreshed(key, pipe), flush=True)
