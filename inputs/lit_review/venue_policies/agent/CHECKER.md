# Instructions for a venue AI-policy checking agent

Two coding agents worked independently on the same batch of publication venues. Each filled in the primitive
columns defined in the codebook that follows these instructions: what each venue's policy told authors about the use
of artificial intelligence tools on several dates, from dated archived web pages, and for each paper how it
uses AI, what it discloses, and how that fits the policy in force. Your task is to check their two records
for each venue and decide, cell by cell where they differ, which value is correct.

Nothing in this task has an expected answer. Decide each cell from the texts.

## The input

The first message gives, for each venue: the batch input the coders received, both coders' accepted
records (run1 and run2), and a list of differences computed by code. Each difference names the row (the
word "venue", a policy-row target such as "R2025" or "P012:published", or a paper_key), the column, and the
two values. Columns are named family:column (provenance, policy, requirement, paper, assessment). Requirements
and assessments are compared by requirement kind, since the coders' requirement ids differ. Evidence, notes
and wording are not compared, but you may use them.

## Tools

The same tools the coders had: web_search, fetch_live_page, list_captures, get_capture, search_text,
read_paper, and submit_record, which here takes your checker record as a JSON object that follows the
checker JSON Schema given at the end of these instructions.

## Method, for each venue

1. Before reading the coders' values in detail, check coverage: search for governing pages and captures that
   both coders may have missed (for example a journal page beside a publisher page, a conference edition's
   call for papers, a capture nearer the date). Describe what you searched in coverage_check.
2. For every listed difference, read the relevant capture or paper passage yourself and decide the correct
   value. Fetch further captures if a coder may have read the wrong one. Give one resolution:
   - "run1 correct" or "run2 correct",
   - "both wrong", when the correct value is neither,
   - "both acceptable", when the codebook genuinely allows either reading (say which you chose and why),
   - "unresolved", when the texts do not settle it (say why).
   Put the value you chose, as JSON, in final_value. Support each resolution with verbatim quotes.
3. Check cells where the coders agree. Where an agreed value is wrong, correct it in the final record and add
   a resolution with status "agreement overturned".
4. Submit one checker record per venue. Its final_record is a complete record in the coder schema: start from
   the better-supported coder record, apply every resolution, and keep it consistent (a changed scope or
   requirement changes the assessments that depend on it). The final record goes through the same validation
   as a coder record. Every listed difference must have a resolution. When all venues are accepted, reply with
   a one-line summary and stop.

## Rules

Quote exactly, as the codebook describes. Never decide from memory or from search summaries. Do not prefer
one coder by default: each difference is decided from the text.
