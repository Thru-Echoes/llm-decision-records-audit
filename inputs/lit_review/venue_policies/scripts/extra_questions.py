"""Eight further questions per policy text, answered by two independent coders and checked, then joined to papers.

The questions (agent/v3/EXTRA_QUESTIONS.md) ask whether a policy text asks authors which specific outputs or
decisions came from AI, what became of the outputs, the human role, records such as prompts and logs, and
limitations; whether it states a consequence; whether the venue says it checks; and which outside guidance
it names. They complement the topics coded by code_items.py and change none of them.

Coders and checks:
- gpt: gpt-6.1-sol reads every coded policy version in full (one call per version, verbatim quotes
  validated, up to three attempts). Blind to the other coder.
- claude: the session model read a keyword-screened pool of the unique sentences of all versions (each shown
  once with the sentence before and after it) and labelled each sentence that answers a question. A
  sentence's labels carry to every version that contains it. The labels are in
  data/library/extra_questions/claude/labels.jsonl.
- screen: the keyword screen itself, used as a recall check on both coders.
- Every quote of either coder is checked verbatim against its version text.

Subcommands (run from scripts/):
  python3 extra_questions.py pool      build the sentence pool, the screen and the reading chunks (no model)
  python3 extra_questions.py gpt       run the gpt coder on every version not yet accepted (API calls)
  python3 extra_questions.py merge     join coders, adjudication and papers, then join the answers with the
                                       human rubric scores (extra_rubric_join.py); write out/ (no model)

Outputs under data/library/extra_questions/ (see the README.md there).

Exports: QUESTIONS, ExtraForm, get_sentences, get_pool, get_extra_errors, main.

Side effects: the gpt subcommand makes OpenAI API calls and appends to data/library/calls.jsonl; every
subcommand writes files under data/library/extra_questions/.
"""

from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from code_items import get_quote_errors, get_squashed
from models import DATA, ROOT

LIB = DATA / "library"
OUT = LIB / "extra_questions"
AGENT = ROOT / "agent" / "v3"
WORKERS = 12

QUESTIONS = ("which_outputs", "fate_of_outputs", "human_role", "records", "limitations", "consequence",
             "venue_checks", "guidance")
AUTHOR_QUESTIONS = QUESTIONS[:5]

