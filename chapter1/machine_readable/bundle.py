"""Step 1 of the machine-readability measurement: gather each paper's material into a saved bundle. No model calls.

For each paper the bundle holds:
- the main PDF and every supplement on disk (fulltext/record_<index>_supp_info*), each with its checksum. Per PDF
  page it records the characters two extractors get (pymupdf and pypdf), the embedded images and the share of the page
  they cover, the number of drawn shapes, and the text from each extractor. A page is rendered as a picture when it
  holds an image, holds RENDER_MIN_DRAWINGS or more drawn shapes (boxed prompts, vector charts), or has less than
  RENDER_MAX_CHARS characters of text, so the model passes can read text that does not extract.
- links are matched after zero-width characters and soft hyphens are removed, which otherwise break a link apart.
- Word supplements: their text and embedded images. Spreadsheet and CSV or plain-text supplements: their text, cut at
  TABLE_TEXT_CAP characters per file with the cut stated. Picture supplements: copied into the bundle so the readers
  see them as pictures. Video and other non-text files are listed by kind.
- repositories and hosted material linked from the paper text. GitHub, Zenodo, Figshare, OSF and Hugging Face are
  saved as dated snapshots (a shallow clone at a recorded commit, or the record's files through the public API, files
  over MAX_DOWNLOAD listed but not downloaded, archives unpacked). A GitHub Pages project site
  (<owner>.github.io/<repo>) is read as its GitHub repository. Other code, data and application hosts get a status
  check only.

Inputs are read only (the paper files in lit_review/papers/fulltext, the paper list in coder 3's score sheet). The
bundle is written to data/machine_readable/bundles/<paper_key>/ with manifest.json. A saved repository snapshot is
reused on reruns unless refresh is asked, so reruns do not depend on the network.

Exports: get_papers, get_supplements, get_corrected_links, get_links, get_pdf_source, get_word_source,
get_table_source, get_archive_sources, get_image_source, get_hf_files, get_repository_source, set_bundle, main.
Side effects: set_bundle and main write the bundle folder and may clone or download linked repositories.
Run: python -m chapter1.machine_readable.bundle PW13 P036 B2-066 [--refresh]
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chapter1.machine_readable.models import FileEntry, FileKind, Manifest, PageEntry, Source
from chapter1.paths import BUNDLES, FULLTEXT, MR_DATA, SCORE_SHEET

KIND_BY_SUFFIX: dict[str, FileKind] = {
    **{s: "text" for s in (".py", ".r", ".rmd", ".sql", ".md", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".yaml",
                           ".yml", ".ipynb", ".sh", ".js", ".ts", ".html", ".tex", ".toml", ".cfg", ".ini", ".xml",
                           ".svg", ".prompt", ".jinja", ".j2", ".java", ".c", ".cpp", ".go", ".rs", ".m", ".jl")},
    **{s: "image" for s in (".png", ".jpg", ".jpeg", ".gif", ".tif", ".tiff", ".bmp", ".webp", ".emf", ".wmf")},
    ".pdf": "pdf", ".docx": "word", ".doc": "word", ".xlsx": "table", ".xlsm": "table",
    **{s: "video" for s in (".mp4", ".mov", ".avi", ".mkv", ".webm")},
    **{s: "archive" for s in (".zip", ".tar", ".gz", ".tgz", ".7z")},
}
RENDER_DPI = 110
RENDER_MIN_DRAWINGS = 5  # drawn boxes or charts; ordinary text pages have about two (header and footer rules)
RENDER_MAX_CHARS = 1200  # pages with less extractable text than this are rendered too
INVISIBLE = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")  # zero-width characters and soft hyphens
MAX_DOWNLOAD = 150 * 1024 * 1024  # bytes per repository file; larger files are listed, not downloaded
TABLE_TEXT_CAP = 40_000  # characters of text shown per spreadsheet or CSV supplement
SNAPSHOT_HOSTS = ("github", "zenodo", "figshare", "osf", "huggingface")
STATUS_URL = {"gitlab": "https://gitlab.com/{}", "bitbucket": "https://bitbucket.org/{}", "osf": "https://osf.io/{}",
              "huggingface": "https://huggingface.co/{}", "dryad": "https://doi.org/10.5061/{}",
              "dataverse": "https://doi.org/10.7910/{}", "codeocean": "https://codeocean.com/capsule/{}",
              "kaggle": "https://www.kaggle.com/{}", "app": "https://{}", "google": "https://{}"}
LINK_PATTERNS = {
    "github": r"github\.com/([\w.-]+/[\w.-]+)",
    "gitlab": r"gitlab\.com/([\w.-]+/[\w./-]+)",
    "bitbucket": r"bitbucket\.org/([\w.-]+/[\w.-]+)",
    "zenodo": r"(?:zenodo\.org/(?:records?|doi/10\.5281/zenodo\.)/?(\d+)|10\.5281/zenodo\.(\d+))",
    "figshare": r"(?:10\.6084/m9\.figshare\.(\d+)|figshare\.com/articles/(?:[^\s/]+/)*(\d{6,}))",
    "osf": r"osf\.io/([a-z0-9]{5})\b",
    "huggingface": r"huggingface\.co/((?:spaces/|datasets/)?[\w.-]+/[\w.-]+)",
    "dryad": r"10\.5061/(dryad\.[\w]+)",
    "dataverse": r"10\.7910/(DVN/[\w]+)",
    "codeocean": r"codeocean\.com/capsule/(\d+)",
    "kaggle": r"kaggle\.com/((?:datasets|code)/[\w.-]+/[\w.-]+)",
    "app": r"((?:[\w-]+\.)+(?:streamlit\.app|shinyapps\.io|gradio\.live|vercel\.app|herokuapp\.com)[\w/.-]*)",
    "google": r"((?:drive|docs|colab\.research)\.google\.com/[\w/?=.&-]+)",
}


def get_now() -> str:
    """Return the current UTC time as an ISO string. Reads the clock."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def get_sha256(path: Path) -> str:
    """Return the SHA-256 of a file. Reads the file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def get_clean(text: str) -> str:
    """Return text with characters that cannot be written as UTF-8 (lone surrogates from some PDF extractions)
    replaced. Pure."""
    return text.encode("utf-8", "replace").decode("utf-8")


def get_kind(name: str) -> FileKind:
    """Return the class of a file by its extension. Pure."""
    return KIND_BY_SUFFIX.get(Path(name).suffix.lower(), "other")


def get_papers() -> dict[str, tuple[str, Path]]:
    """Return {paper_key: (record_index, main PDF path)} for the 93 audited papers, from coder 3's sheet. Read-only."""
    from openpyxl import load_workbook
    ws = load_workbook(SCORE_SHEET, read_only=True, data_only=True)["scores"]
    rows = [r for r in ws.iter_rows(values_only=True) if r and r[0]]
    head = [str(h) for h in rows[0]]
    ri, pi = head.index("record_index"), head.index("pdf")
    return {str(r[0]): (str(r[ri]), FULLTEXT.parent.parent / str(r[pi])) for r in rows[1:]}


