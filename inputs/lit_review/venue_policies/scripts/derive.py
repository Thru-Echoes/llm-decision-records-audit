"""Compute every derived venue-policy column from a coder's primitives (schema version 2).

Agents submit primitives only. This module turns a VenueRecord into derived policy-row and paper-row columns:
the flat disclose and location columns, G4a under the rubric crosswalk and five alternatives, the paper
outcome category, G4b under the rubric crosswalk and seven alternatives, counts, capture gaps, and a separate
reporting-completeness score. The rules are stated in agent/CODEBOOK.md section "Derived columns" and are the
only place these values come from.

Exports: get_snapshot_time, get_policy_derived, get_paper_derived, get_record_derived.

No side effects.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from agent_schema import PaperRow, PolicyRow, Requirement, VenueRecord

DISCLOSURE_KINDS = {"disclose_use", "disclose_tool_name", "disclose_version", "disclose_provider", "disclose_purpose",
                    "disclose_prompts", "disclose_date_of_use", "disclose_sections_affected", "disclose_verification",
                    "disclose_other", "disclosure_location", "declaration_statement"}
ITEM_FOR_KIND = {"disclose_tool_name": "d_all_reported_tools_named", "disclose_version": "d_versions_given",
                 "disclose_provider": "d_provider_given", "disclose_date_of_use": "d_access_dates_given",
                 "disclose_prompts": "d_prompts_disclosed", "disclose_purpose": "d_purpose_described",
                 "disclose_verification": "d_verification_described"}
REPORTING_ITEMS = ("d_all_reported_tools_named", "d_versions_given", "d_provider_given", "d_access_dates_given",
                   "d_parameters_given", "d_prompts_disclosed", "d_purpose_described", "d_verification_described")
OTHER_KEYWORDS = (("parameter", "d_parameters_given"), ("setting", "d_parameters_given"),
                  ("temperature", "d_parameters_given"), ("prompt", "d_prompts_disclosed"),
                  ("version", "d_versions_given"), ("date", "d_access_dates_given"),
                  ("provider", "d_provider_given"), ("verif", "d_verification_described"))
PLACE_FIELD = {"methods": "d_ai_in_methods", "acknowledgments": "d_ai_in_acknowledgments",
               "declaration_section": "d_ai_statement_present", "references_citation": "d_ai_cited_in_references"}


def get_snapshot_time(snapshot_id: str) -> datetime | None:
    """Return the capture time encoded in a snapshot id '<archive>_<YYYYMMDDhhmmss>_<slug>', or None."""
    parts = snapshot_id.split("_")
    try:
        return datetime.strptime(parts[1], "%Y%m%d%H%M%S")
    except (IndexError, ValueError):
        return None


def get_date(iso: str) -> date | None:
    """Return a date from YYYY-MM-DD, or None."""
    try:
        return date.fromisoformat(iso[:10])
    except ValueError:
        return None


def get_force(reqs: list[Requirement], kinds: set[str]) -> str:
    """Return the strongest modality among requirements of the given kinds: mandatory, recommended, or none."""
    mods = {r.modality for r in reqs if r.kind in kinds}
    if "mandatory" in mods:
        return "mandatory"
    if "recommended" in mods:
        return "recommended"
    return "none"


def get_policy_derived(row: PolicyRow, ledger: dict[str, Requirement]) -> dict[str, Any]:
    """Return the derived columns of one policy row."""
    reqs = [ledger[i] for i in row.requirement_ids if i in ledger]
    unknown = row.p_policy_text_found == "unknown"
    out: dict[str, Any] = {"target": row.target}
    target_day = get_date(row.target_date)
    gaps = []
    for sid in row.snapshot_ids:
        t = get_snapshot_time(sid)
        if t and target_day:
            gaps.append((target_day - t.date()).days)
    ai_snaps = {s for r in reqs for s in r.snapshot_ids} & set(row.snapshot_ids)
    ai_gaps = [(target_day - t.date()).days for s in ai_snaps if (t := get_snapshot_time(s)) and target_day]
    out["capture_gap_days_max"] = max(gaps) if gaps else None
    out["capture_gap_days_ai_text"] = max(ai_gaps) if ai_gaps else None
    gap = out["capture_gap_days_ai_text"] if ai_gaps else out["capture_gap_days_max"]
    out["temporal_support"] = ("no capture" if gap is None else "within 180 days" if gap <= 180 else "over 180 days")
    for kind in sorted(DISCLOSURE_KINDS - {"disclosure_location"}):
        out[f"p_{kind}"] = "unknown" if unknown else get_force(reqs, {kind})
    loc_reqs = [r for r in reqs if r.kind == "disclosure_location" and r.modality in ("mandatory", "recommended")]
    for place in ("methods", "acknowledgments", "declaration_section", "cover_letter_or_submission",
                  "references_citation", "figure_caption", "other"):
        mods = {r.modality for r in loc_reqs if place in r.places}
        out[f"p_loc_{place}"] = "unknown" if unknown else ("mandatory" if "mandatory" in mods else
                                                           "recommended" if mods else "none")
    out["p_ai_not_author"] = "unknown" if unknown else ("yes" if any(r.kind == "no_ai_author" for r in reqs) else "no")
    out["p_restrict_ai_images"] = "unknown" if unknown else ("yes" if any(r.kind == "no_ai_images" for r in reqs) else "no")
    out["p_restrict_confidential_upload"] = "unknown" if unknown else (
        "yes" if any(r.kind == "no_confidential_upload" for r in reqs) else "no")
    force = get_force(reqs, DISCLOSURE_KINDS)
    covers = row.p_covers_research_use == "yes" and row.p_excludes_research_use != "yes"
    if unknown:
        g4a = "unknown"
    elif row.p_policy_text_found == "no":
        g4a = "0"
    elif force in ("mandatory", "recommended") and covers:
        g4a = "2"
    else:
        g4a = "1"
    u = "unknown"
    out.update({
        "disclosure_force": u if unknown else force,
        "g4a_rubric": g4a,
        "g4a_alt_any_author_ai_text": u if unknown else ("yes" if row.p_policy_text_found == "yes" else "no"),
        "g4a_alt_disclosure_mandatory": u if unknown else ("yes" if force == "mandatory" else "no"),
        "g4a_alt_disclosure_mandatory_or_recommended": u if unknown else ("yes" if force != "none" else "no"),
        "g4a_alt_covers_research_use": u if unknown else ("yes" if covers else "no"),
        "g4a_alt_venue_own_text": u if unknown else (
            "yes" if set(row.p_policy_levels) & {"journal", "conference", "series"} else "no"),
        "g4a_alt_mandatory_disclosure_clause_count": None if unknown else sum(
            r.modality == "mandatory" and r.kind in DISCLOSURE_KINDS for r in reqs),
    })
    return out


def get_outcome(row: PolicyRow | None, ledger: dict[str, Requirement], paper: PaperRow,
                include_recommended: bool = False, unclear_as_applicable: bool = False) -> str:
    """Return the paper's disclosure outcome category against one policy row."""
    if row is None or row.p_policy_text_found == "unknown":
        return "historical policy unknown"
    if row.p_policy_text_found == "no":
        return "no policy"
    if row.page_coverage == "incomplete" and row.p_policy_text_found != "yes":
        return "indeterminate: incomplete page coverage"
    mods = ("mandatory", "recommended") if include_recommended else ("mandatory",)
    reqs = [ledger[i] for i in row.requirement_ids if i in ledger
            and ledger[i].kind in DISCLOSURE_KINDS and ledger[i].modality in mods]
    if not reqs:
        return ("indeterminate: incomplete page coverage" if row.page_coverage == "incomplete"
                else "no mandatory disclosure requirement")
    by_id = {a.req_id: a for a in paper.assessments}
    states: list[str] = []
    for r in reqs:
        a = by_id.get(r.req_id)
        if a is None:
            states.append("unclear")
            continue
        applicable = a.applicable == "yes" or (unclear_as_applicable and a.applicable == "unclear")
        if a.applicable == "no":
            states.append("not applicable")
        elif not applicable:
            states.append("unclear")
        elif applicable:
            states.append(a.status if a.status != "not applicable" else "unclear")
    if "not met" in states:
        return "breached"
    if "partly met" in states:
        return "partly satisfied"
    if row.page_coverage == "incomplete":
        return "indeterminate: incomplete page coverage"
    if all(s == "not applicable" for s in states):
        return "use outside policy scope"
    if "unclear" in states:
        return "indeterminate"
    if "met" not in states:
        return "not assessable from published paper"
    if "not assessable" in states:
        return "published disclosure satisfies observable requirements"
    return "published disclosure satisfies requirements"


