"""Check a reading pass or review against its packet, and derive the paper-level measures. No model calls.

Checks (both versions): the output parses into the shared format (schema.py); every non-empty evidence quote appears
verbatim in the packet text (whitespace, quote marks and dashes normalized); every text-form item has a quote or names
a file the packet lists; every link in the packet is answered. Version 2 adds: every picture in the packet is listed
as viewed, and the packet was read in full.

Measures, from the paper's own material only:
- narrow: any part only in an image or in text that does not extract intact (mechanisms M1, M2); broad: any of M1-M4.
- version 4, per part: the form of its most complete version (form) and whether that version cannot be read as text
  (unreadable_part: only in an image, or text that does not extract).
- version 3, per part: its status is the reader's overall verdict across the study (status_from_items keeps the
  version-2 derivation beside it).
- version 2, per part (prompt, output, code, settings): its status, the strongest coverage among its items, ordered
  none < description_only < example_only < partial < likely_complete; whether it is given under the liberal reading
  (any verbatim wording: example_only, partial or likely_complete) and the conservative reading (likely_complete
  only); and the narrow and broad measures restricted to what each reading counts as given.

Exports: get_norm, get_check, get_measures, get_findings. Pure apart from reading files.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from chapter1.machine_readable.schema import (COVERAGE_ORDER, Findings, FindingsV2, FindingsV3, FindingsV4, ItemV2,
                                              get_mechanism)

PARTS = ("prompt", "output", "code", "settings")
LIBERAL = {"example_only", "partial", "likely_complete"}
CONSERVATIVE = {"likely_complete"}


def get_norm(text: str) -> str:
    """Return text with whitespace collapsed and quotes and dashes made plain, for verbatim matching. Pure."""
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("–", "-"), ("—", "-"),
                 ("­", "")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip().lower()


def get_check(findings: Findings | FindingsV2, packet: str, images: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Return the checks of one paper's findings against its packet text (and, for version 2, its picture list). Pure."""
    norm = get_norm(packet)
    bad_quotes = [f"{i.part} at {i.where}" for i in findings.items
                  if i.evidence_quote and get_norm(i.evidence_quote) not in norm]
    unsupported = [f"{i.part} at {i.where}" for i in findings.items
                   if i.form == "text" and not i.evidence_quote and get_norm(i.where.split("file")[-1]) not in norm]
    listed = set(re.findall(r"^- ([^:\n]+?): \.\.\.", packet, flags=re.M))
    out: dict[str, Any] = {"items": len(findings.items),
                           "quotes_checked": sum(1 for i in findings.items if i.evidence_quote),
                           "quotes_not_verbatim": bad_quotes, "text_items_without_evidence": unsupported,
                           "links_not_answered": sorted(listed - {c.link for c in findings.links})}
    if isinstance(findings, FindingsV2):
        viewed = {get_norm(v) for v in findings.images_viewed}
        out["images_not_viewed"] = [i["label"] for i in (images or []) if get_norm(i["label"]) not in viewed]
        out["packet_read_all"] = findings.packet_read.strip().lower() == "all"
    return out


def get_measures(findings: Findings | FindingsV2) -> dict[str, Any]:
    """Return the paper-level measures from the paper's own material. Pure."""
    own = [i for i in findings.items if i.own_material]
    m: dict[str, Any] = {
        "narrow": any(get_mechanism(i.form) in ("M1", "M2") for i in own),
        "broad": any(get_mechanism(i.form) for i in own),
        "mechanisms_by_part": {p: sorted({get_mechanism(i.form) for i in own if i.part == p} - {""})
                               for p in PARTS if any(i.part == p for i in own)},
        "own_links": sorted(c.link for c in findings.links if c.own_material)}
    if isinstance(findings, FindingsV2):
        own2 = [i for i in findings.items if isinstance(i, ItemV2) and i.own_material]
        by_items = {p: max((i.coverage for i in own2 if i.part == p), key=COVERAGE_ORDER.index, default="none")
                    for p in PARTS}
        verdicts = {v.part: v.coverage for v in findings.parts} if isinstance(findings, (FindingsV3, FindingsV4)) else {}
        if isinstance(findings, FindingsV4):  # version 4: machine readability per part, from the part's best version
            forms = {v.part: v.form for v in findings.parts}
            m["form"] = {p: forms.get(p, "not_given") for p in PARTS}
            m["unreadable_part"] = {p: m["form"][p] in ("image", "text_not_extractable") for p in PARTS}
        status = {p: verdicts.get(p, by_items[p]) for p in PARTS}  # version 3: the reader's overall verdict
        m["status"], m["status_from_items"] = status, by_items
        for name, given in (("liberal", LIBERAL), ("conservative", CONSERVATIVE)):
            counted = [i for i in own2 if i.coverage in given]
            m[f"given_{name}"] = {p: status[p] in given for p in PARTS}
            m[f"narrow_{name}"] = any(get_mechanism(i.form) in ("M1", "M2") for i in counted)
            m[f"broad_{name}"] = any(get_mechanism(i.form) for i in counted)
        m["absent_parts"] = sorted(p for p in PARTS if status[p] == "none")
    else:
        m["absent_parts"] = sorted(findings.absent_parts)
    return m


def get_findings(path: Path) -> Findings | FindingsV2 | FindingsV3 | FindingsV4:
    """Return the findings in a saved pass or review file (a review's settled findings), version 2 or 1.
    Reads the file."""
    data = json.loads(path.read_text())
    body = data["settled"] if "settled" in data else data
    if "parts" in body:
        if body["parts"] and "form" in body["parts"][0]:
            return FindingsV4.model_validate(body)
        return FindingsV3.model_validate(body)
    return FindingsV2.model_validate(body) if "images_viewed" in body else Findings.model_validate(body)
