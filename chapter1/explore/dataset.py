"""Build one dataset of the 92 chapter papers for exploratory analysis. No model calls.

One row per chapter paper (B2-002 excluded), joined on the record index (the only id unique across the two cohorts).
Column groups, each with a prefix so a reader can tell where a column came from:
- metadata (no prefix): cohort, stratum, access, year, venue, from combined_usable_papers.csv and the venue-policy
  table; the paper type is the human coders' label (coder 3's sheet, and the second coder's sheet where it exists,
  which must agree), not the pre-label column of combined_usable_papers.csv;
- rubric scores: the 17 combined human scores (A1 ... G3, 0 to 2) at the lower bound, with `_upper` where a cell is
  kept as a range, how each cell was settled, and the 0 to 1 dimension scores `dim_A` ... `dim_G` (the mean of the
  dimension's variables divided by 2, as build_combined_scores.py computes them);
- `vp_`: the venue-policy chapter variables (paper_variables.csv);
- `vq_`: the eight extra venue-policy questions (paper_answers.csv), answers only, no quotes;
- `mr_`: machine readability (results_v4_machine_readability/mr_papers.csv) plus counts derived from it;
- `pk_`: what the reading packet held (bundle manifests): pages, characters, pictures, supplements, repositories;
- `au_`: author and citation covariates (author_metrics snapshot 2026-09-08), present only for the papers that
  analysis covered (the first cohort and the paywalled supplement); `au_covered` says which.

Exports: VARIABLE_NAMES, get_score_frame, get_sheet_types, get_coder_types, get_meta_frame, get_venue_frame,
get_mr_frame, get_packet_frame,
get_author_frame, get_dataset, get_dictionary, set_dataset.
Side effects: set_dataset writes chapter_papers_combined.csv, DATA_DICTIONARY.md and provenance.json in EXPLORE_DATA.
Run: python -m chapter1.explore.dataset
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

from chapter1.machine_readable.bundle import get_papers
from chapter1.paths import (AUTHOR_AGG, BUNDLES, COMBINED_CELLS, EXCLUDED, EXPLORE_DATA, MR_DATA, PACKAGE,
                            SCORE_SHEET, SECOND_SHEET, USABLE_PAPERS, VENUE_EXTRA, VENUE_VARS)

MR_PAPERS = MR_DATA / "results_v4_machine_readability" / "mr_papers.csv"
MR_FULL = MR_DATA / "results_v4_full_with_completeness" / "papers.csv"
DATASET_NAME = "chapter_papers_combined.csv"

VARIABLE_NAMES = {
    "A1": "Model named", "A2": "Version or date", "A3": "Access method",
    "B1": "Tasks described", "B2": "Human vs AI role delineation",
    "C1": "Configuration rationale", "C2": "Alternatives considered",
    "D1": "Analytical decision visibility", "D2": "Acceptance or rejection logging",
    "D3": "Iteration and selection transparency",
    "E1": "Verification method", "E2": "Error characterization",
    "F1": "Output-to-claims pathway", "F2": "Uncertainty and limitations of the AI contribution",
    "G1": "Prompt disclosure", "G2": "Output verification artifacts", "G3": "Code and workflow artifacts"}
DIMENSION_NAMES = {"A": "Model identification", "B": "Workflow transparency", "C": "Configuration provenance",
                   "D": "Analytical decision provenance", "E": "Evaluation provenance",
                   "F": "Integration provenance", "G": "Reproducibility"}
META_COLUMNS = ["record_index", "membership", "stratum", "weights_changed",
                "model_trained_or_finetuned", "access_status", "year", "journal", "document_type", "title", "doi"]
AUTHOR_COLUMNS = ["team_size", "single_author", "n_institutions", "n_countries", "is_international",
                  "share_early_career", "share_senior", "any_author_h_ge_20", "any_cs_ai_author",
                  "any_company_author", "any_government_author", "first_author_country", "first_author_home_field",
                  "h_index_at_pub_max", "h_index_at_pub_first", "h_index_at_pub_last",
                  "career_age_at_publication_last", "has_funding", "fwci", "cited_by_openalex", "venue_h_index",
                  "primary_field", "primary_domain"]
QUESTION_COLUMNS = ["n_versions_in_force", "which_outputs", "which_outputs_research_scope", "fate_of_outputs",
                    "human_role", "records", "limitations", "consequence", "venue_checks", "guidance",
                    "which_outputs_beyond_images", "which_outputs_names_decisions", "n_pages_with_ai_clauses",
                    "pages_strength_differs_topics", "pages_place_differs", "pages_one_page_only_topics"]


def get_score_frame(cells: pd.DataFrame) -> pd.DataFrame:
    """Return one row per chapter paper with the 17 scores (lower bound), `_upper` columns, the settling counts and the
    dimension scores, from combined_cells.csv rows. Pure."""
    c = cells[cells["in_chapter"] == "yes"]
    low = c.pivot(index="paper_key", columns="variable", values="lower")
    up = c.pivot(index="paper_key", columns="variable", values="upper")
    how = c.pivot(index="paper_key", columns="variable", values="how")
    out = low[list(VARIABLE_NAMES)].astype(float)
    for v in VARIABLE_NAMES:
        out[f"{v}_upper"] = up[v].astype(float)
    out["cells_kept_as_range"] = (how == "range").sum(axis=1)
    out["n_human_coders"] = c.groupby("paper_key")[["coder_1", "coder_2", "coder_3", "coder_4"]].agg(
        lambda s: s.notna().any()).sum(axis=1)
    for d in DIMENSION_NAMES:
        cols = [v for v in VARIABLE_NAMES if v[0] == d]
        out[f"dim_{d}"] = out[cols].mean(axis=1) / 2
        out[f"dim_{d}_upper"] = out[[f"{v}_upper" for v in cols]].mean(axis=1) / 2
    out["rubric_total"] = out[list(VARIABLE_NAMES)].sum(axis=1)
    return out.reset_index()


def get_sheet_types(path: Path, key_col: str, type_col: str) -> dict[str, str]:
    """Return {paper_key: paper type} from a coder's score workbook (first sheet). Reads path."""
    from openpyxl import load_workbook
    rows = [r for r in load_workbook(path, read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True)
            if r and any(v is not None for v in r)]
    head = [str(h) for h in rows[0]]
    k, t = head.index(key_col), head.index(type_col)
    return {str(r[k]).strip(): str(r[t]).strip() for r in rows[1:] if r[k] and r[t]}


