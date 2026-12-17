"""Classify a policy clause's verbatim operative phrase into a directive strength by a fixed word table.

The table is data/library/verb_table.csv (order, pattern, level, label). Rows are tried in order and the first
regular expression that matches the normalized phrase wins, so exemptions ("does not need to"), consequence
statements, contingent requests and hedged obligations are caught before the plain obligation words they
contain. Levels: 3 obligation, 2 expectation, 1 request, 0 no requirement (permission, exemption, consequence
statement, contingent request, navigation). A phrase where a later row matches separate words at a different
level ("should only be used", "must disclose ... could lead to rejection") carries two forces and is returned
as "mixed wording" with level None, for inline review. A phrase that matches no row is classified by its grammatical form when that form has a fixed
rule (an imperative is an expectation), and is otherwise "unclassified" with level None, for inline review.

Readings used downstream: strict counts level 3, expectation counts level 2 or more, broad counts level 1 or
more. Level 0 (permission) never creates a requirement.

Exports: get_table, get_strength, LEVEL_NAMES, READINGS.

Reads the table file once per process. No other side effects.
"""

from __future__ import annotations

import csv
import re
from functools import cache

from models import DATA

TABLE = DATA / "library" / "verb_table.csv"
LEVEL_NAMES = {3: "obligation", 2: "expectation", 1: "request", 0: "no requirement"}
READINGS = {"strict": 3, "expectation": 2, "broad": 1}
FORM_RULES = {"imperative": (2, "imperative")}


@cache
def get_table() -> tuple[tuple[re.Pattern[str], int, str], ...]:
    """Return the verb table as (compiled pattern, level, label) rows in order."""
    with TABLE.open(newline="", encoding="utf-8") as fh:
        rows = sorted(csv.DictReader(fh), key=lambda r: int(r["order"]))
    return tuple((re.compile(r["pattern"]), int(r["level"]), r["label"]) for r in rows)


def get_normalized(phrase: str) -> str:
    """Return the phrase lower-cased, whitespace-collapsed, with curly apostrophes straightened and negative
    contractions expanded ("can't" to "cannot", "won't" to "will not", "doesn't" to "does not")."""
    low = re.sub(r"\s+", " ", phrase.lower().replace("’", "'")).strip()
    low = re.sub(r"\bcan't\b", "cannot", low)
    low = re.sub(r"\bwon't\b", "will not", low)
    low = re.sub(r"\bshan't\b", "shall not", low)
    return re.sub(r"\b(\w+)n't\b", r"\1 not", low)


def get_strength(phrase: str, form: str) -> tuple[int | None, str]:
    """Return (level, label) for an operative phrase and its grammatical form."""
    low = get_normalized(phrase)
    hits = [(m.span(), level, label) for rx, level, label in get_table() if (m := rx.search(low))]
    if hits:
        (start, end), level, label = hits[0]
        if any(lv != level and (e <= start or s >= end) for (s, e), lv, _ in hits[1:]):
            return None, "mixed wording"
        return level, label
    if form in FORM_RULES:
        return FORM_RULES[form]
    return None, "unclassified"