def get_supplements(record_index: str) -> list[Path]:
    """Return every supplement file on disk for a record, folders expanded, sorted. Read-only."""
    out: list[Path] = []
    for p in sorted(FULLTEXT.glob(f"record_{record_index}_supp*")):
        out += sorted(f for f in p.rglob("*") if f.is_file() and not f.name.startswith(".")) if p.is_dir() else [p]
    return out


LINK_CORRECTIONS = MR_DATA / "link_corrections.json"


def get_corrected_links(paper_key: str, links: list[tuple[str, str]],
                        corrections: dict[str, Any] | None = None) -> tuple[list[tuple[str, str]], dict[str, str]]:
    """Return (links with the paper's recorded corrections applied, {corrected link: identifier as found}).

    A correction is recorded by hand in link_corrections.json as {paper: {"host:found": {"to": "host:right",
    "reason": "..."}}} for a link the PDF text garbles beyond the join rules (two words run together after a URL,
    for example). Reads link_corrections.json unless corrections are given."""
    table = corrections if corrections is not None else (
        json.loads(LINK_CORRECTIONS.read_text()) if LINK_CORRECTIONS.exists() else {})
    mine, out, found_as = table.get(paper_key, {}), set(), {}
    for host, ident in links:
        fix = mine.get(f"{host}:{ident}")
        if fix:
            h, i = fix["to"].split(":", 1)
            out.add((h, i))
            found_as[f"{h}:{i}"] = ident
        else:
            out.add((host, ident))
    return sorted(out), found_as


