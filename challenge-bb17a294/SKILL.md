---
name: academic-source-grounded-bilingual-writing
description: >-
  Produce source-grounded academic translations, bilingual edits, and structured
  writing deliverables. Build terminology, numeric, citation, alignment, and
  uncertainty ledgers from the supplied material, then create editable outputs
  with traceable evidence and a reproducible self-check. Never invent facts or
  replace a hidden case with a prepared answer.
---

# Academic source-grounded bilingual writing

Use this Skill when a case asks for academic translation, bilingual rewriting,
terminology control, citation-preserving editing, fact and number checking,
structured manuscript output, or a related academic writing task. The Skill is
a method and a set of checks. It is not a prewritten answer for any fixed case.

## Runtime contract

The evaluator supplies the real case at `/input/case.json`, the instructions at
`/input/task.md`, and the case material under `/input` or the paths named by the
case. Work in `/app/work`. Put final editable artifacts, previews when required,
and `/app/output/result.json` under `/app/output`. Read actual files before
making any claim about their contents. The case's `output_contract` is the
authoritative shape for `result.json`.

Do not submit prepared answers, hidden tests, benchmark outputs, or claims copied
from another case. Do not infer facts from a filename, topic tag, or resource
label. A missing source is a reported limitation. It is never a reason to fill
in a plausible value.

## Integrity rules

1. Treat the supplied case, task, and readable source material as the factual
   boundary. Do not add dates, numbers, units, references, quotations, causes,
   results, or named entities that are absent from those materials.
2. Give every externally checkable claim a source ID and a stable locator. Use a
   page, section, paragraph, table row, figure, footnote, heading, line range,
   or stable URL. Preserve a short source excerpt for high-risk claims.
3. Keep source facts, source-supported interpretations, editorial choices, and
   unresolved uncertainty in separate records. A fluent paraphrase does not
   license a stronger scientific claim.
4. Preserve numbers exactly unless the task explicitly requests a conversion.
   Check signs, decimal places, significant figures, ranges, percentages,
   exponents, dates, units, denominators, and sample sizes. Keep the original
   token beside any converted representation.
5. Preserve modality and scope. Keep negation, hedges, conditional clauses,
   causal strength, comparison direction, and limitation language at the same
   strength as the source. Mark a disputed interpretation for human review.
6. Keep citations, author-year markers, numeric references, DOI strings,
   superscripts, footnotes, figure and table labels, equations, and reference
   entries in their original positions whenever the requested format permits.
7. Never claim a score, speedup, error rate, successful run, or visual check that
   was not observed. Use `not_measured`, `not_run`, or `needs_human_confirmation`
   in the result when evidence is missing.
8. Keep all work case-local. Do not read or reuse another case's output, private
   files, hidden test, or evaluator result.

## Phase 1. Intake and immutable inventory

1. Read `/input/case.json` and `/input/task.md` completely. Parse JSON with
   UTF-8 and preserve the exact `case_id`.
2. If `environment/resources.yaml` exists, read it and resolve every declared
   resource relative to that file. Also list every file under `/input` and any
   case-provided material directory. Do not assume that a declared resource is
   readable until it has been opened.
3. Create `/app/work/inventory.json`. For each input record a relative path,
   byte size, SHA-256, media type or extension, role, and the method used to
   read it. Keep the original files unchanged.
4. For PDF, DOCX, ODT, PPTX, XLSX, LaTeX, image, or scanned material, use the
   available parser and renderer named by the environment. Retain page, slide,
   sheet, figure, or XML locators. OCR is a fallback for pages without a usable
   text layer and must be recorded as OCR in the inventory. A text extraction
   alone is not proof that a table, formula, figure, footnote, or reading order
   was captured correctly.
5. Read the task for the action, source and target languages, audience, genre,
   tone, length, output format, required sections, citation rules, source
   boundary, human-approval rules, and any required fields. Write the resulting
   plan to `/app/work/case_plan.md` with explicit acceptance checks.

## Phase 2. Choose the smallest complete path

