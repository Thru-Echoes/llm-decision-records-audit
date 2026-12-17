"""Build the venue list: one row per distinct normalized venue, resolved to its publisher and policy setter.

Reads the 93-paper index and the cached Crossref records (run get_crossref.py first). Venue names are
normalized for case, spacing, '&' against 'and', and the two spellings of Applied Sciences. The publisher
comes from the Crossref 'publisher' field of the venue's papers. The policy setter is the publisher unless a
society publishes through it (POLICY_SETTER below names those cases and why).

Side effects: writes data/venues.csv and data/venues.json.

Run: python3 build_venues.py
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict

from models import DATA, INDEX_CSV, Venue

# Distinct index strings that name one venue.
ALIASES = {"APPLIED SCIENCES (SWITZERLAND)": "APPLIED SCIENCES-BASEL"}

# Crossref publisher string -> (publisher, policy setter). The policy setter differs from the publisher only
# where a society owns the venue and sets its own authorship policy.
PUBLISHER_NAMES = {
    "MDPI AG": "MDPI",
    "Elsevier BV": "Elsevier",
    "Springer Science and Business Media LLC": "Springer Nature",
    "Springer Nature Switzerland": "Springer Nature",
    "Springer Nature Singapore": "Springer Nature",
    "Institute of Electrical and Electronics Engineers (IEEE)": "IEEE",
    "American Chemical Society (ACS)": "ACS",
    "Public Library of Science (PLoS)": "PLOS",
    "Frontiers Media SA": "Frontiers",
    "Informa UK Limited": "Taylor & Francis",
}
POLICY_SETTER = {
    "American Geophysical Union (AGU)": ("AGU (published with Wiley)", "AGU",
                                         "AGU journals follow AGU publication policies"),
}


def get_normalized(name: str) -> str:
    """Return a venue name normalized for case, spacing, and '&' against 'and'."""
    s = re.sub(r"\s+", " ", name.strip().upper().replace("&", " AND "))
    s = re.sub(r"\s+", " ", s)
    return ALIASES.get(s, ALIASES.get(name.strip().upper(), s))


def get_slug(name: str) -> str:
    """Return a filesystem-safe slug for a venue name."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60]


def get_venues() -> list[Venue]:
    """Return one Venue per normalized venue name, with publisher resolved from Crossref."""
    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    with INDEX_CSV.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            groups[get_normalized(row["journal"])].append(row)
    venues = []
    for name, rows in sorted(groups.items()):
        pubs = sorted({json.loads((DATA / "crossref" / f"{r['paper_key']}.json").read_text()).get("publisher", "")
                       for r in rows})
        raw = pubs[0] if len(pubs) == 1 else " | ".join(pubs)
        publisher = PUBLISHER_NAMES.get(raw, raw)
        setter, source = publisher, f"Crossref publisher field: {raw}"
        if raw in POLICY_SETTER:
            publisher, setter, why = POLICY_SETTER[raw]
            source += f"; {why}"
        kinds = {r["document_type"] for r in rows}
        kind = "proceedings" if any("onference" in k or "roceedings" in k for k in kinds) else "journal"
        venues.append(Venue(
            venue_id=get_slug(name), venue_name=name, original_strings=sorted({r["journal"] for r in rows}),
            venue_kind=kind, publisher=publisher, policy_setter=setter, resolution_source=source,
            paper_keys=sorted(r["paper_key"] for r in rows), document_types=sorted(kinds),
            years=sorted({int(r["year"]) for r in rows}),
        ))
    return venues


def set_outputs(venues: list[Venue]) -> None:
    """Write data/venues.csv (list fields joined with ' | ') and data/venues.json. Side effect: writes files."""
    dumped = [v.model_dump() for v in venues]
    flat = [{k: " | ".join(map(str, x)) if isinstance(x, list) else x for k, x in d.items()} for d in dumped]
    with (DATA / "venues.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(flat[0]))
        writer.writeheader()
        writer.writerows(flat)
    (DATA / "venues.json").write_text(json.dumps(dumped, indent=1))


def main() -> None:
    venues = get_venues()
    set_outputs(venues)
    setters = {v.policy_setter for v in venues}
    print(f"{len(venues)} venues, {len(setters)} policy setters")


if __name__ == "__main__":
    main()
