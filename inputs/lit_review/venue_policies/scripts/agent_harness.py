"""Run a gpt-6.1-sol coding or checking agent over one batch of venues, with tools and a validating submit.

The agent gets agent/INSTRUCTIONS.md (coder) or agent/CHECKER.md (checker), agent/CODEBOOK.md and the JSON
Schema as its instructions, and the batch input as its first message. Tools: OpenAI web search (to find
pages), live page fetch, archive capture listing (Wayback CDX and arquivo.pt), capture fetch, text search,
paper reading, and a submit tool. Submit validates the record against the schema and the rules in
get_validation_errors (capture eligibility from the saved capture manifest, exact targets, ledger integrity,
field-level evidence binding, verbatim quotes) and returns errors to fix. Derived columns are never submitted.

Side effects: OpenAI API calls; archive and live fetches through fetch_snapshots.get_http (cached, one per
second per host); captures saved under snapshots/<venue_id>/ with a JSON manifest; one JSON file per model
turn, every submission, and the accepted records under passes/agents/<run_id>/<batch_id>/. Reads
OPENAI_API_KEY from the environment or a local .env without printing it.

Run: python3 agent_harness.py <run_id> <batch_id> [coder|checker]
"""

from __future__ import annotations

import calendar
import json
import re
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import requests
from openai import OpenAI
from pydantic import ValidationError

import fetch_snapshots as fs
from agent_schema import FLAG_VOCABULARY, SCHEMA_VERSION, CheckerRecord, Evidence, PolicyRow, VenueRecord
from models import DATA, PASSES, REFERENCE_DATES, ROOT, SNAPSHOTS
from run_passes import get_openai_client

MODEL = "gpt-6.1-sol"
AGENT_DIR = ROOT / "agent"
PAPER_TEXT_DIRS = (ROOT.parent / "scores/final-scores-sept-2026/ai_dual_coding/inputs", DATA / "control_texts")
CHUNK = 40000
MAX_TURNS = 120
MAX_REJECTED_SUBMITS = 12
MAX_SECONDS = 90 * 60
MAX_INPUT_TOKENS = 30_000_000
REF_LABELS = {"R2024": REFERENCE_DATES[0], "R2025": REFERENCE_DATES[1], "R2026": REFERENCE_DATES[2]}
EVIDENCED_POLICY_COLUMNS = [k for k in PolicyRow.model_fields if k.startswith("p_") and k not in
                            ("p_policy_levels", "p_stated_policy_date", "p_policy_text_found")]
_wayback_up: bool | None = None
UNREADABLE = re.compile(r"(?i)please wait while your request is being verified|just a moment|checking your browser|"
                        r"attention required|access denied|enable javascript and cookies|verify you are human")
FAILED_DIR = DATA / "failed_captures"


def get_quality(text: str) -> str:
    """Return 'readable', or the reason a saved capture is not usable as evidence."""
    if len(text) < 300:
        return "unreadable: stub under 300 characters"
    if UNREADABLE.search(text[:3000]) and len(text) < 5000:
        return "unreadable: bot-check or access page captured by the archive"
    return "readable"


def set_failed_capture(url: str, archive: str, timestamp: str, error: str) -> None:
    """Record a capture that could not be fetched. Side effect: writes data/failed_captures/<archive>_<ts>_<hash>.json."""
    import hashlib
    FAILED_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(url.encode()).hexdigest()[:12]
    (FAILED_DIR / f"{archive}_{timestamp}_{key}.json").write_text(json.dumps(
        {"url": url, "archive": archive, "timestamp": timestamp, "error": error, "at": datetime.now(UTC).isoformat()}))


def get_unusable_timestamps(url: str) -> set[str]:
    """Return capture timestamps of a URL that were fetched and found unreadable, or failed to fetch."""
    import hashlib
    out = set()
    key = hashlib.sha1(url.encode()).hexdigest()[:12]
    for f in FAILED_DIR.glob(f"*_{key}.json"):
        out.add(json.loads(f.read_text())["timestamp"])
    for f in SNAPSHOTS.glob("*/*.json"):
        meta = json.loads(f.read_text())
        if meta.get("url") == url and meta.get("quality", "readable") != "readable":
            out.add(meta["timestamp"])
    return out


# ---------- tools ----------

def get_snapshot_meta(snapshot_id: str) -> dict[str, Any] | None:
    """Return the saved manifest of a snapshot id, or None."""
    hits = list(SNAPSHOTS.glob(f"*/{snapshot_id}.json"))
    return json.loads(hits[0].read_text()) if hits else None


def get_snapshot_text(snapshot_id: str) -> str | None:
    """Return the saved text of a snapshot id, or None."""
    hits = list(SNAPSHOTS.glob(f"*/{snapshot_id}.txt"))
    return hits[0].read_text().split("\n\n", 1)[1] if hits else None