def get_links(text: str) -> list[tuple[str, str]]:
    """Return sorted unique (host, identifier) pairs of repository and hosted-material links in a text. Pure.

    Line breaks inside links ("https://\\ndoi.org/...") are joined before matching."""
    text = INVISIBLE.sub("", text)
    # a host name broken after its dot: "https://github.\ncom/Owner/repo" becomes "https://github.com/Owner/repo"
    text = re.sub(r"\b(github|gitlab|bitbucket|zenodo|figshare|osf|huggingface)\.[ \t]*\n\s*(com|org|io|co)/", r"\1.\2/",
                  text)
    # a host path broken right after its slash: "https://github.com/\nOwner/repo" becomes "https://github.com/Owner/repo"
    text = re.sub(r"((?:github|gitlab|bitbucket)\.(?:com|org)/|doi\.org/|osf\.io/|zenodo\.org/records?/)\s+", r"\1", text)
    # a repository path broken across a line with no hyphen, where the next line only finishes it and ends the
    # sentence: ".../jmbh/Climat\neActivistCoverage." becomes ".../jmbh/ClimateActivistCoverage."
    text = re.sub(r"((?:github|gitlab|bitbucket)\.(?:com|org)/[\w.-]+/[\w.-]*\w)\n([\w-]*[A-Za-z][\w-]*[.,;)](?:\s|$))",
                  r"\1\2", text)  # the fragment must hold a letter, so a footnote number such as "15." is never joined
    flat = re.sub(r"(https?://)\s+", r"\1", re.sub(r"-\s*\n\s*", "-", text))
    flat = re.sub(r"\s*\n\s*", " ", flat)
    found = set()
    # a GitHub Pages project site, <owner>.github.io/<repo>, is published from the repository <owner>/<repo>
    for m in re.finditer(r"\b([A-Za-z0-9-]+)\.github\.io/([A-Za-z0-9_.-]+)", flat):
        repo = m.group(2).rstrip(".,;)")
        if repo and not repo.lower().endswith((".html", ".htm", ".pdf")):
            found.add(("github", f"{m.group(1)}/{repo}"))
    for host, pat in LINK_PATTERNS.items():
        for m in re.finditer(pat, flat, flags=re.I):
            ident = next(g for g in m.groups() if g).rstrip(".,;)")
            if host == "github" and ident.lower().endswith(".git"):
                ident = ident[:-4]
            found.add((host, ident))
    return sorted(found)


def get_link_context(text: str, ident: str, width: int = 250) -> str:
    """Return the text around the first mention of a link identifier, line breaks flattened. Pure."""
    flat = re.sub(r"\s+", " ", INVISIBLE.sub("", text))
    i = flat.lower().find(ident.lower().split("/")[-1])
    return flat[max(0, i - width): i + width] if i >= 0 else ""


def get_pdf_source(path: Path, kind: str, out: Path, slug: str) -> Source:
    """Return the Source for one PDF and write its per-page text and rendered image pages under out/slug.

    Side effects: writes text files and PNG pages under out/slug."""
    import fitz
    from pypdf import PdfReader
    fitz.TOOLS.mupdf_display_errors(False)  # structure-tree warnings do not affect text or images
    folder = out / slug
    folder.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(path)
    try:
        reader_pages = [p.extract_text() or "" for p in PdfReader(path).pages]
    except Exception as exc:  # a PDF one extractor cannot open is itself a finding
        reader_pages = [""] * doc.page_count
        print(f"pypdf could not read {path.name}: {exc}", file=sys.stderr)
    pages = []
    for i in range(doc.page_count):
        page = doc[i]
        text = str(page.get_text("text"))
        text = get_clean(text)
        (folder / f"page_{i + 1:03d}.pymupdf.txt").write_text(text)
        (folder / f"page_{i + 1:03d}.pypdf.txt").write_text(get_clean(reader_pages[i] if i < len(reader_pages) else ""))
        infos = page.get_image_info()
        drawings = len(page.get_drawings())
        area = page.rect.width * page.rect.height or 1.0
        covered = sum(max(0.0, (b[2] - b[0]) * (b[3] - b[1])) for b in (info["bbox"] for info in infos))
        reasons = [r for r, hit in (("images", bool(infos)), ("drawn shapes", drawings >= RENDER_MIN_DRAWINGS),
                                    ("little text", len(text.strip()) < RENDER_MAX_CHARS)) if hit]
        rendered = ""
        if reasons:
            png = folder / f"page_{i + 1:03d}.png"
            page.get_pixmap(dpi=RENDER_DPI).save(png)
            rendered = str(png.relative_to(out))
        pages.append(PageEntry(page=i + 1, chars_pymupdf=len(text.strip()),
                               chars_pypdf=len((reader_pages[i] if i < len(reader_pages) else "").strip()),
                               images=len(infos), image_area_share=round(min(1.0, covered / area), 3),
                               rendered=rendered, drawings=drawings, render_reason=", ".join(reasons)))
    return Source(kind=kind, name=path.name, path=get_store_path(path), sha256=get_sha256(path),  # type: ignore[arg-type]
                  retrieved=get_now(), pages=pages, folder=slug)


