"""The human check of the machine-readability measure: a seeded sample of the narrow positives and a workbook to check
them in. No model calls.

The narrow measure counts a paper when some part of its AI-use record (prompt, output, code, settings) that has
content to read has its fullest version inside an image (M1) or in text that does not extract intact (M2). The check
asks, for each such part of each sampled paper:
1. is it only a picture or broken text (the text cannot be copied cleanly);
2. what it shows: the study's own prompts, outputs, code or settings (what this study actually used or got), an
   illustrative example, or not AI material;
3. when it is the study's own: whether the same thing is also given as normal text elsewhere (the main text, an
   appendix, a supplement or the code repository), in which case software can read it there and it is not blocked.

get_sample draws the papers with a fixed seed from the counted readings; get_rows turns each blocked part into a row
with the files and the places in them to look (from the settled review's items), and the text versions the reader
found for the same part (places to check for a text copy); set_workbook writes the checklist as a one-sheet xlsx
file with a description row, dropdowns that name each row's part, and a formula for each part's outcome. main carries
over answers already typed into the workbook and answers the investigator recorded separately (prefill_<date>.json, each with
its source), so a rebuild never loses them.

Exports: SEED, K, READER_CALL, PART_WORDS, ANSWER_HEADS, ANSWERS, get_population, get_sample, get_file_for,
get_supplement_note, get_rows, get_options, get_existing_answers, set_workbook, get_answers, set_answers, main.
Side effects: set_workbook writes the workbook; main also writes the sample record (json); set_answers writes
answers.csv from a completed workbook.
Run: python -m chapter1.machine_readable.human_check            (build the workbook)
     python -m chapter1.machine_readable.human_check --record    (record the answers of the completed workbook)
"""

from __future__ import annotations

import csv
import json
import random
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chapter1.machine_readable.bundle import get_papers, get_supplements
from chapter1.machine_readable.results import MR_OUT, get_sources
from chapter1.paths import MR_DATA

SEED = 20261116
K = 8
OUT = MR_DATA / "human_check"
FULLTEXT_LABEL = "manuscript/lit_review/papers/fulltext/"
MECH_LABEL = {"M1": "M1: inside an image", "M2": "M2: text that does not extract intact"}
READER_CALL = {"example_only": "an illustrative example", "partial": "the study's own, part of it",
               "likely_complete": "the study's own, likely all of it"}
PART_WORDS = {"prompt": ("the prompts this study used", "an illustrative example prompt", "a prompt"),
              "output": ("outputs the model produced in this study", "an illustrative example output",
                         "a model output"),
              "code": ("the code this study used to run the AI step", "an illustrative code example", "code"),
              "settings": ("the model settings this study used", "illustrative example settings", "model settings")}
ANSWER_HEADS = ["Only a picture or broken text?", "What does it show?",
                "Is the same thing also given as normal text somewhere else?", "Where that text copy is", "Notes"]


def get_population(mr_papers: Path = MR_OUT / "mr_papers.csv") -> list[str]:
    """Return the sorted papers on the narrow measure from the machine-readability results. Reads the csv."""
    with mr_papers.open() as fh:
        return sorted(r["paper"] for r in csv.DictReader(fh) if r["narrow"] == "True")


def get_sample(population: list[str], k: int = K, seed: int = SEED, keep: list[str] | None = None) -> list[str]:
    """Return k papers, sorted: those of keep still in the population, then papers drawn with the seed from the rest of
    the sorted population to make up k. With no keep this is a plain seeded draw. Keeping an earlier sample means a
    paper that leaves the population is replaced while the papers already being checked stay. Pure."""
    kept = sorted(set(keep or []) & set(population))[:k]
    rest = sorted(set(population) - set(kept))
    return sorted(kept + random.Random(seed).sample(rest, min(k - len(kept), len(rest))))


def get_file_for(where: str, record: str, supplements: list[Path]) -> tuple[str, str, str]:
    """Return (file name, folder, place in the file) for a review item's 'where' text. Main-text places map to
    record_<n>.pdf; a supplement named in the text maps to that file (inside its folder when it has one); a repository
    maps to its web address. Pure."""
    w = where.strip()
    if w.lower().startswith("main"):
        return f"record_{record}.pdf", FULLTEXT_LABEL, re.sub(r"^main,?\s*", "", w, flags=re.I) or w
    m = re.match(r"repository (\w+):(\S+)(?: file (.+))?", w)
    if m:
        host, ident, path = m.groups()
        url = {"github": f"https://github.com/{ident}", "huggingface": f"https://huggingface.co/{ident}",
               "zenodo": f"https://zenodo.org/records/{ident}"}.get(host, f"{host}:{ident}")
        return (path or "(repository)").replace("tree/", "", 1), url, "file shown"
    for f in supplements:
        if f.name in w:
            folder = FULLTEXT_LABEL + (f"{f.parent.name}/" if f.parent.name.startswith("record_") else "")
            place = w.split(f.name, 1)[1].strip(" ,") or "whole file"
            return f.name, folder, place
    return "(see place)", FULLTEXT_LABEL, w