def get_chunk(text: str, offset: int) -> dict[str, Any]:
    """Return one CHUNK of text from offset with paging information."""
    end = min(len(text), offset + CHUNK)
    return {"offset": offset, "end": end, "total_chars": len(text), "next_offset": end if end < len(text) else None,
            "text": text[offset:end]}


def get_links(html: str, base: str) -> list[str]:
    """Return 'anchor text -> href' lines for the links in html, deduplicated, at most 400."""
    from urllib.parse import urljoin

    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    out: list[str] = []
    for a in soup.find_all("a", href=True):
        line = f"{a.get_text(' ', strip=True)[:80]} -> {urljoin(base, str(a['href']))}"
        if line not in out:
            out.append(line)
    return out[:400]


def tool_fetch_live_page(venue_id: str, url: str, mode: str = "text", offset: int = 0) -> dict[str, Any]:
    """Fetch a live page and save it as a 'live' snapshot. Side effect: network fetch and files under snapshots/."""
    status, final, body = fs.get_http(url, timeout=30)
    retrieved = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    res: dict[str, Any] = {"status": status, "final_url": final, "retrieved": retrieved,
                           "note": "Live pages are never evidence for a policy on a past date."}
    if status != 200:
        res["note"] += " Page not retrieved: use the archive tools."
        return res
    if mode == "links":
        res["links"] = get_links(body, final)
        return res
    snap = fs.set_snapshot(venue_id, url, "live", retrieved[:8] + "000000", url)
    if isinstance(snap, str):
        return {"error": snap}
    text = (ROOT / snap.text_path).read_text().split("\n\n", 1)[1]
    return {**res, "snapshot_id": Path(snap.text_path).stem, **get_chunk(text, offset)}


def get_captures(url: str) -> tuple[str, list[str], str, list[str]]:
    """Return (wayback status, wayback timestamps, arquivo status, arquivo timestamps) for a URL."""
    global _wayback_up
    if _wayback_up is None:
        try:
            _wayback_up = requests.get("https://web.archive.org/cdx/search/cdx?url=example.com&limit=1",
                                       headers={"User-Agent": fs.USER_AGENT}, timeout=30).status_code == 200
        except requests.RequestException:
            _wayback_up = False
    wb_status, wb = fs.get_wayback_captures(url) if _wayback_up else ("wayback unreachable (HTTP 503)", [])
    aq_status, aq = fs.get_arquivo_captures(url)
    return wb_status, wb, aq_status, aq


def tool_list_captures(url: str) -> dict[str, Any]:
    """List captures of a URL in both archives. Side effect: network fetch through the cache."""
    wb_status, wb, aq_status, aq = get_captures(url)
    return {"url": url, "wayback_status": wb_status, "wayback": wb, "arquivo_status": aq_status, "arquivo": aq}


def tool_get_capture(venue_id: str, url: str, timestamp: str, archive: str, mode: str = "text",
                     offset: int = 0) -> dict[str, Any]:
    """Fetch, save and return one capture. Side effect: network fetch and files under snapshots/."""
    if archive not in ("wayback", "arquivo"):
        return {"error": "archive must be wayback or arquivo"}
    snap = fs.set_snapshot(venue_id, url, archive, timestamp, fs.get_raw_url(archive, timestamp, url))
    if isinstance(snap, str):
        set_failed_capture(url, archive, timestamp, snap)
        return {"error": snap, "note": "Recorded as a failed capture. If it is the latest before a date, the next "
                "earlier readable capture may be used, with a note."}
    host = "web.archive.org" if archive == "wayback" else "arquivo.pt"
    if host not in snap.archive_url:
        return {"error": f"archive replay left the archive (final URL {snap.archive_url}); not usable as evidence"}
    sid = Path(snap.text_path).stem
    text = (ROOT / snap.text_path).read_text().split("\n\n", 1)[1]
    quality = get_quality(text)
    meta_path = (ROOT / snap.text_path).with_suffix(".json")
    meta = json.loads(meta_path.read_text())
    meta["quality"] = quality
    meta_path.write_text(json.dumps(meta))
    if quality != "readable":
        return {"snapshot_id": sid, "quality": quality, "text": text[:300],
                "note": "Not usable as evidence. The next earlier readable capture may be used, with a note."}
    if mode == "links":
        html = (ROOT / snap.text_path).with_suffix(".html").read_text()
        return {"snapshot_id": sid, "archive_url": snap.archive_url, "links": get_links(html, url)}
    return {"snapshot_id": sid, "archive_url": snap.archive_url, "capture_timestamp": timestamp, **get_chunk(text, offset)}


def get_paper_path(paper_key: str) -> Path | None:
    """Return the text file of a paper key, or None."""
    for d in PAPER_TEXT_DIRS:
        if (d / f"{paper_key}.txt").exists():
            return d / f"{paper_key}.txt"
    return None


