"""Build the reading packet of one paper from its bundle: the identical input every model reads. No model calls.

The packet is one text file plus a list of image files:
- the main text and every supplement's text, with page markers such as [main p. 12];
- the links found, each with the text around it;
- for each repository snapshot, its status, its file listing (capped) and the content of its text files up to a
  character cap per repository;
- the images: rendered pages that hold images, image files from Word supplements and picture supplements, each with a
  label. Spreadsheet, CSV and plain-text supplements are shown as text (bundle.py cuts them at TABLE_TEXT_CAP). Video
  and other non-text files are listed by name, kind and size.
Caps and omissions are written into the packet, so a reader knows when something was left out.

Versions (each written to its own files, never overwriting another version):
- 1 (first pilot): repository files with prompt- or model-like names first, then the rest alphabetically; 60,000
  characters per repository.
- 2: code files first (scripts and notebooks), then configuration, documentation and data, prompt- or model-like names
  first within each class; 80,000 characters per repository. A repository whose surrounding text reads as a citation
  of an outside tool ("(Author, 2024)" next to the link, or a reference-list entry such as "Gerganov, G. (2024)", and
  no words such as "our", "we", "available") gets its file
  listing and README only, with that rule stated in the packet; the reader still decides own_material.

- 3: as 2, and every rendered page is shown, not only pages with embedded images: pages with drawn shapes (boxed
  prompts, vector charts) or little extractable text are rendered by bundle.py from its third revision on.
- 4: as 3, and a link that sits in a list of three or more other links with no own-material wording (a footnote
  list of tools) is also treated as a cited tool.

Inputs: data/machine_readable/bundles/<paper_key>/ (bundle.py). Outputs: packet_v<N>.md, images_v<N>.json and
packet_v<N>.sha256 in the same folder.
Exports: get_order, get_cited_tool, get_packet, set_packet. Side effect: set_packet writes the three files.
Run: python -m chapter1.machine_readable.packet 2 PW13 P036 B2-066
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from chapter1.machine_readable.models import FileEntry, Manifest
from chapter1.paths import BUNDLES

LISTING_CAP = 300  # files listed per repository
FILE_CAP = 15_000  # characters per repository file
REPO_TEXT_CAP = {1: 60_000, 2: 80_000, 3: 80_000, 4: 80_000}  # characters of repository file content per repository
PRIORITY = re.compile(r"prompt|llm|gpt|openai|claude|gemini|chat|agent|template|config|readme|model|setting", re.I)
VIEWABLE = (".png", ".jpg", ".jpeg", ".gif", ".webp")
CLASS_BY_SUFFIX = {**{s: 0 for s in (".py", ".r", ".rmd", ".ipynb", ".js", ".ts", ".sh", ".m", ".jl", ".java", ".c",
                                     ".cpp", ".go", ".rs", ".prompt", ".jinja", ".j2")},
                   **{s: 1 for s in (".yaml", ".yml", ".json", ".toml", ".cfg", ".ini")},
                   **{s: 2 for s in (".md", ".txt", ".tex", ".html", ".rst")}}
CITATION = re.compile(r"\([A-Z][\w'’-]+(?: et al\.)?(?: and [A-Z][\w'’-]+)?,? (?:19|20)\d\d[a-z]?\)"  # (Aarya, 2024)
                      r"|\b[A-Z][\w'’-]+, (?:[A-Z]\. ?){1,3}\((?:19|20)\d\d[a-z]?\)")  # reference entry: Gerganov, G. (2024)
OWN = re.compile(r"\b(?:our|we|this study|this work|available (?:at|from|on)|code availability|data availability|"
                 r"supplementary|provided|released|deposited)\b", re.I)


def get_order(f: FileEntry, version: int) -> tuple[int, int, str]:
    """Return the sort key that decides which repository text files enter the packet first. Pure."""
    named = 0 if PRIORITY.search(f.path) else 1
    if version == 1:
        return (0, named, f.path)
    return (CLASS_BY_SUFFIX.get(Path(f.path).suffix.lower(), 3), named, f.path)


def get_cited_tool(context: str, version: int = 3) -> bool:
    """Return True when the text around a link reads as a citation of an outside tool. From version 4, a link that
    sits in a list of three or more other links (a footnote list of tools) counts too. Pure."""
    if OWN.search(context):
        return False
    return bool(CITATION.search(context)) or (version >= 4 and len(re.findall(r"https?://", context)) >= 4)


def get_packet(paper_key: str, version: int = 2) -> tuple[str, list[dict[str, str]]]:
    """Return (packet text, image list) for one paper from its saved bundle. Reads the bundle only."""
    root = BUNDLES / paper_key
    m = Manifest.model_validate_json((root / "manifest.json").read_text())
    out = [f"# Reading packet for paper {paper_key}", ""]
    images: list[dict[str, str]] = []
    for s in [s for s in m.sources if s.kind != "repository"]:
        label = "main" if s.kind == "main" else f"supplement {s.name}"
        out.append(f"## {label}")
        if s.pages:
            for p in s.pages:
                text = (root / s.folder / f"page_{p.page:03d}.pymupdf.txt").read_text()
                out += [f"[{label} p. {p.page}]", text.strip(), ""]
                if p.rendered and (version >= 3 or p.images > 0):
                    images.append({"label": f"{label} p. {p.page} (whole page rendered)", "path": p.rendered})
        elif s.name.lower().endswith((".docx", ".doc")):
            out += [(root / s.folder / "text.txt").read_text().strip(), ""]
            for f in s.files:
                if f.path.lower().endswith(VIEWABLE):
                    images.append({"label": f"{label}, embedded image {f.path}", "path": f"{s.folder}/{f.path}"})
                else:
                    out.append(f"[{label}: embedded image {f.path} in a format that cannot be shown]")
        elif s.folder and (root / s.folder / "text.txt").exists():  # spreadsheet, CSV or plain-text supplement
            out += [f"[{label}: {s.detail}]", (root / s.folder / "text.txt").read_text().strip(), ""]
        elif s.folder and s.files and all(f.kind == "image" for f in s.files):  # picture supplement
            for f in s.files:
                if f.path.lower().endswith(VIEWABLE):
                    out.append(f"[{label}: picture file, shown as an image]")
                    images.append({"label": f"{label} (picture file)", "path": f"{s.folder}/{f.path}"})
                else:
                    out.append(f"[{label}: picture in a format that cannot be shown]")
            out.append("")
        else:
            out += [f"[{label}: {s.detail}; not text]", ""]
    out += ["## links found in the paper", ""]
    for link in m.links_found:
        out += [f"- {link}: ...{m.link_context.get(link, '')}...", ""]
    for s in [s for s in m.sources if s.kind == "repository"]:
        out += [f"## repository {s.name}", f"status: {s.status}; {s.detail}; {len(s.files)} files", ""]
        out += [f"- {f.path} ({f.kind}, {f.size} bytes)" for f in s.files[:LISTING_CAP]]
        if len(s.files) > LISTING_CAP:
            out.append(f"[listing cut: {len(s.files) - LISTING_CAP} more files not listed]")
        texts = sorted((f for f in s.files if f.kind == "text"), key=lambda f: get_order(f, version))
        if version >= 2 and get_cited_tool(m.link_context.get(s.name, ""), version):
            texts = [f for f in texts if Path(f.path).name.lower().startswith("readme")][:1]
            out.append("[file contents not included except the README: the text around this link reads as a "
                       "citation of an outside tool; decide own_material from that text]")
        used, cap = 0, REPO_TEXT_CAP[version]
        for f in texts:
            if used >= cap:
                out.append(f"[repository text cut at {cap} characters; later text files not shown]")
                break
            body = (root / s.path / f.path).read_text(errors="replace")[:FILE_CAP]
            used += len(body)
            out += ["", f"[repository {s.name} file {f.path}]", body]
        out.append("")
    return "\n".join(out), images


def set_packet(paper_key: str, version: int = 2) -> Path:
    """Write packet_v<N>.md, images_v<N>.json and packet_v<N>.sha256 for one paper; return the packet path.
    Side effect: writes the three files."""
    text, images = get_packet(paper_key, version)
    root = BUNDLES / paper_key
    (root / f"packet_v{version}.md").write_text(text)
    (root / f"images_v{version}.json").write_text(json.dumps(images, indent=1))
    digest = hashlib.sha256(text.encode() + json.dumps(images).encode()).hexdigest()
    (root / f"packet_v{version}.sha256").write_text(digest + "\n")
    return root / f"packet_v{version}.md"


if __name__ == "__main__":
    ver = int(sys.argv[1])
    for key in sys.argv[2:]:
        p = set_packet(key, ver)
        imgs = json.loads((p.parent / f"images_v{ver}.json").read_text())
        print(f"{key}: version {ver}, {len(p.read_text()):,} characters, {len(imgs)} images")
