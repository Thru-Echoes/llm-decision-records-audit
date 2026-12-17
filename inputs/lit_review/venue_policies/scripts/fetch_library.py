"""Select, fetch and deduplicate the archived copy of every registered policy page at every target date.

For each page in data/library/pages.csv and each venue it applies to, the targets are the three reference
dates and, for each of the venue's papers, the publication date (Crossref's, or the printed one when more precise; the first and the last day when it is known
only to the month or year) and the printed received and accepted dates from the paper profile when one exists.
For each (page, target) the script picks the latest capture on or before the end of the target day in either
archive, and walks back past captures that fail or are unreadable (bot-check pages, stubs, replays that leave
the archive, captures the archive keeps refusing after every retry wait), up to MAX_WALKBACK, recording each
skipped capture. Refused captures are counted in a closing warning and retried on the next run.

From each readable capture it cuts the AI excerpt: every line that mentions AI with WINDOW lines either side,
merged. Captures whose excerpts are identical (ignoring case and whitespace) share one version_id, so each
distinct policy text is coded once. An empty excerpt is the empty version "none" and needs no coding.

Outputs (data/library/):
- captures.json: per page, the archive status and capture timestamps,
- selections.csv/json: one row per (venue, target, page) with the capture used, gap in days, version_id,
  and status (ok, no capture on or before, archive unreachable, no readable capture),
- versions/<version_id>.txt and versions.json: the excerpt text and the captures sharing it.

Side effects: archive requests through the cache in data/fetch_cache, snapshots under snapshots/_library/,
the files above.

Run: python3 fetch_library.py [setter,...]
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any

import fetch_snapshots as fs
from agent_harness import get_captures, get_quality, set_failed_capture
from models import DATA, REFERENCE_DATES, ROOT

LIB = DATA / "library"
WINDOW = 6
MIN_TRIGGER_WORDS = 4  # shorter lines that mention AI are menu items or journal names ("AI Sensors")
MIN_HASH_WORDS = 6  # only sentence lines set the version id
MAX_WALKBACK = 6
_vlock = threading.Lock()
TRANSIENT = re.compile(r"HTTP (0|429|5\d\d) ")
TRANSIENT_WAITS = (60, 120, 300, 600)
REFUSED = "archive kept refusing"
_capture_locks: dict[tuple[str, str, str], threading.Lock] = {}
_capture_done: dict[tuple[str, str, str], tuple[dict[str, Any] | None, str]] = {}
AI_LINE = re.compile(r"generative|artificial intelligence|\bA\.?I\.?\b|large language|language model|\bLLMs?\b|"
                     r"ChatGPT|\bGPT|chatbot|machine-generated|AI-assisted|AI-generated", re.I)


def get_interval_ends(iso: str) -> tuple[str, str]:
    """Return the first and last day of a YYYY, YYYY-MM or YYYY-MM-DD date."""
    parts = iso.split("-")
    if len(parts) == 3:
        return iso, iso
    if len(parts) == 2:
        y, m = int(parts[0]), int(parts[1])
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        return f"{iso}-01", date.fromordinal(nxt.toordinal() - 1).isoformat()
    return f"{iso}-01-01", f"{iso}-12-31"


def get_targets(venue: dict[str, Any], dates: dict[str, dict[str, Any]]) -> list[tuple[str, str]]:
    """Return (target, YYYY-MM-DD) pairs for a venue."""
    out = [(f"R{d[:4]}", d) for d in REFERENCE_DATES]
    for key in venue["paper_keys"]:
        pub = dates.get(key, {}).get("publication_date", "")
        prof = get_profile(key)
        if prof and len(prof.get("published_date", "")) > len(pub):
            pub = prof["published_date"]  # the printed date, when it is more precise than Crossref's
        if pub:
            start, end = get_interval_ends(pub)
            out.append((f"{key}:published", start))
            if end != start:
                out.append((f"{key}:published_end", end))
        if prof:
            for t in ("received", "accepted"):
                v = prof.get(f"{t}_date", "")
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                    out.append((f"{key}:{t}", v))
    return out


def get_profile(paper_key: str) -> dict[str, Any] | None:
    """Return the final paper profile when it exists, else None."""
    p = LIB / "paper_codes" / "final" / f"{paper_key}.json"
    return json.loads(p.read_text()) if p.exists() else None


def get_excerpt(text: str) -> str:
    """Return the AI excerpt of a page text: lines mentioning AI with WINDOW lines of context, merged."""
    lines = text.splitlines()
    keep: set[int] = set()
    for i, ln in enumerate(lines):
        if AI_LINE.search(ln) and len(ln.split()) >= MIN_TRIGGER_WORDS:
            keep.update(range(max(0, i - WINDOW), min(len(lines), i + WINDOW + 1)))
    out, last = [], -2
    for i in sorted(keep):
        if i != last + 1 and out:
            out.append("[...]")
        out.append(lines[i])
        last = i
    return "\n".join(out)


def get_version_id(excerpt: str) -> str:
    """Return the version id of an excerpt: 'none' when empty, else a short hash of its sentence lines (lines of
    at least MIN_HASH_WORDS words), ignoring case and whitespace, so menu and link-list changes around the
    policy text do not create new versions."""
    if not excerpt.strip():
        return "none"
    body = "".join(ln for ln in excerpt.splitlines() if len(ln.split()) >= MIN_HASH_WORDS)
    return "v" + hashlib.sha256(re.sub(r"\s+", "", body.lower()).encode()).hexdigest()[:12]


def get_capture(url: str, archive: str, ts: str) -> tuple[dict[str, Any] | None, str]:
    """Return (capture info, '') for a readable capture, or (None, reason). Fetches each capture once per process,
    under a per-capture lock so threads never write the same snapshot files at once.

    Side effects: fetches the capture through the cache, writes snapshot and failed-capture records.
    """
    key = (url, archive, ts)
    with _vlock:
        lock = _capture_locks.setdefault(key, threading.Lock())
    with lock:
        if key in _capture_done:
            return _capture_done[key]
        snap: Any = None
        for wait in TRANSIENT_WAITS:
            snap = fs.set_snapshot("_library", url, archive, ts, fs.get_raw_url(archive, ts, url))
            if not (isinstance(snap, str) and TRANSIENT.search(snap)):
                break
            print(f"transient failure, waiting {wait}s: {snap[:100]}", flush=True)
            time.sleep(wait)
        result: tuple[dict[str, Any] | None, str]
        if isinstance(snap, str) and TRANSIENT.search(snap):
            result = (None, f"{REFUSED}: {snap}")  # not recorded as a failed capture, so a rerun tries it again
        elif isinstance(snap, str):
            set_failed_capture(url, archive, ts, snap)
            result = (None, snap)
        elif ("web.archive.org" if archive == "wayback" else "arquivo.pt") not in snap.archive_url:
            result = (None, "replay left the archive")
        else:
            path = ROOT / snap.text_path
            text = path.read_text().split("\n\n", 1)[1]
            quality = get_quality(text)
            meta = json.loads(path.with_suffix(".json").read_text())
            meta["quality"] = quality
            path.with_suffix(".json").write_text(json.dumps(meta))
            result = (({"snapshot_id": path.stem, "timestamp": ts, "archive": archive, "text": text}, "")
                      if quality == "readable" else (None, quality))
        _capture_done[key] = result
        return result


def get_readable(url: str, stamps: list[tuple[str, str]], cutoff: str) -> tuple[dict[str, Any] | None, list[str]]:
    """Return (capture info, skipped notes) for the latest readable capture at or before cutoff.

    Side effects: as get_capture.
    """
    before = sorted([c for c in stamps if c[0] <= cutoff], key=lambda c: (c[0], c[1] == "wayback"), reverse=True)
    skipped: list[str] = []
    for ts, archive in before[:MAX_WALKBACK]:
        info, reason = get_capture(url, archive, ts)
        if info:
            return info, skipped
        skipped.append(f"{archive} {ts}: {reason}")
    return None, skipped


def main(setters: list[str] | None) -> None:
    venues = {v["venue_id"]: v for v in json.loads((DATA / "venues.json").read_text())}
    dates = {d["paper_key"]: d for d in json.loads((DATA / "paper_dates.json").read_text())}
    with (LIB / "pages.csv").open(newline="", encoding="utf-8") as fh:
        pages = [r for r in csv.DictReader(fh) if setters is None or r["setter"] in setters]
    cap_path = LIB / "captures.json"
    captures: dict[str, Any] = json.loads(cap_path.read_text()) if cap_path.exists() else {}

    def list_one(page: dict[str, str]) -> None:
        wb_s, wb, aq_s, aq = get_captures(page["url"])
        captures[page["page_id"]] = {"url": page["url"], "wayback_status": wb_s, "arquivo_status": aq_s,
                                     "captures": sorted([[t, "wayback"] for t in wb] + [[t, "arquivo"] for t in aq])}
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(list_one, pages))
    cap_path.write_text(json.dumps(captures, indent=1))

    jobs: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for page in pages:
        ids = ([v for v, x in venues.items() if x["policy_setter"] == page["setter"]] if page["applies_to"] == "all"
               else [v for v in page["applies_to"].split(";") if v in venues])
        for vid in ids:
            for target, day in get_targets(venues[vid], dates):
                cutoff = day.replace("-", "") + "235959"
                jobs.setdefault((page["page_id"], cutoff), []).append(
                    {"venue_id": vid, "target": target, "target_date": day, "page_id": page["page_id"],
                     "url": page["url"], "level": page["level"], "layer": page["layer"]})
    print(f"{len(pages)} pages, {len(jobs)} distinct page-cutoff selections", flush=True)

    versions: dict[str, dict[str, Any]] = {}
    vpath = LIB / "versions.json"
    if vpath.exists():
        versions = json.loads(vpath.read_text())
    (LIB / "versions").mkdir(parents=True, exist_ok=True)

    def select(key: tuple[str, str]) -> list[dict[str, Any]]:
        page_id, cutoff = key
        cap = captures[page_id]
        stamps = [tuple(c) for c in cap["captures"]]
        rows = jobs[key]
        pick, skipped = get_readable(rows[0]["url"], stamps, cutoff) if stamps else (None, [])
        unreachable = "unreachable" in cap["wayback_status"] or "unreachable" in cap["arquivo_status"]
        has_before = any(t <= cutoff for t, _ in stamps)
        if pick:
            status = "ok"
        elif has_before:
            status = "no readable capture"
        elif unreachable:
            status = "archive unreachable"
        else:
            status = "no capture on or before"
        out = []
        vid, gap, sid = "", "", ""
        if pick:
            excerpt = get_excerpt(pick["text"])
            vid = get_version_id(excerpt)
            sid = pick["snapshot_id"]
            gap = (date.fromisoformat(rows[0]["target_date"]) - date(int(pick["timestamp"][:4]),
                   int(pick["timestamp"][4:6]), int(pick["timestamp"][6:8]))).days
            if vid != "none":
                (LIB / "versions" / f"{vid}.txt").write_text(excerpt)
            with _vlock:
                v = versions.setdefault(vid, {"version_id": vid, "page_ids": [], "captures": []})
                if page_id not in v["page_ids"]:
                    v["page_ids"].append(page_id)
                if sid not in v["captures"]:
                    v["captures"].append(sid)
        later = [t for t, _ in stamps if t > cutoff]
        for r in rows:
            out.append({**r, "status": status, "snapshot_id": sid, "gap_days": gap, "version_id": vid,
                        "next_capture_after": later[0] if later else "", "skipped": " | ".join(skipped)})
        return out

    with ThreadPoolExecutor(max_workers=6) as pool:
        selections = [r for rows in pool.map(select, list(jobs)) for r in rows]
    run_venues = {r["venue_id"] for rows in jobs.values() for r in rows} | {
        v for v, x in venues.items() if setters is None or x["policy_setter"] in setters}
    spath = LIB / "selections.json"
    if spath.exists():
        selections += [r for r in json.loads(spath.read_text()) if r["venue_id"] not in run_venues]
    selections.sort(key=lambda r: (r["venue_id"], r["target"], r["page_id"]))
    with (LIB / "selections.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(selections[0]), extrasaction="ignore")
        w.writeheader()
        w.writerows(selections)
    (LIB / "selections.json").write_text(json.dumps(selections, indent=1))
    vpath.write_text(json.dumps(versions, indent=1))
    by_status: dict[str, int] = {}
    for r in selections:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    print(f"{len(selections)} selection rows {by_status}; {len([v for v in versions if v != 'none'])} versions to code")
    refused = [r for r in selections if REFUSED in r["skipped"]]
    if refused:
        print(f"WARNING {len(refused)} selection rows walked past a capture the archive kept refusing; rerun to retry")


if __name__ == "__main__":
    main(sys.argv[1].split(",") if len(sys.argv) > 1 else None)
