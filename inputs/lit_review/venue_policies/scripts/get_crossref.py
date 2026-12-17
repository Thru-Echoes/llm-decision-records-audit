"""Fetch the Crossref record of every audited paper and derive its publication date.

Reads the 93-paper index, fetches https://api.crossref.org/works/<doi> for each DOI (cached), and writes
data/paper_dates.csv and data/paper_dates.json (PaperDate rows). The publication date is the earliest of
published-online and published-print, with both recorded. A paper whose DOI returns nothing gets an empty
date and a flag, to be filled from its PDF.

Side effects: network calls to api.crossref.org (one per second, cached in data/crossref/<paper_key>.json);
writes the two output files.

Run: python3 get_crossref.py
"""

from __future__ import annotations

import os
import csv
import json
import time
from typing import Literal
import requests

from models import DATA, INDEX_CSV, PaperDate

USER_AGENT = "venue-policy study" + (" (mailto:" + os.environ["CONTACT_EMAIL"] + ")" if os.environ.get("CONTACT_EMAIL") else "")
CACHE = DATA / "crossref"


def get_index() -> list[dict[str, str]]:
    """Return the index rows as dicts."""
    with INDEX_CSV.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def get_crossref_record(paper_key: str, doi: str) -> dict | None:
    """Return the Crossref 'message' for a DOI, using the cache. Side effect: may fetch and write the cache."""
    path = CACHE / f"{paper_key}.json"
    if path.exists():
        return json.loads(path.read_text()) or None
    CACHE.mkdir(parents=True, exist_ok=True)
    msg: dict | None = None
    for attempt in range(3):
        resp = requests.get(f"https://api.crossref.org/works/{doi}", headers={"User-Agent": USER_AGENT}, timeout=30)
        time.sleep(1)
        if resp.status_code == 200:
            msg = resp.json()["message"]
            break
        if resp.status_code == 404:
            break
        time.sleep(2**attempt)
    path.write_text(json.dumps(msg or {}, indent=1))
    return msg


def get_date_string(parts: list[int]) -> str:
    """Return an ISO date from Crossref date-parts, keeping only the precision given."""
    return "-".join(f"{p:02d}" if i else str(p) for i, p in enumerate(parts))


def get_paper_date(paper_key: str, doi: str, msg: dict | None) -> PaperDate:
    """Return the PaperDate for one paper from its Crossref message."""
    if not msg:
        return PaperDate(paper_key=paper_key, doi=doi, publication_date="", date_precision="year", source="pdf",
                         flag="Crossref returned nothing for this DOI; date must come from the PDF")
    online = get_date_string(msg.get("published-online", {}).get("date-parts", [[]])[0] or [])
    printed = get_date_string(msg.get("published-print", {}).get("date-parts", [[]])[0] or [])
    candidates = [d for d in (online, printed) if d]
    flag = ""
    if not candidates:
        fallback = get_date_string(msg.get("issued", {}).get("date-parts", [[]])[0] or [])
        candidates = [fallback] if fallback else []
        flag = "no published-online or published-print date; used Crossref issued"
    if not candidates:
        return PaperDate(paper_key=paper_key, doi=doi, publication_date="", date_precision="year", source="pdf",
                         flag="Crossref record has no date; date must come from the PDF")
    earliest = min(candidates, key=lambda d: (d + "-99-99")[:10])
    precision: Literal["day", "month", "year"] = {1: "year", 2: "month", 3: "day"}[len(earliest.split("-"))]  # type: ignore[assignment]
    if precision != "day":
        flag = (flag + "; " if flag else "") + f"date known only to the {precision}"
    return PaperDate(paper_key=paper_key, doi=doi, published_online=online, published_print=printed,
                     publication_date=earliest, date_precision=precision, source="crossref", flag=flag)


def set_outputs(rows: list[PaperDate], stem: str) -> None:
    """Write rows as data/<stem>.csv and data/<stem>.json. Side effect: writes two files."""
    dumped = [r.model_dump() for r in rows]
    with (DATA / f"{stem}.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(dumped[0]))
        writer.writeheader()
        writer.writerows(dumped)
    (DATA / f"{stem}.json").write_text(json.dumps(dumped, indent=1))


def main() -> None:
    rows = [get_paper_date(r["paper_key"], r["doi"], get_crossref_record(r["paper_key"], r["doi"])) for r in get_index()]
    set_outputs(rows, "paper_dates")
    print(f"{len(rows)} papers, {sum(1 for r in rows if r.flag)} flagged")


if __name__ == "__main__":
    main()