def get_source_text(source_id: str) -> str | None:
    """Return the text of a snapshot id or a paper key, or None."""
    text = get_snapshot_text(source_id)
    if text is not None:
        return text
    paper = get_paper_path(source_id)
    return paper.read_text() if paper else None


def tool_search_text(source_id: str, pattern: str, context_chars: int = 300) -> dict[str, Any]:
    """Return regex matches with context in a snapshot or paper text."""
    text = get_source_text(source_id)
    if text is None:
        return {"error": f"unknown source_id {source_id}"}
    try:
        rx = re.compile(pattern, re.I)
    except re.error as exc:
        return {"error": f"bad pattern: {exc}"}
    hits = [{"offset": m.start(), "context": text[max(0, m.start() - context_chars):m.end() + context_chars]}
            for m in rx.finditer(text)]
    return {"n_matches": len(hits), "matches": hits[:40]}


def tool_read_paper(paper_key: str, offset: int = 0) -> dict[str, Any]:
    """Return a chunk of a paper's text (main text and any supplement)."""
    path = get_paper_path(paper_key)
    if path is None:
        return {"error": f"no text for {paper_key}"}
    return {"paper_key": paper_key, **get_chunk(path.read_text(), offset)}


# ---------- validation ----------

def get_squashed(s: str) -> str:
    """Return s without whitespace, for verbatim comparison."""
    return re.sub(r"\s+", "", s)