Use = Literal["writing", "translation", "research", "code", "images", "any", "unspecified"]
YesNo = Literal["yes", "no"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Quote(_Strict):
    quote: str = Field(..., description="Exact passage from the excerpt, 4 to 120 words")
    kind: Literal["instruction", "example"] = Field(..., description="An instruction, or sample wording")
    applies_to: list[Use] = Field(..., description="Uses the passage covers")


class YesNoAnswer(_Strict):
    answer: YesNo = Field(..., description="yes only when the excerpt's words say it")
    quotes: list[Quote] = Field(..., description="Every supporting passage for yes, empty for no")


class WhichAnswer(_Strict):
    answer: Literal["specific outputs or decisions", "parts or sections only", "no"] = Field(
        ..., description="The finest grain the text asks for")
    quotes: list[Quote] = Field(..., description="Every supporting passage, empty for no")


class RecordsAnswer(_Strict):
    answer: YesNo = Field(..., description="yes only when the excerpt's words say it")
    quotes: list[Quote] = Field(..., description="Every supporting passage for yes, empty for no")
    records_what: list[Literal["prompts", "inputs", "outputs", "logs or transcripts", "settings or parameters",
                               "other"]] = Field(..., description="Which records, empty for no")
    records_how: list[Literal["in the manuscript", "supplementary material", "repository", "on request",
                              "kept by authors", "unspecified"]] = Field(..., description="Where, empty for no")


class ConsequenceAnswer(_Strict):
    answer: YesNo = Field(..., description="yes only when an action linked to AI rules is named")
    quotes: list[Quote] = Field(..., description="Every supporting passage for yes, empty for no")
    consequence_actions: list[Literal["reject or return", "retract", "correct", "investigate",
                                      "COPE or misconduct procedure", "bar or sanction", "editor decides",
                                      "other"]] = Field(..., description="Named actions, empty for no")


class GuidanceAnswer(_Strict):
    answer: YesNo = Field(..., description="yes when an outside body or guideline is named as a basis")
    quotes: list[Quote] = Field(..., description="Every supporting passage for yes, empty for no")
    guidance_names: list[str] = Field(..., description="Names as written in the text, empty for no")


class ExtraForm(_Strict):
    version_id: str = Field(..., description="The version id given in the input")
    has_author_ai_text: YesNo = Field(..., description="The excerpt tells authors something about their AI use")
    which_outputs: WhichAnswer
    fate_of_outputs: YesNoAnswer
    human_role: YesNoAnswer
    records: RecordsAnswer
    limitations: YesNoAnswer
    consequence: ConsequenceAnswer
    venue_checks: YesNoAnswer
    guidance: GuidanceAnswer
    notes: str = Field(..., description="Anything odd, or a close call")


def get_extra_errors(form: ExtraForm, version_id: str, excerpt: str) -> list[str]:
    """Return every problem with one gpt form: wrong id, quotes not verbatim, yes without quote, no with quote,
    author questions answered yes without author AI text."""
    src = get_squashed(excerpt)
    errs = [] if form.version_id == version_id else [f"version_id must be {version_id}"]
    for q in QUESTIONS:
        a = getattr(form, q)
        yes = a.answer != "no"
        if yes and not any(qt.kind == "instruction" for qt in a.quotes):
            errs.append(f"{q}: answer is {a.answer!r} but no quote of kind 'instruction' is given")
        if not yes and a.quotes:
            errs.append(f"{q}: answer is 'no' but quotes are given")
        for i, qt in enumerate(a.quotes):
            errs += get_quote_errors(f"{q}.quotes[{i}]", qt.quote, src)
        if q in AUTHOR_QUESTIONS and yes and form.has_author_ai_text == "no":
            errs.append(f"{q}: yes, but has_author_ai_text is 'no'")
    if form.records.answer == "no" and (form.records.records_what or form.records.records_how):
        errs.append("records: answer is 'no' but records_what or records_how is filled")
    if form.consequence.answer == "no" and form.consequence.consequence_actions:
        errs.append("consequence: answer is 'no' but consequence_actions is filled")
    if form.guidance.answer == "yes" and not form.guidance.guidance_names:
        errs.append("guidance: answer is 'yes' but guidance_names is empty")
    return errs


# ---------- the version set and the sentence pool ----------

AI_WORDS = re.compile(
    r"\b(AI|A\.I\.|GenAI|artificial intelligence|generative|LLMs?|large language|language models?|ChatGPT|GPT|"
    r"chatbots?|Copilot|Gemini|Claude|Bard|machine[- ]generated|AI-assisted|AI-generated|"
    r"automated (writing|text|content))\b", re.I)

SCREEN = {
    "which_outputs": r"\b(which|what)\b[^.]{0,40}\b(parts?|portions?|sections?|content|text|data|results?|outputs?|"
                     r"analys\w*|figures?|images?|steps?|elements?|aspects?|material|decisions?|choices?|tasks?)\b|"
                     r"\b(identif\w*|indicat\w*|specif\w*|distinguish\w*|clearly (mark|label)\w*|highlight\w*|"
                     r"attribut\w*)\b[^.]{0,60}\b(generated|produced|created|AI|content|outputs?|parts?|portions?|"
                     r"sections?|text)\b|\bdecisions?\b|\bchoices?\b|\bjudge?ments?\b|\bextent\b",
    "fate_of_outputs": r"\b(accept\w*|reject\w*|modif\w*|edit\w*|revis\w*|incorporat\w*|adopt\w*|discard\w*|"
                       r"integrat\w*)\b[^.]{0,60}\b(outputs?|content|text|generated|suggestions?|results?|responses?)\b|"
                       r"\b(outputs?|content|text|generated|suggestions?|results?|responses?)\b[^.]{0,60}\b(accept\w*|"
                       r"reject\w*|modif\w*|edit\w*|revis\w*|incorporat\w*|adopt\w*|discard\w*|integrat\w*)\b|"
                       r"\bhow\b[^.]{0,40}\b(used|integrated|incorporated|applied)\b",
    "human_role": r"\brole\b|\bdirect(ed|ing|ion)\b|\bovers(ee|aw|een|ight)\w*|supervis\w*|human (input|review|judg|"
                  r"interven|involv|contribut|oversight|verification)\w*|intellectual contribution|in the loop",
    "records": r"\brecords?\b|\blogs?\b|transcripts?|\bhistor(y|ies)\b|\bconversations?\b|chat histor|\barchiv\w*|"
               r"\bretain\w*|\bkeep\b|\bsav(e|ed|ing)\b|\bstor(e|ed|ing)\b|(up)?on request|supplementa\w*|"
               r"repositor\w*|\bprompts?\b",
    "limitations": r"limitations?|\brisks?\b|\bbias\w*|inaccura\w*|hallucinat\w*|reliab\w*|\bvalidity\b|potential "
                   r"(errors?|impact)|impact on|affect\w* (the )?(results|conclusions|findings|work)|influence on",
    "consequence": r"reject|retract|withdr|correct|erratum|corrigend|sanction|misconduct|investigat|\bCOPE\b|\bban|"
                   r"penal|return|desk|not be (considered|accepted|published|reviewed)|declin|consequence|breach|"
                   r"violat|non-?complian|fail(s|ure|ing)? to|remov|\baction\b|expression of concern|flag",
    "venue_checks": r"detect\w*|\bscreen\w*|\bscan\w*|monitor\w*|(we|editors?|journal|publisher|staff)\b[^.]{0,30}"
                    r"\b(will|may|can|reserve)\b[^.]{0,30}\b(check|request|ask|use|employ|verify|investigate)\w*|"
                    r"software|tools? (to|that) (identify|detect)",
    "guidance": r"\bCOPE\b|ICMJE|WAME|\bSTM\b|Committee on Publication Ethics|International Committee of Medical|"
                r"World Association of Medical|\bCSE\b|Council of Science Editors|\bEASE\b|position statement|"
                r"in (line|accordance) with|according to|consistent with|guidance from|recommendations? (of|from|by)",
}
SCREEN_RE = {q: re.compile(p, re.I) for q, p in SCREEN.items()}


def get_version_ids() -> list[str]:
    """Return the coded policy versions: every version selected for any page and date."""
    sel = json.loads((LIB / "selections.json").read_text())
    return sorted({r["version_id"] for r in sel if r["version_id"] not in ("", "none")})


def get_version_text(version_id: str) -> str:
    """Return the excerpt text of one version."""
    return (LIB / "versions" / f"{version_id}.txt").read_text()


def get_sentences(text: str) -> list[str]:
    """Return the sentences of an excerpt: each non-empty line split after . ! ? ; : before a capital."""
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if line:
            out += [s.strip() for s in re.split(r"(?<=[.!?;:])\s+(?=[A-Z(\"“])", line) if s.strip()]
    return out


def get_key(sentence: str) -> str:
    """Return the pool key of a sentence: whitespace collapsed."""
    return re.sub(r"\s+", " ", sentence).strip()


def get_pool(version_ids: list[str]) -> list[dict[str, Any]]:
    """Return the unique sentences of all versions with their versions, AI nearness, screen hits and context.

    near_ai: the sentence mentions AI or lies within two sentences of one that does, in some version.
    Context is taken from the first version (by id) that contains the sentence."""
    pool: dict[str, dict[str, Any]] = {}
    for v in version_ids:
        ss = [get_key(s) for s in get_sentences(get_version_text(v))]
        flags = [bool(AI_WORDS.search(s)) for s in ss]
        for i, s in enumerate(ss):
            if len(s) < 15:
                continue
            d = pool.setdefault(s, {"text": s, "versions": [], "near_ai": False,
                                    "before": ss[i - 1] if i else "", "after": ss[i + 1] if i + 1 < len(ss) else ""})
            d["versions"].append(v)
            d["near_ai"] |= any(flags[max(0, i - 2):i + 3])
    rows = []
    for n, d in enumerate(sorted(pool.values(), key=lambda x: (x["versions"][0], x["text"]))):
        hits = [q for q, r in SCREEN_RE.items() if r.search(d["text"])] if d["near_ai"] else []
        rows.append({"sid": f"s{n:05d}", **d, "versions": sorted(set(d["versions"])), "screen": hits})
    return rows


def set_pool() -> None:
    """Write sentence_pool.jsonl and the reading chunks for the claude coder. Side effect: files under OUT."""
    (OUT / "claude" / "chunks").mkdir(parents=True, exist_ok=True)
    rows = get_pool(get_version_ids())
    with (OUT / "sentence_pool.jsonl").open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    screened = [r for r in rows if r["screen"]]
    size, chunk, n = 0, [], 0
    def flush() -> None:
        nonlocal chunk, size, n
        if chunk:
            n += 1
            (OUT / "claude" / "chunks" / f"chunk_{n:02d}.txt").write_text("\n".join(chunk))
            chunk, size = [], 0
    for r in screened:
        block = (f"[{r['sid']}] screen={','.join(r['screen'])} versions={len(r['versions'])}\n"
                 f"  before: {r['before'][:300]}\n  >>> {r['text']}\n  after: {r['after'][:300]}\n")
        chunk.append(block)
        size += len(block)
        if size > 45000:
            flush()
    flush()
    print(f"pool {len(rows)} unique sentences, near AI {sum(r['near_ai'] for r in rows)}, "
          f"screened {len(screened)}, chunks {n}")


# ---------- gpt coder ----------

def set_gpt() -> None:
    """Run the gpt coder on every version without an accepted form. Side effects: API calls, files in OUT/gpt."""
    from llm import get_client, get_form
    gdir = OUT / "gpt"
    gdir.mkdir(parents=True, exist_ok=True)
    instructions = (AGENT / "EXTRA_QUESTIONS.md").read_text()
    todo = [v for v in get_version_ids()
            if not ((gdir / f"{v}.json").exists() and json.loads((gdir / f"{v}.json").read_text())["accepted"])]
    print(f"gpt: {len(todo)} versions to code", flush=True)
    client = get_client()

    def run(v: str) -> None:
        src = get_version_text(v)
        res = get_form(client, "extra-gpt", v, instructions, f"version_id: {v}\n\nPolicy excerpt:\n\n{src}",
                       ExtraForm, lambda f: get_extra_errors(f, v, src), effort="medium")
        (gdir / f"{v}.json").write_text(json.dumps(res.model_dump(), indent=1))
        print(f"gpt {v}: accepted={res.accepted} attempts={res.attempts} {res.seconds}s", flush=True)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(run, todo))


def main(argv: list[str]) -> None:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "pool":
        set_pool()
    elif cmd == "gpt":
        set_gpt()
    elif cmd == "merge":
        from extra_merge import set_merge
        from extra_rubric_join import set_rubric_join
        set_merge()
        set_rubric_join()
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
