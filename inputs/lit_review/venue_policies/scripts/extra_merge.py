"""Join the two coders of the eight further policy questions, apply the adjudication, and carry the answers to papers.

Reads (all under data/library/extra_questions/ unless noted):
- gpt/<version_id>.json: the gpt coder's CallResult per version (extra_questions.py gpt).
- claude/labels.jsonl: the claude coder's sentence labels; a label carries to every version containing the sentence.
- sentence_pool.jsonl: the unique sentences with their versions and keyword-screen hits (extra_questions.py pool).
- adjudication.jsonl: one decision per disputed claim (question, text, side, decision, reason). Claims without a
  decision are written to disputes.csv and keep the version "unresolved".
- ../selections.json, ../out/adjudicated/clauses_in_force.csv, ../policy_codes/final/*.json, ../versions/*.txt.

Writes under data/library/extra_questions/out/:
- version_answers.csv: one row per version and question: claude, gpt, agreement, final, the supporting quotes.
- disputes.csv: the claims on which the coders differ, one row per question and distinct text, with any decision.
- agreement.csv: per question, the 2 by 2 of claude against gpt over versions, before adjudication.
- paper_answers.csv: one row per paper, each question at the published date on the primary pages (any page in
  force), plus the same restricted to quotes whose scope covers research use.
- venue_answers.csv: one row per venue at its papers' published dates (any paper), and at the R2025 reference date.
- pages_disagree_evidence.csv and the typed pages-disagree columns in paper_answers.csv (no model).
- coverage_unmatched.csv: AI sentences with directive wording in versions with author AI text that no final clause
  quote of the version contains (a recall check of the earlier topic coding, for the human pass).
- quote_check_existing.csv: every final clause quote of the earlier coding checked verbatim against its version.
- consequence_three_way.csv: the earlier marker consequence_stated beside the new claude and gpt answers.
- for_human_pass.csv: every final "yes" claim and every dispute, one row each, with a blank column for the reviewer.
- SUMMARY.md: every count, with totals and percentages.

No model calls. Exports: set_merge.
Side effects: writes the files above.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from code_items import get_squashed
from extra_questions import AI_WORDS, QUESTIONS, get_sentences, get_version_ids, get_version_text
from models import DATA

LIB = DATA / "library"
EQ = LIB / "extra_questions"
OUT = EQ / "out"
RANK = {"no": 0, "parts or sections only": 1, "specific outputs or decisions": 2, "yes": 2}
RESEARCH_SCOPES = {"research", "any", "unspecified", "code"}
DECISION_WORDS = re.compile(r"\b(decision|decisions|decide|choice|choices|chose|judge?ment|interpretations?)\b", re.I)
DECISION_SCREEN = re.compile(r"\b(decision|decisions|decide[sd]?|deciding|choice|choices|chose|choose|judge?ment|"
                             r"interpretations?|interpret(ed|ing)?|analytical (step|steps|choices))\b", re.I)
IMAGE_WORDS = re.compile(r"\b(images?|figures?|graphics?|captions?|legends?|visuals?|artwork|cover art|photographs?|"
                         r"graphs?|charts?|illustrations?)\b", re.I)
REVIEWER = re.compile(r"\b(reviewers?|editors?|editorial board|peer review)\b", re.I)
BASIS_WORDS = re.compile(r"\b(follows?|following|in line with|in accordance|according to|aligned?|aligns|based on|"
                         r"consistent with|member of|endorsed|in keeping)\b", re.I)
DIRECTIVE = re.compile(r"\b(must|should|shall|required|requires|require|please|need to|expected|encourage[sd]?|"
                       r"recommend\w*|asked to|may not|cannot|disclose|describe|declare|state|include|provide|"
                       r"report|document|indicate|specify|acknowledge|ensure)\b", re.I)


def get_rows(path: Path) -> list[dict[str, str]]:
    """Return the rows of a CSV file."""
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def set_rows(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    """Write rows to a CSV file. Side effect: writes path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0].keys()) if rows else ["empty"])
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("; ".join(v) if isinstance(v, list) else v) for k, v in r.items()})


def get_answer_name(rank: int, question: str) -> str:
    """Return the answer label for a rank."""
    if question == "which_outputs":
        return {0: "no", 1: "parts or sections only", 2: "specific outputs or decisions"}[rank]
    return "yes" if rank else "no"


