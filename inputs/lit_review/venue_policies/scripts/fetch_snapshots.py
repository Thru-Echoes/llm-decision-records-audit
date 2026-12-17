"""Find and save the archived copy of each candidate policy page in force on each date that matters.

For every candidate URL (data/candidate_urls_<tag>.csv) this script:
1. checks the live URL (status and whether the page mentions AI), as a route check only, never as evidence;
2. lists captures from the Wayback Machine (CDX API) and from arquivo.pt (Memento timemap);
3. for each target date (the three reference dates and the publication date of each of the venue's papers)
   selects the latest capture on or before the date and the earliest after it, from either archive;
4. fetches each selected capture in raw form, extracts the text, and saves html and text under
   snapshots/<venue_id>/<archive>_<timestamp>_<url-slug>.{html,txt}.
A date with no on-or-before capture is filled from the earliest later capture and flagged
"blank-and-flagged: no on-or-before snapshot". A live page is saved only for the 2026 reference date and only
when no 2026 capture exists. An archive that is unreachable is recorded as such, never as "no snapshot".

Side effects: network calls to web.archive.org, arquivo.pt and the live sites, at most one per second per
host, cached in data/fetch_cache/ so no URL is fetched twice; writes snapshots/ and
data/snapshot_selection_<tag>.csv, data/snapshots_<tag>.csv, data/url_checks_<tag>.csv, with JSON twins.

Run: python3 fetch_snapshots.py pilot
"""

from __future__ import annotations

import os
import csv
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
import sys
import threading
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Literal, cast
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from models import DATA, REFERENCE_DATES, ROOT, SNAPSHOTS, CandidateUrl, Snapshot

USER_AGENT = "venue-policy study, archived policy retrieval" + (" (mailto:" + os.environ["CONTACT_EMAIL"] + ")" if os.environ.get("CONTACT_EMAIL") else "")
AI_PATTERN = re.compile(r"generative|artificial intelligence|\bAI\b|large language model|\bLLMs?\b|ChatGPT", re.I)
CACHE = DATA / "fetch_cache"
PDF_MARK = "[text extracted from PDF]\n"
_last_call: dict[str, float] = {}
_host_lock = threading.Lock()
HOST_INTERVAL = {"web.archive.org": 4.0}  # Wayback refuses connections when replays come faster


def get_http(url: str, timeout: int = 60) -> tuple[int, str, str]:
    """Return (status, final_url, body) for a GET, cached on disk; network errors give status 0.

    Side effects: sleeps to keep one request per second per host, retries 429/5xx with backoff, and writes
    the cache entry for any response that is not a server error.
    """
    key = hashlib.sha1(url.encode()).hexdigest()
    path = CACHE / f"{key}.json"
    if path.exists():
        hit = json.loads(path.read_text())
        if not hit["body"].startswith("%PDF"):  # older entries hold a PDF decoded as text, so refetch those
            return hit["status"], hit["final_url"], hit["body"]
    CACHE.mkdir(parents=True, exist_ok=True)
    host = urlparse(url).netloc
    status, final, body = 0, url, ""
    for attempt in range(4):
        with _host_lock:
            wait = HOST_INTERVAL.get(host, 1.0) - (time.monotonic() - _last_call.get(host, 0.0))
            _last_call[host] = time.monotonic() + max(wait, 0.0)
        if wait > 0:
            time.sleep(wait)
        try:
            resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
            status, final, body = resp.status_code, resp.url, get_decoded(resp)
        except requests.RequestException as exc:
            status, final, body = 0, url, f"{type(exc).__name__}: {exc}"
        if status not in (0, 429, 500, 502, 503, 504):
            break
        time.sleep(3 * 2**attempt)
    if status not in (0, 429, 500, 502, 503, 504):
        path.write_text(json.dumps({"url": url, "status": status, "final_url": final, "body": body,
                                    "fetched_at": datetime.now(UTC).isoformat()}))
    return status, final, body


