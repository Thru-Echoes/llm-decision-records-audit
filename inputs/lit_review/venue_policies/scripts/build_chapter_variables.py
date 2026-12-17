"""Build the venue-policy variables used in the chapter, one row per paper, from the scored library outputs.

Nothing here is coded by a model. Every value is derived from data/library/out/<source>/paper_outcomes.csv and
policy_by_target.csv (written by score.py), data/venues.json, data/paper_dates.json and, read-only, the paper
year and paper type of the final human score sheet. The variables and their values are defined in
CHAPTER_VARIABLES.md. The primary reading is liberal scoring at the published date on the venue's own pages
plus the publisher-wide pages.

Outputs (data/library/out/chapter/):
- paper_variables.csv/.json: the variables for all 93 papers, with in_chapter "no" for the excluded paper.
- venue_reference_policies.csv/.json: each venue's policy on the reference dates R2024, R2025 and R2026.
- agreement.csv: for each variable, how often coder1, coder2 and the checked final forms give the same value
  as the adjudicated source, over the chapter papers.
- SUMMARY.md: the distributions over the chapter papers, the item table, the year and paper-type splits,
  the agreement table and the comparison with the human G4 scores.

Exports: get_paper_variables, get_placement, get_summary, main.

Side effects: main writes the files above.

Run: python3 build_chapter_variables.py
"""

from __future__ import annotations

import csv
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from library_schema import DISCLOSURE_TOPICS
from models import DATA
from score import PLACE_FIELD, get_form

LIB = DATA / "library"
OUT = LIB / "out" / "chapter"
SHEET = DATA.parents[1] / "scores" / "final-scores-sept-2026" / "coder_3_scores_2026-09-15.xlsx"
EXCLUDED = {"B2-002": "its generative model is not a language model, so the chapter covers 92 papers"}
SOURCES = ("adjudicated", "final", "coder1", "coder2")
RANK = {"none": 0, "not asked": 0, "unclear scope": 0, "no requirement": 0, "request": 1, "expectation": 2,
        "obligation": 3}
LEVEL = {0: "none", 1: "request", 2: "expectation", 3: "obligation"}
ITEM_LABEL = {"disclose_use": "that AI was used", "disclose_tool_name": "the tool name",
              "disclose_version": "the version", "disclose_provider": "the provider",
              "disclose_purpose": "the purpose", "disclose_prompts": "the prompts",
              "disclose_date_of_use": "the date of use", "disclose_sections_affected": "the sections affected",
              "disclose_verification": "how output was verified", "disclosure_location": "a particular place",
              "declaration_statement": "a dedicated AI statement"}
CLARITY = {"pages_disagree": None, "consequence_stated": "marker_consequence_stated",
           "defines_ai": "marker_defines_ai", "template_wording_given": "marker_template_wording_given",
           "exempts_language_editing": "marker_exempts_language_editing",
           "authors_responsible": "marker_authors_responsible"}
DISCLOSURE_PLACES = ("methods", "acknowledgments", "declaration_section")
CATEGORICAL = ("V1_policy_present", "V2_strongest_wording", "V2_strongest_wording_all_uses", "V3_scope_fit",
               "C1_compliance", "C1_compliance_strict", "C3_placement_as_asked", "C4_robust",
               "C5_compliance_at_received", "C5_changed_since_received", "G4a", "G4a_must_only", "G4b",
               "G4b_crosswalk", "G4b_should_counts", *(f"V5_{k}" for k in CLARITY),
               *(f"P2_in_{k}" for k in DISCLOSURE_PLACES))
RECORD_ITEMS = ("versions_given", "prompts_disclosed", "verification_described")
NUMERIC = ("V4_items_asked", "V4_items_asked_obligation", "P1_reporting_items_full")


def get_rows(path: Path) -> list[dict[str, str]]:
    """Return the rows of a CSV file."""
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def get_sheet() -> dict[str, dict[str, str]]:
    """Return {paper_key: {year, paper_type, G4a_human, G4b_human}} from the final human score sheet, read-only."""
    from openpyxl import load_workbook
    rows = list(load_workbook(SHEET, read_only=True, data_only=True)["scores"].iter_rows(values_only=True))
    head = list(rows[0])
    out = {}
    for r in rows[1:]:
        r = list(r) + [None] * (len(head) - len(r))
        if not r[0]:
            continue
        get = dict(zip(head, r))
        fmt = (lambda v: "" if v is None else str(int(v)) if isinstance(v, float) else str(v))
        out[str(r[0])] = {"year": fmt(get["year"]), "paper_type": fmt(get["paper_type"]),
                          "G4a_human": fmt(get["G4a_venue_has_policy"]),
                          "G4b_human": fmt(get["G4b_disclosure_meets_policy"])}
    return out


