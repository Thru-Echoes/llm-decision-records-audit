"""Which chapter papers have supplementary material, which of it is on file, and copies of supplements found elsewhere.

For each of the 92 chapter papers:
- the supplement files on file in lit_review/papers/fulltext (bundle.get_supplements, which reads record_<n>_supp*);
- the supplement items the main text cites (S1 Table, Fig. S2, Text S3, ...: get_cited_items), and which of them
  appear in the text of the files on file (get_items_found), so a partial set shows;
- for papers whose main text mentions supplementary material but have no file, or whose mention is not a
  supplement, the hand-reviewed status in data/machine_readable/supplement_status.json, each with the paper's own
  sentence and where the material can be had.
Statuses: on file; on file, possibly incomplete; cited, not on file; linked folder or site, not retrieved; none at
the publisher (checked by hand); appendix inside the PDF; not a supplement; none cited. Supplement files are read as
text when they are PDF, Word, spreadsheet or CSV; pictures are counted (n_image_files) and not read.

set_copy copies a supplement found elsewhere on the machine into fulltext as record_<n>_supp_info<ext>, never over an
existing file, and records the source, the checksum and the evidence in data/machine_readable/supplement_copies.json.

Exports: STATUS_FILE, COPIES_FILE, IMAGE_SUFFIXES, get_cited_items, get_items_found, get_file_text, get_inventory,
set_copy, set_copy_folder, set_inventory.
Side effects: set_copy writes one file into fulltext and updates supplement_copies.json; set_inventory writes
supplements_inventory.csv and SUPPLEMENTS.md in data/machine_readable.
Run: python -m chapter1.machine_readable.supplements
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chapter1.machine_readable.bundle import get_papers, get_supplements
from chapter1.paths import EXCLUDED, FULLTEXT, MR_DATA, PACKAGE

STATUS_FILE = MR_DATA / "supplement_status.json"
COPIES_FILE = MR_DATA / "supplement_copies.json"
ITEM = re.compile(r"\bS\d+ (?:Fig|File|Table|Appendix|Text|Data)\b|\b(?:Table|Fig\.|Figure|Text|Note|Data|File|Algorithm)"
                  r" S\d+\b")


def get_cited_items(text: str) -> list[str]:
    """Return the distinct supplement items a main text cites, such as 'S1 Table' or 'Fig. S2', sorted. Pure."""
    return sorted(set(ITEM.findall(re.sub(r"\s+", " ", text))))


def get_items_found(items: list[str], supplement_text: str) -> list[str]:
    """Return the cited items whose label appears in the supplement text, in either word order ('S1 Table' or
    'Table S1'; Fig., Figure and Fig count as one kind). Pure."""
    text = re.sub(r"\s+", " ", supplement_text)
    out = []
    for it in items:
        n = re.search(r"S(\d+)", it)
        if not n:
            continue
        kind = re.sub(r"S\d+|\s|\.", "", it).replace("Figure", "Fig")
        if re.search(rf"S{n.group(1)}\s*{kind}|{kind}\w*\.?\s*S{n.group(1)}\b", text, re.I):
            out.append(it)
    return out


IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".bmp")


def get_file_text(path: Path) -> str:
    """Return the text of a PDF, Word (paragraphs and tables), spreadsheet (every cell) or CSV/TXT file, or '' for other
    formats such as pictures and video. Reads the file."""
    if path.suffix.lower() == ".pdf":
        import fitz
        with fitz.open(path) as doc:
            return "".join(str(p.get_text()) for p in doc)
    if path.suffix.lower() == ".docx":
        import docx
        d = docx.Document(str(path))
        rows = [" ".join(c.text for c in r.cells) for t in d.tables for r in t.rows]
        return "\n".join([p.text for p in d.paragraphs] + rows)
    if path.suffix.lower() == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        out = [ws.title + "\n" + "\n".join(" ".join(str(c) for c in row if c is not None)
                                            for row in ws.iter_rows(values_only=True)) for ws in wb.worksheets]
        wb.close()
        return "\n".join(out)
    if path.suffix.lower() in (".csv", ".txt", ".md", ".json"):
        return path.read_text(errors="replace")
    return ""


def get_inventory() -> list[dict[str, Any]]:
    """Return one row per chapter paper: files on file, cited items, items found in the files, the status and where
    to get missing material. Reads the paper list, the PDFs, the supplement files and supplement_status.json."""
    status = {k: v for k, v in json.loads(STATUS_FILE.read_text()).items() if not k.startswith("_")}
    rows = []
    for key, (rec, pdf) in sorted(get_papers().items()):
        if key in EXCLUDED:
            continue
        files = get_supplements(rec)
        cited = get_cited_items(get_file_text(pdf))
        found = get_items_found(cited, " ".join(get_file_text(f) for f in files)) if files else []
        missing = [c for c in cited if c not in found] if files else cited
        if files:
            st = "on file, possibly incomplete" if missing else "on file"
            note = f"cited items not found in the files: {', '.join(missing)}" if missing else ""
            get_from = ""
        elif key in status:
            st, note, get_from = status[key]["status"], status[key]["evidence"], status[key]["get_from"]
        else:
            st, note, get_from = ("none cited", "", "") if not cited else ("cited, not on file", "", "")
        rows.append({"paper": key, "record_index": rec, "status": st, "files": " ".join(f.name for f in files),
                     "n_files": len(files), "n_image_files": sum(f.suffix.lower() in IMAGE_SUFFIXES for f in files),
                     "cited_items": len(cited), "items_found": len(found),
                     "get_from": get_from, "note": note})
    return rows


def set_copy(record_index: str, source: Path, evidence: str, fulltext: Path = FULLTEXT,
             log: Path = COPIES_FILE) -> Path:
    """Copy a verified supplement into fulltext as record_<n>_supp_info<ext> and record it. Side effects: writes one
    file (never over an existing one) and updates the copies log. Returns the new path."""
    target = fulltext / f"record_{record_index}_supp_info{source.suffix.lower()}"
    if target.exists():
        raise FileExistsError(f"{target.name} already exists; not overwritten")
    shutil.copy2(source, target)
    entries = json.loads(log.read_text()) if log.exists() else []
    entries.append({"record_index": record_index, "to": target.name, "from": str(source).replace(str(Path.home()), "~"),
                    "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "evidence": evidence,
                    "copied_utc": datetime.now(UTC).isoformat(timespec="seconds")})
    log.write_text(json.dumps(entries, indent=1))
    return target


def set_copy_folder(record_index: str, sources: list[Path], evidence: str, fulltext: Path = FULLTEXT,
                    log: Path = COPIES_FILE) -> Path:
    """Copy several verified supplement files into fulltext/record_<n>_supp_info/ under their own names and record
    them. Side effects: creates the folder (never over an existing one), copies the files, updates the copies log.
    Returns the folder."""
    target = fulltext / f"record_{record_index}_supp_info"
    if target.exists():
        raise FileExistsError(f"{target.name} already exists; not overwritten")
    target.mkdir()
    entries = json.loads(log.read_text()) if log.exists() else []
    for src in sources:
        shutil.copy2(src, target / src.name)
        entries.append({"record_index": record_index, "to": f"{target.name}/{src.name}", "from": src.name,
                        "sha256": hashlib.sha256((target / src.name).read_bytes()).hexdigest(), "evidence": evidence,
                        "copied_utc": datetime.now(UTC).isoformat(timespec="seconds")})
    log.write_text(json.dumps(entries, indent=1))
    return target


def set_inventory(out: Path = MR_DATA) -> list[dict[str, Any]]:
    """Write supplements_inventory.csv and SUPPLEMENTS.md and return the rows. Side effect: writes two files."""
    import csv
    from collections import Counter

    rows = get_inventory()
    with (out / "supplements_inventory.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    counts = Counter(r["status"] for r in rows)
    lines = ["# Supplementary material of the 92 chapter papers", "",
             f"Built by `{Path(__file__).relative_to(PACKAGE)}`; one row per paper in `supplements_inventory.csv`. "
             "Hand-reviewed statuses with each paper's own sentence: `supplement_status.json`. Copies made from "
             "elsewhere on the machine: `supplement_copies.json`.", "", "| Status | Papers |", "|---|---|"]
    lines += [f"| {s} | {n} |" for s, n in counts.most_common()]
    for st in ("cited, not on file", "linked folder, not retrieved", "linked site, not retrieved",
               "none at the publisher", "on file, possibly incomplete"):
        sel = [r for r in rows if r["status"] == st]
        if sel:
            lines += ["", f"## {st}", ""] + [f"- **{r['paper']}** (record {r['record_index']}): "
                                              f"{r['get_from'] or r['note']}" for r in sel]
    (out / "SUPPLEMENTS.md").write_text("\n".join(lines) + "\n")
    return rows


if __name__ == "__main__":
    inv = set_inventory()
    print(f"{len(inv)} papers; written to {MR_DATA / 'SUPPLEMENTS.md'}")