def get_word_source(path: Path, kind: str, out: Path, slug: str) -> Source:
    """Return the Source for one Word file and write its text and embedded images under out/slug.

    Side effects: writes the text and the image files under out/slug."""
    import docx
    folder = out / slug
    folder.mkdir(parents=True, exist_ok=True)
    d = docx.Document(str(path))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        parts += [" | ".join(c.text for c in row.cells) for row in t.rows]
    (folder / "text.txt").write_text(get_clean("\n".join(parts)))
    files = []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.startswith("word/media/"):
                target = folder / "media" / Path(name).name
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(z.read(name))
                files.append(FileEntry(path=f"media/{target.name}", size=target.stat().st_size,
                                       kind=get_kind(name), sha256=get_sha256(target)))
    return Source(kind=kind, name=path.name, path=get_store_path(path), sha256=get_sha256(path),  # type: ignore[arg-type]
                  retrieved=get_now(), detail=f"{len(''.join(parts))} characters of text", files=files, folder=slug)


def get_store_path(path: Path) -> str:
    """Return a supplement's path relative to the fulltext store, or its name when it lies elsewhere. Pure."""
    return str(path.relative_to(FULLTEXT)) if path.is_relative_to(FULLTEXT) else path.name


def get_table_source(path: Path, kind: str, out: Path, slug: str) -> Source:
    """Return the Source for one spreadsheet, CSV or plain-text supplement and write its text under out/slug, cut at
    TABLE_TEXT_CAP characters with the cut stated. Side effect: writes out/slug/text.txt."""
    folder = out / slug
    folder.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".ipynb":  # a notebook: its cells' code and text, not the stored outputs
        nb = json.loads(path.read_text(errors="replace"))
        cells = nb.get("cells", [])
        full = "\n\n".join(f"[cell {i}, {c.get('cell_type', '')}]\n" + "".join(c.get("source", []))
                            for i, c in enumerate(cells, 1))
        what = f"notebook, {len(cells)} cells (stored outputs not shown)"
    elif path.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        parts, rows = [], 0
        for ws in wb.worksheets:
            lines = ["\t".join("" if c is None else str(c) for c in r) for r in ws.iter_rows(values_only=True)]
            rows += len(lines)
            parts.append(f"[sheet {ws.title}: {len(lines)} rows]\n" + "\n".join(lines))
        wb.close()
        full, what = "\n\n".join(parts), f"spreadsheet, {len(parts)} sheets, {rows} rows"
    else:
        full = path.read_text(errors="replace")
        what = f"text file, {full.count(chr(10)) + 1} lines"
    shown = full if len(full) <= TABLE_TEXT_CAP else (
        full[:TABLE_TEXT_CAP] + f"\n[text cut at {TABLE_TEXT_CAP} of {len(full)} characters; the rest not shown]")
    (folder / "text.txt").write_text(get_clean(shown))
    return Source(kind=kind, name=path.name, path=get_store_path(path), sha256=get_sha256(path),  # type: ignore[arg-type]
                  retrieved=get_now(), detail=f"{what}; {len(full)} characters of text", folder=slug)


