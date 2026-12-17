"""Append the claude coder's sentence labels to labels.jsonl from a pipe-separated block on stdin.

Line format: ref|question|answer|kind|applies_to(comma)|extra(key=v1;v2&key2=v)|note
ref is a sentence id (s01234) or text:<unique substring of the sentence>. Lines starting with # are skipped.
A label row is written for every question a sentence answers; a sentence with no row answers none.
Side effect: appends to data/library/extra_questions/claude/labels.jsonl. Raises on an unresolved ref.
"""
import json, sys
from pathlib import Path
HERE = Path(__file__).parent
pool = [json.loads(l) for l in (HERE.parent / "sentence_pool.jsonl").open()]
by_sid = {r["sid"]: r for r in pool}
chunk = sys.argv[1]
rows = []
for line in sys.stdin:
    line = line.rstrip("\n")
    if not line.strip() or line.startswith("#"):
        continue
    ref, q, ans, kind, applies, extra, note = (line.split("|") + [""] * 7)[:7]
    if ref.startswith("text:"):
        sub = ref[5:]
        hits = [r for r in pool if sub in r["text"]]
        if len(hits) != 1:
            raise SystemExit(f"ref {ref!r} matches {len(hits)} sentences")
        r = hits[0]
    else:
        r = by_sid[ref]
    ex = {}
    for part in filter(None, extra.split("&")):
        if "=" not in part:
            raise SystemExit(f"bad extra {part!r} in line {line!r}")
        k, v = part.split("=", 1)
        ex[k] = v.split(";")
    rows.append({"sid": r["sid"], "question": q, "answer": ans, "kind": kind,
                 "applies_to": [a for a in applies.split(",") if a], "extra": ex, "note": note,
                 "chunk": chunk, "coder": "claude-opus-5-5", "text": r["text"]})
with (HERE / "labels.jsonl").open("a") as fh:
    for row in rows:
        fh.write(json.dumps(row) + "\n")
print(f"{chunk}: {len(rows)} labels")