def get_interval(iso: str) -> tuple[date, date] | None:
    """Return (first day, last day) of a YYYY, YYYY-MM or YYYY-MM-DD date, or None if malformed."""
    m = re.fullmatch(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", iso)
    if not m:
        return None
    y, mo, d = int(m.group(1)), m.group(2), m.group(3)
    try:
        if d and mo:
            day = date(y, int(mo), int(d))
            return day, day
        if mo:
            return date(y, int(mo), 1), date(y, int(mo), calendar.monthrange(y, int(mo))[1])
        return date(y, 1, 1), date(y, 12, 31)
    except ValueError:
        return None


def get_evidence_errors(where: str, items: list[Evidence], allowed_sources: set[str]) -> list[str]:
    """Return problems with evidence entries: unknown or disallowed source, short, long or non-verbatim quotes."""
    errs = []
    for e in items:
        if e.source_id not in allowed_sources:
            errs.append(f"{where}: evidence source_id {e.source_id} is not allowed here (allowed: {sorted(allowed_sources)[:8]})")
            continue
        text = get_source_text(e.source_id)
        squashed = get_squashed(e.quote)
        if text is None:
            errs.append(f"{where}: evidence source_id {e.source_id} was never fetched")
        elif len(squashed) < 20:
            errs.append(f"{where}: quote too short to identify its context: {e.quote!r}")
        elif squashed not in get_squashed(text):
            errs.append(f"{where}: quote not found verbatim in {e.source_id}: {e.quote[:120]!r}")
        if len(e.quote.split()) > 200:
            errs.append(f"{where}: quote over 200 words in {e.source_id}: split it")
    return errs


def get_supported(items: list[Evidence]) -> set[str]:
    """Return the set of column names or ids that evidence entries support."""
    return {s for e in items for s in e.supports}


def get_target_dates(venue_input: dict[str, Any], record: VenueRecord) -> dict[str, tuple[date, date]]:
    """Return the required targets and their date intervals, from the reference dates and the papers' printed dates."""
    out = {k: (date.fromisoformat(v), date.fromisoformat(v)) for k, v in REF_LABELS.items()}
    crossref = {p["paper_key"]: p["crossref_date"] for p in venue_input["papers"]}
    for p in record.paper_rows:
        primary = p.published_date or crossref.get(p.paper_key, "")
        for name, value in (("received", p.received_date), ("accepted", p.accepted_date), ("published", primary)):
            iv = get_interval(value) if value else None
            if iv:
                out[f"{p.paper_key}:{name}"] = iv
    return out


def get_validation_errors(record: VenueRecord, venue_input: dict[str, Any]) -> list[str]:
    """Return every problem with a coder's venue record. Empty means accepted."""
    errs: list[str] = []
    if record.schema_version != SCHEMA_VERSION:
        errs.append(f"schema_version must be {SCHEMA_VERSION}")
    if record.venue_id != venue_input["venue_id"]:
        errs.append(f"venue_id must be {venue_input['venue_id']}")
    papers = [p["paper_key"] for p in venue_input["papers"]]
    got = [p.paper_key for p in record.paper_rows]
    if sorted(got) != sorted(papers):
        errs.append(f"paper_rows must cover each of {sorted(papers)} exactly once, got {sorted(got)}")
    targets = [r.target for r in record.policy_rows]
    if len(targets) != len(set(targets)):
        errs.append("duplicate policy row targets")
    req_ids = [r.req_id for r in record.requirements]
    if len(req_ids) != len(set(req_ids)):
        errs.append("duplicate req_id in requirements")
    ledger = {r.req_id: r for r in record.requirements}
    for p in record.paper_rows:
        for name, value in (("received_date", p.received_date), ("revised_date", p.revised_date),
                            ("accepted_date", p.accepted_date), ("published_date", p.published_date)):
            if value and get_interval(value) is None:
                errs.append(f"{p.paper_key}: {name} {value!r} is not YYYY, YYYY-MM or YYYY-MM-DD")
    want = get_target_dates(venue_input, record)
    for p in record.paper_rows:
        primary = want.get(f"{p.paper_key}:published")
        if primary and primary[0] != primary[1]:
            want[f"{p.paper_key}:published_end"] = (primary[1], primary[1])
    rows = {r.target: r for r in record.policy_rows}
    page_snaps = {s for page in record.pages_consulted for s in page.snapshot_ids}
    for t in sorted(set(want) - set(rows)):
        errs.append(f"missing policy row for target {t} (date {want[t][0].isoformat()})")
    for t in sorted(set(rows) - set(want)):
        errs.append(f"unexpected policy row target {t}")
    for t, row in rows.items():
        if t not in want:
            continue
        expected = want[t][0].isoformat()
        if row.target_date != expected:
            errs.append(f"{t}: target_date must be {expected}")
        cutoff = datetime.combine(date.fromisoformat(expected), datetime.max.time())
        cutoff_ts = cutoff.strftime("%Y%m%d%H%M%S")
        for sid in row.snapshot_ids:
            meta = get_snapshot_meta(sid)
            if meta is None:
                errs.append(f"{t}: snapshot_id {sid} was never fetched")
                continue
            if sid not in page_snaps:
                errs.append(f"{t}: snapshot_id {sid} is not listed under pages_consulted")
            if meta["archive"] == "live":
                errs.append(f"{t}: live page {sid} cannot be evidence for a past date: move it to later_snapshot_ids")
                continue
            if meta["timestamp"] > cutoff_ts:
                errs.append(f"{t}: snapshot {sid} was captured after {expected}: move it to later_snapshot_ids")
                continue
            if meta.get("quality", "readable") != "readable":
                errs.append(f"{t}: snapshot {sid} is {meta['quality']}, so it cannot be cited")
                continue
            _, wb, _, aq = get_captures(meta["url"])
            unusable = get_unusable_timestamps(meta["url"])
            later = [c for c in wb + aq if meta["timestamp"] < c <= cutoff_ts and c not in unusable]
            if later:
                errs.append(f"{t}: {sid} is not the latest capture on or before {expected}; {meta['url']} also has "
                            f"{max(later)} (fetch it; if it is unreadable or fails, it is excused)")
        for sid in row.later_snapshot_ids:
            meta = get_snapshot_meta(sid)
            if meta and meta["archive"] != "live" and meta["timestamp"] <= cutoff_ts:
                errs.append(f"{t}: later_snapshot_ids has {sid}, which is not after {expected}")
        if not row.snapshot_ids and row.p_policy_text_found != "unknown":
            errs.append(f"{t}: no capture on or before the date, so p_policy_text_found must be unknown")
        if row.p_policy_text_found == "no" and row.page_coverage != "complete":
            errs.append(f"{t}: 'no' policy text needs page_coverage complete, otherwise use unknown")
        row_texts = [get_squashed(get_snapshot_text(s) or "") for s in row.snapshot_ids]
        for rid in row.requirement_ids:
            req = ledger.get(rid)
            if req is None:
                errs.append(f"{t}: requirement_id {rid} is not in the requirements ledger")
            elif not any(get_squashed(req.wording) in txt for txt in row_texts):
                errs.append(f"{t}: requirement {rid} wording does not appear in any of this row's in-force captures")
        for req in record.requirements:
            if req.req_id not in row.requirement_ids and any(get_squashed(req.wording) in txt for txt in row_texts):
                errs.append(f"{t}: requirement {req.req_id} appears in this row's in-force captures but is not in requirement_ids")
        if row.p_policy_text_found == "yes" and not row.requirement_ids and "p_policy_text_found" not in get_supported(row.evidence):
            errs.append(f"{t}: policy text found but no requirement and no evidence for p_policy_text_found")
        if row.p_covers_research_use == "yes" and row.p_excludes_research_use == "yes" and "pages_conflict" not in row.flags:
            errs.append(f"{t}: covers and excludes research use both yes: add pages_conflict and explain precedence in notes")
        supported = get_supported(row.evidence)
        for col in EVIDENCED_POLICY_COLUMNS:
            if getattr(row, col) in ("yes", "no") and col not in supported:
                errs.append(f"{t}: {col} is {getattr(row, col)} but no evidence lists it in supports")
        errs += get_evidence_errors(t, row.evidence, set(row.snapshot_ids))
    for req in record.requirements:
        if len(get_squashed(req.wording)) < 20:
            errs.append(f"{req.req_id}: wording must be the clause text, at least about six words")
        elif not any(get_squashed(req.wording) in get_squashed(e.quote) or get_squashed(e.quote) in get_squashed(req.wording)
                     for e in req.evidence):
            errs.append(f"{req.req_id}: wording must match one of its evidence quotes")
        if not req.snapshot_ids:
            errs.append(f"{req.req_id}: needs the snapshot_ids it appears in")
        for sid in req.snapshot_ids:
            if get_snapshot_meta(sid) is None:
                errs.append(f"{req.req_id}: snapshot_id {sid} was never fetched")
        if not req.evidence:
            errs.append(f"{req.req_id}: needs at least one policy quote")
        errs += get_evidence_errors(req.req_id, req.evidence, set(req.snapshot_ids))
        for sid in req.snapshot_ids:
            if get_squashed(req.wording) not in get_squashed(get_snapshot_text(sid) or ""):
                errs.append(f"{req.req_id}: wording not found verbatim in listed snapshot {sid}")
        if req.kind == "disclosure_location" and (not req.places or req.place_logic == "not applicable"):
            errs.append(f"{req.req_id}: a disclosure_location requirement needs places and place_logic")
    live_ok = {s for s in page_snaps if (m := get_snapshot_meta(s)) and m["archive"] == "live"}
    for p in record.paper_rows:
        in_force = {rid for suffix in ("received", "accepted", "published", "published_end")
                    for rid in (rows[f"{p.paper_key}:{suffix}"].requirement_ids if f"{p.paper_key}:{suffix}" in rows else [])}
        assessed = [a.req_id for a in p.assessments]
        if len(assessed) != len(set(assessed)):
            errs.append(f"{p.paper_key}: duplicate assessments")
        missing = in_force - set(assessed)
        if missing:
            errs.append(f"{p.paper_key}: no assessment for requirements {sorted(missing)}")
        retro = "retrospective_repository_content" in p.flags and p.d_repository_read == "yes"
        allowed = {p.paper_key} | (live_ok if retro else set())
        for a in p.assessments:
            if a.status == "met" and not any(e.source_id == p.paper_key for e in a.evidence):
                errs.append(f"{p.paper_key}/{a.req_id}: met needs at least one quote from the paper itself")
            if a.req_id not in ledger:
                errs.append(f"{p.paper_key}: assessment for unknown requirement {a.req_id}")
            if a.status in ("met", "partly met") and not a.evidence:
                errs.append(f"{p.paper_key}/{a.req_id}: {a.status} needs paper evidence")
            if a.applicable == "no" and a.status != "not applicable":
                errs.append(f"{p.paper_key}/{a.req_id}: applicable no requires status 'not applicable'")
            req = ledger.get(a.req_id)
            if req and req.observable_in_paper == "no" and a.status not in ("not assessable", "not applicable"):
                errs.append(f"{p.paper_key}/{a.req_id}: the requirement is not observable in a paper, so status must be "
                            "'not assessable' or 'not applicable'")
            errs += get_evidence_errors(f"{p.paper_key}/{a.req_id}", a.evidence, allowed)
        supported = get_supported(p.evidence)
        for col, val in p.model_dump().items():
            needs = (col.startswith("u_") and val == "yes") or (
                col.startswith("d_") and val in ("full", "partial", "yes") and col != "d_repository_read")
            if needs and col not in supported:
                errs.append(f"{p.paper_key}: {col} is {val} but no paper evidence lists it in supports")
        errs += get_evidence_errors(p.paper_key, p.evidence, allowed)
    flags = list(record.flags) + [f for r in record.policy_rows for f in r.flags] + [f for p in record.paper_rows for f in p.flags]
    errs += [f"flag {f!r} is not in the vocabulary" for f in flags if f not in FLAG_VOCABULARY]
    return errs


def get_checker_errors(rec: CheckerRecord, venue_input: dict[str, Any]) -> list[str]:
    """Return problems with a checker record: the final record must validate and every difference be accounted for."""
    from compare_runs import get_cells
    errs = [f"final_record: {e}" for e in get_validation_errors(rec.final_record, venue_input)]
    want = {(d["row"], d["column"]) for d in venue_input.get("differences", [])}
    got_list = [(r.row, r.column) for r in rec.resolutions]
    got = set(got_list)
    if len(got_list) != len(got):
        errs.append("duplicate resolutions for the same row and column")
    missing = want - got
    if missing:
        errs.append(f"{len(missing)} differences have no resolution, for example {sorted(missing)[:10]}")
    c1 = get_cells(venue_input["run1"])
    c2 = get_cells(venue_input["run2"])
    cf = get_cells(rec.final_record.model_dump())
    for key in set(c1) & set(c2):
        if c1[key] == c2[key] and cf.get(key, "null") != c1[key] and key not in got:
            errs.append(f"final record changes agreed cell {key} without an 'agreement overturned' resolution")
    def get_same(x: str, y: str) -> bool:
        try:
            return json.loads(x) == json.loads(y)
        except json.JSONDecodeError:
            return x == y

    for r in rec.resolutions:
        key = (r.row, r.column)
        if key not in set(c1) | set(c2) | set(cf):
            errs.append(f"resolution {r.row}/{r.column}: no such cell in either run or the final record")
            continue
        actual, v1, v2 = cf.get(key, "null"), c1.get(key, "null"), c2.get(key, "null")
        if r.status == "unresolved":
            continue
        if not get_same(r.final_value, actual):
            errs.append(f"resolution {r.row}/{r.column}: final_value {r.final_value} differs from the final record's {actual}")
        if r.status == "run1 correct" and not get_same(actual, v1):
            errs.append(f"resolution {r.row}/{r.column}: status run1 correct but the final record does not hold run1's value")
        if r.status == "run2 correct" and not get_same(actual, v2):
            errs.append(f"resolution {r.row}/{r.column}: status run2 correct but the final record does not hold run2's value")
        if r.status == "both wrong" and (get_same(actual, v1) or get_same(actual, v2)):
            errs.append(f"resolution {r.row}/{r.column}: status both wrong but the final record holds a coder's value")
    snaps = {s for p in rec.final_record.pages_consulted for s in p.snapshot_ids} | {
        p["paper_key"] for p in venue_input["papers"]}
    for r in rec.resolutions:
        errs += get_evidence_errors(f"resolution {r.row}/{r.column}", r.evidence, snaps)
    errs += [f"flag {f!r} is not in the vocabulary" for f in rec.flags if f not in FLAG_VOCABULARY]
    return errs


# ---------- agent loop ----------

TOOLS: list[dict[str, Any]] = [
    {"type": "web_search"},
    {"type": "function", "name": "fetch_live_page", "description": "Fetch a live web page as text (saved as a live snapshot) or as a list of links.",
     "parameters": {"type": "object", "properties": {"venue_id": {"type": "string"}, "url": {"type": "string"},
                    "mode": {"type": "string", "enum": ["text", "links"]}, "offset": {"type": "integer"}},
                    "required": ["venue_id", "url"]}},
    {"type": "function", "name": "list_captures", "description": "List archived captures (timestamps YYYYMMDDhhmmss) of a URL in the Wayback Machine and arquivo.pt.",
     "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"type": "function", "name": "get_capture", "description": "Fetch and save one archived capture; returns its snapshot_id and text (or links).",
     "parameters": {"type": "object", "properties": {"venue_id": {"type": "string"}, "url": {"type": "string"},
                    "timestamp": {"type": "string"}, "archive": {"type": "string", "enum": ["wayback", "arquivo"]},
                    "mode": {"type": "string", "enum": ["text", "links"]}, "offset": {"type": "integer"}},
                    "required": ["venue_id", "url", "timestamp", "archive"]}},
    {"type": "function", "name": "search_text", "description": "Regex search (case-insensitive) in a saved capture (snapshot_id) or a paper (paper_key).",
     "parameters": {"type": "object", "properties": {"source_id": {"type": "string"}, "pattern": {"type": "string"},
                    "context_chars": {"type": "integer"}}, "required": ["source_id", "pattern"]}},
    {"type": "function", "name": "read_paper", "description": "Read a paper's full text (main text and supplement) in chunks.",
     "parameters": {"type": "object", "properties": {"paper_key": {"type": "string"}, "offset": {"type": "integer"}},
                    "required": ["paper_key"]}},
    {"type": "function", "name": "submit_record", "description": "Submit the record for one venue as a JSON string. Returns 'accepted' or a list of errors to fix and resubmit.",
     "parameters": {"type": "object", "properties": {"record_json": {"type": "string"}}, "required": ["record_json"]}},
    {"type": "function", "name": "revise_submission",
     "description": ("Fix a previous submission without resending it: apply patch operations to submission number n and validate "
                     "the result as if submitted. Each op is {op: replace|add|remove, path: JSON pointer such as "
                     "/resolutions/12 or /final_record/paper_rows/4/evidence/2/quote, value: JSON for replace or add}. "
                     "For add on a list, use the index to insert at or '-' to append."),
     "parameters": {"type": "object", "properties": {"n": {"type": "integer"}, "ops_json": {"type": "string"}},
                    "required": ["n", "ops_json"]}},
]


def get_patched(doc: Any, ops: list[dict[str, Any]]) -> Any:
    """Return doc with JSON-pointer patch operations applied (replace, add, remove)."""
    import copy
    out = copy.deepcopy(doc)
    for op in ops:
        parts = [p.replace("~1", "/").replace("~0", "~") for p in op["path"].lstrip("/").split("/")]
        parent = out
        for part in parts[:-1]:
            parent = parent[int(part)] if isinstance(parent, list) else parent[part]
        last = parts[-1]
        if op["op"] == "remove":
            del parent[int(last) if isinstance(parent, list) else last]
        elif op["op"] == "replace":
            parent[int(last) if isinstance(parent, list) else last] = op["value"]
        elif op["op"] == "add":
            if isinstance(parent, list):
                parent.insert(len(parent) if last == "-" else int(last), op["value"])
            else:
                parent[last] = op["value"]
        else:
            raise ValueError(f"unknown op {op['op']}")
    return out


def get_tool_result(name: str, args: dict[str, Any], batch: dict[str, Any], state: dict[str, Any],
                    role: str, run_dir: Path) -> Any:
    """Dispatch one function call and return its JSON-serializable result. Side effect: may save records."""
    if name == "revise_submission":
        src = run_dir / f"submission_{int(args['n']):03d}.json"
        if not src.exists():
            return {"status": "error", "errors": [f"no submission {args['n']}"]}
        try:
            patched = get_patched(json.loads(src.read_text()), json.loads(args["ops_json"]))
        except (KeyError, IndexError, ValueError, TypeError, json.JSONDecodeError) as exc:
            return {"status": "error", "errors": [f"patch failed: {type(exc).__name__}: {exc}"]}
        return get_tool_result("submit_record", {"record_json": json.dumps(patched)}, batch, state, role, run_dir)
    if name == "fetch_live_page":
        return tool_fetch_live_page(args.get("venue_id", "live"), args["url"], args.get("mode", "text"),
                                    int(args.get("offset", 0)))
    if name == "list_captures":
        return tool_list_captures(args["url"])
    if name == "get_capture":
        return tool_get_capture(args["venue_id"], args["url"], args["timestamp"], args["archive"],
                                args.get("mode", "text"), int(args.get("offset", 0)))
    if name == "search_text":
        return tool_search_text(args["source_id"], args["pattern"], int(args.get("context_chars", 300)))
    if name == "read_paper":
        return tool_read_paper(args["paper_key"], int(args.get("offset", 0)))
    if name == "submit_record":
        state["submits"] += 1
        sub_path = run_dir / f"submission_{state['submits']:03d}.json"
        sub_path.write_text(args.get("record_json", ""))
        try:
            raw = json.loads(args["record_json"])
        except json.JSONDecodeError as exc:
            return {"status": "error", "errors": [f"record_json is not valid JSON: {exc}"]}
        venues = {v["venue_id"]: v for v in batch["venues"]}
        vid = raw.get("venue_id", "")
        if vid not in venues:
            return {"status": "error", "errors": [f"venue_id must be one of {sorted(venues)}"]}
        if state["rejected"].get(vid, 0) >= MAX_REJECTED_SUBMITS:
            return {"status": "error", "errors": ["submission limit reached for this venue; stop and report"]}
        try:
            if role == "coder":
                errs = get_validation_errors(VenueRecord.model_validate(raw), venues[vid])
            else:
                errs = get_checker_errors(CheckerRecord.model_validate(raw), venues[vid])
        except ValidationError as exc:
            errs = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()][:60]
        if errs:
            state["rejected"][vid] = state["rejected"].get(vid, 0) + 1
            state["log"].append({"venue_id": vid, "submission": sub_path.name, "n_errors": len(errs), "errors": errs[:80]})
            return {"status": "error", "errors": errs[:80]}
        state["accepted"][vid] = raw
        state["log"].append({"venue_id": vid, "submission": sub_path.name, "n_errors": 0})
        (run_dir / f"record_{vid}.json").write_text(json.dumps(raw, indent=1))
        return {"status": "accepted", "venues_still_to_submit": sorted(set(venues) - set(state["accepted"]))}
    return {"error": f"unknown tool {name}"}