def get_coder_types(first: dict[str, str], second: dict[str, str]) -> pd.DataFrame:
    """Return paper_key and paper_type from the coders' labels: coder 3's for every paper, checked against the second
    coder's where both labeled the paper. Raises ValueError if they disagree on any paper. Pure."""
    differ = sorted(k for k in second if k in first and second[k] != first[k])
    if differ:
        raise ValueError(f"coders disagree on the paper type of {differ}")
    return pd.DataFrame({"paper_key": list(first), "paper_type": list(first.values())})


def get_meta_frame(usable: pd.DataFrame, keys: dict[str, str]) -> pd.DataFrame:
    """Return paper metadata keyed by paper_key, joined on the record index. `cohort` is batch1, batch2 or both.
    keys maps paper_key to record_index. Pure."""
    m = usable[META_COLUMNS].copy()
    m["record_index"] = m["record_index"].astype(str)
    mem = [str(x) for x in m["membership"]]
    m["cohort"] = ["both" if "+" in x else ("batch2" if x.startswith("batch2") else "batch1") for x in mem]
    m["batch1_part"] = ["supplement" if "supplement" in x else ("frame" if "frame" in x else "") for x in mem]
    k = pd.DataFrame({"paper_key": list(keys), "record_index": [keys[x] for x in keys]})
    return k.merge(m.drop(columns=["membership"]), on="record_index", how="left", validate="one_to_one")


