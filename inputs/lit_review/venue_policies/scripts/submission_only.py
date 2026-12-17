"""For the chapter papers that miss an obligation (C1, liberal reading), find whether any missed item was asked only
at submission (a cover letter or the submission system), which the published paper cannot show.

For each such paper, the primary-layer clauses in force at the published date are scored again exactly as score.py
scores C1 (liberal leniency, every wording level), and each clause the paper does not meet or only partly meets is
listed with the places it names. A clause that names no place takes the places of the same policy version's
disclosure-of-use clauses for an overlapping use (the sentence that says where the use is disclosed, for example
Frontiers' "This explanation must list the name, version, model, and source" after "such use must be acknowledged in
the acknowledgements section ... and the methods section"). A missed clause is submission-only when every place it
names, or takes, is one the published paper cannot show (not in score.PLACE_FIELD). A paper counts when one of its
missed obligation items has only submission-only clauses.

Reads (read-only): data/library/out/chapter/paper_variables.csv, data/library/selections.json, the adjudicated
policy and paper codes (through score.py). Writes data/library/out/chapter/submission_only_misses.csv, one row per
paper and missed clause. No model calls.
Exports: Miss, get_misses, get_summary, set_misses. Side effects: set_misses writes the CSV.
Run: python3 submission_only.py (from scripts/)
"""

from __future__ import annotations

import csv
import json
from typing import Any

from pydantic import BaseModel, Field

import score as S
from verbs import READINGS

SOURCE = "adjudicated"
CHAPTER = S.LIB / "out" / "chapter"
OUT = CHAPTER / "submission_only_misses.csv"
OBLIGATION = 3


class Miss(BaseModel):
    """One clause a paper that misses an obligation does not meet, with where the clause asks for the item."""

    paper_key: str = Field(..., description="Chapter paper key")
    venue_id: str = Field(..., description="Venue id in venues.json")
    topic: str = Field(..., description="Disclosure item, such as disclose_version")
    level: int = Field(..., description="Wording level: 3 obligation, 2 expectation, 1 request")
    status: str = Field(..., description="not met or partly met")
    places_named: str = Field(..., description="Places the clause itself names, comma-separated")
    places_used: str = Field(..., description="Places used: the named ones, or those taken from the disclosure clause")
    place_source: str = Field(..., description="'clause' or 'disclosure clause of the same version'")
    submission_only: bool = Field(..., description="Every place used is one the published paper cannot show")
    quote: str = Field(..., description="The clause wording")


def get_paper_clauses(key: str, venue_id: str, selections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the assessed primary-layer clauses at the published date for one paper, scored as C1 is (liberal, any
    wording level). Reads the codes through score.py."""
    rows = [r for r in selections if r["venue_id"] == venue_id and r["target"] == f"{key}:published"]
    layer = [r for r in rows if S.get_row_layer(r, SOURCE) in S.LAYERS["primary"]]
    clauses, _ = S.get_clauses(layer, SOURCE)
    cols = S.get_policy_columns(layer, SOURCE)
    paper = S.get_form("paper", SOURCE, key)
    if paper is None:
        raise ValueError(f"paper {key} has no adjudicated coding")
    _, assessed = S.get_outcome(clauses, paper, READINGS["broad"], cols["policy_status"], leniency="liberal")
    return assessed


def get_places(c: dict[str, Any], assessed: list[dict[str, Any]]) -> tuple[list[str], str]:
    """Return (places, source) for a clause: its own places, or the places of the same version's disclose_use
    clauses whose uses overlap. Pure."""
    if c["places"]:
        return list(c["places"]), "clause"
    uses = set(c.get("applies_to") or [])
    taken = sorted({pl for a in assessed if a["topic"] == "disclose_use" and a["version_id"] == c["version_id"]
                    and uses & set(a.get("applies_to") or []) for pl in a["places"]})
    return taken, "disclosure clause of the same version"


def get_misses() -> list[Miss]:
    """Return every missed clause of every chapter paper that misses an obligation (C1, liberal). Reads inputs."""
    with (CHAPTER / "paper_variables.csv").open(newline="", encoding="utf-8") as fh:
        papers = [r for r in csv.DictReader(fh) if r["in_chapter"] == "yes"
                  and r["C1_compliance"] == "misses an obligation"]
    selections = json.loads((S.LIB / "selections.json").read_text())
    out: list[Miss] = []
    for p in sorted(papers, key=lambda r: r["paper_key"]):
        assessed = get_paper_clauses(p["paper_key"], p["venue_id"], selections)
        seen: set[tuple[str, str]] = set()
        for c in assessed:
            if c["status"] not in ("not met", "partly met") or (c["topic"], c["quote"]) in seen:
                continue
            seen.add((c["topic"], c["quote"]))
            places, src = get_places(c, assessed)
            out.append(Miss(paper_key=p["paper_key"], venue_id=p["venue_id"], topic=c["topic"], level=c["level"],
                            status=c["status"], places_named=",".join(c["places"]), places_used=",".join(places),
                            place_source=src,
                            submission_only=bool(places) and all(pl not in S.PLACE_FIELD for pl in places),
                            quote=c["quote"]))
    return out


def get_summary(misses: list[Miss]) -> tuple[int, list[str], list[str]]:
    """Return (papers that miss an obligation, papers with a missed obligation item asked only at submission, papers
    with a missed clause whose place could not be found). Pure."""
    papers = sorted({m.paper_key for m in misses})
    hit = []
    for k in papers:
        items = {m.topic for m in misses if m.paper_key == k and m.level == OBLIGATION}
        if any(all(m.submission_only for m in misses if m.paper_key == k and m.topic == t) for t in items):
            hit.append(k)
    unplaced = sorted({m.paper_key for m in misses if not m.places_used})
    return len(papers), hit, unplaced


def set_misses() -> list[Miss]:
    """Write submission_only_misses.csv and return the misses. Side effect: writes OUT."""
    misses = get_misses()
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(Miss.model_fields))
        w.writeheader()
        w.writerows(m.model_dump() for m in misses)
    return misses


if __name__ == "__main__":
    n, hit, unplaced = get_summary(set_misses())
    print(f"{len(hit)} of {n} papers missed an obligation item asked only at submission: {', '.join(hit) or 'none'}")
    print(f"missed clauses with no place found: {', '.join(unplaced) or 'none'}")