def main(run_id: str, batch_id: str, role: str, resume: bool = False) -> None:
    if role == "checker":
        batch = json.loads((DATA / "checker_inputs" / f"{batch_id}.json").read_text())
    else:
        batch = json.loads((DATA / "batches.json").read_text())[batch_id]
    instructions = (AGENT_DIR / ("INSTRUCTIONS.md" if role == "coder" else "CHECKER.md")).read_text()
    instructions += "\n\n" + (AGENT_DIR / "CODEBOOK.md").read_text()
    schema = (VenueRecord if role == "coder" else CheckerRecord).model_json_schema()
    instructions += "\n\n## JSON Schema for submit_record\n\n" + json.dumps(schema, separators=(",", ":"))
    run_dir = PASSES / "agents" / run_id / batch_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "instructions.md").write_text(instructions)
    (run_dir / "batch_input.json").write_text(json.dumps(batch, indent=1))
    client: OpenAI = get_openai_client().with_options(timeout=3600, max_retries=0)
    state: dict[str, Any] = {"accepted": {}, "rejected": {}, "submits": 0, "log": []}
    items: list[Any] = [{"role": "user", "content": "Batch input:\n" + json.dumps(batch, indent=1)}]
    prev_id: str | None = None
    if resume:
        turns = sorted(run_dir.glob("turn_*.json"))
        prev_id = json.loads(turns[-1].read_text())["response_id"]
        state["submits"] = len(list(run_dir.glob("submission_*.json")))
        for rec_path in run_dir.glob("record_*.json"):
            state["accepted"][rec_path.stem[len("record_"):]] = json.loads(rec_path.read_text())
        items = [{"role": "user", "content": (
            f"A new tool, revise_submission, is now available. It applies patch operations to one of your earlier "
            f"submissions (numbered 1 to {state['submits']}) and validates the result, so you do not need to resend "
            "a whole record. Use it to fix the remaining errors, then stop.")}]
        print(f"resuming from {prev_id} with {state['submits']} submissions", flush=True)
    t0 = time.monotonic()
    usage_total = {"input": 0, "cached_input": 0, "output": 0, "reasoning": 0}
    status = "incomplete: turn limit"
    turn = 0
    turn0 = len(list(run_dir.glob("turn_*.json"))) if resume else 0
    for turn in range(turn0, turn0 + MAX_TURNS):
        if time.monotonic() - t0 > MAX_SECONDS:
            status = "incomplete: wall-time limit"
            break
        if usage_total["input"] > MAX_INPUT_TOKENS:
            status = "incomplete: token limit"
            break
        resp = None
        for attempt in range(4):
            try:
                resp = client.responses.create(model=MODEL, instructions=instructions, input=items, tools=TOOLS,  # type: ignore[arg-type]
                                               previous_response_id=prev_id, max_output_tokens=128000,
                                               reasoning={"effort": "high"})  # type: ignore[arg-type]
                break
            except Exception as exc:  # noqa: BLE001  transient API errors are retried, then raised
                if attempt == 3:
                    raise
                print(f"api error {type(exc).__name__}: {str(exc)[:200]}; retrying", flush=True)
                time.sleep(15 * (attempt + 1))
        assert resp is not None
        prev_id = resp.id
        u = resp.usage
        if u:
            usage_total["input"] += u.input_tokens
            usage_total["cached_input"] += getattr(u.input_tokens_details, "cached_tokens", 0) or 0
            usage_total["output"] += u.output_tokens
            usage_total["reasoning"] += getattr(u.output_tokens_details, "reasoning_tokens", 0) or 0
        calls = [o for o in resp.output if o.type == "function_call"]
        items, results = [], []
        for call in calls:
            try:
                args = json.loads(call.arguments)  # type: ignore[union-attr]
                result = get_tool_result(call.name, args, batch, state, role, run_dir)  # type: ignore[union-attr]
            except Exception as exc:  # noqa: BLE001  a failing tool call is reported back to the agent
                result = {"error": f"{type(exc).__name__}: {exc}"}
            out = json.dumps(result, default=str)
            items.append({"type": "function_call_output", "call_id": call.call_id, "output": out})  # type: ignore[union-attr]
            results.append({"name": call.name, "arguments": call.arguments[:3000], "result": out[:3000]})  # type: ignore[union-attr]
        (run_dir / f"turn_{turn:03d}.json").write_text(json.dumps(
            {"response_id": resp.id, "status": resp.status, "output_types": [o.type for o in resp.output],
             "text": resp.output_text[:5000], "usage": u.model_dump() if u else None, "tool_calls": results},
            indent=1, default=str))
        print(f"{run_id}/{batch_id} turn {turn} {[c.name for c in calls]} accepted={sorted(state['accepted'])}",  # type: ignore[union-attr]
              flush=True)
        if not calls:
            if set(state["accepted"]) >= {v["venue_id"] for v in batch["venues"]}:
                status = "complete"
                break
            if all(state["rejected"].get(v["venue_id"], 0) >= MAX_REJECTED_SUBMITS for v in batch["venues"]
                   if v["venue_id"] not in state["accepted"]):
                status = "incomplete: submission limit"
                break
            items = [{"role": "user", "content": "Not every venue has an accepted record yet. Continue, and submit "
                      "each remaining venue with submit_record."}]
    summary = {"run_id": run_id, "batch_id": batch_id, "role": role, "model": MODEL, "status": status,
               "turns": turn + 1, "seconds": round(time.monotonic() - t0), "usage": usage_total,
               "accepted": sorted(state["accepted"]), "submissions": state["log"],
               "finished": datetime.now(UTC).isoformat()}
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != "submissions"}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "coder", "--resume" in sys.argv)