def get_archive_sources(path: Path, out: Path, slug: str) -> list[Source]:
    """Return a Source for the zip supplement itself (listing its members) and one for each member that is a PDF,
    Word, spreadsheet, text or picture file, each read as such. Side effect: unpacks the archive under out/slug."""
    folder = out / slug / "unpacked"
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as z:
        z.extractall(folder)
    members = [m for m in sorted(folder.rglob("*")) if m.is_file() and not m.name.startswith(".")
               and "__MACOSX" not in m.parts]
    out_sources = [Source(kind="supplement", name=path.name, path=get_store_path(path), sha256=get_sha256(path),
                          retrieved=get_now(), detail=f"zip archive, {len(members)} files: "
                          + ", ".join(m.name for m in members)[:300])]
    for i, m in enumerate(members, 1):
        kind, sub = get_kind(m.name), f"{slug}_{i:02d}"
        if kind == "pdf":
            out_sources.append(get_pdf_source(m, "supplement", out, sub))
        elif kind == "word":
            out_sources.append(get_word_source(m, "supplement", out, sub))
        elif kind in ("table", "text"):
            out_sources.append(get_table_source(m, "supplement", out, sub))
        elif kind == "image":
            out_sources.append(get_image_source(m, "supplement", out, sub))
    return out_sources


def get_image_source(path: Path, kind: str, out: Path, slug: str) -> Source:
    """Return the Source for one picture supplement, copied to out/slug so the readers are shown it. Side effect:
    copies the file."""
    folder = out / slug
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, folder / path.name)
    entry = FileEntry(path=path.name, size=path.stat().st_size, kind="image", sha256=get_sha256(path))
    return Source(kind=kind, name=path.name, path=get_store_path(path), sha256=entry.sha256,  # type: ignore[arg-type]
                  retrieved=get_now(), detail=f"picture file, {entry.size} bytes", files=[entry], folder=slug)


def get_file_listing(folder: Path) -> list[FileEntry]:
    """Return the files under a folder with size, kind and checksum, sorted. Reads the files."""
    return [FileEntry(path=str(f.relative_to(folder)), size=f.stat().st_size, kind=get_kind(f.name),
                      sha256=get_sha256(f))
            for f in sorted(folder.rglob("*")) if f.is_file() and ".git" not in f.parts and f.name != "snapshot.json"]


def set_unpacked(folder: Path) -> None:
    """Unpack every zip archive under folder next to itself. Side effect: writes the unpacked files."""
    for z in sorted(folder.rglob("*.zip")):
        with zipfile.ZipFile(z) as zf:
            zf.extractall(z.parent / f"{z.stem}__unpacked")


def set_extracted(folder: Path) -> None:
    """Write the text of every Word and PDF file under folder to a sidecar <name>.extracted.txt, so the packet can
    show it. Side effect: writes the sidecar files."""
    import docx
    import fitz
    fitz.TOOLS.mupdf_display_errors(False)
    for f in sorted(folder.rglob("*")):
        kind = get_kind(f.name)
        if not f.is_file() or kind not in ("word", "pdf") or f.name.startswith("~$"):
            continue
        try:
            if kind == "word":
                d = docx.Document(str(f))
                text = "\n".join([p.text for p in d.paragraphs] +
                                 [" | ".join(c.text for c in row.cells) for t in d.tables for row in t.rows])
            else:
                doc = fitz.open(f)
                text = "\n".join(f"[page {i + 1}]\n" + str(doc[i].get_text("text")) for i in range(doc.page_count))
        except Exception as exc:  # a file that will not open is recorded, not raised
            text = f"[text could not be extracted: {type(exc).__name__}]"
        f.with_name(f.name + ".extracted.txt").write_text(text)