def get_venue_frame(variables: pd.DataFrame, answers: pd.DataFrame) -> pd.DataFrame:
    """Return the venue-policy variables (`vp_`) and the extra-question answers (`vq_`) keyed by paper_key. Pure."""
    v = variables.drop(columns=["in_chapter", "paper_type", "year"]).set_index("paper_key").add_prefix("vp_")
    q = answers.set_index("paper_key")[QUESTION_COLUMNS].add_prefix("vq_")
    return v.join(q, how="left").reset_index()


def get_mr_frame(mr: pd.DataFrame) -> pd.DataFrame:
    """Return the machine-readability columns (`mr_`) keyed by paper_key, with the number of parts that have content
    and the number blocked. Pure."""
    out = mr.rename(columns={"paper": "paper_key"}).set_index("paper_key").add_prefix("mr_")
    parts = ["prompt", "output", "code", "settings"]
    out["mr_n_parts_with_content"] = sum(out[f"mr_{p}_has_content"].astype(bool) for p in parts)
    out["mr_n_parts_with_own_content"] = sum(out[f"mr_{p}_role"].fillna("").eq("own") for p in parts)
    out["mr_n_parts_blocked"] = sum(out[f"mr_{p}_blocked_own"].astype(bool) for p in parts)
    return out.reset_index()


def get_packet_frame(manifests: dict[str, dict[str, Any]], full: pd.DataFrame) -> pd.DataFrame:
    """Return what each reading packet held (`pk_`): main-text pages, characters and pictures, pages rendered as
    images, supplements, repositories linked and retrieved, the paper's own links, and whether a repository's text was
    cut. manifests maps paper_key to its bundle manifest; full is the full results papers.csv. Pure."""
    counted = full[full["counted"].astype(str) == "True"].set_index("paper")
    rows = []
    for k, m in sorted(manifests.items()):
        main = [s for s in m["sources"] if s["kind"] == "main"]
        pages = [pg for s in main for pg in (s.get("pages") or [])]
        repos = [s for s in m["sources"] if s["kind"] == "repository"]
        own = str(counted.loc[k, "own_links"]) if k in counted.index else ""
        rows.append({"paper_key": k, "pk_main_pages": len(pages),
                     "pk_main_chars": sum(int(pg.get("chars_pymupdf") or 0) for pg in pages),
                     "pk_main_images": sum(int(pg.get("images") or 0) for pg in pages),
                     "pk_pages_rendered": sum(bool(pg.get("rendered")) for pg in pages),
                     "pk_supplements": sum(s["kind"] == "supplement" for s in m["sources"]),
                     "pk_repos_linked": len(repos), "pk_repos_retrieved": sum(s["status"] == "ok" for s in repos),
                     "pk_own_links": len(own.split()) if own and own != "nan" else 0,
                     "pk_repo_text_cut": bool(str(counted.loc[k, "repos_cut"]).strip() not in ("", "nan"))
                     if k in counted.index else False})
    out = pd.DataFrame(rows)
    out["pk_images_per_page"] = out["pk_main_images"] / out["pk_main_pages"].where(out["pk_main_pages"] > 0)
    return out


def get_author_frame(agg: pd.DataFrame, dois: pd.DataFrame) -> pd.DataFrame:
    """Return the author and citation covariates (`au_`) keyed by paper_key, joined on the lower-cased DOI; papers
    outside the author analysis get blanks and au_covered False. dois has paper_key and doi. Pure."""
    a = pd.DataFrame(agg[["doi", *AUTHOR_COLUMNS]]).copy()
    a["doi"] = [str(x).lower().strip() for x in a["doi"]]
    a = a[~a["doi"].duplicated()].set_index("doi").add_prefix("au_")
    d = dois[["paper_key", "doi"]].copy()
    d["doi"] = [str(x).lower().strip() for x in d["doi"]]
    out = d.merge(a, left_on="doi", right_index=True, how="left").drop(columns=["doi"])
    out["au_covered"] = out["au_team_size"].notna()
    return out