def get_pdf_text(content: bytes) -> str:
    """Return the text of a PDF (pdftotext, reading order), prefixed with PDF_MARK, or PDF_MARK alone when it
    has no extractable text. Side effects: a temporary file, a pdftotext subprocess."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.pdf"
        src.write_bytes(content)
        run = subprocess.run(["pdftotext", "-enc", "UTF-8", str(src), "-"], capture_output=True, timeout=120)
    return PDF_MARK + run.stdout.decode("utf-8", errors="replace")


def get_decoded(resp: requests.Response) -> str:
    """Return the response body as text. A PDF (by content type or %PDF signature) is converted to its text.
    Without a declared charset, try UTF-8 before the detected encoding.

    requests falls back to ISO-8859-1 when the header names no charset, which turns UTF-8 punctuation into
    mojibake (a right single quote becomes three Latin-1 characters) and breaks verbatim quote checks.
    """
    if "pdf" in resp.headers.get("Content-Type", "").lower() or resp.content[:5] == b"%PDF-":
        return get_pdf_text(resp.content)
    if "charset" in resp.headers.get("Content-Type", "").lower():
        return resp.text
    try:
        return resp.content.decode("utf-8")
    except UnicodeDecodeError:
        return resp.content.decode(resp.apparent_encoding or "utf-8", errors="replace")


def get_text(html: str) -> str:
    """Return readable text from html: scripts, styles and archive toolbars removed, blank lines collapsed.
    A body converted from PDF (PDF_MARK) is returned as its text lines, blank lines collapsed."""
    if html.startswith(PDF_MARK):
        lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in html[len(PDF_MARK):].splitlines()]
        return "\n".join(ln for ln in lines if ln)
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    for tag in soup.select("#wm-ipp-base, #wm-ipp, #donato"):
        tag.decompose()
    lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in soup.get_text("\n").splitlines()]
    return "\n".join(ln for ln in lines if ln)


def get_wayback_captures(url: str) -> tuple[str, list[str]]:
    """Return (archive_status, timestamps of 200 captures) from the Wayback CDX API."""
    bare = re.sub(r"^https?://", "", url)
    cdx = (f"https://web.archive.org/cdx/search/cdx?url={bare}&output=json&fl=timestamp,statuscode"
           f"&filter=statuscode:200&collapse=digest")
    status, _, body = get_http(cdx)
    if status != 200:
        return f"wayback unreachable (HTTP {status})", []
    rows = json.loads(body) if body.strip() else []
    return "ok", [r[0] for r in rows[1:]]


def get_arquivo_captures(url: str) -> tuple[str, list[str]]:
    """Return (archive_status, timestamps of captures) from the arquivo.pt Memento timemap."""
    status, _, body = get_http(f"https://arquivo.pt/wayback/timemap/link/{url}")
    if status == 404:
        return "ok", []
    if status != 200:
        return f"arquivo unreachable (HTTP {status})", []
    stamps = []
    for dt in re.findall(r'rel="memento"; datetime="([^"]+)"', body):
        stamps.append(parsedate_to_datetime(dt).strftime("%Y%m%d%H%M%S"))
    return "ok", sorted(stamps)


def get_raw_url(archive: str, timestamp: str, url: str) -> str:
    """Return the raw (unrewritten) capture URL for an archive."""
    if archive == "wayback":
        return f"https://web.archive.org/web/{timestamp}id_/{url}"
    return f"https://arquivo.pt/wayback/{timestamp}id_/{url}"


def get_target_cutoff(date: str) -> str:
    """Return the last timestamp that counts as on or before a date (YYYY, YYYY-MM or YYYY-MM-DD).

    A date known only to the month or year is cut off at its first day, so the selected capture was in force
    for the whole period the paper might have appeared in.
    """
    parts = date.split("-") + ["01", "01"]
    return f"{parts[0]}{parts[1]}{parts[2]}235959"


def get_selection(captures: list[tuple[str, str]], date: str) -> tuple[tuple[str, str] | None, tuple[str, str] | None]:
    """Return (latest capture on or before date, earliest capture after it) from (timestamp, archive) pairs."""
    cutoff = get_target_cutoff(date)
    before = [c for c in captures if c[0] <= cutoff]
    after = [c for c in captures if c[0] > cutoff]
    pick_before = max(before, key=lambda c: (c[0], c[1] == "wayback")) if before else None
    pick_after = min(after, key=lambda c: (c[0], c[1] != "wayback")) if after else None
    return pick_before, pick_after


def set_snapshot(venue_id: str, url: str, archive: str, timestamp: str, fetch_url: str) -> Snapshot | str:
    """Fetch one capture and save its html and text. Returns the Snapshot or an error string.

    Side effects: network fetch (cached) and two files under snapshots/<venue_id>/.
    """
    status, final, body = get_http(fetch_url)
    if status != 200:
        return f"fetch failed HTTP {status} {fetch_url}"
    slug = re.sub(r"[^a-z0-9]+", "-", urlparse(url).netloc + urlparse(url).path.lower()).strip("-")[:70]
    stem = SNAPSHOTS / venue_id / f"{archive}_{timestamp}_{slug}"
    stem.parent.mkdir(parents=True, exist_ok=True)
    text = get_text(body)
    stem.with_suffix(".html").write_text(body)
    stem.with_suffix(".txt").write_text(f"SOURCE {final}\nARCHIVE {archive}\nTIMESTAMP {timestamp}\n\n{text}\n")
    stem.with_suffix(".json").write_text(json.dumps({"url": url, "archive": archive, "timestamp": timestamp,
                                                     "requested_url": fetch_url, "final_url": final,
                                                     "sha256": hashlib.sha256(body.encode()).hexdigest()}))
    return Snapshot(venue_id=venue_id, url=url, archive=cast(Literal["wayback", "arquivo", "live"], archive), timestamp=timestamp, archive_url=final,
                    text_path=str(stem.with_suffix(".txt").relative_to(ROOT)), n_chars=len(text),
                    has_ai_terms=bool(AI_PATTERN.search(text)))


def set_csv_json(rows: list[dict], stem: str) -> None:
    """Write rows to data/<stem>.csv and data/<stem>.json. Side effect: writes two files."""
    if not rows:
        return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (DATA / f"{stem}.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (DATA / f"{stem}.json").write_text(json.dumps(rows, indent=1))


def get_targets(venue_id: str, venues: dict[str, dict], dates: dict[str, dict]) -> list[tuple[str, str]]:
    """Return (target_kind, date) pairs: the three reference dates plus each paper's publication date."""
    targets = [("reference", d) for d in REFERENCE_DATES]
    for key in venues[venue_id]["paper_keys"]:
        if dates[key]["publication_date"]:
            targets.append((f"paper {key}", dates[key]["publication_date"]))
    return targets