def get_osf_files(node: str, url: str = "", prefix: str = "", depth: int = 0) -> list[tuple[str, int, str]]:
    """Return (path, size, download link) for every file in an OSF project's storage, folders followed up to five
    levels deep. Calls the OSF public API."""
    import requests
    out: list[tuple[str, int, str]] = []
    url = url or f"https://api.osf.io/v2/nodes/{node}/files/osfstorage/"
    while url and depth <= 5:
        data = requests.get(url, timeout=60).json()
        if "data" not in data:
            raise RuntimeError(f"OSF API: {str(data)[:200]}")
        for item in data["data"]:
            a = item["attributes"]
            if a["kind"] == "folder":
                sub = item["relationships"]["files"]["links"]["related"]["href"]
                out += get_osf_files(node, sub, f"{prefix}{a['name']}/", depth + 1)
            else:
                out.append((f"{prefix}{a['name']}", int(a.get("size") or 0), item["links"]["download"]))
        url = data.get("links", {}).get("next") or ""
    return out


def get_api_files(host: str, ident: str) -> list[tuple[str, int, str]]:
    """Return (name, size, download link) for the files of a Zenodo, Figshare or OSF record. Calls the public API.
    An OSF identifier is tried as a project, then as a registration."""
    import requests
    if host == "osf":
        try:
            return get_osf_files(ident)
        except RuntimeError:
            return get_osf_files(ident, f"https://api.osf.io/v2/registrations/{ident}/files/osfstorage/")
    if host == "zenodo":
        data = requests.get(f"https://zenodo.org/api/records/{ident}", timeout=60).json()
        return [(f["key"], int(f["size"]), f["links"]["self"]) for f in data.get("files", [])]
    data = requests.get(f"https://api.figshare.com/v2/articles/{ident}", timeout=60).json()
    return [(f["name"], int(f["size"]), f["download_url"]) for f in data.get("files", [])]


def get_hf_files(ident: str) -> list[tuple[str, int, str]]:
    """Return (path, size, download link) for every file of a Hugging Face model, dataset or space ("datasets/<owner>/
    <name>", "spaces/<owner>/<name>" or "<owner>/<name>"). Calls the public Hugging Face API; raises when the
    repository is not found."""
    import requests
    kind, repo = ("datasets", ident[9:]) if ident.startswith("datasets/") else (
        ("spaces", ident[7:]) if ident.startswith("spaces/") else ("models", ident))
    r = requests.get(f"https://huggingface.co/api/{kind}/{repo}", params={"blobs": "true"}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"Hugging Face API {r.status_code} for {kind}/{repo}")
    base = "https://huggingface.co/" + ("" if kind == "models" else f"{kind}/") + repo + "/resolve/main/"
    return [(s["rfilename"], int(s.get("size") or 0), base + s["rfilename"]) for s in r.json().get("siblings", [])]


def get_repository_source(host: str, ident: str, out: Path, refresh: bool = False) -> Source:
    """Return the Source for one linked repository, saving a snapshot when the host allows it.

    Side effects: may clone or download into out/repos/<host>__<ident> and write snapshot.json there."""
    import requests
    folder = out / "repos" / f"{host}__{ident.replace('/', '__')}"
    meta = folder / "snapshot.json"
    if meta.exists() and not refresh:
        return Source.model_validate_json(meta.read_text())
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    src = Source(kind="repository", name=f"{host}:{ident}", url=ident, path=str(folder.relative_to(out)),
                 retrieved=get_now())
    try:
        if host == "github":
            url = f"https://github.com/{ident}"
            done = subprocess.run(["git", "clone", "--depth", "1", "--quiet", url, str(folder / "tree")],
                                  capture_output=True, text=True, timeout=600)
            if done.returncode != 0:
                src.status = f"clone failed: {done.stderr.strip()[:200]}"
            else:
                commit = subprocess.run(["git", "-C", str(folder / "tree"), "rev-parse", "HEAD"], capture_output=True,
                                        text=True).stdout.strip()
                shutil.rmtree(folder / "tree" / ".git", ignore_errors=True)
                set_extracted(folder)
                src.detail = f"commit {commit}"
        elif host in ("zenodo", "figshare", "osf", "huggingface"):
            files = get_hf_files(ident) if host == "huggingface" else get_api_files(host, ident)
            skipped = []
            for name, size, link in files:
                if size > MAX_DOWNLOAD:
                    skipped.append(f"{name} ({size} bytes)")
                    continue
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(requests.get(link, timeout=600).content)
            set_unpacked(folder)
            set_extracted(folder)
            src.detail = f"{len(files)} files in the record" + (f"; not downloaded: {', '.join(skipped)}" if skipped else "")
        else:
            url = ident if ident.startswith("http") else STATUS_URL.get(host, "https://{}").format(ident)
            r = requests.get(url, timeout=30, allow_redirects=True, stream=True)
            src.status = f"HTTP {r.status_code}"
            src.detail = f"final address {r.url}; content type {r.headers.get('content-type', '')}"
            r.close()
    except Exception as exc:  # an unreachable source is a finding (mechanism M4), recorded, not raised
        src.status = f"error: {type(exc).__name__}: {str(exc)[:200]}"
    src.files = get_file_listing(folder)
    src.sha256 = hashlib.sha256(json.dumps([f.model_dump() for f in src.files]).encode()).hexdigest()
    meta.write_text(src.model_dump_json(indent=1))
    return src


