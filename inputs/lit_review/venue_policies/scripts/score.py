"""Join coded policy versions and paper profiles into venue-by-date policy columns and paper outcomes.

Nothing here is coded by a model. For each venue and target date, the pages in force are read from
data/library/selections.json, each page's version is looked up in data/library/policy_codes/<source>/, and
every clause's directive strength comes from verbs.py. Each paper's profile comes from
data/library/paper_codes/<source>/. <source> is "final" for the reported tables, or "coder1" / "coder2" to
score one coder's forms alone (used to measure how much the coders' differences change the endpoints).

Readings of policy wording (verbs.READINGS): strict counts obligation wording only (level 3), expectation
counts levels 2 and 3, broad counts levels 1 to 3. Permission wording (level 0) never creates a requirement.
Scope readings: the main reading applies each clause to the uses coders read in it. The wide-scope reading
(category_wide_scope) applies a clause to every use it does not explicitly exclude when its scope wording
refers only to the manuscript or work in general (scope_names_uses "no", e.g. "in the preparation of a
manuscript"), and the narrow-scope reading (category_narrow_scope) applies the same clauses to writing only.
Clauses whose scope wording names kinds of use keep their coded scope. scope_changes_category is "yes" when
the narrow and wide readings differ. The open-list reading (category_open_list) applies a clause to every use
when its scope wording names kinds of use only as an explicitly open list ("including but not limited to text,
figures, images, and code"), where the main reading keeps the listed uses. open_list_changes_category is
"yes" when it differs from the main reading.
Lenient readings: the liberal reading (category_liberal, with g4b_<strength>_liberal and missed_items_liberal)
counts a requirement for a dedicated AI statement or for a particular place as met whenever the paper discloses
its AI use anywhere, so only the content of the disclosure (tool, version, purpose and so on) can be missed.
category_liberal_narrow_scope and category_liberal_open_list combine it with those scope readings. The
any-disclosure reading (category_any_disclosure) counts every disclosure requirement as met when the paper
discloses its AI use anywhere, an upper bound.
Under the liberal reading at the published date, ask_<topic> and gave_<topic> give, for each disclosure topic, the
strongest wording that applies to the paper's uses and the worst status of the paper against it (get_item_columns),
and category_liberal_at_received and category_liberal_at_accepted give the liberal category at those dates.
gave_strict_<topic> gives the same status without leniency for the two form topics (FORM_TOPICS).
Content reading: the name-plus-version reading (category_name_plus_version) adds a version requirement to
every tool-name clause whose wording leaves the content undefined (data/library/implied_topics.csv, e.g.
"product details").
Page layers: the main reading uses the venue's own pages (journal, setter and society) plus any page of the
hosting publisher whose version says it applies to every journal that publisher publishes (marker
covers_all_publisher_journals). "own pages" (suffix _own_pages) uses the venue's own pages only. "with
platform" (suffix _with_platform) adds every hosting-publisher page. Commentary pages (blogs) are listed in
clauses_in_force.csv but never score.

Paper category (the headline):
- "meets everything asked": no requirement at any strength is missed,
- "meets obligations, misses softer requests": nothing worded as an obligation is missed, but something
  worded as an expectation or request is,
- "misses an obligation": something worded as an obligation is missed or only partly met,
- "no disclosure requirement at any strength", "no policy text", "unknown", "unclear".

Outputs (data/library/out/<source>/): policy_by_target.csv, paper_outcomes.csv, clauses_in_force.csv,
review_items.csv (unclassified wording and unclear statuses), summary.json. JSON twins for the CSVs.

Exports: get_policy_columns, get_paper_columns, get_category, main.

Side effects: writes the files above.

Run: python3 score.py <source> [setter,...]
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from typing import Any

from library_schema import CONDUCT_TOPICS, DISCLOSURE_TOPICS, MARKERS, TOPICS
from models import DATA
from verbs import LEVEL_NAMES, READINGS, get_strength

LIB = DATA / "library"
OPEN_LIST = re.compile(r"including,? but not limited to", re.I)
LAYERS = {"primary": ("primary", "publisher-wide"), "with platform": ("primary", "publisher-wide", "secondary"),
          "own pages": ("primary",)}
LAYER_SUFFIX = {"primary": "", "with platform": "_with_platform", "own pages": "_own_pages"}
USE_MAP = {"use_writing_editing": {"writing"}, "use_translation": {"translation", "writing"},
           "use_data_processing": {"research"}, "use_content_generation_as_data": {"research"},
           "use_llm_object_of_study": {"research"}, "use_llm_in_built_system": {"research"},
           "use_literature_search_review": {"research"}, "use_code_generation": {"code"},
           "use_images_figures": {"images"}}
ITEM_FOR_TOPIC = {"disclose_tool_name": "all_tools_named", "disclose_version": "versions_given",
                  "disclose_provider": "provider_given", "disclose_purpose": "purpose_described",
                  "disclose_prompts": "prompts_disclosed", "disclose_date_of_use": "date_of_use_given",
                  "disclose_sections_affected": "sections_affected_described",
                  "disclose_verification": "verification_described"}
PLACE_FIELD = {"methods": "in_methods", "acknowledgments": "in_acknowledgments",
               "declaration_section": "in_declaration_section", "references_citation": "in_references",
               "figure_caption": "in_figure_caption", "other": "in_other_place"}
FORM_TOPICS = ("declaration_statement", "disclosure_location")
LENIENT_READINGS: dict[str, dict[str, Any]] = {
    "liberal": {"leniency": "liberal"},
    "liberal_narrow_scope": {"leniency": "liberal", "narrow_scope": True},
    "liberal_open_list": {"leniency": "liberal", "open_list": True},
    "any_disclosure": {"leniency": "any disclosure"}}
REPORTING_ITEMS = ("all_tools_named", "versions_given", "provider_given", "date_of_use_given", "parameters_given",
                   "prompts_disclosed", "purpose_described", "verification_described", "sections_affected_described")
STATUS_ORDER = ("not met", "partly met", "unclear", "not assessable", "met observable", "met")
EMPTY = {"has_author_ai_text": "no", "topics": {t: {"addressed": "no", "clauses": []} for t in TOPICS},
         "markers": {m: {"value": "no", "quote": ""} for m in MARKERS}}


def get_overrides() -> dict[str, Any]:
    """Return the inline adjudication overrides, or empty lists when there is no file."""
    path = LIB / "inline_overrides.json"
    return json.loads(path.read_text()) if path.exists() else {"papers": [], "wording": []}


def get_level(c: dict[str, Any], version_id: str, source: str) -> tuple[int | None, str]:
    """Return (level, label) for a clause: the word table, or for the adjudicated source an inline override. An
    override matches on version (or "*") and operative phrase, and when it gives quote_contains, only clauses whose
    quote contains that text, so a short phrase graded in one sentence does not regrade another."""
    if source == "adjudicated":
        for o in get_overrides()["wording"]:
            if (o["version_id"] in ("*", version_id) and o["operative_phrase"] == c["operative_phrase"]
                    and o.get("quote_contains", "") in c.get("quote", "")):
                return o["level"], o["label"] + " [inline]"
    return get_strength(c["operative_phrase"], c["phrase_form"])


def get_row_layer(r: dict[str, Any], source: str) -> str:
    """Return a selection row's scoring layer: a secondary page whose coded version says it applies to every
    journal of the publisher is "publisher-wide", any other row keeps its registry layer."""
    if r["layer"] != "secondary" or r["status"] != "ok":
        return r["layer"]
    form = get_form("policy", source, r["version_id"])
    mk = (form or {}).get("markers", {}).get("covers_all_publisher_journals", {})
    return "publisher-wide" if mk.get("value") == "yes" else "secondary"


def get_implied() -> list[tuple[re.Pattern[str], str, str]]:
    """Return (pattern, from_topic, implied_topic) rows of data/library/implied_topics.csv."""
    path = LIB / "implied_topics.csv"
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return [(re.compile(r["pattern"], re.I), r["from_topic"], r["implied_topic"]) for r in csv.DictReader(fh)]


def get_with_implied(clauses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return clauses plus a copy under the implied topic of each clause whose wording leaves content undefined."""
    extra = [{**c, "topic": to, "label": c["label"] + " [implied]"} for c in clauses for rx, frm, to in get_implied()
             if c["topic"] == frm and rx.search(c["quote"])]
    return clauses + extra


