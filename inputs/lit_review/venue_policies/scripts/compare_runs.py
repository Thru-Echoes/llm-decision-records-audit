"""Compare coding runs cell by cell, build the checker input, and report agreement by family (schema version 2).

Cells are primitives in canonical form, so two runs that use different requirement ids still compare:
- provenance: per policy row, the set of governing page URLs and the capture timestamps read, page_coverage,
  p_policy_levels,
- policy: per policy row, every p_ column,
- requirement: per policy row and requirement kind, the sorted modalities in force (with places for locations),
- paper: per paper, dates, U and D columns,
- assessment: per paper and requirement kind (published target), 'applicable/status' joined over that kind,
- derived: every column derive.py computes (compared and reported, never sent to the checker).
Not compared: notes, flags, evidence, wording, reasons, policy_setter_reason.

Subcommands:
  diff <run1> <run2> <batch_id>                  writes data/checker_inputs/<batch_id>.json
  agree <label> <runA>:<batch> <runB>:<batch>... writes data/agreement_<label>.csv and .json, for pairs
                                                 given as runA,runB,batch triples via --pairs file
Side effects: writes the files named above.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from typing import Any

from agent_schema import VenueRecord
from derive import get_record_derived
from get_agreement import get_kappa
from models import DATA, PASSES

DEFAULT_CHECKER_FAMILIES = ("provenance", "policy", "requirement", "paper", "assessment")


def get_url_of(snapshot_id: str) -> str:
    """Return the page URL encoded in a snapshot's manifest, or the id when unknown."""
    from agent_harness import get_snapshot_meta
    meta = get_snapshot_meta(snapshot_id)
    return meta["url"] if meta else snapshot_id


def get_cells(record: dict[str, Any], with_derived: bool = False) -> dict[tuple[str, str], str]:
    """Return {(row, family:column): JSON value} for the compared cells of one venue record."""
    cells: dict[tuple[str, str], str] = {}
    cells[("venue", "policy:policy_setter")] = json.dumps(record["policy_setter"].strip().lower())
    ledger = {r["req_id"]: r for r in record["requirements"]}
    for row in record["policy_rows"]:
        t = row["target"]
        cells[(t, "provenance:governing_pages")] = json.dumps(sorted({get_url_of(s) for s in row["snapshot_ids"]}))
        cells[(t, "provenance:capture_timestamps")] = json.dumps(sorted(s.split("_")[1] for s in row["snapshot_ids"]
                                                                        if "_" in s))
        cells[(t, "provenance:page_coverage")] = json.dumps(row["page_coverage"])
        cells[(t, "provenance:p_policy_levels")] = json.dumps(sorted(row["p_policy_levels"]))
        for k, v in row.items():
            if k.startswith("p_") and k not in ("p_policy_levels", "p_stated_policy_date"):
                cells[(t, f"policy:{k}")] = json.dumps(v)
        by_kind: dict[str, list[str]] = defaultdict(list)
        for rid in row["requirement_ids"]:
            r = ledger.get(rid)
            if r:
                extra = f"[{r['place_logic']}:{','.join(sorted(r['places']))}]" if r["kind"] == "disclosure_location" else ""
                scope = f"|applies={','.join(sorted(r['applies_to']))}|excludes={','.join(sorted(r['excludes']))}"
                by_kind[r["kind"]].append(r["modality"] + extra + scope + f"|observable={r['observable_in_paper']}"
                                          + f"|condition={'yes' if r.get('condition') else 'no'}")
        from agent_schema import REQUIREMENT_KINDS
        for kind in REQUIREMENT_KINDS:
            cells[(t, f"requirement:{kind}")] = json.dumps(sorted(by_kind.get(kind, [])))
    rows = {r["target"]: r for r in record["policy_rows"]}
    for p in record["paper_rows"]:
        key = p["paper_key"]
        for k, v in p.items():
            if k.startswith(("u_", "d_")) or k.endswith("_date"):
                cells[(key, f"paper:{k}")] = json.dumps(sorted(v) if isinstance(v, list) else v)
        by_id = {a["req_id"]: a for a in p["assessments"]}
        for suffix in ("published", "received", "accepted", "published_end"):
            row = rows.get(f"{key}:{suffix}")
            if row is None:
                continue
            by_kind = defaultdict(list)
            for rid in row["requirement_ids"]:
                r, a = ledger.get(rid), by_id.get(rid)
                if r:
                    by_kind[r["kind"]].append(f"{r['modality']}:{a['applicable']}/{a['status']}" if a else f"{r['modality']}:missing")
            for kind, vals in by_kind.items():
                cells[(f"{key}:{suffix}", f"assessment:{kind}")] = json.dumps(sorted(vals))
    if with_derived:
        der = get_record_derived(VenueRecord.model_validate(record))
        for t, cols in der["policy"].items():
            for k, v in cols.items():
                if k != "target":
                    cells[(t, f"derived:{k}")] = json.dumps(v)
        for key, cols in der["paper"].items():
            for k, v in cols.items():
                if k != "paper_key":
                    cells[(key, f"derived:{k}")] = json.dumps(v)
    return cells