def set_bundle(paper_key: str, refresh: bool = False) -> Manifest:
    """Build and save the bundle of one paper; return its manifest.

    Side effects: writes data/machine_readable/bundles/<paper_key>/ and may fetch linked repositories."""
    record, pdf = get_papers()[paper_key]
    out = BUNDLES / paper_key
    out.mkdir(parents=True, exist_ok=True)
    sources = [get_pdf_source(pdf, "main", out, "main")]
    for i, f in enumerate(get_supplements(record), 1):
        slug = f"supplement_{i:02d}"
        kind = get_kind(f.name)
        if kind == "pdf":
            sources.append(get_pdf_source(f, "supplement", out, slug))
        elif kind == "word":
            sources.append(get_word_source(f, "supplement", out, slug))
        elif kind in ("table", "text"):
            sources.append(get_table_source(f, "supplement", out, slug))
        elif kind == "image":
            sources.append(get_image_source(f, "supplement", out, slug))
        elif kind == "archive" and f.suffix.lower() == ".zip":
            sources += get_archive_sources(f, out, slug)
        else:
            sources.append(Source(kind="supplement", name=f.name, path=str(f.relative_to(FULLTEXT)),
                                  sha256=get_sha256(f), retrieved=get_now(),
                                  detail=f"{kind} file, {f.stat().st_size} bytes"))
    text = "\n".join(p.read_text() for p in sorted(out.glob("*/page_*.pymupdf.txt")))
    text += "\n".join(p.read_text() for p in sorted(out.glob("supplement_*/text.txt")))
    links, corrected = get_corrected_links(paper_key, get_links(text))
    for host, ident in links:
        sources.append(get_repository_source(host, ident, out, refresh) if host in SNAPSHOT_HOSTS or host in
                       ("gitlab", "bitbucket", "osf", "huggingface", "dryad", "dataverse", "codeocean", "kaggle",
                        "app", "google") else Source(kind="repository", name=f"{host}:{ident}", status="not checked"))
    manifest = Manifest(paper_key=paper_key, record_index=record, sources=sources,
                        links_found=[f"{h}:{i}" for h, i in links],
                        link_context={f"{h}:{i}": get_link_context(text, corrected.get(f"{h}:{i}", i)) for h, i in links},
                        link_corrections=corrected)
    (out / "manifest.json").write_text(manifest.model_dump_json(indent=1))
    return manifest


def main() -> None:
    """Build the bundles of the papers named on the command line. Side effects: as set_bundle."""
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    failed = []
    for key in args:
        try:
            m = set_bundle(key, refresh="--refresh" in sys.argv)
        except Exception as exc:  # one paper's failure is reported and the rest continue; the exit code shows it
            failed.append(key)
            print(f"{key}: FAILED {type(exc).__name__}: {str(exc)[:200]}")
            continue
        pages = [p for s in m.sources if s.kind != "repository" for p in s.pages]
        print(f"{key}: {len(m.sources)} sources; {len(pages)} PDF pages, {sum(1 for p in pages if p.images)} with "
              f"images; links: {', '.join(m.links_found) or 'none'}")
        for s in m.sources:
            if s.kind == "repository":
                kinds: dict[str, int] = {}
                for f in s.files:
                    kinds[f.kind] = kinds.get(f.kind, 0) + 1
                print(f"   {s.name}: {s.status}; {s.detail}; files by kind {kinds}")
    if failed:
        print(f"failed: {' '.join(failed)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
