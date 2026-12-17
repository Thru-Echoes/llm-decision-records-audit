"""Per-answer counts for the survey's multi-select questions Q2 (tools), Q3 (tasks), Q4 (workflow activities) and
Q9 (reasons for not disclosing), each out of the AI users (Chapter 1 section 3.1).

The cohort rules (which responses count, who is an AI user) come from the registered analysis script through
chapter1.survey.figure_counts.get_users, so these counts use the same 44 AI users as Figure 5. Qualtrics joins the
ticked options of one answer with commas, and several option texts contain commas themselves, so each option is
matched by a distinctive substring of its text (the options are those of the instrument,
manuscript/survey/ver2-all-of-ucb/survey_final_v2.3.md). get_unmatched checks that every ticked option of every
answer is matched by one marker, so a missed or renamed option fails the tests instead of going uncounted.

Run: python -m chapter1.survey.answer_counts
Input (read-only, not in git): the Qualtrics export named by the registered script.
Output (side effect): data/survey/survey_answer_counts.txt. Exports: Answer, get_answer_counts, get_saved_answer_counts, get_shared_answer_counts, get_unmatched,
set_answer_counts.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field

from chapter1.paths import DATA
from chapter1.survey.figure_counts import SCRIPT, get_script, get_users

OUT = DATA / "survey" / "survey_answer_counts.txt"

# question -> [(answer as printed, distinctive substring of the Qualtrics option text)]
OPTIONS: dict[str, list[tuple[str, str]]] = {
    "Q2": [("ChatGPT", "ChatGPT (OpenAI)"), ("GitHub Copilot", "GitHub Copilot"), ("Claude", "Claude (Anthropic)"),
           ("Gemini", "Gemini (Google)"), ("Perplexity", "Perplexity AI"),
           ("Cursor, Windsurf or other AI code editors", "Cursor, Windsurf"),
           ("custom or API access", "Custom or API access"), ("other", "Other (please specify)")],
    "Q3": [("writing or fixing analysis code", "Generating, debugging, or refactoring"),
           ("writing or editing text", "Writing or editing manuscript text"),
           ("data analysis or interpretation", "Data analysis or interpretation"),
           ("literature search, screening or synthesis", "Literature search, screening, or synthesis"),
           ("study design decisions", "Experimental or study design decisions"),
           ("data extraction or transformation", "Data extraction or transformation"),
           ("visualizations", "Creating or refining visualizations"),
           ("brainstorming questions or hypotheses", "Brainstorming research questions"),
           ("other", "Other (please specify)")],
    "Q4": [("selected or compared tools", "Selecting or comparing which AI model"),
           ("designed prompts", "Designing prompts, parameters"),
           ("used AI to inform analytical choices", "Using AI to inform analytical choices"),
           ("ran several prompts and selected among results", "Running multiple AI prompts"),
           ("checked AI outputs systematically", "Systematically checking or validating"),
           ("put AI results into conclusions or claims", "Incorporating AI-generated results"),
           ("documented or shared prompts, code or logs", "Documenting or sharing AI prompts"),
           ("none of the above", "None of the above")],
    "Q9": [("too minor", "seemed too minor to mention"), ("unsure how to describe it", "unsure how to describe"),
           ("venue did not require it", "did not require disclosure"),
           ("reviewer or editor skepticism", "reviewer or editor skepticism"),
           ("co-authors or colleagues", "perceptions from co-authors or colleagues"),
           ("did not occur to me", "did not occur to me"), ("always disclosed (N/A)", "have always disclosed"),
           ("other", "Other (please specify)")],
}


class Answer(BaseModel):
    """One answer option of a multi-select question, counted over the AI users."""

    question: str = Field(..., description="Q2, Q3, Q4 or Q9")
    answer: str = Field(..., description="The option as the chapter names it")
    count: int = Field(..., ge=0, description="AI users who ticked this option")
    users: int = Field(..., ge=0, description="AI users (the denominator)")


def get_unmatched(cell: str, question: str) -> str:
    """Return the ticked options in one answer cell that no marker matches, joined by ' | ' (empty when all match).
    Qualtrics separates options with a bare comma; commas inside an option text are followed by a space. Pure."""
    parts = [x for x in re.split(r",(?=\S)", cell) if x.strip()]
    return " | ".join(x for x in parts if not any(m in x for _, m in OPTIONS[question]))


def get_answer_counts(path: Path | None = None) -> list[Answer]:
    """Count every option of Q2, Q3, Q4 and Q9 over the AI users (reads the export). Output: one Answer per
    option, in instrument order."""
    s = get_script()
    col, _, users = get_users(s, path)
    return [Answer(question=q, answer=label, count=sum(marker in r[col[q]] for r in users), users=len(users))
            for q, opts in OPTIONS.items() for label, marker in opts]


def get_saved_answer_counts(path: Path = OUT) -> list[Answer]:
    """Read the counts written by set_answer_counts (reads path). Raises ValueError if any option of OPTIONS is
    missing, so a stale or edited file fails loudly. Output: one Answer per option, in instrument order."""
    rows: dict[tuple[str, str], Answer] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not re.match(r"Q\d+ ", line):
            continue
        head, tail = line.rsplit(": ", 1)
        question, answer = head.split(" ", 1)
        count, users = (int(x) for x in tail.split(" of "))
        rows[(question, answer)] = Answer(question=question, answer=answer, count=count, users=users)
    missing = [(q, label) for q, opts in OPTIONS.items() for label, _ in opts if (q, label) not in rows]
    if missing:
        raise ValueError(f"{path.name} lacks {missing}")
    return [rows[(q, label)] for q, opts in OPTIONS.items() for label, _ in opts]


def get_shared_answer_counts() -> list[Answer]:
    """Return the counts from the raw export when it is on disk, else from the saved counts file. The raw answers
    are not shared, so a shared copy of the package uses the saved file. Reads one of the two."""
    if SCRIPT.exists() and get_script().EXPORT.exists():
        return get_answer_counts()
    return get_saved_answer_counts()


def get_unmatched_cells(path: Path | None = None) -> list[tuple[str, str]]:
    """Return (question, leftover text) for every AI user's answer with an unmatched option (reads the export)."""
    s = get_script()
    col, _, users = get_users(s, path)
    return [(q, left) for q in OPTIONS for r in users if (left := get_unmatched(r[col[q]], q))]


def set_answer_counts(out: Path = OUT) -> list[Answer]:
    """Compute and write the counts as text. Side effect: writes out. Output: the counts."""
    rows = get_answer_counts()
    L = ["Per-answer counts, multi-select questions, out of the AI users",
         "Generated by chapter1/survey/answer_counts.py. Do not edit by hand.", ""]
    L += [f"{a.question} {a.answer}: {a.count} of {a.users}" for a in rows]
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return rows


if __name__ == "__main__":
    for a in set_answer_counts():
        print(f"{a.question} {a.answer}: {a.count} of {a.users}")