def get_dataset() -> pd.DataFrame:
    """Return the combined dataset: one row per chapter paper. Reads every input; raises if a join loses or doubles a
    paper."""
    keys = {k: rec for k, (rec, _) in get_papers().items() if k not in EXCLUDED}
    types = get_coder_types(get_sheet_types(SCORE_SHEET, "paper_key", "paper_type"),
                            get_sheet_types(SECOND_SHEET, "Paper key", "Paper type"))
    meta = get_meta_frame(pd.read_csv(USABLE_PAPERS), keys).merge(types, on="paper_key", how="left",
                                                                    validate="one_to_one")
    scores = get_score_frame(pd.read_csv(COMBINED_CELLS, dtype=str))
    venue = get_venue_frame(pd.read_csv(VENUE_VARS), pd.read_csv(VENUE_EXTRA))
    mr = get_mr_frame(pd.read_csv(MR_PAPERS))
    manifests = {k: json.loads((BUNDLES / k / "manifest.json").read_text()) for k in keys}
    packet = get_packet_frame(manifests, pd.read_csv(MR_FULL, dtype=str))
    authors = get_author_frame(pd.read_csv(AUTHOR_AGG), meta)
    out = meta
    for part in (scores, venue, mr, packet, authors):
        out = out.merge(part, on="paper_key", how="left", validate="one_to_one")
    if len(out) != len(keys) or out["paper_key"].duplicated().any():
        raise RuntimeError(f"dataset has {len(out)} rows for {len(keys)} papers")
    for col, src in (("dim_A", "scores"), ("vp_V1_policy_present", "venue"), ("mr_narrow", "machine readability"),
                     ("pk_main_pages", "packets"), ("stratum", "metadata"),
                     ("paper_type", "coder paper type")):
        if bool(out[col].isna().any()):
            raise RuntimeError(f"{src} missing for {sorted(out.loc[out[col].isna(), 'paper_key'])}")
    return out.sort_values("paper_key").reset_index(drop=True)