def get_placement(row: dict[str, str]) -> str:
    """Return C3: whether the disclosure is where, and in the form, the venue asked, without leniency.

    "as asked" when every asked form rule (a place, a dedicated statement) is met, "not as asked" when one is not
    met or only partly met, "cannot tell" when one cannot be assessed from the paper, "no placement rule" when
    neither is asked, and "" when there is no policy text."""
    vals = [row.get(f"gave_strict_{t}", "") for t in ("disclosure_location", "declaration_statement")]
    if row.get("V1_policy_present") not in ("disclosure rule", "AI text, no disclosure rule"):
        return ""
    asked = [v for v in vals if v]
    if not asked:
        return "no placement rule"
    if any(v in ("not met", "partly met") for v in asked):
        return "not as asked"
    if any(v in ("not assessable", "unclear") for v in asked):
        return "cannot tell"
    return "as asked"


def get_places(form: dict[str, Any] | None) -> dict[str, str]:
    """Return P2, where the paper discloses its AI use (yes, no, unclear) in the methods, the acknowledgments and a
    dedicated AI statement (DISCLOSURE_PLACES), as coded in the paper form. The other place fields record any
    mention of a model, such as a figure caption, and are not disclosures. Blank when the paper has no form."""
    return {f"P2_in_{k}": (form[PLACE_FIELD[k]]["value"] if form else "") for k in DISCLOSURE_PLACES}


def get_g4b_record(g4b: str, c1: str, form: dict[str, Any] | None) -> str:
    """Return G4b as decided by the investigator (the record reading): "0" when an obligation is missed, "2"
    when the paper meets everything asked and also gives in full at least two of the version, the prompts and
    how output was verified (RECORD_ITEMS, the rubric's example of exceeding a policy), "1" otherwise. NA and
    unknown pass through."""
    if g4b in ("NA", "unknown", "") or form is None:
        return g4b
    if c1 == "misses an obligation":
        return "0"
    full = sum(form[i]["value"] == "full" for i in RECORD_ITEMS)
    return "2" if c1 == "meets everything asked" and full >= 2 else "1"


def get_policy_present(status: str, pol: dict[str, str]) -> str:
    """Return V1 from the policy status and the topic strengths of the venue's policy at the published date."""
    if status != "policy text found":
        return status or "unknown"
    asked = any(RANK.get(pol.get(f"{t}_strength", "none"), 0) > 0 for t in DISCLOSURE_TOPICS)
    return "disclosure rule" if asked else "AI text, no disclosure rule"


def get_scope_fit(row: dict[str, str], v1: str) -> str:
    """Return V3: does a disclosure rule reach the paper's kind of use by naming it, only through general wording
    ("in the preparation of a manuscript"), or not at all. "" without a disclosure rule."""
    if v1 != "disclosure rule":
        return ""
    if row["category"] == "no disclosure requirement at any strength":
        return "does not cover the use"
    if row["category_narrow_scope"] == "no disclosure requirement at any strength":
        return "general wording only"
    return "names the use"


def get_clarity(pol: dict[str, str], found: bool) -> dict[str, str]:
    """Return the V5 clarity markers of the venue's policy at the published date, blank without policy text.
    V5_pages_disagree is "yes" when two pages in force ask different things on at least one topic."""
    if not found:
        return {f"V5_{n}": "" for n in CLARITY}
    out = {}
    for name, col in CLARITY.items():
        if col is None:
            out[f"V5_{name}"] = "yes" if int(pol.get("n_topics_pages_disagree") or 0) > 0 else "no"
        else:
            out[f"V5_{name}"] = pol.get(col, "")
    return out