def get_record(run_id: str, batch_id: str, venue_id: str) -> dict[str, Any] | None:
    """Return a run's accepted record for a venue (the final_record for a checker run), or None."""
    path = PASSES / "agents" / run_id / batch_id / f"record_{venue_id}.json"
    if not path.exists():
        return None
    rec = json.loads(path.read_text())
    return rec.get("final_record", rec)


def get_differences(r1: dict[str, Any], r2: dict[str, Any]) -> list[dict[str, str]]:
    """Return the differing primitive cells between two records."""
    c1, c2 = get_cells(r1), get_cells(r2)
    out = []
    for key in sorted(set(c1) | set(c2)):
        a, b = c1.get(key, "null"), c2.get(key, "null")
        if a != b and key[1].split(":")[0] in DEFAULT_CHECKER_FAMILIES:
            out.append({"row": key[0], "column": key[1], "run1": a, "run2": b})
    return out


def set_checker_input(run1: str, run2: str, batch_id: str) -> None:
    """Write the checker input for a batch. Side effect: writes data/checker_inputs/<batch_id>.json."""
    batch = json.loads((DATA / "batches.json").read_text())[batch_id]
    venues = []
    for v in batch["venues"]:
        r1, r2 = get_record(run1, batch_id, v["venue_id"]), get_record(run2, batch_id, v["venue_id"])
        if r1 is None or r2 is None:
            print(f"{v['venue_id']}: missing a run record, skipped")
            continue
        venues.append({**v, "run1": r1, "run2": r2, "differences": get_differences(r1, r2)})
    out = DATA / "checker_inputs"
    out.mkdir(exist_ok=True)
    (out / f"{batch_id}.json").write_text(json.dumps({"batch_id": batch_id, "venues": venues}, indent=1))
    print({v["venue_id"]: len(v["differences"]) for v in venues})


def get_family_rows(label: str, ca: dict, cb: dict) -> list[dict[str, Any]]:
    """Return agreement rows per family and per column for one comparison."""
    by_col: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for key in set(ca) | set(cb):
        by_col[key[1]].append((ca.get(key, "null"), cb.get(key, "null")))
    rows = []
    fams: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for col, vals in by_col.items():
        fams[col.split(":")[0]].extend(vals)
    for fam, vals in sorted(fams.items()):
        agree = sum(a == b for a, b in vals)
        rows.append({"comparison": label, "family": fam, "column": "ALL", "n": len(vals), "agree": agree,
                     "percent_agreement": round(100 * agree / len(vals), 1), "cohens_kappa": "",
                     "positive_agreement": "", "categories": ""})
    for col, vals in sorted(by_col.items()):
        la, lb = [a for a, _ in vals], [b for _, b in vals]
        agree = sum(a == b for a, b in vals)
        cats = Counter(la + lb)
        k = get_kappa(la, lb) if 1 < len(cats) <= 10 else None
        pos = ""
        if len(cats) == 2 and any(c in cats for c in ('"yes"', '"mandatory"', '"met"')):
            p = next(c for c in ('"yes"', '"mandatory"', '"met"') if c in cats)
            a2 = sum(x == p and y == p for x, y in vals)
            bc = sum((x == p) != (y == p) for x, y in vals)
            pos = round(2 * a2 / (2 * a2 + bc), 3) if a2 + bc else ""
        rows.append({"comparison": label, "family": col.split(":")[0], "column": col, "n": len(vals), "agree": agree,
                     "percent_agreement": round(100 * agree / len(vals), 1),
                     "cohens_kappa": "undefined" if k is None else round(k, 3), "positive_agreement": pos,
                     "categories": json.dumps(dict(cats.most_common(6)))})
    return rows


def get_pair_cells(run_a: str, run_b: str, batches: list[str]) -> tuple[dict, dict]:
    """Return pooled cells (with derived) for two runs over batches, keyed by venue."""
    ca, cb = {}, {}
    all_batches = json.loads((DATA / "batches.json").read_text())
    for bid in batches:
        for v in all_batches[bid]["venues"]:
            ra, rb = get_record(run_a, bid, v["venue_id"]), get_record(run_b, bid, v["venue_id"])
            if ra is None or rb is None:
                continue
            for k, val in get_cells(ra, True).items():
                ca[(f"{v['venue_id']}|{k[0]}", k[1])] = val
            for k, val in get_cells(rb, True).items():
                cb[(f"{v['venue_id']}|{k[0]}", k[1])] = val
    return ca, cb


def main() -> None:
    cmd = sys.argv[1]
    if cmd == "diff":
        set_checker_input(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "agree":
        label, spec = sys.argv[2], json.loads(sys.argv[3])
        rows = []
        for comp in spec:
            ca, cb = get_pair_cells(comp["a"], comp["b"], comp["batches"])
            rows += get_family_rows(comp["label"], ca, cb)
        with (DATA / f"agreement_{label}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        (DATA / f"agreement_{label}.json").write_text(json.dumps(rows, indent=1))
        for r in rows:
            if r["column"] == "ALL":
                print(r["comparison"], r["family"], f"{r['agree']}/{r['n']}", r["percent_agreement"])


if __name__ == "__main__":
    main()