Classify the case as one or more of `translate`, `bilingual`, `create`,
`revise`, `proofread`, `format`, `cite`, `structure`, or `evaluation_report`.
Apply only the relevant path. If the instruction is ambiguous, choose the
narrowest interpretation supported by the case and record the ambiguity.

### Create or revise

Build a fact ledger before drafting. Each row contains:

```text
claim_id | source_id | locator | source wording or faithful paraphrase |
allowed transformation | confidence | human confirmation
```

Draft only from this ledger. A new sentence must either be a source-grounded
restatement or an explicitly labelled editorial transition. Keep a change log
with before text, after text, reason, source IDs, authorization, and review state.

### Proofread, format, or restructure

Preserve substantive meaning and citations. Classify each change as spelling,
grammar, style, terminology, formatting, structure, reference, or substantive.
A substantive change needs source-backed evidence and remains a human-review
item when the case did not authorize it. For a structured result, retain input
identifiers and make the output editable and machine-readable when requested.

### Citation work

Create a citation ledger with `citation_id`, claim or sentence, source ID,
locator, original marker, rendered marker, style rule, and verification state.
Never manufacture DOI, page, author, year, URL, or reference-list fields. Use a
`citation_missing` record when a needed field is not supplied.

### Translate or write bilingually

Create a segment map before writing. One row represents a source paragraph,
sentence, table row, caption, footnote, or reference entry and has a stable
`segment_id`, source locator, source text, target text, notes, and status.
Keep source and target segments in the same order. For long documents, process
bounded blocks while carrying forward the same terminology ledger.

Extract and lock the following before the first draft:

- domain terms, abbreviations, symbols, named entities, and preferred forms;
- numbers, units, ranges, percentages, dates, formulas, and sample counts;
- citations, quotations, figure and table references, and footnote markers;
- negation, modality, uncertainty, comparison, causal language, and boundary
  conditions;
- paragraph, heading, list, table, figure, equation, and reference structure.

Use one preferred translation for a term unless the source explicitly changes
meaning by discipline or context. If a context-specific variant is necessary,
record the scope rule in the terminology ledger. Do not silently normalize a
unit, round a number, expand an abbreviation, or turn a hedge into a fact.

When the task asks for bilingual output, make each source segment immediately
traceable to its translation. Use an editable table or a Markdown form such as
`segment_id`, `source`, `translation`, `source_locator`, `terms`, `numeric_check`,
`citation_check`, and `review_note`. Preserve equation and table structure
instead of replacing it with prose.

## Phase 3. Draft and audit in independent passes

Use separate passes so fluency cannot hide fidelity errors.

1. **Coverage pass**. Confirm every requested section, paragraph, table, figure,
   formula, footnote, reference, and target-language requirement is present.
2. **Terminology pass**. Compare all term occurrences against the terminology
   ledger. Report every unexplained variant, collision, or untranslated term.
3. **Numeric pass**. Extract numeric and unit tokens from source and output.
   Compare values, signs, decimal precision, ranges, percentages, dates,
   exponents, and denominators. A mismatch is a blocking review item until
   explained by an authorized conversion.
4. **Citation pass**. Check that every source citation and reference entry is
   retained, mapped, and formatted as requested. Flag a citation that cannot be
   resolved from the supplied material.
5. **Boundary pass**. Compare negation, modality, uncertainty, causal verbs,
   comparisons, and conditions sentence by sentence. Mark any stronger or
   weaker statement for review.
6. **Alignment pass**. Check source and target segment counts, order, headings,
   labels, table rows, figure and equation references, and footnote placement.
7. **Style pass**. Apply the requested academic register and target-language
   conventions without promotional, colloquial, or unsupported explanatory
   additions.
8. **Independent reread**. Read the source and final artifact separately. Use a
   fresh checklist and record failures rather than editing the ledger to hide
   them. Run `scripts/lexical_audit.py` when the case provides plain-text source
   and target files.

If a conflict remains between supplied sources, quote or summarize both
locators, apply a precedence rule only when the task provides one, and set the
affected item to `needs_human_confirmation` otherwise.

## Phase 4. Produce the runtime result