def get_supplement_note(row: dict[str, str] | None) -> str:
    """Return a short note on a paper's supplementary material from its supplement-inventory row. Pure."""
    if not row:
        return ""
    st = row["status"]
    if st.startswith("on file"):
        return f"on file: {row['files'][:120]}" + (f" ({row['note']})" if row["note"] else "")
    if st == "cited, not on file":
        return f"NOT YET ON FILE: {row['get_from']}. Check 3 is not final until it is added."
    return st


def get_rows(sample: list[str]) -> list[dict[str, Any]]:
    """Return one checklist row per blocked part (M1 or M2) of each sampled paper, with the places to look and the
    text versions to compare. Reads the settled reviews, the results and the paper list."""
    with (MR_OUT / "mr_papers.csv").open() as fh:
        mr = {r["paper"]: r for r in csv.DictReader(fh)}
    src = {s.paper: s for s in get_sources() if s.counted}
    papers = get_papers()
    with (MR_DATA / "supplements_inventory.csv").open() as fh:
        supp_status = {r["paper"]: r for r in csv.DictReader(fh)}
    rows = []
    for key in sample:
        record = papers[key][0]
        supp = get_supplements(record)
        settled = json.loads(Path(src[key].review_path).read_text())["settled"]
        verdicts = {v["part"]: v for v in settled["parts"]}
        for part in ("prompt", "output", "code", "settings"):
            mech = mr[key][f"{part}_mechanism"]
            if mech not in MECH_LABEL:
                continue
            look, compare = [], []
            for it in settled["items"]:
                if it["part"] != part or not it["own_material"]:
                    continue
                name, folder, place = get_file_for(it["where"], record, supp)
                line = f"{name} | {place}" if folder.startswith(FULLTEXT_LABEL) else f"{folder} : {name}"
                if it["form"] in ("image", "text_not_extractable"):
                    look.append((line, folder, it["evidence_note"]))
                elif it["form"] == "text":
                    compare.append(line)
            rows.append({
                "paper": key, "record": record, "read_by": "Claude" if src[key].pipeline == "claude" else "gpt-6.1-terra",
                "part": part, "mechanism": MECH_LABEL[mech], "files": "\n".join(sorted({x[0].split(" | ")[0] for x in look})),
                "folder": "\n".join(sorted({x[1] for x in look})), "where": "\n".join(x[0] for x in look),
                "reader_saw": " / ".join(x[2] for x in look)[:900], "reader_verdict": verdicts[part]["reason"],
                "reader_call": READER_CALL.get(verdicts[part]["coverage"], verdicts[part]["coverage"]),
                "compare_text": "\n".join(compare) or "none found by the reader",
                "supplement": get_supplement_note(supp_status.get(key))})
    return rows


def get_options(part: str) -> list[str]:
    """Return the three answer options of 'What does it show?' for a part, each naming the part. Pure."""
    own, example, thing = PART_WORDS[part]
    opts = [f"Own: {own}", f"Example: {example} (not one this study used)", f"Not AI material: not {thing} at all"]
    assert not any("," in o for o in opts), "Excel list options cannot hold commas"
    return opts