def get_paper_variables(source: str, sheet: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    """Return the chapter variables for every paper scored from one source."""
    out_dir = LIB / "out" / source
    pol = {r["target"].rsplit(":", 1)[0]: r for r in get_rows(out_dir / "policy_by_target.csv")
           if r["layers"] == "primary" and r["target"].endswith(":published")}
    venues = {v["venue_id"]: v for v in json.loads((DATA / "venues.json").read_text())}
    dates = {d["paper_key"]: d for d in json.loads((DATA / "paper_dates.json").read_text())}
    rows = []
    for r in sorted(get_rows(out_dir / "paper_outcomes.csv"), key=lambda x: x["paper_key"]):
        k, v, p = r["paper_key"], venues[r["venue_id"]], pol.get(r["paper_key"], {})
        v1 = get_policy_present(p.get("policy_status", "unknown"), p)
        found = v1 in ("disclosure rule", "AI text, no disclosure rule")
        asks = {t: r.get(f"ask_{t}", "") if found else "" for t in DISCLOSURE_TOPICS}
        top = max((RANK.get(a, 0) for a in asks.values()), default=0)
        top_all = max((RANK.get(p.get(f"{t}_strength", "none"), 0) for t in DISCLOSURE_TOPICS), default=0)
        lib = (r["category_liberal"], r["category_liberal_narrow_scope"], r["category_liberal_open_list"])
        rec = r.get("category_liberal_at_received", "")
        row: dict[str, Any] = {
            "paper_key": k, "in_chapter": "no" if k in EXCLUDED else "yes",
            "venue_id": r["venue_id"], "venue_name": v["venue_name"], "venue_kind": v["venue_kind"],
            "publisher": v["publisher"], "policy_setter": v["policy_setter"],
            "year": sheet.get(k, {}).get("year", ""), "paper_type": sheet.get(k, {}).get("paper_type", ""),
            "publication_date": dates.get(k, {}).get("publication_date", ""),
            "V1_policy_present": v1,
            "V2_strongest_wording": LEVEL[top] if found else "",
            "V2_strongest_wording_all_uses": LEVEL[top_all] if found else "",
            "V3_scope_fit": get_scope_fit(r, v1),
            "V4_items_asked": r.get("n_items_asked", "") if found else "",
            "V4_items_asked_obligation": r.get("n_items_asked_obligation", "") if found else "",
            **{f"asked_{t}": asks[t] for t in DISCLOSURE_TOPICS},
            **{f"gave_{t}": r.get(f"gave_{t}", "") if found else "" for t in DISCLOSURE_TOPICS},
            **get_clarity(p, found),
            **get_places(get_form("paper", source, k)),
            "P1_reporting_items_full": r["reporting_items_full"],
            "C1_compliance": r["category_liberal"],
            "C1_compliance_strict": r["category"],
            "C2_items_missed": r.get("missed_items_liberal", ""),
            "gave_strict_disclosure_location": r.get("gave_strict_disclosure_location", ""),
            "gave_strict_declaration_statement": r.get("gave_strict_declaration_statement", ""),
            "C4_robust": "yes" if len(set(lib)) == 1 else "no",
            "C4_categories_across_readings": " | ".join(sorted(set(lib))),
            "C5_compliance_at_received": rec or "date not printed",
            "C5_changed_since_received": ("date not printed" if not rec else "same" if rec == r["category_liberal"]
                                          else "different"),
            "G4a": r["g4a_expectation"] or "unknown", "G4a_must_only": r["g4a_strict"] or "unknown",
            "G4b": get_g4b_record(r["g4b_strict_liberal"] or "unknown", r["category_liberal"],
                                  get_form("paper", source, k)),
            "G4b_crosswalk": r["g4b_strict_liberal"] or "unknown",
            "G4b_should_counts": r["g4b_expectation_liberal"] or "unknown",
            "G4a_human": sheet.get(k, {}).get("G4a_human", ""), "G4b_human": sheet.get(k, {}).get("G4b_human", ""),
        }
        row["C3_placement_as_asked"] = get_placement(row)
        rows.append(row)
    return rows


def get_agreement(by_source: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Return, per variable, the share of chapter papers on which each other source equals the adjudicated one."""
    base = {r["paper_key"]: r for r in by_source["adjudicated"] if r["in_chapter"] == "yes"}
    out = []
    items = (*CATEGORICAL, *NUMERIC, "C2_items_missed", *(f"asked_{t}" for t in DISCLOSURE_TOPICS),
             *(f"gave_{t}" for t in DISCLOSURE_TOPICS))
    for var in items:
        row: dict[str, Any] = {"variable": var}
        for src in ("final", "coder1", "coder2"):
            other = {r["paper_key"]: r for r in by_source[src]}
            same = sum(str(other[k][var]) == str(b[var]) for k, b in base.items() if k in other)
            row[f"{src}_same_as_adjudicated"] = f"{same}/{len(base)}"
        c1 = {r["paper_key"]: r for r in by_source["coder1"]}
        c2 = {r["paper_key"]: r for r in by_source["coder2"]}
        row["coder1_same_as_coder2"] = f"{sum(str(c1[k][var]) == str(c2[k][var]) for k in base)}/{len(base)}"
        out.append(row)
    return out


def get_table(counter: Counter[str], n: int) -> list[str]:
    """Return markdown rows 'value | count | percent' for a counter over n papers."""
    return [f"| {v or '(blank: no policy text or not applicable)'} | {c} | {100 * c / n:.0f}% |"
            for v, c in counter.most_common()]


def get_summary(rows: list[dict[str, Any]], agreement: list[dict[str, Any]]) -> str:
    """Return SUMMARY.md text for the chapter papers."""
    ch = [r for r in rows if r["in_chapter"] == "yes"]
    n = len(ch)
    lines = [f"# Venue-policy variables: summary over the {n} chapter papers",
             "",
             "Generated by scripts/build_chapter_variables.py from the adjudicated source. Do not edit by hand.",
             f"Excluded: {', '.join(f'{k} ({why})' for k, why in EXCLUDED.items())}.",
             "Definitions: CHAPTER_VARIABLES.md. Reading: liberal, published date, primary pages.", ""]
    for var in CATEGORICAL:
        lines += [f"## {var}", "", "| Value | Papers | Share |", "|---|---|---|",
                  *get_table(Counter(str(r[var]) for r in ch), n), ""]
    for var in NUMERIC:
        vals = [int(r[var]) for r in ch if str(r[var]).strip() != ""]
        lines += [f"## {var}", "", f"{len(vals)} papers with a value. Median {statistics.median(vals):g}, "
                  f"range {min(vals)} to {max(vals)}. Counts: "
                  + ", ".join(f"{k}: {c}" for k, c in sorted(Counter(vals).items())) + ".", ""]
    lines += ["## Item by item: what the policy asks of the paper, and what the paper gave", "",
              "Asked counts papers whose venue's rule applies to the paper's own kind of use. Gave is the worst "
              "status of the paper against the rules that ask it.", "",
              "| Item | Asked (any strength) | Asked as obligation | Met | Partly met | Not met | Unclear or not "
              "assessable |", "|---|---|---|---|---|---|---|"]
    for t in DISCLOSURE_TOPICS:
        asked = [r for r in ch if RANK.get(r[f"asked_{t}"], 0) > 0]
        g = Counter(r[f"gave_{t}"] for r in asked)
        lines.append(f"| {ITEM_LABEL[t]} | {len(asked)} | {sum(r[f'asked_{t}'] == 'obligation' for r in asked)} | "
                     f"{g['met'] + g['met observable']} | {g['partly met']} | {g['not met']} | "
                     f"{g['unclear'] + g['not assessable']} |")
    lines += ["", "## C1_compliance by publication year", "", "| Year | Papers | " +
              " | ".join(sorted({r["C1_compliance"] for r in ch})) + " | Median V4 items asked |",
              "|---|---|" + "---|" * (len({r["C1_compliance"] for r in ch}) + 1)]
    cats = sorted({r["C1_compliance"] for r in ch})
    for y in sorted({r["year"] for r in ch}):
        sub = [r for r in ch if r["year"] == y]
        c = Counter(r["C1_compliance"] for r in sub)
        v4 = [int(r["V4_items_asked"]) for r in sub if str(r["V4_items_asked"]).strip()]
        lines.append(f"| {y} | {len(sub)} | " + " | ".join(str(c[k]) for k in cats)
                     + f" | {statistics.median(v4) if v4 else ''} |")
    lines += ["", "## C1_compliance by paper type", "", "| Paper type | Papers | " + " | ".join(cats) + " |",
              "|---|---|" + "---|" * len(cats)]
    for t in sorted({r["paper_type"] for r in ch}):
        sub = [r for r in ch if r["paper_type"] == t]
        c = Counter(r["C1_compliance"] for r in sub)
        lines.append(f"| {t} | {len(sub)} | " + " | ".join(str(c[k]) for k in cats) + " |")
    ref = get_venue_reference()
    lines += ["", "## Venue policies on the reference dates", "",
              "Each venue counted once per date, primary pages, every topic over all uses. Asked means expectation or "
              "obligation wording.", "", "| Date | Venues | Policy text | " + " | ".join(ITEM_LABEL[t] for t in
                                                                                   DISCLOSURE_TOPICS) + " |",
              "|---|---|---|" + "---|" * len(DISCLOSURE_TOPICS)]
    for tgt in ("R2024", "R2025", "R2026"):
        sub = [r for r in ref if r["target"] == tgt]
        lines.append(f"| {tgt} ({sub[0]['target_date']}) | {len(sub)} | "
                     f"{sum(r['policy_status'] == 'policy text found' for r in sub)} | "
                     + " | ".join(str(sum(RANK.get(r[f'{t}_strength'], 0) >= 2 for r in sub)) for t in DISCLOSURE_TOPICS)
                     + " |")
    changed = [r for r in ch if r["C5_changed_since_received"] == "different"]
    lines += ["", "Papers whose category differs between the received and the published date: "
              + ", ".join(f"{r['paper_key']} ({r['C5_compliance_at_received']} at received, {r['C1_compliance']} at "
                          "published)" for r in changed) + "."]
    hum = [r for r in ch if r["G4a_human"]]
    lines += ["", "## Library G4 against the human G4 scores", "",
              f"The final human sheet has G4a for {len(hum)} of the {n} chapter papers. The human scores were made "
              "from live pages, not from archived text, so they are a check and not a reference.", "",
              f"- G4a equal: {sum(r['G4a'] == r['G4a_human'] for r in hum)} of {len(hum)}. Pairs (library, human): "
              + ", ".join(f"{k}: {c}" for k, c in sorted(Counter((r['G4a'], r['G4a_human']) for r in hum).items())),
              f"- G4b equal: {sum(r['G4b'] == r['G4b_human'] for r in hum if r['G4b_human'])} of "
              f"{sum(1 for r in hum if r['G4b_human'])}. Pairs (library, human): "
              + ", ".join(f"{k}: {c}" for k, c in sorted(Counter((r['G4b'], r['G4b_human']) for r in hum
                                                                    if r['G4b_human']).items())),
              f"- G4b_crosswalk equal: {sum(r['G4b_crosswalk'] == r['G4b_human'] for r in hum if r['G4b_human'])} of "
              f"{sum(1 for r in hum if r['G4b_human'])}.",
              "", "## Agreement with the adjudicated values", "",
              "final is the checked model forms before hand corrections, coder1 and coder2 are each coder alone.", "",
              "| Variable | final | coder1 | coder2 | coder1 vs coder2 |", "|---|---|---|---|---|"]
    lines += [f"| {a['variable']} | {a['final_same_as_adjudicated']} | {a['coder1_same_as_adjudicated']} | "
              f"{a['coder2_same_as_adjudicated']} | {a['coder1_same_as_coder2']} |" for a in agreement]
    return "\n".join(lines) + "\n"


def get_venue_reference() -> list[dict[str, Any]]:
    """Return each venue's primary-page policy on the reference dates, with every topic strength over all uses."""
    keep = ("venue_id", "policy_setter", "target", "target_date", "policy_status",
            *(f"{t}_strength" for t in DISCLOSURE_TOPICS), "no_ai_author_strength", "no_confidential_upload_strength",
            "n_topics_pages_disagree", *(c for c in CLARITY.values() if c))
    return [{k: r[k] for k in keep} for r in get_rows(LIB / "out" / "adjudicated" / "policy_by_target.csv")
            if r["layers"] == "primary" and r["target"] in ("R2024", "R2025", "R2026")]


def set_table(rows: list[dict[str, Any]], stem: Path) -> None:
    """Write rows as CSV and JSON. Side effect: writes two files."""
    stem.parent.mkdir(parents=True, exist_ok=True)
    with stem.with_suffix(".csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    stem.with_suffix(".json").write_text(json.dumps(rows, indent=1))


def main() -> None:
    """Build and write every chapter output. Side effect: writes data/library/out/chapter/."""
    sheet = get_sheet()
    by_source = {s: get_paper_variables(s, sheet) for s in SOURCES}
    agreement = get_agreement(by_source)
    set_table(by_source["adjudicated"], OUT / "paper_variables")
    set_table(get_venue_reference(), OUT / "venue_reference_policies")
    with (OUT / "agreement.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(agreement[0]))
        w.writeheader()
        w.writerows(agreement)
    (OUT / "SUMMARY.md").write_text(get_summary(by_source["adjudicated"], agreement))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
