"""Find candidate policy pages per policy setter and build the page registry.

For each policy setter, two independent discovery calls (gpt-6.1-sol with web search, agent/v3/DISCOVERY.md)
list pages with text for authors on AI use. The registry is the union of both calls plus seed pages found by
earlier runs (data/library/seed_pages.csv), so a page either call finds is read. Pages from a company other
than the setter (level "platform") form a secondary layer that scoring reports separately, and blog or
insight articles form a commentary layer reported descriptively only.

Outputs:
- data/library/discovery/<setter-slug>_<pass>.json: each call's raw form,
- data/library/pages.csv: page_id, url, setter, level, layer, applies_to (';'-joined venue_ids or 'all'),
  found_by, reason.

Side effects: OpenAI API calls, writes the files above.

Run: python3 discover_pages.py <setter>[,<setter>...] [--rebuild]
(--rebuild makes no API calls: it rebuilds those setters' registry rows from the seed file and saved forms.)
"""

from __future__ import annotations

import csv
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from library_schema import DiscoveredPages
from llm import get_client, get_form
from models import DATA, ROOT

LIB = DATA / "library"
INSTRUCTIONS = (ROOT / "agent" / "v3" / "DISCOVERY.md").read_text()
FIELDS = ["page_id", "url", "setter", "level", "layer", "applies_to", "found_by", "reason"]


def get_slug(text: str) -> str:
    """Return a lower-case dash slug of text."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def get_page_id(url: str) -> str:
    """Return a stable id for a page URL: host and path, slugged, without scheme, www and trailing slash."""
    p = urlparse(url.strip())
    host = p.netloc.lower().removeprefix("www.")
    return get_slug(host + p.path.rstrip("/"))[:90]


def get_registry() -> dict[tuple[str, str], dict[str, str]]:
    """Return the current page registry keyed by (setter, page_id). One page can serve several setters (a
    publisher page that also governs a society's journals), with one row per setter."""
    path = LIB / "pages.csv"
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as fh:
        return {(r["setter"], r["page_id"]): r for r in csv.DictReader(fh)}


def set_registry(reg: dict[tuple[str, str], dict[str, str]]) -> None:
    """Write the page registry. Side effect: writes data/library/pages.csv."""
    with (LIB / "pages.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(sorted(reg.values(), key=lambda r: (r["setter"], r["page_id"])))


def get_merged(reg: dict[tuple[str, str], dict[str, str]], row: dict[str, str]) -> None:
    """Merge one page row into the registry in place: union of applies_to and found_by."""
    old = reg.get((row["setter"], row["page_id"]))
    if old is None:
        reg[(row["setter"], row["page_id"])] = row
        return
    for k in ("applies_to", "found_by"):
        vals = set(old[k].split(";")) | set(row[k].split(";"))
        old[k] = "all" if "all" in vals and k == "applies_to" else ";".join(sorted(v for v in vals if v))
    if row["reason"] and row["reason"] not in old["reason"]:
        old["reason"] = (old["reason"] + " | " + row["reason"]).strip(" |")


def get_layer(level: str, url: str) -> str:
    """Return the page's layer: 'commentary' for blog and insight articles, 'secondary' for a platform page,
    else 'primary'. Scoring uses the primary layer, reports the secondary layer as a sensitivity reading, and
    reports commentary descriptively only."""
    p = urlparse(url)
    if p.netloc.startswith("blog.") or "/blog/" in p.path or "/insights/" in p.path:
        return "commentary"
    return "secondary" if level == "platform" else "primary"


def set_from_saved(reg: dict[tuple[str, str], dict[str, str]], setters: list[str]) -> None:
    """Merge the saved discovery forms of the setters (data/library/discovery/) into the registry in place."""
    for setter in setters:
        for n in (1, 2):
            path = LIB / "discovery" / f"{get_slug(setter)}_{n}.json"
            res = json.loads(path.read_text()) if path.exists() else None
            if not res or not res.get("accepted"):
                continue
            for p in res["form"]["pages"]:
                get_merged(reg, {"page_id": get_page_id(p["url"]), "url": p["url"].strip(), "setter": setter,
                                 "level": p["level"], "layer": get_layer(p["level"], p["url"]),
                                 "applies_to": ";".join(p["applies_to"]), "found_by": f"discovery{n}",
                                 "reason": p["reason"]})


def set_seeds(reg: dict[tuple[str, str], dict[str, str]], setters: list[str]) -> None:
    """Merge the seed pages of the setters (data/library/seed_pages.csv) into the registry in place."""
    seed = LIB / "seed_pages.csv"
    if seed.exists():
        with seed.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["setter"] in setters:
                    get_merged(reg, {"page_id": get_page_id(r["url"]), "url": r["url"], "setter": r["setter"],
                                     "level": r["level"], "layer": get_layer(r["level"], r["url"]),
                                     "applies_to": r["applies_to"], "found_by": "seed", "reason": r["reason"]})


def main(setters: list[str], rebuild: bool = False) -> None:
    """Run discovery for the setters, or with rebuild=True rebuild their registry rows from saved forms only."""
    venues = json.loads((DATA / "venues.json").read_text())
    reg = get_registry()
    if rebuild:
        reg = {k: v for k, v in reg.items() if v["setter"] not in setters}
        set_seeds(reg, setters)
        set_from_saved(reg, setters)
        set_registry(reg)
        print(f"registry: {len(reg)} rows")
        return
    set_seeds(reg, setters)
    client = get_client()
    jobs = []
    for setter in setters:
        vs = [{"venue_id": v["venue_id"], "venue_name": v["venue_name"], "publisher": v["publisher"],
               "years": v["years"]} for v in venues if v["policy_setter"] == setter]
        known = [{"url": r["url"], "level": r["level"]} for r in reg.values() if r["setter"] == setter]
        user = json.dumps({"policy_setter": setter, "venues": vs, "known_pages": known}, indent=1)
        ids = {v["venue_id"] for v in vs}

        def check(form: DiscoveredPages, ids: set[str] = ids) -> list[str]:
            errs = []
            for p in form.pages:
                if not p.url.startswith("http"):
                    errs.append(f"{p.url}: not a URL")
                bad = set(p.applies_to) - ids - {"all"}
                if bad:
                    errs.append(f"{p.url}: unknown venue_ids {sorted(bad)}")
            return errs
        for n in (1, 2):
            jobs.append((setter, n, user, check))

    def run(job: tuple) -> tuple[str, int, dict | None]:
        setter, n, user, check = job
        res = get_form(client, "discover", f"{setter}#{n}", INSTRUCTIONS, user, DiscoveredPages, check,
                       effort="medium", tools=[{"type": "web_search"}])
        out = LIB / "discovery" / f"{get_slug(setter)}_{n}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res.model_dump(), indent=1))
        print(f"{setter} #{n}: accepted={res.accepted} pages={len(res.form['pages']) if res.form else 0} "
              f"{res.seconds}s", flush=True)
        return setter, n, res.form if res.accepted else None

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(run, jobs))
    set_from_saved(reg, [s for s, _, _ in results])
    set_registry(reg)
    print(f"registry: {len(reg)} pages")


if __name__ == "__main__":
    main(sys.argv[1].split(","), rebuild="--rebuild" in sys.argv)