def get_paper_derived(paper: PaperRow, rows: dict[str, PolicyRow], ledger: dict[str, Requirement],
                      policy_derived: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Return the derived columns of one paper."""
    key = paper.paper_key
    pub = rows.get(f"{key}:published")
    out: dict[str, Any] = {"paper_key": key, "policy_target_primary": f"{key}:published"}
    outcome = get_outcome(pub, ledger, paper)
    end = rows.get(f"{key}:published_end")
    end_outcome = get_outcome(end, ledger, paper) if end else None
    if end_outcome is not None and end_outcome != outcome:
        outcome = "indeterminate: publication date interval"
    out["outcome_primary"] = outcome
    out["outcome_include_recommended"] = get_outcome(pub, ledger, paper, include_recommended=True)
    out["outcome_unclear_as_applicable"] = get_outcome(pub, ledger, paper, unclear_as_applicable=True)
    for t in ("received", "accepted"):
        r = rows.get(f"{key}:{t}")
        out[f"outcome_at_{t}"] = get_outcome(r, ledger, paper) if r else f"no {t} date"
    out["outcome_published_interval_start"] = get_outcome(pub, ledger, paper)
    out["outcome_published_interval_end"] = end_outcome if end_outcome is not None else "date exact"
    g4a = policy_derived.get(f"{key}:published", {}).get("g4a_rubric", "unknown")
    out["g4a_rubric_at_publication"] = g4a
    reqs_pub = [ledger[i] for i in (pub.requirement_ids if pub else []) if i in ledger and ledger[i].modality == "mandatory"]
    assessed = {a.req_id: a for a in paper.assessments}
    applicable_mand = [r for r in reqs_pub if r.req_id in assessed and assessed[r.req_id].applicable != "no"]
    required_items = {ITEM_FOR_KIND[r.kind] for r in applicable_mand if r.kind in ITEM_FOR_KIND}
    for r in applicable_mand:
        if r.kind == "disclose_other":
            low = r.wording.lower()
            required_items |= {item for word, item in OTHER_KEYWORDS if word in low}
    full_items = [i for i in REPORTING_ITEMS if getattr(paper, i) == "full"]
    out["reporting_completeness_full_items"] = len(full_items)
    out["full_items_beyond_requirements"] = len([i for i in full_items if i not in required_items])
    exceeds = out["full_items_beyond_requirements"] >= 2
    if g4a == "0":
        g4b = "NA"
    elif g4a == "unknown" or outcome.startswith(("historical policy unknown", "indeterminate", "not assessable")):
        g4b = "unknown"
    elif outcome in ("breached", "partly satisfied"):
        g4b = "0"
    else:
        g4b = "2" if exceeds else "1"
    out["g4b_rubric"] = g4b
    literal = {"published disclosure satisfies requirements": "meets",
               "published disclosure satisfies observable requirements": "meets observable",
               "breached": "does not meet", "partly satisfied": "partly meets",
               "no mandatory disclosure requirement": "no requirement", "use outside policy scope": "no requirement",
               "no policy": "no policy", "historical policy unknown": "unknown", "indeterminate": "unknown",
               "indeterminate: incomplete page coverage": "unknown", "not assessable from published paper": "unknown",
               "indeterminate: publication date interval": "unknown"}
    out["g4b_alt_literal"] = literal[outcome]
    out["g4b_alt_scope_aware"] = outcome
    out["g4b_alt_include_recommended"] = out["outcome_include_recommended"]
    out["g4b_alt_unclear_as_applicable"] = out["outcome_unclear_as_applicable"]
    out["g4b_alt_at_received"] = out["outcome_at_received"]
    out["g4b_alt_at_accepted"] = out["outcome_at_accepted"]

    loc_reqs = [r for r in reqs_pub if r.kind == "disclosure_location"
                and r.req_id in assessed and assessed[r.req_id].applicable != "no"]
    loc_unclear = any(assessed[r.req_id].applicable == "unclear" for r in loc_reqs)
    if pub is None or pub.p_policy_text_found != "yes":
        strict = "no policy" if pub is not None and pub.p_policy_text_found == "no" else "unknown"
    elif not loc_reqs:
        strict = "no location required"
    else:
        places = {p for r in loc_reqs for p in r.places if p in PLACE_FIELD}
        unobservable = {p for r in loc_reqs for p in r.places if p not in PLACE_FIELD}
        present = {p for p in places if getattr(paper, PLACE_FIELD[p]) == "yes"}
        unclear = {p for p in places if getattr(paper, PLACE_FIELD[p]) == "unclear"}
        if loc_unclear:
            strict = "unclear"
        elif not places:
            strict = "not assessable"
        elif unclear and present | unclear == places:
            strict = "unclear"
        else:
            strict = "meets" if present == places else "does not meet"
            if unobservable and strict == "meets":
                strict = "meets observable places"
    out["g4b_alt_location_strict"] = strict
    by_id = {a.req_id: a for a in paper.assessments}
    states = [by_id[r.req_id].status for r in reqs_pub if r.kind in DISCLOSURE_KINDS and r.req_id in by_id
              and by_id[r.req_id].applicable == "yes"]
    out["c_requirements_applicable"] = len(states)
    out["c_requirements_met"] = states.count("met")
    out["c_requirements_not_met"] = states.count("not met") + states.count("partly met")
    out["c_requirements_not_assessable"] = states.count("not assessable")
    return out


def get_record_derived(record: VenueRecord) -> dict[str, Any]:
    """Return {'policy': {target: columns}, 'paper': {paper_key: columns}} for a venue record."""
    ledger = {r.req_id: r for r in record.requirements}
    rows = {r.target: r for r in record.policy_rows}
    policy = {t: get_policy_derived(r, ledger) for t, r in rows.items()}
    papers = {p.paper_key: get_paper_derived(p, rows, ledger, policy) for p in record.paper_rows}
    return {"policy": policy, "paper": papers}