def get_form(kind: str, source: str, item_id: str) -> dict[str, Any] | None:
    """Return a coded form, the empty policy form for version 'none', or None when not coded.

    The 'adjudicated' source is the final form with inline paper overrides applied (wording overrides are
    applied in get_level).
    """
    if kind == "policy" and item_id == "none":
        return EMPTY
    if source == "adjudicated":
        form = get_form(kind, "final", item_id)
        if form is not None and kind == "paper":
            form = json.loads(json.dumps(form))
            for o in get_overrides()["papers"]:
                if o["paper_key"] == item_id:
                    field = form[o["field"]]
                    if isinstance(field, dict):
                        field["value"] = o["value"]
                        if o["value"] == "no":
                            field["quote"], field["section_heading"] = "", ""
                    else:
                        form[o["field"]] = o["value"]
        return form
    path = LIB / f"{kind}_codes" / source / f"{item_id}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    return data["form"] if "accepted" in data else data


def get_scoped(c: dict[str, Any], source: str) -> dict[str, Any]:
    """Return a clause with an inline scope override applied (adjudicated source only): an override whose
    quote_prefix starts the clause quote replaces its applies_to. Used where the coded scope lists a use the
    sentence's own context excludes, such as an image-section sentence coded as covering all research."""
    if source != "adjudicated":
        return c
    for o in get_overrides().get("scope", []):
        if c["quote"].startswith(o["quote_prefix"]):
            return {**c, "applies_to": o["applies_to"]}
    return c