def get_existing_answers(path: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """Return the answers already typed into a workbook, keyed by (paper, part), for the answer columns of this
    layout. Reads the file; an absent file or another layout gives no answers."""
    if not path.exists():
        return {}
    from openpyxl import load_workbook
    ws = load_workbook(path).active
    if ws is None:
        return {}
    head = [c.value for c in ws[1]]
    if not all(h in head for h in ANSWER_HEADS):
        return {}
    out = {}
    for row in ws.iter_rows(min_row=3, values_only=True):
        if row[0]:
            vals = {h: row[head.index(h)] for h in ANSWER_HEADS if row[head.index(h)] not in (None, "")}
            if vals:
                out[(str(row[0]), str(row[3]))] = vals
    return out


def set_workbook(rows: list[dict[str, Any]], path: Path,
                 answers: dict[tuple[str, str], dict[str, Any]] | None = None) -> Path:
    """Write the checklist workbook: one sheet; row 1 the column names, row 2 a plain description of each column;
    then one row per blocked part with dropdowns in the yellow answer cells and an outcome formula. Answers already
    given (by paper and part) are written back in. Side effect: writes the xlsx file. Returns the path."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    font, bold = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)
    note_font = Font(name="Arial", size=9, italic=True, color="595959")
    head_fill, desc_fill = PatternFill("solid", fgColor="DCE6F1"), PatternFill("solid", fgColor="F2F2F2")
    fill_in = PatternFill("solid", fgColor="FFFF00")
    thin = Side(style="thin", color="BFBFBF")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(wrap_text=True, vertical="top")
    answers = answers or {}
    cols = [
        ("Paper", "paper", 9, "The paper's key."),
        ("Record", "record", 8, "The file number: the paper is record_<number>.pdf."),
        ("Read by", "read_by", 12, "The model pipeline that read the paper."),
        ("Part", "part", 9, "Which part of the AI-use record this row is about: the prompts, the model's outputs, the "
                            "code that runs the AI step, or the model settings."),
        ("How the reader says it is blocked", "mechanism", 20,
         "M1: only inside a picture (a figure or screenshot). M2: given as text, but the text copies out broken."),
        ("File(s)", "files", 26, "The file(s) to open."),
        ("Folder or web address", "folder", 32, "Where the file is: a folder of the study's files, or "
                                                "the web address of a code repository."),
        ("Where to look (file | place)", "where", 44, "The pages, figures or files where the reader found this part."),
        ("What the reader saw there", "reader_saw", 58, "The reader's description of what is in the picture."),
        ("Reader's call", "reader_call", 18, "Whether the reader took it as the study's own (part or all of it) or "
                                             "as an illustrative example."),
        ("Places to check for a text copy (file | place)", "compare_text", 40,
         "Where the reader found text about this part. Look there for a normal-text copy of what the picture shows."),
        ("Supplement", "supplement", 28, "The paper's supplementary files, which are also places to look."),
    ]
    descs = [
        "Yes: you cannot select and copy the text in a PDF viewer, or the copied text comes out garbled. No: the "
        "text can be copied cleanly.",
        "Own: the study's own prompts, outputs, code or settings, meaning the ones this study actually used or got "
        "(the option names the part). Example: an illustrative example of what one could type or get, not what this "
        "study used. Not AI material: something else, such as a diagram or a results chart.",
        "Answer only when the answer before is Own. A picture does not count as blocked if the paper also gives the "
        "same thing as normal text you can copy somewhere else (in the main text, an appendix, a supplement or the "
        "code repository), because software can read that copy. Yes: such a text copy exists. No: the picture is "
        "the only place it appears.",
        "Only if Yes before: where that text copy is (file and page, or repository file).",
        "Anything else worth recording.",
    ]
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Checklist"
    first = len(cols) + 1
    heads = [c[0] for c in cols] + ANSWER_HEADS + ["Outcome"]
    all_descs = [c[3] for c in cols] + descs + [
        "Filled by formula. Blocked, confirmed: counts in the main measure. Not blocked: the text can be read. "
        "Example only: counts only in a secondary count of examples. Drop: not AI material."]
    widths = [c[2] for c in cols] + [16, 34, 18, 28, 30, 26]
    for j, (h, d, w) in enumerate(zip(heads, all_descs, widths), 1):
        c = ws.cell(row=1, column=j, value=h)
        c.font, c.fill, c.alignment, c.border = bold, head_fill, wrap, box
        e = ws.cell(row=2, column=j, value=d)
        e.font, e.fill, e.alignment, e.border = note_font, desc_fill, wrap, box
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[2].height = 120
    yes_no = DataValidation(type="list", formula1='"Yes,No,Unsure"', allow_blank=True)
    ws.add_data_validation(yes_no)
    q1, q2, q3 = (get_column_letter(first + k) for k in range(3))
    for i, r in enumerate(rows, 3):
        for j, (_, key, _, _) in enumerate(cols, 1):
            c = ws.cell(row=i, column=j, value=r[key])
            c.font, c.alignment, c.border = font, wrap, box
        given = answers.get((r["paper"], r["part"]), {})
        for k, h in enumerate(ANSWER_HEADS):
            c = ws.cell(row=i, column=first + k, value=given.get(h))
            c.fill, c.font, c.alignment, c.border = fill_in, font, wrap, box
        yes_no.add(f"{q1}{i}")
        yes_no.add(f"{q3}{i}")
        shows = DataValidation(type="list", formula1='"' + ",".join(get_options(r["part"])) + '"', allow_blank=True)
        ws.add_data_validation(shows)
        shows.add(f"{q2}{i}")
        out = ws.cell(row=i, column=first + len(ANSWER_HEADS), value=(
            f'=IF({q1}{i}="No","Not blocked: the text can be read",'
            f'IF(LEFT({q2}{i},3)="Exa","Example only: secondary count",'
            f'IF(LEFT({q2}{i},3)="Not","Drop: not AI material",'
            f'IF(AND({q1}{i}="Yes",LEFT({q2}{i},3)="Own",{q3}{i}="No"),"Blocked, confirmed",'
            f'IF(AND(LEFT({q2}{i},3)="Own",{q3}{i}="Yes"),"Not blocked: a text version exists","To check")))))'))
        out.font, out.alignment, out.border = font, wrap, box
    ws.freeze_panes = "B3"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(heads))}{len(rows) + 2}"
    wb.calculation.fullCalcOnLoad = True  # the outcome formulas are computed when the file is opened
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


ANSWERS = OUT / "answers.csv"
ROLE_OF = {"Own": "own", "Exa": "example", "Not": "not_ai"}


def get_answers(book: Path) -> list[dict[str, str]]:
    """Return the answers in a completed checklist, one per row: paper, part, whether it is only a picture or broken
    text, the role of what it shows (own, example, not_ai), whether a text copy exists and where, the notes, and the
    reader's call. Reads the workbook (cached values, so a copy exported from Numbers or saved by Excel works)."""
    from openpyxl import load_workbook
    ws = load_workbook(book, data_only=True).active
    if ws is None:
        return []
    head = [c.value for c in ws[1]]
    col = {h: head.index(h) for h in head if h}
    out = []
    for row in ws.iter_rows(min_row=3, values_only=True):
        if not row[0]:
            continue
        shows = str(row[col["What does it show?"]] or "")
        out.append({"paper": str(row[col["Paper"]]), "part": str(row[col["Part"]]),
                    "picture_only": str(row[col["Only a picture or broken text?"]] or ""),
                    "shows": shows, "role": ROLE_OF.get(shows[:3], ""),
                    "text_copy": str(row[col["Is the same thing also given as normal text somewhere else?"]] or ""),
                    "text_copy_at": str(row[col["Where that text copy is"]] or ""),
                    "notes": str(row[col["Notes"]] or ""), "reader_call": str(row[col["Reader's call"]] or "")})
    return out


def set_answers(book: Path, out: Path = ANSWERS, checker: str = "investigator") -> list[dict[str, str]]:
    """Record the answers of a completed checklist as answers.csv, with the checker, the source file and its
    checksum. Side effect: writes the csv (replacing an earlier answers.csv only with the same rows or more).
    Returns the rows."""
    import hashlib
    rows = get_answers(book)
    sha = hashlib.sha256(book.read_bytes()).hexdigest()
    for r in rows:
        r.update({"checker": checker, "source_file": book.name, "source_sha256": sha})
    if out.exists():
        with out.open() as fh:
            if len(list(csv.DictReader(fh))) > len(rows):
                raise RuntimeError(f"{out} holds more answers than {book.name}; not replaced")
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rows


def main() -> Path:
    """Draw the sample, write the workbook and the sample record. Side effects: writes two files in OUT."""
    population = get_population()
    day = datetime.now(UTC).date().isoformat()
    OUT.mkdir(parents=True, exist_ok=True)
    record = OUT / f"sample_{day}.json"
    earlier = json.loads(record.read_text()) if record.exists() else {}
    keep = earlier.get("sample")
    sample = get_sample(population, keep=keep)
    history = earlier.get("history", [])
    if keep and sample != sorted(keep):
        history.append({"dropped": sorted(set(keep) - set(sample)), "added": sorted(set(sample) - set(keep)),
                        "reason": "the dropped papers left the narrow measure after their reading was refreshed",
                        "at_utc": datetime.now(UTC).isoformat(timespec="seconds")})
    rows = get_rows(sample)
    record.write_text(json.dumps({
        "seed": SEED, "k": K, "population": population, "population_size": len(population), "sample": sample,
        "method": "keep the earlier sample's papers still in the population; fill to k with "
                  "random.Random(seed).sample(sorted(rest of population), k - kept); sorted",
        "history": history, "rows": len(rows),
        "source": "results_v4_machine_readability/mr_papers.csv, narrow == True"}, indent=1))
    book = OUT / f"human_check_{day}.xlsx"
    answers = get_existing_answers(book)
    prefill = OUT / f"prefill_{day}.json"
    if prefill.exists():  # answers the investigator recorded separately, each with its source
        for a in json.loads(prefill.read_text())["answers"]:
            answers.setdefault((a["paper"], a["part"]), {}).update({k: v for k, v in a["values"].items()})
    return set_workbook(rows, book, answers)


if __name__ == "__main__":
    import sys
    if "--record" in sys.argv:
        recorded = set_answers(OUT / f"human_check_{datetime.now(UTC).date().isoformat()}.xlsx")
        print(f"{len(recorded)} answers recorded in {ANSWERS}")
    else:
        print(main())