def get_claims(versions: list[str]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Return {(version, question): [claim]} from both coders. A claim is one supporting passage with its answer,
    kind (instruction or example), scope and coder."""
    claims: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    pool = {r["sid"]: r for r in map(json.loads, (EQ / "sentence_pool.jsonl").open())}
    for lab in map(json.loads, (EQ / "claude" / "labels.jsonl").open()):
        for v in pool[lab["sid"]]["versions"]:
            claims[(v, lab["question"])].append({
                "coder": "claude", "text": lab["text"], "answer": lab["answer"], "kind": lab["kind"],
                "applies_to": lab["applies_to"], "extra": lab["extra"], "note": lab["note"]})
    for v in versions:
        form = json.loads((EQ / "gpt" / f"{v}.json").read_text())["form"]
        for q in QUESTIONS:
            a = form[q]
            for qt in a["quotes"]:
                extra = {k: a[k] for k in ("records_what", "records_how", "consequence_actions", "guidance_names")
                         if k in a}
                claims[(v, q)].append({"coder": "gpt", "text": qt["quote"], "answer": a["answer"],
                                       "kind": qt["kind"], "applies_to": qt["applies_to"], "extra": extra,
                                       "note": ""})
    return claims


def get_is_image_rule(claim: dict[str, Any]) -> bool:
    """Return True for a passage about images or figures only: scope tagged images, or image wording with no other
    scope, and nothing beyond images and the research use that produced them."""
    scopes = set(claim["applies_to"])
    tagged = "images" in scopes or (bool(IMAGE_WORDS.search(claim["text"])) and scopes <= {"unspecified"})
    return tagged and scopes <= {"images", "research", "unspecified"}


def get_coder_answer(claims: list[dict[str, Any]], coder: str, question: str) -> int:
    """Return a coder's rank for one version and question: the highest answer among its instruction claims."""
    return max((RANK[c["answer"]] for c in claims if c["coder"] == coder and c["kind"] == "instruction"), default=0)


def get_overlap(a: str, b: str) -> bool:
    """Return True when one passage contains the other after squashing (a gpt quote may span two pool sentences)."""
    x, y = get_squashed(a), get_squashed(b)
    return bool(x) and bool(y) and (x in y or y in x)


def get_adjudication() -> dict[tuple[str, str, str], dict[str, str]]:
    """Return {(question, coder, squashed text): decision row} from adjudication.jsonl."""
    path = EQ / "adjudication.jsonl"
    out = {}
    if path.exists():
        for r in map(json.loads, path.open()):
            out[(r["question"], r["coder"], get_squashed(r["text"]))] = r
    return out


def get_human() -> dict[tuple[str, str], str]:
    """Return {(question, squashed text): decision} from human_review.csv, the reviewer's copy of
    out/for_human_pass.csv with reviewer_decision filled in (accept, reject, parts or sections only)."""
    path = EQ / "human_review.csv"
    if not path.exists():
        return {}
    return {(r["question"], get_squashed(r["text"])): r["reviewer_decision"].strip()
            for r in get_rows(path) if r.get("reviewer_decision", "").strip()}


def get_human_checked() -> list[str]:
    """Return the questions, in QUESTIONS order, for which every row of out/for_human_pass.csv has a reviewer
    decision in human_review.csv. Reads both files; returns [] when either is missing."""
    path = OUT / "for_human_pass.csv"
    human = get_human()
    if not path.exists() or not human:
        return []
    rows = get_rows(path)
    return [q for q in QUESTIONS if any(r["question"] == q for r in rows)
            and all((q, get_squashed(r["text"])) in human for r in rows if r["question"] == q)]


def get_reviewers() -> dict[str, set[str]]:
    """Return {question: the set of reviewer labels} from the reviewer column of human_review.csv ('investigator',
    'student'); empty when the file or the column is missing. Reads the file."""
    path = EQ / "human_review.csv"
    out: dict[str, set[str]] = {}
    if path.exists():
        for r in get_rows(path):
            if r.get("reviewer_decision", "").strip():
                out.setdefault(r["question"], set()).add(r.get("reviewer", "").strip() or "unrecorded")
    return out


def set_human(question: str, rank: int, status: str, kept: list[dict[str, Any]], claims: list[dict[str, Any]],
              human: dict[tuple[str, str], str]) -> tuple[int, str, list[dict[str, Any]]]:
    """Return (rank, status, kept) after the reviewer's decisions, which override both coders and the AI
    adjudication: reject drops a claim, accept adds it, 'parts or sections only' lowers its grain."""
    touched = False
    out = []
    for c in kept:
        h = human.get((question, get_squashed(c["text"])))
        if h == "reject":
            touched = True
            continue
        if h == "parts or sections only":
            touched = True
            c = {**c, "answer": "parts or sections only"}
        out.append(c)
    for c in claims:
        if c["kind"] == "instruction" and human.get((question, get_squashed(c["text"]))) == "accept" and not any(
                get_squashed(k["text"]) == get_squashed(c["text"]) for k in out):
            touched = True
            out.append(c)
    if not touched:
        return rank, status, kept
    return max((RANK[c["answer"]] for c in out), default=0), "human-reviewed", out


def get_final(claims: list[dict[str, Any]], question: str, adj: dict[tuple[str, str, str], dict[str, str]]
              ) -> tuple[int, str, list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (final rank, status, accepted claims, disputed claims) for one version and question.

    Agreed: both coders give the same rank; the instruction claims of both are kept.
    Disputed: the claims of the higher side above the lower side's rank go to adjudication. A decision is
    "accept", "reject", or "parts or sections only" (for which_outputs). Without decisions the status is
    "unresolved" and the final rank is the lower side's."""
    ins = [c for c in claims if c["kind"] == "instruction"]
    rc, rg = get_coder_answer(claims, "claude", question), get_coder_answer(claims, "gpt", question)
    if rc == rg:
        # an agreed answer keeps both coders' passages, except a passage the adjudication rejected elsewhere
        kept = [c for c in ins if adj.get((question, c["coder"], get_squashed(c["text"])), {}).get("decision")
                != "reject"]
        if rc and kept:
            return max(RANK[c["answer"]] for c in kept), "agreed", kept, []
        return rc, "agreed", ins, []
    low = min(rc, rg)
    high_coder = "claude" if rc > rg else "gpt"
    disputed = [c for c in ins if c["coder"] == high_coder and RANK[c["answer"]] > low]
    kept = [c for c in ins if c not in disputed]
    rank, open_ = low, False
    for c in disputed:
        d = adj.get((question, c["coder"], get_squashed(c["text"])))
        if d is None:
            # a gpt quote that contains or sits inside an agreed claude sentence inherits its decision
            open_ = True
            continue
        if d["decision"] == "accept":
            rank = max(rank, RANK[c["answer"]])
            kept.append(c)
        elif d["decision"] == "parts or sections only":
            rank = max(rank, 1)
            kept.append({**c, "answer": "parts or sections only"})
    status = "unresolved" if open_ else "adjudicated"
    return rank, status, kept, disputed


def get_papers_in_force() -> dict[str, list[str]]:
    """Return {paper_key: [version_id]} for the primary pages in force at each paper's published date."""
    sel = json.loads((LIB / "selections.json").read_text())
    out: dict[str, list[str]] = defaultdict(list)
    for r in sel:
        if r["layer"] == "primary" and r["target"].endswith(":published") and r["version_id"] not in ("", "none"):
            out[r["target"].rsplit(":", 1)[0]].append(r["version_id"])
    return out


def get_venues_at(target: str) -> dict[str, list[str]]:
    """Return {venue_id: [version_id]} for the primary pages in force at a reference target (e.g. R2025)."""
    sel = json.loads((LIB / "selections.json").read_text())
    out: dict[str, list[str]] = defaultdict(list)
    for r in sel:
        if r["layer"] == "primary" and r["target"] == target and r["version_id"] not in ("", "none"):
            out[r["venue_id"]].append(r["version_id"])
    return out


def get_pages_disagree() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Return per-paper typed pages-disagree flags and the evidence rows, from the adjudicated clauses in force at
    the published date on primary pages. Types: strength (two pages give the same topic different strongest
    wording), place (two pages name disjoint places for the disclosure), one-page-only (a disclosure topic asked
    on one page with author AI text and not on another such page)."""
    rows = [r for r in get_rows(LIB / "out" / "adjudicated" / "clauses_in_force.csv")
            if r["target"].endswith(":published") and r["layer"] == "primary"]
    by_paper: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_paper[r["target"].rsplit(":", 1)[0]].append(r)
    flags: dict[str, dict[str, Any]] = {}
    evidence: list[dict[str, Any]] = []
    disclosure = ("disclose_use", "disclose_tool_name", "disclose_version", "disclose_provider", "disclose_purpose",
                  "disclose_prompts", "disclose_date_of_use", "disclose_sections_affected", "disclose_verification",
                  "declaration_statement")
    for paper, rs in by_paper.items():
        pages = sorted({r["page_id"] for r in rs})
        f = {"strength": 0, "place": 0, "one_page_only": 0}
        for topic in sorted({r["topic"] for r in rs}):
            per = defaultdict(list)
            for r in rs:
                if r["topic"] == topic and r["level"] not in ("", "None"):
                    per[r["page_id"]].append(r)
            top = {p: max(cl, key=lambda c: int(c["level"])) for p, cl in per.items()}
            if len({int(c["level"]) for c in top.values()}) > 1:
                f["strength"] += 1
                for p, c in sorted(top.items()):
                    evidence.append({"paper_key": paper, "type": "strength", "topic": topic, "page_id": p,
                                     "level": c["label"], "quote": c["quote"]})
        places = {}
        for r in rs:
            if r["topic"] == "disclosure_location" and r["places"]:
                places.setdefault(r["page_id"], set()).update(p for p in r["places"].split(",") if p)
        sets = list(places.values())
        if any(not (a & b) for i, a in enumerate(sets) for b in sets[i + 1:]):
            f["place"] = 1
            for p, s in sorted(places.items()):
                evidence.append({"paper_key": paper, "type": "place", "topic": "disclosure_location", "page_id": p,
                                 "level": ",".join(sorted(s)), "quote": ""})
        if len(pages) > 1:
            asked = {p: {r["topic"] for r in rs if r["page_id"] == p and r["topic"] in disclosure
                         and r["level"] not in ("", "None") and int(r["level"]) > 0} for p in pages}
            with_disc = [p for p in pages if asked[p]]
            for t in disclosure:
                on = [p for p in with_disc if t in asked[p]]
                if on and len(on) < len(with_disc):
                    f["one_page_only"] += 1
                    for p in with_disc:
                        evidence.append({"paper_key": paper, "type": "one page only", "topic": t, "page_id": p,
                                         "level": "asked" if p in on else "not asked", "quote": ""})
        flags[paper] = {"n_pages_with_ai_clauses": len(pages), "pages_strength_differs_topics": f["strength"],
                        "pages_place_differs": "yes" if f["place"] else "no",
                        "pages_one_page_only_topics": f["one_page_only"]}
    return flags, evidence


def get_coverage(versions: list[str]) -> list[dict[str, Any]]:
    """Return AI sentences with directive wording, in versions with author AI text, that no final clause quote
    of the version contains or overlaps (a recall check of the earlier topic coding)."""
    out = []
    for v in versions:
        p = LIB / "policy_codes" / "final" / f"{v}.json"
        if not p.exists():
            continue
        form = json.loads(p.read_text())
        if form.get("has_author_ai_text") != "yes":
            continue
        quotes = [get_squashed(c["quote"]) for t in form["topics"].values() for c in t["clauses"]]
        for s in get_sentences(get_version_text(v)):
            if len(s) < 30 or not AI_WORDS.search(s) or not DIRECTIVE.search(s) or REVIEWER.search(s):
                continue
            sq = get_squashed(s)
            if not any(sq in q or q in sq for q in quotes):
                out.append({"version_id": v, "sentence": s})
    return out


def get_quote_check(versions: list[str]) -> list[dict[str, Any]]:
    """Return one row per final clause quote of the earlier coding with whether it is verbatim in its version."""
    out = []
    for v in versions:
        p = LIB / "policy_codes" / "final" / f"{v}.json"
        if not p.exists():
            continue
        src = get_squashed(get_version_text(v))
        form = json.loads(p.read_text())
        for t, slot in form["topics"].items():
            for c in slot["clauses"]:
                out.append({"version_id": v, "topic": t, "verbatim": "yes" if get_squashed(c["quote"]) in src
                            else "no", "quote": c["quote"]})
    return out


def get_decision_screen(versions: list[str]) -> list[dict[str, Any]]:
    """Return every distinct sentence that has a decision word and an AI mention within one sentence, across all
    versions, joined to the reading recorded in decision_word_readings.csv ('unread' when none)."""
    readings = {r["sentence"]: r["reading"] for r in get_rows(EQ / "decision_word_readings.csv")} if (
        EQ / "decision_word_readings.csv").exists() else {}
    hits: dict[str, set[str]] = defaultdict(set)
    for v in versions:
        ss = [re.sub(r"\s+", " ", s).strip() for s in get_sentences(get_version_text(v))]
        fl = [bool(AI_WORDS.search(s)) for s in ss]
        for i, s in enumerate(ss):
            if DECISION_SCREEN.search(s) and any(fl[max(0, i - 1):i + 2]):
                hits[s].add(v)
    return [{"n_versions": len(vs), "reading": readings.get(s, "unread"), "sentence": s, "versions": sorted(vs)}
            for s, vs in sorted(hits.items(), key=lambda x: (-len(x[1]), x[0]))]


def get_pct(n: int, d: int) -> str:
    """Return 'n of d (p%)'."""
    return f"{n} of {d} ({100 * n / d:.0f}%)" if d else f"{n} of 0"


def set_merge() -> None:
    """Build every output listed in the module docstring. Side effect: writes files under OUT."""
    versions = get_version_ids()
    claims = get_claims(versions)
    adj = get_adjudication()
    human = get_human()
    vrows, disputes, final = [], {}, {}
    agree: dict[str, Counter[str]] = {q: Counter() for q in QUESTIONS}
    for v in versions:
        for q in QUESTIONS:
            cl = claims.get((v, q), [])
            rc, rg = get_coder_answer(cl, "claude", q), get_coder_answer(cl, "gpt", q)
            agree[q][f"claude {get_answer_name(rc, q)} / gpt {get_answer_name(rg, q)}"] += 1
            rank, status, kept, disp = get_final(cl, q, adj)
            rank, status, kept = set_human(q, rank, status, kept, cl, human)
            final[(v, q)] = (rank, kept)
            names_dec = "yes" if q == "which_outputs" and any(
                DECISION_WORDS.search(c["text"]) for c in kept if c["answer"] == "specific outputs or decisions") else ""
            vrows.append({"version_id": v, "question": q, "names_decisions": names_dec,
                          "claude": get_answer_name(rc, q),
                          "gpt": get_answer_name(rg, q), "status": status, "final": get_answer_name(rank, q),
                          "final_quotes": " || ".join(sorted({c["text"] for c in kept})),
                          "example_quotes": " || ".join(sorted({c["text"] for c in cl if c["kind"] == "example"}))})
            for c in disp:
                key = (q, c["coder"], get_squashed(c["text"]))
                d = adj.get(key, {})
                row = disputes.setdefault(key, {"question": q, "coder": c["coder"], "answer": c["answer"],
                                                "text": c["text"], "applies_to": ",".join(c["applies_to"]),
                                                "n_versions": 0, "versions": [], "decision": d.get("decision", ""),
                                                "reason": d.get("reason", "")})
                row["n_versions"] += 1
                row["versions"].append(v)
    OUT.mkdir(parents=True, exist_ok=True)
    set_rows(OUT / "version_answers.csv", vrows)
    drows = sorted(disputes.values(), key=lambda r: (r["question"], r["coder"], -r["n_versions"]))
    set_rows(OUT / "disputes.csv", drows, ["question", "coder", "answer", "decision", "reason", "applies_to",
                                           "n_versions", "text", "versions"])
    arows = []
    for q in QUESTIONS:
        n = len(versions)
        same = sum(c for k, c in agree[q].items() if k.split(" / ")[0][7:] == k.split(" / ")[1][4:])
        arows.append({"question": q, "versions": n, "agree": same, "agree_pct": f"{100 * same / n:.1f}",
                      **dict(agree[q])})
    set_rows(OUT / "agreement.csv", arows, ["question", "versions", "agree", "agree_pct"] + sorted(
        {k for q in QUESTIONS for k in agree[q]}))
    # papers
    in_force = get_papers_in_force()
    pv = {r["paper_key"]: r for r in get_rows(LIB / "out" / "chapter" / "paper_variables.csv")}
    flags, evidence = get_pages_disagree()
    set_rows(OUT / "pages_disagree_evidence.csv", evidence)
    prow = []
    for k, r in sorted(pv.items()):
        vs = sorted(set(in_force.get(k, [])))
        row: dict[str, Any] = {"paper_key": k, "in_chapter": r["in_chapter"], "venue_id": r["venue_id"],
                               "publisher": r["publisher"], "V1_policy_present": r["V1_policy_present"],
                               "C1_compliance": r["C1_compliance"], "n_versions_in_force": len(vs)}
        has_policy = r["V1_policy_present"] in ("disclosure rule", "AI text, no disclosure rule")
        for q in QUESTIONS:
            ranks = [final[(v, q)][0] for v in vs if (v, q) in final]
            rr = [max([RANK[c["answer"]] for c in final[(v, q)][1]
                       if set(c["applies_to"]) & RESEARCH_SCOPES], default=0) for v in vs if (v, q) in final]
            row[q] = get_answer_name(max(ranks, default=0), q) if has_policy else ""
            row[f"{q}_research_scope"] = get_answer_name(max(rr, default=0), q) if has_policy else ""
            row[f"{q}_quotes"] = " || ".join(sorted({c["text"] for v in vs for c in final.get((v, q), (0, []))[1]})
                                            ) if has_policy else ""
        kept_w = [c for v in vs for c in final.get((v, "which_outputs"), (0, []))[1]]
        row["which_outputs_beyond_images"] = get_answer_name(max(
            [RANK[c["answer"]] for c in kept_w if not get_is_image_rule(c)], default=0),
            "which_outputs") if has_policy else ""
        row["which_outputs_names_decisions"] = ("yes" if any(DECISION_WORDS.search(c["text"]) for c in kept_w
                                                             if c["answer"] != "parts or sections only") else "no"
                                                ) if has_policy else ""
        kept_g = [c for v in vs for c in final.get((v, "guidance"), (0, []))[1]]
        row["guidance_stated_basis"] = ("yes" if any(BASIS_WORDS.search(c["text"]) for c in kept_g) else "no"
                                        ) if has_policy else ""
        fl = flags.get(k, {})
        row |= {"n_pages_with_ai_clauses": fl.get("n_pages_with_ai_clauses", 0),
                "pages_strength_differs_topics": fl.get("pages_strength_differs_topics", 0),
                "pages_place_differs": fl.get("pages_place_differs", "no"),
                "pages_one_page_only_topics": fl.get("pages_one_page_only_topics", 0),
                "V5_pages_disagree_old": r["V5_pages_disagree"], "V5_consequence_stated_old": r["V5_consequence_stated"]}
        prow.append(row)
    set_rows(OUT / "paper_answers.csv", prow)
    # venues: any of its papers at the published date, and the R2025 reference date
    vrow = []
    ref = get_venues_at("R2025")
    venues = sorted({r["venue_id"] for r in pv.values()})
    for vid in venues:
        papers = [p for p in prow if p["venue_id"] == vid and p["in_chapter"] == "yes"]
        row = {"venue_id": vid, "n_papers": len(papers)}
        for q in QUESTIONS:
            row[f"{q}_published"] = get_answer_name(max((RANK.get(p[q], 0) for p in papers), default=0), q)
            vs = sorted(set(ref.get(vid, [])))
            row[f"{q}_R2025"] = get_answer_name(max((final[(v, q)][0] for v in vs if (v, q) in final), default=0), q)
        vrow.append(row)
    set_rows(OUT / "venue_answers.csv", vrow)
    dws = get_decision_screen(versions)
    set_rows(OUT / "decision_word_screen.csv", dws, ["n_versions", "reading", "sentence", "versions"])
    cov = get_coverage(versions)
    set_rows(OUT / "coverage_unmatched.csv", cov, ["version_id", "sentence"])
    qc = get_quote_check(versions)
    set_rows(OUT / "quote_check_existing.csv", qc)
    three = []
    for v in versions:
        p = LIB / "policy_codes" / "final" / f"{v}.json"
        old = json.loads(p.read_text())["markers"]["consequence_stated"]["value"] if p.exists() else ""
        r = next(x for x in vrows if x["version_id"] == v and x["question"] == "consequence")
        three.append({"version_id": v, "old_marker": old, "claude": r["claude"], "gpt": r["gpt"],
                      "final": r["final"]})
    set_rows(OUT / "consequence_three_way.csv", three)
    # the human pass list: every final yes claim (distinct text per question) and every dispute
    hp: dict[tuple[str, str], dict[str, Any]] = {}
    for (v, q), (rank, kept) in final.items():
        for c in kept:
            key = (q, get_squashed(c["text"]))
            h = hp.setdefault(key, {"question": q, "answer": c["answer"], "kind": c["kind"], "text": c["text"],
                                    "coders": set(), "n_versions": 0, "versions": [], "reviewer_decision": "",
                                    "reviewer_note": ""})
            h["coders"].add(c["coder"])
            if v not in h["versions"]:
                h["versions"].append(v)
                h["n_versions"] += 1
    hrows = [{**h, "coders": ",".join(sorted(h["coders"])), "source": "final yes"} for h in hp.values()]
    hrows += [{"question": d["question"], "answer": d["answer"], "kind": "instruction", "text": d["text"],
               "coders": d["coder"], "n_versions": d["n_versions"], "versions": d["versions"],
               "source": f"dispute, AI adjudication: {d['decision'] or 'none'}", "reviewer_decision": "",
               "reviewer_note": d["reason"]} for d in drows if d["decision"] != "accept"]
    set_rows(OUT / "for_human_pass.csv", sorted(hrows, key=lambda r: (r["question"], r["source"], -r["n_versions"])),
             ["question", "answer", "source", "coders", "n_versions", "text", "reviewer_decision", "reviewer_note",
              "versions"])
    set_summary(versions, vrows, arows, drows, prow, vrow, cov, qc, three, dws)


def set_summary(versions: list[str], vrows: list[dict[str, Any]], arows: list[dict[str, Any]],
                drows: list[dict[str, Any]], prow: list[dict[str, Any]], vrow: list[dict[str, Any]],
                cov: list[dict[str, Any]], qc: list[dict[str, Any]], three: list[dict[str, Any]],
                dws: list[dict[str, Any]]) -> None:
    """Write SUMMARY.md with every count. Side effect: writes OUT/SUMMARY.md."""
    n = len(versions)
    checked = get_human_checked()
    rest = [q for q in QUESTIONS if q not in checked]
    who = get_reviewers()
    by = {q: " and ".join(sorted(who.get(q, {"unrecorded"}))) for q in checked}
    groups: dict[str, list[str]] = {}
    for q in checked:
        groups.setdefault(by[q], []).append(q)
    status = ("Every count is AI-coded (claude and gpt, then an AI adjudication of the disputes) until the human pass "
              "in for_human_pass.csv is done." if not checked else
              "Human-checked (every passage confirmed in human_review.csv): "
              + "; ".join(f"by the {k}: {', '.join(v)}" for k, v in groups.items()) + ". "
              f"Still AI-coded: {', '.join(rest) or 'none'}. "
              "The headline (no text asks which decisions came from AI) was checked by the investigator: "
              "HEADLINE_HUMAN_CHECK.md. Questions checked by the student await the investigator's sample check.")
    L = ["# Eight further policy questions: summary", "",
         "Generated by scripts/extra_merge.py. Do not edit by hand. Definitions: agent/v3/EXTRA_QUESTIONS.md. "
         + status, "", f"## Versions ({n} archived policy texts)", "",
         "| Question | final yes (any grain) | claude yes | gpt yes | agree before adjudication | unresolved |",
         "|---|---|---|---|---|---|"]
    for q, a in zip(QUESTIONS, arows):
        rs = [r for r in vrows if r["question"] == q]
        fy = sum(r["final"] != "no" for r in rs)
        L.append(f"| {q} | {get_pct(fy, n)} | {sum(r['claude'] != 'no' for r in rs)} | "
                 f"{sum(r['gpt'] != 'no' for r in rs)} | {a['agree']} of {n} ({a['agree_pct']}%) | "
                 f"{sum(r['status'] == 'unresolved' for r in rs)} |")
    rs = [r for r in vrows if r["question"] == "which_outputs"]
    L += ["", "which_outputs by grain (final): " + ", ".join(f"{k} {v}" for k, v in Counter(
        r["final"] for r in rs).most_common()) + ".", ""]
    n_v = n
    ch = [p for p in prow if p["in_chapter"] == "yes"]
    pol = [p for p in ch if p["V1_policy_present"] in ("disclosure rule", "AI text, no disclosure rule")]
    comp = [p for p in pol if p["C1_compliance"] == "meets everything asked"]
    L += [f"## Chapter papers ({len(ch)}), policy text at the published date ({len(pol)})", "",
          "Any primary page in force at the paper's published date. 'Research scope' counts only quotes whose "
          "scope covers research, code, any or unspecified use.", "",
          "| Question | papers, any scope | papers, research scope | of the papers that meet everything asked |",
          "|---|---|---|---|"]
    for q in QUESTIONS:
        a = sum(p[q] not in ("", "no") for p in pol)
        b = sum(p[f"{q}_research_scope"] not in ("", "no") for p in pol)
        c = sum(p[q] not in ("", "no") for p in comp)
        L.append(f"| {q} | {get_pct(a, len(pol))} | {get_pct(b, len(pol))} | {get_pct(c, len(comp))} |")
    L += ["", "which_outputs at the paper level: " + ", ".join(f"{k} {v}" for k, v in Counter(
        p["which_outputs"] for p in pol).most_common()) + ".",
          "which_outputs beyond image-only rules: " + ", ".join(f"{k} {v}" for k, v in Counter(
              p["which_outputs_beyond_images"] for p in pol).most_common()) + ".",
          f"A which_outputs passage at the specific grain that names decisions, choices, judgment or interpretation: "
          f"{get_pct(sum(p['which_outputs_names_decisions'] == 'yes' for p in pol), len(pol))} papers; "
          f"{sum(r['names_decisions'] == 'yes' for r in vrows)} of {n_v} versions.",
          f"guidance stated as the basis of the rules (follows, in line with, based on ...), not only listed: "
          f"{get_pct(sum(p['guidance_stated_basis'] == 'yes' for p in pol), len(pol))}.", ""]
    nv = [v for v in vrow if v["n_papers"]]
    del n_v
    L += [f"## Venues ({len(nv)} with chapter papers)", "", "| Question | venues at papers' published dates | "
          "venues at R2025 |", "|---|---|---|"]
    for q in QUESTIONS:
        L.append(f"| {q} | {get_pct(sum(v[f'{q}_published'] != 'no' for v in nv), len(nv))} | "
                 f"{get_pct(sum(v[f'{q}_R2025'] != 'no' for v in nv), len(nv))} |")
    st = sum(int(p["pages_strength_differs_topics"]) > 0 for p in pol)
    pl = sum(p["pages_place_differs"] == "yes" for p in pol)
    op = sum(int(p["pages_one_page_only_topics"]) > 0 for p in pol)
    multi = sum(int(p["n_pages_with_ai_clauses"]) > 1 for p in pol)
    old = sum(p["V5_pages_disagree_old"] == "yes" for p in pol)
    L += ["", "## Pages that disagree (computed from the adjudicated clauses, no model)", "",
          f"- Papers whose venue had more than one primary page with AI clauses at the published date: "
          f"{get_pct(multi, len(pol))}.",
          f"- Two pages give the same topic a different strongest wording: {get_pct(st, len(pol))} "
          f"(this is the earlier V5_pages_disagree definition, which gave {old}).",
          f"- Two pages name different places for the disclosure with no place in common: {get_pct(pl, len(pol))}.",
          f"- A disclosure item asked on one page and not on another page that asks for disclosure: "
          f"{get_pct(op, len(pol))}.", ""]
    c3 = Counter((t["old_marker"], t["final"]) for t in three)
    L += ["## Consequence: the earlier marker beside the new answer (versions)", "",
          "| earlier marker | new final yes | new final no |", "|---|---|---|",
          f"| yes | {c3[('yes', 'yes')]} | {c3[('yes', 'no')]} |", f"| no | {c3[('no', 'yes')]} | {c3[('no', 'no')]} |",
          "", "## Third check on the decision question: every decision-word sentence near an AI mention", "",
          f"{len(dws)} distinct sentences in {len({v for d in dws for v in d['versions']})} versions, each read once "
          "(decision_word_screen.csv). Readings: " + ", ".join(f"{k} {v}" for k, v in Counter(
              d["reading"] for d in dws).most_common()) + ". Read as asking authors to identify which decisions came "
          f"from AI: {sum(d['reading'] == 'asks which decisions came from AI' for d in dws)}. Unread: "
          f"{sum(d['reading'] == 'unread' for d in dws)}.",
          "", "## Checks", "",
          f"- Disputed claims (distinct text per question): {len(drows)}; decided {sum(bool(d['decision']) for d in drows)}"
          f", accepted {sum(d['decision'] == 'accept' for d in drows)}.",
          f"- Earlier clause quotes verbatim in their version: {get_pct(sum(q['verbatim'] == 'yes' for q in qc), len(qc))}.",
          f"- AI sentences with directive wording that no earlier clause quote covers: {len(cov)} sentences in "
          f"{len({c['version_id'] for c in cov})} versions (coverage_unmatched.csv, for the human pass).", ""]
    (OUT / "SUMMARY.md").write_text("\n".join(L) + "\n")
