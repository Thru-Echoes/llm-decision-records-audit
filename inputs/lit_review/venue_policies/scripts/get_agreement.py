"""Compare passes A and B per field and check every quoted passage against its saved text.

Reads passes/A/*.json and passes/B/*.json (written by run_passes.py). For each categorical field it reports
percent agreement and Cohen's kappa over the texts both passes read. For each pass it reports how many quoted
passages appear verbatim in the saved text (ignoring whitespace only) and lists the ones that do not.

Side effects: writes data/agreement_<tag>.csv, data/agreement_<tag>.json, data/quote_check_<tag>.csv.

Run: python3 get_agreement.py pilot
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter

from models import DATA, PASSES, ROOT, VenueYearFields

CATEGORICAL = [name for name, f in VenueYearFields.model_fields.items()
               if f.annotation is not None and "Literal" in str(f.annotation)]


def get_kappa(a: list[str], b: list[str]) -> float | None:
    """Return Cohen's kappa for two equal-length label lists, None when chance agreement is 1."""
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n**2
    return None if pe == 1 else (po - pe) / (1 - pe)


def get_squashed(s: str) -> str:
    """Return s with all whitespace removed, for verbatim comparison.

    Every non-space character must still match in order. Whitespace is ignored because text extraction puts
    line breaks at inline tag boundaries (a link followed by a period becomes "Conditions ."), which a reader
    copying the passage does not reproduce.
    """
    return re.sub(r"\s+", "", s)


def get_records(pass_id: str) -> dict[str, dict]:
    """Return pass records keyed by file name, only those with parsed fields."""
    out = {}
    for path in sorted((PASSES / pass_id).glob("*.json")):
        rec = json.loads(path.read_text())
        if rec.get("fields"):
            out[path.name] = rec
    return out


def main(tag: str) -> None:
    a, b = get_records("A"), get_records("B")
    shared = sorted(set(a) & set(b))
    rows = []
    for field in CATEGORICAL:
        la = [a[k]["fields"][field] for k in shared]
        lb = [b[k]["fields"][field] for k in shared]
        agree = sum(x == y for x, y in zip(la, lb))
        kappa = get_kappa(la, lb)
        rows.append({"field": field, "n": len(shared), "agree": agree,
                     "percent_agreement": round(100 * agree / len(shared), 1) if shared else "",
                     "cohens_kappa": "" if kappa is None else round(kappa, 3)})
    quote_rows = []
    for pass_id, recs in (("A", a), ("B", b)):
        for name, rec in recs.items():
            text = get_squashed((ROOT / rec["text_path"]).read_text())
            for i, passage in enumerate(rec["fields"]["passages"]):
                quote_rows.append({"pass_id": pass_id, "record": name, "i": i,
                                   "verbatim": get_squashed(passage) in text, "passage": passage[:300]})
    with (DATA / f"agreement_{tag}.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (DATA / f"agreement_{tag}.json").write_text(json.dumps(rows, indent=1))
    with (DATA / f"quote_check_{tag}.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(quote_rows[0]))
        writer.writeheader()
        writer.writerows(quote_rows)
    for r in rows:
        print(f"{r['field']:26} {r['agree']:>3}/{r['n']:<3} {r['percent_agreement']:>6}%  kappa={r['cohens_kappa']}")
    for pass_id in "AB":
        q = [r for r in quote_rows if r["pass_id"] == pass_id]
        print(f"pass {pass_id}: {sum(r['verbatim'] for r in q)}/{len(q)} passages verbatim")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "pilot")