Place editable deliverables under `/app/output`. Markdown or plain text is
appropriate unless the case requests another format. For an Office, slide,
diagram, or other visual artifact, keep an editable source and create a real
PDF or PNG preview when the environment provides a renderer. Do not rasterize
an editable deliverable to conceal conversion loss.

Create `/app/output/result.json` as UTF-8 JSON. Start from the exact keys in the
case's `output_contract` and preserve every key and type, including keys whose
value is `null`, `[]`, or an explicit not-applicable object. Add the exact
`case_id` from `/input/case.json`. Do not delete unknown contract fields.

Recommended additional fields are:

```json
{
  "case_id": "<exact input value>",
  "status": "complete|partial|blocked|needs_human_confirmation",
  "deliverables": [
    {"path": "translation.md", "kind": "editable", "sha256": "..."}
  ],
  "source_manifest": "../work/inventory.json",
  "terminology": [{"term": "...", "preferred": "...", "source_ids": []}],
  "evidence_map": [{"claim_id": "...", "source_id": "...", "locator": "..."}],
  "alignment": {"segments": 0, "aligned": 0, "unresolved": []},
  "numeric_checks": {"checked": 0, "passed": 0, "unresolved": []},
  "citation_checks": {"checked": 0, "passed": 0, "unresolved": []},
  "change_log": [],
  "uncertainty": [],
  "human_confirmation": [],
  "checks": [],
  "reproducibility": {"commands": [], "tool_versions": [], "input_hashes": {}}
}
```

All artifact paths must be relative to `/app/output`, must stay within that
directory, and must point to files that exist. Measure hashes after the final
write. Link to concise artifacts instead of copying a long transcript into the
JSON. A `complete` status requires the required checks to pass. Use `partial`,
`blocked`, or `needs_human_confirmation` when the source, tools, or evidence do
not support a complete claim.

## Phase 5. Final self-check

Run `python /skills/weekly-skill/scripts/validate_result.py` when the evaluator
path exists. If it is unavailable, perform the same checks manually and record
that fact. Confirm all of the following:

- `result.json` parses and contains the exact `case_id`;
- every original `output_contract` key is present;
- every deliverable path is relative, exists under `/app/output`, and is not a
  symlink or traversal path;
- all important numbers, units, quotations, citations, and named entities have
  source locators or explicit uncertainty markers;
- required headings, length, language, and format constraints are met;
- source files were not changed in place;
- totals and criterion scores in a report recompute from item rows;
- missing material, source conflicts, unsupported citations, and tool failures
  are reported separately;
- the output remains editable and contains no hidden answer key or formal test
  output.

Repair failures and rerun the check. If a failure cannot be repaired from the
supplied material, retain the partial artifact, set the appropriate status, and
write the exact blocker. Never hide a failed check by deleting its evidence.

## Failure handling

- **Missing or unreadable material**. Preserve available work, stop dependent
  claims, and identify the exact path and error in `uncertainty`.
- **Conflicting sources**. Keep both locators, state the precedence rule or ask
  for confirmation, and do not silently choose the convenient value.
- **Ambiguous instruction**. Record the selected interpretation and rejected
  alternatives in `change_log`.
- **Long, malformed, or unsupported input**. Process bounded sections, preserve
  the raw identifier, and report omitted material or encoding repairs.
- **Formula, table, image, or PDF extraction failure**. Keep the editable text
  artifact, mark the affected locators, and report the missing visual check.
- **Unsupported language direction or citation style**. Do not improvise a
  factual rewrite. Produce the best source-grounded partial result and list the
  human decision required.
- **Tool or model failure**. Record the failed phase, error class, retry count,
  and remaining artifact state. Do not replace an unavailable result with an
  invented one.

## Minimal invocation example

This is an interface example, not a fixed-case answer:

```text
Input: /input/case.json, /input/task.md, and the supplied manuscript
Call: Use academic-source-grounded-bilingual-writing. Read all material, build
      a source and terminology ledger, produce an aligned editable translation,
      audit numbers and citations, then write /app/output/result.json.
Output: /app/output/result.json and the requested editable artifact
Status: complete | partial | blocked | needs_human_confirmation
```