def main(tag: str) -> None:
    t0 = time.monotonic()
    venues = {v["venue_id"]: v for v in json.loads((DATA / "venues.json").read_text())}
    dates = {d["paper_key"]: d for d in json.loads((DATA / "paper_dates.json").read_text())}
    with (DATA / f"candidate_urls_{tag}.csv").open(newline="", encoding="utf-8") as fh:
        candidates = [CandidateUrl.model_validate(r) for r in csv.DictReader(fh)]
    checks, selections, saved = [], [], {}
    probe = requests.get("https://web.archive.org/cdx/search/cdx?url=example.com&limit=1",
                         headers={"User-Agent": USER_AGENT}, timeout=30).status_code
    wayback_up = probe == 200
    print(f"wayback probe HTTP {probe}", flush=True)
    for cand in candidates:
        live_status, live_final, live_body = get_http(cand.url, timeout=30)
        wb_status, wb = get_wayback_captures(cand.url) if wayback_up else (f"wayback unreachable (HTTP {probe})", [])
        aq_status, aq = get_arquivo_captures(cand.url)
        captures = sorted([(t, "wayback") for t in wb] + [(t, "arquivo") for t in aq])
        checks.append({"venue_id": cand.venue_id, "level": cand.level, "url": cand.url, "route": cand.route,
                       "live_status": live_status, "live_final_url": live_final,
                       "live_mentions_ai": bool(AI_PATTERN.search(get_text(live_body))) if live_status == 200 else "",
                       "wayback_status": wb_status, "wayback_captures": len(wb),
                       "arquivo_status": aq_status, "arquivo_captures": len(aq),
                       "first_capture": captures[0][0] if captures else "",
                       "last_capture": captures[-1][0] if captures else ""})
        for kind, date in get_targets(cand.venue_id, venues, dates):
            before, after = get_selection(captures, date)
            pick, flag = before, ""
            if pick is None and after is not None:
                pick, flag = after, "blank-and-flagged: no on-or-before snapshot"
            if pick is None:
                flag = "no capture in any reachable archive"
                if wb_status != "ok" or aq_status != "ok":
                    flag += f" ({wb_status}; {aq_status})"
            row = {"venue_id": cand.venue_id, "level": cand.level, "url": cand.url, "target_kind": kind,
                   "target_date": date, "before_timestamp": before[0] if before else "",
                   "before_archive": before[1] if before else "", "after_timestamp": after[0] if after else "",
                   "after_archive": after[1] if after else "", "flag": flag, "text_path": "", "has_ai_terms": ""}
            if pick is not None:
                fetch_url = get_raw_url(pick[1], pick[0], cand.url)
                key = (cand.venue_id, fetch_url)
                if key not in saved:
                    saved[key] = set_snapshot(cand.venue_id, cand.url, pick[1], pick[0], fetch_url)
                snap = saved[key]
                if isinstance(snap, str):
                    row["flag"] = (flag + "; " if flag else "") + snap
                else:
                    row["text_path"], row["has_ai_terms"] = snap.text_path, snap.has_ai_terms
            elif kind == "reference" and date.startswith("2026") and live_status == 200:
                row["flag"] = "live page, no 2026 capture; retrieved " + datetime.now(UTC).strftime("%Y-%m-%d")
            selections.append(row)
        print(f"{cand.venue_id[:30]:30} {cand.url[:70]:70} live={live_status} wb={len(wb)}({wb_status[:5]}) "
              f"aq={len(aq)}", flush=True)
    set_csv_json(checks, f"url_checks_{tag}")
    set_csv_json(selections, f"snapshot_selection_{tag}")
    set_csv_json([s.model_dump() for s in saved.values() if isinstance(s, Snapshot)], f"snapshots_{tag}")
    print(f"done in {time.monotonic() - t0:.0f}s: {len(candidates)} urls, {len(selections)} url-date rows, "
          f"{sum(isinstance(s, Snapshot) for s in saved.values())} snapshots saved")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "pilot")