def get_dictionary(df: pd.DataFrame) -> list[str]:
    """Return the markdown lines of DATA_DICTIONARY.md: every column with its source, meaning, type, missing count and
    values (levels for categories, range for numbers). Pure."""
    def meaning(c: str) -> str:
        base = c.removesuffix("_upper")
        if base in VARIABLE_NAMES:
            return f"Rubric {base}, {VARIABLE_NAMES[base]} (0 absent, 1 partial, 2 full)" + (
                ", upper bound where the cell is kept as a range" if c.endswith("_upper") else ", lower bound")
        if base.startswith("dim_") and base[4:] in DIMENSION_NAMES:
            return f"Dimension {base[4:]}, {DIMENSION_NAMES[base[4:]]}: mean of its variables / 2 (0 to 1)"
        known = {"cohort": "batch1 (first cohort), batch2 (second cohort) or both",
                 "batch1_part": "for first-cohort papers: frame or paywalled supplement",
                 "stratum": "sampling stratum (field): BIO, CLM, NLP, RS, XD",
                 "paper_type": "paper type as labeled by the human coders: APPLIED, MODEL, SYSTEM, APP",
                 "access_status": "open access or paywalled",
                 "rubric_total": "sum of the 17 scores (lower bound)",
                 "n_human_coders": "human coders who scored the paper",
                 "cells_kept_as_range": "cells where humans disagreed and no rule settled them",
                 "mr_narrow": "some part of the study's own record (prompts, outputs, code, settings it used) has its "
                              "fullest version inside an image or in text that does not extract intact (M1 or M2); "
                              "human-check answers applied",
                 "mr_broad": "some part of the study's own record is blocked by any mechanism (M1 to M4)",
                 "mr_narrow_incl_examples": "as mr_narrow, counting illustrative examples too",
                 "mr_broad_incl_examples": "as mr_broad, counting illustrative examples too",
                 "mr_example_only": "the paper's only blocked parts are illustrative examples",
                 "mr_n_parts_with_own_content": "parts with at least an excerpt of the study's own record",
                 "mr_any_place_narrow": "some place a part appears is M1 or M2, even if the part is text elsewhere",
                 "mr_any_place_broad": "some place a part appears is blocked by any mechanism",
                 "mr_pipeline": "which reading pipeline is counted (claude or openai); assigned by a seeded draw",
                 "mr_n_parts_with_content": "parts (of prompt, output, code, settings) with content to read",
                 "mr_n_parts_blocked": "parts of the study's own record whose fullest version is blocked",
                 "pk_images_per_page": "pictures per main-text page",
                 "au_covered": "the paper is in the author-metrics analysis (first cohort and paywalled supplement)"}
        if c in known:
            return known[c]
        for part in ("prompt", "output", "code", "settings"):
            if c == f"mr_{part}_has_content":
                return f"the paper gives at least an example, an excerpt or the whole {part}"
            if c == f"mr_{part}_form":
                return f"form of the fullest {part}: text, image, text_not_extractable, video_or_app, " \
                       f"not_retrievable, or no_content"
            if c == f"mr_{part}_mechanism":
                return f"blocking mechanism of the fullest {part}: M1 image, M2 does not extract, M3 non-text, " \
                       f"M4 not retrievable; blank when text or no content"
        if c.startswith("vp_asked_"):
            return f"strength with which the venue asks for item '{c[9:]}' (blank: no policy)"
        if c.startswith("vp_gave_"):
            return f"whether the paper gives the asked item '{c[8:]}' (blank: not asked)"
        if c.startswith("vp_"):
            return "venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies)"
        if c.startswith("vq_"):
            return "extra venue-policy question (lit_review/venue_policies/data/library/extra_questions)"
        if c.startswith("pk_"):
            return "what the reading packet held (bundle manifest)"
        if c.startswith("au_"):
            return "author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered"
        return "paper metadata (combined_usable_papers.csv)"

    lines = ["# Data dictionary: chapter_papers_combined.csv", "",
             f"{len(df)} rows (one per chapter paper) and {df.shape[1]} columns. Built by "
             "`chapter1/explore/dataset.py`; inputs and their checksums are in provenance.json.", "",
             "| Column | Meaning | Type | Missing | Values |", "|---|---|---|---|---|"]
    for c in df.columns:
        s = pd.Series(df[c])
        if pd.api.types.is_bool_dtype(s) or (s.dropna().nunique() <= 12 and not pd.api.types.is_float_dtype(s)):
            vals = "; ".join(f"{k} {v}" for k, v in s.astype(str).value_counts().head(12).items())
            kind = "category"
        elif pd.api.types.is_numeric_dtype(s):
            vals, kind = (f"{s.min():g} to {s.max():g}, median {s.median():g}" if bool(s.notna().any()) else ""), "number"
        else:
            vals, kind = f"{s.nunique()} distinct", "text"
        lines.append(f"| {c} | {meaning(c)} | {kind} | {int(s.isna().sum())} | {vals.replace('|', '/')} |")
    return lines


def set_dataset(out: Path = EXPLORE_DATA) -> pd.DataFrame:
    """Write chapter_papers_combined.csv, DATA_DICTIONARY.md and provenance.json and return the dataset. Side effect:
    writes three files."""
    df = get_dataset()
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / DATASET_NAME, index=False)
    (out / "DATA_DICTIONARY.md").write_text("\n".join(get_dictionary(df)) + "\n")
    inputs = [COMBINED_CELLS, SCORE_SHEET, SECOND_SHEET, USABLE_PAPERS, VENUE_VARS, VENUE_EXTRA, AUTHOR_AGG, MR_PAPERS,
              MR_FULL]
    prov = {"rows": len(df), "columns": df.shape[1],
            "inputs": {str(p.relative_to(PACKAGE.parent)): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
            "bundles": "chapter1_analysis/data/machine_readable/bundles/<paper>/manifest.json"}
    (out / "provenance.json").write_text(json.dumps(prov, indent=1))
    return df


if __name__ == "__main__":
    data = set_dataset()
    print(f"{len(data)} papers, {data.shape[1]} columns; written to {EXPLORE_DATA}")
