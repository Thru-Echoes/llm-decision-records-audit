"""Check every number in a Chapter 1 draft against the current output files, so no draft carries a stale value.

What it checks, in the draft's methods, results, discussion and conclusion (sections 2 to 5, tables and captions
included; the introduction and the references are skipped because their numbers come from cited work):
1. Known stale values: every pattern in STALE (values superseded by the combined human scores or dropped as not
   reproducible) is reported wherever it appears.
2. Denominators "of 90" and "of 91" for rubric variables: every variable is now scored for all 92 papers.
3. Every "k of n" pair, every decimal such as 0.33, and every percentage must appear in at least one current source
   file. A sentence that cites other work (an author and a year in brackets) is skipped. Anything not found is
   listed for a person to resolve: either the value is stale, or its source file is missing from SOURCES.

Sources (current outputs, all rebuilt by tested modules): data/numbers/rubric_numbers.csv,
data/supplement/SUPPLEMENT_SCORING.md, data/machine_readable/results_v4_machine_readability/SUMMARY.md,
data/survey/*.txt, the venue-policy outputs (chapter SUMMARY.md, extra-questions SUMMARY.md and RUBRIC_JOIN.md), the
and the combined-scores SUMMARY.md.

Inputs: a draft markdown file (read-only) and the sources. Output: a report (stdout, and data/checks/<draft>.md).
Exports: Finding, get_findings, set_report. Side effects: set_report writes the report file.
Run: python -m chapter1.checks.draft_numbers <draft.md>   (exit code 1 when anything is flagged)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from pydantic import BaseModel, Field

from chapter1.paths import DATA, LIT

SOURCES = [DATA / "numbers" / "rubric_numbers.csv", DATA / "numbers" / "NUMBERS.md",
           DATA / "supplement" / "SUPPLEMENT_SCORING.md", DATA / "supplement" / "agreement_by_variable.csv",
           DATA / "machine_readable" / "results_v4_machine_readability" / "SUMMARY.md",
           DATA / "survey" / "survey_primary_output.txt", DATA / "survey" / "survey_descriptive_output.txt",
           DATA / "survey" / "survey_answer_counts.txt",
           LIT / "venue_policies" / "data" / "library" / "out" / "chapter" / "SUMMARY.md",
           LIT / "venue_policies" / "data" / "library" / "extra_questions" / "out" / "SUMMARY.md",
           LIT / "venue_policies" / "data" / "library" / "extra_questions" / "out" / "RUBRIC_JOIN.md",
           LIT / "scores" / "final-scores-nov-2026" / "SUMMARY.md"]
# Retired on the settled scores (2026-11-28), because each is now a current value: "70 of 92" (B1 tasks fully
# described), "0.37" (upper end of the mean-D interval), "D 0.34" (mean D where the venue checks for AI use, and the
# sensitivity value) and "-0.07 to 0.13" (interval of the compliant-minus-other difference in mean D).
STALE: list[tuple[str, str]] = [
    (r"\b12 of (the )?24\b", "dropped with that count"),
    (r"\b54 inside\b", "dropped with that count"),
    (r"\b38 of 76\b|\b18 of 60\b|\b11 of 60\b", "coder-3 denominators in the closest-rule comparisons"),
    (r"\b48 of 90\b", "coder-3 value; D2 absent is 49 of 92"),
    (r"\b(33|15) of 85\b", "coder-3 denominator; now of 86"),
    (r"\b18% of 91\b|\berrors in 18%", "coder-3 value; E2 full is 17%"),
    (r"\b50% of 90\b", "coder-3 value; D3 absent is 47 of 92 (51%)"),
    (r"\b41\b(?= papers get full credit)", "coder-3 value; 42"),
    (r"\b16% debatable|\b16%\)? debatable", "recomputed: 14% on the Figure 5 fields"),
    (r"\b19 variables|\bnineteen variables", "the rubric has 17 variables"),
]
CITED = re.compile(r"\([A-Z][^()]*\b(19|20)\d\d[a-z]?\)|et al\.")


class Finding(BaseModel):
    """One flagged value in a draft."""

    line: int = Field(..., description="1-based line in the draft")
    kind: str = Field(..., description="stale, denominator, or not found")
    value: str = Field(..., description="The flagged text")
    note: str = Field(..., description="Why it is flagged")
    context: str = Field(..., description="The surrounding sentence, shortened")


def get_corpus(paths: list[Path] = SOURCES) -> str:
    """Return the text of every source, with whitespace and minus signs normalized. Reads files. Raises
    FileNotFoundError if a source is missing, so a check never passes on a partial corpus."""
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        raise FileNotFoundError(f"number sources missing, so the check cannot vouch for the text: {missing}")
    text = " ".join(p.read_text(encoding="utf-8", errors="replace") for p in paths)
    return re.sub(r"\s+", " ", text.replace("−", "-"))


def get_body(lines: list[str]) -> list[tuple[int, str]]:
    """Return (line number, text) for sections 2 to 5 of the draft, stopping at the references. Pure."""
    out, on = [], False
    for i, ln in enumerate(lines, 1):
        if re.match(r"^## 2\.", ln):
            on = True
        if re.match(r"^## References", ln):
            break
        if on and not ln.startswith("FIXME"):
            out.append((i, ln))
    return out


DENOMS = (44, 53, 92, 86, 78, 61, 59, 288, 93, 56)


def get_found(value: str, corpus: str, sentence: str = "") -> bool:
    """Return True if value traces to the corpus. Pure.

    - 'k of n': found as written, or k and n within 60 characters of each other in a source.
    - a decimal: found as written, or a longer decimal in a source rounds to it.
    - a percentage: found as written (with or without '%', or with one more decimal), or it equals round(100 k / n)
      for integers k and n in the same sentence (n from the sentence or a standard denominator), in which case the
      count k is what traces to a source.
    """
    v = value.replace("\u2212", "-")
    if v in corpus:
        return True
    m = re.fullmatch(r"(\d+) of (\d+)", v)
    if m:
        k, n = m.groups()
        return bool(re.search(rf"\b{k}\b.{{0,60}}\b{n}\b|\b{n}\b.{{0,60}}\b{k}\b", corpus))
    if re.fullmatch(r"0\.\d+", v):
        digits = len(v) - 2
        return any(round(float(x), digits) == float(v) for x in re.findall(r"0\.\d{" + str(digits + 1) + r",}", corpus))
    if v.endswith("%"):
        num = v[:-1]
        if re.search(rf"(?<![\d.]){re.escape(num)}(\.\d)?(%|\b)", corpus):
            return True
        ints = [int(x) for x in re.findall(r"(?<![\d.])\d{1,4}(?![\d.%])", sentence)]
        for k in ints:
            for n in set(ints) | set(DENOMS):
                if n and k <= n and round(100 * k / n) == round(float(num)):
                    return True
    return False


def get_findings(draft: Path, corpus: str | None = None) -> list[Finding]:
    """Return every flagged value in the draft. Reads the draft and, unless given, the sources."""
    corpus = get_corpus() if corpus is None else corpus
    out: list[Finding] = []
    for i, ln in get_body(draft.read_text(encoding="utf-8").split("\n")):
        short = ln[:160]
        for pat, why in STALE:
            for m in re.finditer(pat, ln):
                out.append(Finding(line=i, kind="stale", value=m.group(0), note=why, context=short))
        for m in re.finditer(r"\bof (90|91)\b", ln):
            out.append(Finding(line=i, kind="denominator", value=m.group(0),
                               note="every rubric variable is scored for all 92 papers", context=short))
        for sent in re.split(r"(?<=[.!?])\s+", ln):
            if CITED.search(sent):
                continue
            for m in re.finditer(r"\b\d{1,4} of (the )?\d{1,4}\b|(?<![\d.])0\.\d{2,3}\b|\b\d{1,3}(\.\d)?%", sent):
                val = m.group(0).replace(" of the ", " of ")
                if not get_found(val, corpus, sent):
                    out.append(Finding(line=i, kind="not found", value=val,
                                       note="not in any current output file", context=sent[:160]))
    return out


def set_report(draft: Path, findings: list[Finding]) -> Path:
    """Write the report for one draft to data/checks/<draft stem>.md and return its path. Side effect: writes it."""
    out = DATA / "checks"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{draft.stem}.md"
    L = [f"# Number check: {draft.name}", "", f"{len(findings)} flagged "
         f"({sum(f.kind == 'stale' for f in findings)} stale, {sum(f.kind == 'denominator' for f in findings)} "
         f"denominator, {sum(f.kind == 'not found' for f in findings)} not found).", "",
         "| Line | Kind | Value | Note | Context |", "|---|---|---|---|---|"]
    L += [f"| {f.line} | {f.kind} | {f.value} | {f.note} | {f.context.replace('|', '/')} |" for f in findings]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    d = Path(sys.argv[1])
    fs = get_findings(d)
    p = set_report(d, fs)
    print(f"{len(fs)} flagged; report: {p}")
    sys.exit(1 if fs else 0)