def get_clauses(rows: list[dict[str, Any]], source: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Return (clauses in force with page and strength, ids of versions not coded) for selection rows."""
    out, missing = [], []
    for r in rows:
        if r["status"] != "ok":
            continue
        form = get_form("policy", source, r["version_id"])
        if form is None:
            missing.append(r["version_id"])
            continue
        for topic in TOPICS:
            for c in form["topics"][topic]["clauses"]:
                c = get_scoped(c, source)
                level, label = get_level(c, r["version_id"], source)
                out.append({"page_id": r["page_id"], "layer": r["layer"], "version_id": r["version_id"],
                            "snapshot_id": r["snapshot_id"], "topic": topic, "level": level, "label": label, **c})
    return out, missing


def get_markers(rows: list[dict[str, Any]], source: str) -> dict[str, str]:
    """Return each marker as 'yes' when any page version in force has it."""
    out = {m: "no" for m in MARKERS}
    for r in rows:
        form = get_form("policy", source, r["version_id"]) if r["status"] == "ok" else None
        if form:
            for m in MARKERS:
                if form["markers"][m]["value"] == "yes":
                    out[m] = "yes"
    return out


def get_covers_research(c: dict[str, Any]) -> bool:
    """Return whether a clause covers research use and does not exclude it."""
    return bool(set(c["applies_to"]) & {"research", "any", "unspecified"}) and "research" not in c["excludes"]


def get_status_of_policy(rows: list[dict[str, Any]], clauses: list[dict[str, Any]], missing: list[str]) -> str:
    """Return 'policy text found', 'no policy text' or 'unknown' for the pages in force."""
    if clauses:
        return "policy text found"
    if missing or not rows or any(r["status"] in ("archive unreachable", "no readable capture") for r in rows):
        return "unknown"
    if all(r["status"] != "ok" for r in rows):
        return "unknown"
    return "no policy text"


def get_policy_columns(rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
    """Return the derived policy columns for one venue, target and layer set."""
    clauses, missing = get_clauses(rows, source)
    status = get_status_of_policy(rows, clauses, missing)
    out: dict[str, Any] = {"policy_status": status, "n_pages": len(rows),
                           "n_pages_ok": sum(r["status"] == "ok" for r in rows),
                           "n_pages_no_capture_yet": sum(r["status"] == "no capture on or before" for r in rows),
                           "n_pages_unreadable_or_unreachable": sum(r["status"] in ("archive unreachable",
                                                                                     "no readable capture") for r in rows),
                           "pages_with_ai_text": ";".join(sorted({c["page_id"] for c in clauses})),
                           "versions_not_coded": ";".join(sorted(set(missing))),
                           "max_capture_gap_days": max([r["gap_days"] for r in rows if r["gap_days"] != ""], default="")}
    for topic in TOPICS:
        lv = [c["level"] for c in clauses if c["topic"] == topic and c["level"] is not None]
        out[f"{topic}_strength"] = LEVEL_NAMES[max(lv)] if lv else ("unclassified" if any(
            c["topic"] == topic for c in clauses) else "none")
        pages = {c["page_id"] for c in clauses if c["topic"] == topic}
        per_page = {p: max([c["level"] for c in clauses if c["topic"] == topic and c["page_id"] == p
                            and c["level"] is not None], default=-1) for p in pages}
        out[f"{topic}_pages_disagree"] = "yes" if len(set(per_page.values())) > 1 else "no"
    out |= {f"marker_{m}": v for m, v in get_markers(rows, source).items()}
    disc = [c for c in clauses if c["topic"] in DISCLOSURE_TOPICS]
    out["n_clauses"] = len(clauses)
    out["n_disclosure_clauses"] = len(disc)
    for lvl, name in LEVEL_NAMES.items():
        out[f"n_disclosure_clauses_{name.replace(' ', '_')}"] = sum(c["level"] == lvl for c in disc)
    out["n_disclosure_clauses_unclassified"] = sum(c["level"] is None for c in disc)
    out["n_topics_pages_disagree"] = sum(out[f"{t}_pages_disagree"] == "yes" for t in TOPICS)
    res = [c["level"] for c in disc if get_covers_research(c) and c["level"] is not None]
    out["disclosure_strength_research"] = LEVEL_NAMES[max(res)] if res else "none"
    for reading, t in READINGS.items():
        if status == "unknown":
            g = "unknown"
        elif status == "no policy text":
            g = "0"
        else:
            g = "2" if any(lv >= t for lv in res) else "1"
        out[f"g4a_{reading}"] = g
    return out


def get_paper_uses(p: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Return (use categories reported 'yes', use categories reported 'unclear')."""
    yes, unclear = set(), set()
    for f, cats in USE_MAP.items():
        if p[f]["value"] == "yes":
            yes |= cats
        elif p[f]["value"] == "unclear":
            unclear |= cats
    if p["use_other"].strip():
        yes.add("other")
    return yes, unclear


def get_applicable(c: dict[str, Any], uses: set[str], unclear: set[str]) -> str:
    """Return 'yes', 'no' or 'unclear': does a clause cover any of the paper's reported uses."""
    cover = set(c["applies_to"])
    general = bool(cover & {"any", "unspecified"})
    hit = {u for u in uses if (general or u in cover) and u not in c["excludes"]}
    if hit:
        return "yes"
    if {u for u in unclear if (general or u in cover) and u not in c["excludes"]}:
        return "unclear"
    return "no"


def get_degree_status(value: str, supplement: str) -> str:
    """Return a requirement status from a paper reporting degree."""
    if value == "full":
        return "met"
    if value == "partial":
        return "partly met"
    if value == "unclear" or supplement == "yes":
        return "unclear"
    return "not met"


def get_clause_status(c: dict[str, Any], p: dict[str, Any], leniency: str = "") -> str:
    """Return the status of one disclosure clause for one paper: met, partly met, not met, unclear,
    met observable, or not assessable.

    leniency "liberal" scores the form topics (FORM_TOPICS: a dedicated statement, a required place) as met
    whenever the paper discloses its AI use anywhere. leniency "any disclosure" does the same for every disclosure
    topic, so content items such as the version count as met too."""
    t = c["topic"]
    if t == "disclose_use" or leniency == "any disclosure" or (leniency == "liberal" and t in FORM_TOPICS):
        vals = [p[f]["value"] for f in PLACE_FIELD.values()]
        return "met" if "yes" in vals else "unclear" if "unclear" in vals else "not met"
    if t in ITEM_FOR_TOPIC:
        return get_degree_status(p[ITEM_FOR_TOPIC[t]]["value"], p["supplement_referenced_not_in_text"])
    if t == "declaration_statement":
        v = p["in_declaration_section"]["value"]
        return "met" if v == "yes" else "unclear" if v == "unclear" else "not met"
    if t == "disclosure_location":
        obs = [pl for pl in c["places"] if pl in PLACE_FIELD]
        unobs = [pl for pl in c["places"] if pl not in PLACE_FIELD]
        vals = [p[PLACE_FIELD[pl]]["value"] for pl in obs]
        if not obs:
            return "not assessable"
        if c["place_logic"] == "all of":
            if all(v == "yes" for v in vals):
                return "met observable" if unobs else "met"
            if "unclear" in vals and all(v in ("yes", "unclear") for v in vals):
                return "unclear"
            return "partly met" if "yes" in vals else "not met"
        if "yes" in vals:
            return "met"
        if "unclear" in vals:
            return "unclear"
        return "not assessable" if unobs else "not met"
    return "not assessable"


def get_outcome(clauses: list[dict[str, Any]], p: dict[str, Any], threshold: int, policy_status: str,
                wide_scope: bool = False, narrow_scope: bool = False,
                open_list: bool = False, leniency: str = "") -> tuple[str, list[dict[str, Any]]]:
    """Return (outcome, assessed clauses) for a paper against the clauses at or above a strength threshold.

    wide_scope reads a clause whose scope wording refers only to the manuscript in general ("in the preparation
    of a manuscript", scope_names_uses "no") as covering every use except what it explicitly excludes.
    narrow_scope reads the same clauses as covering writing only.
    open_list reads a clause whose scope wording lists uses as an explicitly open list ("including but not limited
    to text, figures, images, and code", OPEN_LIST) as covering every use, instead of only the uses listed.
    leniency is passed to get_clause_status ("liberal" or "any disclosure").
    """
    if policy_status != "policy text found":
        return policy_status, []
    uses, unclear = get_paper_uses(p)
    assessed = []
    for c in clauses:
        if c["topic"] not in DISCLOSURE_TOPICS or c["level"] is None or c["level"] < threshold or c["level"] == 0:
            continue
        general = c.get("scope_names_uses") == "no"
        if general and wide_scope:
            c = {**c, "applies_to": ["any"]}
        elif general and narrow_scope:
            c = {**c, "applies_to": ["writing"]}
        if open_list and OPEN_LIST.search(c.get("scope_quote", "")):
            c = {**c, "applies_to": ["any"]}
        app = get_applicable(c, uses, unclear)
        status = get_clause_status(c, p, leniency) if app == "yes" else ("unclear" if app == "unclear" else "not applicable")
        assessed.append({**c, "applicable": app, "status": status})
    states = [a["status"] for a in assessed if a["status"] != "not applicable"]
    if not states:
        return "no requirement at this strength", assessed
    if "not met" in states:
        return "misses", assessed
    if "partly met" in states:
        return "partly meets", assessed
    if "unclear" in states:
        return "unclear", assessed
    if all(s == "not assessable" for s in states):
        return "not assessable", assessed
    if "not assessable" in states or "met observable" in states:
        return "meets observable", assessed
    return "meets", assessed


def get_review_kind(c: dict[str, Any]) -> str:
    """Return why a clause needs inline review, or "". Unclassified wording has no strength. A prohibition or an
    exemption inside a disclosure topic grades fine but its direction (do not disclose, need not disclose) or
    scope can reverse what the topic is scored as asking, so a person checks it."""
    if c["level"] is None:
        return "mixed wording" if c["label"] == "mixed wording" else "unclassified wording"
    if "prohibition" in c["label"] or c["label"] == "exemption":
        return f"{c['label']} in a disclosure topic"
    return ""


def get_category(strict: str, broad: str) -> str:
    """Return the headline paper category from the strict and broad outcomes."""
    if strict in ("unknown", "no policy text"):
        return strict
    if strict in ("misses", "partly meets"):
        return "misses an obligation"
    if broad in ("meets", "meets observable"):
        return "meets everything asked"
    if broad == "no requirement at this strength":
        return "no disclosure requirement at any strength"
    if broad in ("misses", "partly meets"):
        return "meets obligations, misses softer requests" if strict != "unclear" else "unclear"
    return "unclear"


def get_g4b(g4a: str, outcome: str, assessed: list[dict[str, Any]], p: dict[str, Any]) -> str:
    """Return G4b under the rubric crosswalk for one reading."""
    if g4a == "0":
        return "NA"
    if g4a == "unknown" or outcome in ("unknown", "unclear", "not assessable"):
        return "unknown"
    if outcome in ("misses", "partly meets"):
        return "0"
    required = {ITEM_FOR_TOPIC[a["topic"]] for a in assessed if a["applicable"] == "yes" and a["topic"] in ITEM_FOR_TOPIC}
    beyond = [i for i in REPORTING_ITEMS if p[i]["value"] == "full" and i not in required]
    return "2" if len(beyond) >= 2 else "1"


def get_item_columns(assessed: list[dict[str, Any]]) -> dict[str, Any]:
    """Return, for each disclosure topic, what the policy asks of this paper and what the paper gave.

    assessed is the clause list returned by get_outcome. ask_<topic> is the strongest level (LEVEL_NAMES) among
    clauses that apply to one of the paper's uses, "unclear scope" when the only such clauses depend on a use
    the paper reports as unclear, and "not asked" otherwise. gave_<topic> is the worst status among the applying
    clauses (STATUS_ORDER), or "" when the topic is not asked. n_items_asked and n_items_asked_obligation count
    the topics asked at any strength and at obligation strength."""
    out: dict[str, Any] = {}
    n_any = n_ob = 0
    for t in DISCLOSURE_TOPICS:
        yes = [a for a in assessed if a["topic"] == t and a["applicable"] == "yes"]
        if yes:
            top = max(a["level"] for a in yes)
            out[f"ask_{t}"] = LEVEL_NAMES[top]
            out[f"gave_{t}"] = min((a["status"] for a in yes), key=STATUS_ORDER.index)
            n_any += 1
            n_ob += top == 3
        else:
            unclear = any(a["topic"] == t and a["applicable"] == "unclear" for a in assessed)
            out[f"ask_{t}"] = "unclear scope" if unclear else "not asked"
            out[f"gave_{t}"] = ""
    out["n_items_asked"] = n_any
    out["n_items_asked_obligation"] = n_ob
    return out


def get_paper_columns(key: str, p: dict[str, Any], by_target: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """Return a paper's outcome columns. by_target maps target to {layer set: (clauses, policy columns)}."""
    out: dict[str, Any] = {"paper_key": key}
    full = [i for i in REPORTING_ITEMS if p[i]["value"] == "full"]
    out["reporting_items_full"] = len(full)
    out["tools"] = "; ".join(t["name"] for t in p["tools"])
    out["uses"] = ",".join(sorted(get_paper_uses(p)[0]))
    for col in ("category_wide_scope", "category_narrow_scope", "category_open_list", "category_name_plus_version",
                *(f"category_{n}" for n in LENIENT_READINGS)):
        out[col] = "unknown"  # set below from the primary layer at the published target, when there is one
    for layer in LAYERS:
        sfx = LAYER_SUFFIX[layer]
        cats = {}
        for tgt in ("published", "published_end", "received", "accepted"):
            entry = by_target.get(f"{key}:{tgt}", {}).get(layer)
            if entry is None:
                continue
            clauses, pol = entry["clauses"], entry["columns"]
            res = {r: get_outcome(clauses, p, t, pol["policy_status"]) for r, t in READINGS.items()}
            cats[tgt] = get_category(res["strict"][0], res["broad"][0])
            if layer == "primary" and tgt in ("received", "accepted"):
                lib = {r: get_outcome(clauses, p, t, pol["policy_status"], leniency="liberal")[0]
                       for r, t in READINGS.items()}
                out[f"category_liberal_at_{tgt}"] = get_category(lib["strict"], lib["broad"])
            if tgt == "published":
                for r in READINGS:
                    out[f"outcome_{r}{sfx}"] = res[r][0]
                    out[f"g4a_{r}{sfx}"] = pol[f"g4a_{r}"]
                    out[f"g4b_{r}{sfx}"] = get_g4b(pol[f"g4a_{r}"], res[r][0], res[r][1], p)
                missed = sorted({f"{a['topic']}({a['label']})" for a in res["broad"][1]
                                 if a["status"] in ("not met", "partly met")})
                out[f"missed_items{sfx}"] = "; ".join(missed)
                out[f"unclear_items{sfx}"] = "; ".join(sorted({a["topic"] for a in res["broad"][1]
                                                               if a["status"] == "unclear"}))
                if layer == "primary" and pol["policy_status"] == "policy text found":
                    strict_items = get_item_columns(res["broad"][1])
                    for t in FORM_TOPICS:
                        out[f"gave_strict_{t}"] = strict_items[f"gave_{t}"]
            if tgt == "published" and layer == "primary":
                wide = {r: get_outcome(clauses, p, t, pol["policy_status"], wide_scope=True)[0]
                        for r, t in READINGS.items()}
                out["category_wide_scope"] = get_category(wide["strict"], wide["broad"])
                narrow = {r: get_outcome(clauses, p, t, pol["policy_status"], narrow_scope=True)[0]
                          for r, t in READINGS.items()}
                out["category_narrow_scope"] = get_category(narrow["strict"], narrow["broad"])
                ol = {r: get_outcome(clauses, p, t, pol["policy_status"], open_list=True)[0]
                      for r, t in READINGS.items()}
                out["category_open_list"] = get_category(ol["strict"], ol["broad"])
                for name, kw in LENIENT_READINGS.items():
                    lr = {r: get_outcome(clauses, p, t, pol["policy_status"], **kw) for r, t in READINGS.items()}
                    out[f"category_{name}"] = get_category(lr["strict"][0], lr["broad"][0])
                    if name == "liberal":
                        for r in READINGS:
                            out[f"g4b_{r}_liberal"] = get_g4b(pol[f"g4a_{r}"], lr[r][0], lr[r][1], p)
                        out["missed_items_liberal"] = "; ".join(sorted({f"{a['topic']}({a['label']})"
                                                                       for a in lr["broad"][1]
                                                                       if a["status"] in ("not met", "partly met")}))
                        if pol["policy_status"] == "policy text found":
                            out.update(get_item_columns(lr["broad"][1]))
                withv = get_with_implied(clauses)
                nv = {r: get_outcome(withv, p, t, pol["policy_status"])[0] for r, t in READINGS.items()}
                out["category_name_plus_version"] = get_category(nv["strict"], nv["broad"])
        cat = cats.get("published", "unknown")
        if "published_end" in cats and cats["published_end"] != cat:
            cat = "depends on date within publication interval"
        out[f"category{sfx}"] = cat
        for tgt in ("received", "accepted"):
            out[f"category_at_{tgt}{sfx}"] = cats.get(tgt, "date not printed")
    out["layer_changes_category"] = "yes" if out["category"] != out["category_with_platform"] else "no"
    out["own_pages_changes_category"] = "yes" if out["category"] != out["category_own_pages"] else "no"
    out["open_list_changes_category"] = "yes" if out["category"] != out["category_open_list"] else "no"
    out["version_reading_changes_category"] = ("yes" if out["category"] != out.get("category_name_plus_version",
                                                                                   out["category"]) else "no")
    out["scope_changes_category"] = ("yes" if out.get("category_narrow_scope") != out.get("category_wide_scope")
                                     else "no")
    return out


def set_table(rows: list[dict[str, Any]], path_stem: str) -> None:
    """Write rows as CSV and JSON. Side effect: writes two files."""
    from pathlib import Path
    stem = Path(path_stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with stem.with_suffix(".csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    stem.with_suffix(".json").write_text(json.dumps(rows, indent=1, default=str))


def main(source: str, setters: list[str] | None) -> dict[str, Any]:
    venues = {v["venue_id"]: v for v in json.loads((DATA / "venues.json").read_text())
              if setters is None or v["policy_setter"] in setters}
    sel = [r for r in json.loads((LIB / "selections.json").read_text()) if r["venue_id"] in venues]
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in sel:
        groups[(r["venue_id"], r["target"])].append(r)
    pol_rows, clause_rows, review, paper_rows = [], [], [], []
    by_venue: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for (vid, tgt), rows in sorted(groups.items()):
        for layer, keep in LAYERS.items():
            lr = [r for r in rows if get_row_layer(r, source) in keep]
            cols = get_policy_columns(lr, source)
            clauses, _ = get_clauses(lr, source)
            by_venue[vid].setdefault(tgt, {})[layer] = {"clauses": clauses, "columns": cols}
            pol_rows.append({"venue_id": vid, "policy_setter": venues[vid]["policy_setter"], "target": tgt,
                             "target_date": rows[0]["target_date"], "layers": layer, **cols})
        allc, _ = get_clauses(rows, source)
        for c in allc:
            clause_rows.append({"venue_id": vid, "target": tgt, **{k: v for k, v in c.items()
                                                                    if k not in ("places", "applies_to", "excludes")},
                                "applies_to": ",".join(c["applies_to"]), "excludes": ",".join(c["excludes"]),
                                "places": ",".join(c["places"])})
            kind = get_review_kind(c)
            if kind and c["topic"] in DISCLOSURE_TOPICS and c["layer"] != "commentary" and not any(
                    x["item"] == c["version_id"] and c["quote"][:200] in x["detail"] for x in review):
                review.append({"kind": kind, "venue_id": vid, "target": tgt,
                               "item": c["version_id"], "detail": f"{c['topic']}: {c['operative_phrase']!r} "
                               f"({c['phrase_form']}) in: {c['quote'][:200]}"})
    for vid, v in venues.items():
        for key in v["paper_keys"]:
            p = get_form("paper", source, key)
            if p is None:
                review.append({"kind": "paper not coded", "venue_id": vid, "target": "", "item": key, "detail": ""})
                continue
            cols = get_paper_columns(key, p, by_venue[vid])
            paper_rows.append({"venue_id": vid, "policy_setter": v["policy_setter"], **cols})
            if cols.get("unclear_items"):
                review.append({"kind": "unclear status", "venue_id": vid, "target": "published", "item": key,
                               "detail": cols["unclear_items"]})
    out = LIB / "out" / source
    set_table(pol_rows, str(out / "policy_by_target"))
    set_table(clause_rows, str(out / "clauses_in_force"))
    set_table(paper_rows, str(out / "paper_outcomes"))
    set_table(review, str(out / "review_items"))
    ref = [r for r in pol_rows if r["target"] == "R2025" and r["layers"] == "primary"]
    disc_ref = [c for c in clause_rows if c["target"] == "R2025" and c["layer"] == "primary"
                and c["topic"] in DISCLOSURE_TOPICS]
    summary = {
        "source": source, "venues": len(venues), "papers": len(paper_rows),
        "paper_category": dict(Counter(r["category"] for r in paper_rows)),
        "paper_category_with_platform": dict(Counter(r["category_with_platform"] for r in paper_rows)),
        "paper_category_wide_scope": dict(Counter(r["category_wide_scope"] for r in paper_rows)),
        "paper_category_open_list": dict(Counter(r["category_open_list"] for r in paper_rows)),
        **{f"paper_category_{n}": dict(Counter(r[f"category_{n}"] for r in paper_rows)) for n in LENIENT_READINGS},
        "paper_category_narrow_scope": dict(Counter(r["category_narrow_scope"] for r in paper_rows)),
        "paper_category_own_pages": dict(Counter(r["category_own_pages"] for r in paper_rows)),
        "paper_category_name_plus_version": dict(Counter(r["category_name_plus_version"] for r in paper_rows)),
        "g4b_strict": dict(Counter(r.get("g4b_strict", "") for r in paper_rows)),
        "g4b_broad": dict(Counter(r.get("g4b_broad", "") for r in paper_rows)),
        "R2025_venues_policy_status": dict(Counter(r["policy_status"] for r in ref)),
        "R2025_disclosure_clause_wording": dict(Counter(c["label"] for c in disc_ref)),
        "R2025_venues_with_pages_disagreeing": sum(r["n_topics_pages_disagree"] > 0 for r in ref),
        "R2025_venues_consequence_stated": sum(r["marker_consequence_stated"] == "yes" for r in ref),
        "R2025_venues_defines_ai": sum(r["marker_defines_ai"] == "yes" for r in ref),
        "R2025_disclose_use_strength": dict(Counter(r["disclose_use_strength"] for r in ref)),
        "R2025_disclosure_location_strength": dict(Counter(r["disclosure_location_strength"] for r in ref)),
        "review_items": dict(Counter(r["kind"] for r in review)),
        "conduct_topics": list(CONDUCT_TOPICS),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2].split(",") if len(sys.argv) > 2 else None)
