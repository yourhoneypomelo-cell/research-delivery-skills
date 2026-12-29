---
name: academic-writing-benchmark
version: 1.0.0
description: >-
  Build, revise, and audit source-grounded academic writing deliverables. Convert
  supplied materials into traceable task specifications, accepted answer variants,
  observable scoring anchors, reproducible runs, and case-level reports without
  inventing facts or precomputing benchmark answers.
---

# Academic Writing Benchmark Skill

## Purpose

Use this skill when the input asks for academic writing, editing, citation or
formatting work, or when the input asks for a benchmark and evaluation workflow
for that work. The skill closes the loop from source material to an editable
result and an auditable evaluation record. It is a method and set of templates,
not a prepared answer for any hidden case.

The evaluator supplies the real case at `/input/case.json` and the task
statement at `/input/task.md`. Read those files and every resource named by the
case before drafting. Do not infer content from a filename, topic label, or
example. Work in `/app/work` and put the final editable artifacts and
`result.json` in `/app/output`.

## Non-negotiable integrity rules

1. Treat the supplied case, source documents and task instruction as the only
   factual basis. Do not add facts, dates, numbers, references, quotations or
   study results that are absent from the materials. If a needed fact is absent,
   write `UNKNOWN` or `NEEDS_HUMAN_CONFIRMATION` and explain why.
2. Keep source identity and location for every externally checkable claim. A
   page, section, paragraph, table, figure, heading, row or stable URL is a
   valid locator. Preserve the original wording when a number or quotation must
   be checked.
3. Separate style choices from substantive errors. A paraphrase, heading style
   or accepted bilingual variant may be valid when the facts, scope and required
   meaning are preserved. Wrong units, changed direction of an effect, invented
   evidence, missing required sections and unsupported citations are substantive
   failures.
4. Never claim a benchmark score, speedup, inter-rater agreement or successful
   tool run that was not actually observed. State `not_measured` when the case
   does not provide the measurement.
5. Keep all work case-local. Do not read or copy another case's output, private
   files, hidden tests, prior answer, or evaluator result. Do not put a prepared
   answer for a fixed case into the Skill resources.
6. Preserve uncertainty and conflicts. A conflict is a finding to report, not a
   reason to silently choose the convenient source. Mark the preferred source
   and the decision rule if the task explicitly authorizes reconciliation.

## Execution protocol

### 1. Inspect and inventory

Read `/input/case.json` as JSON and `/input/task.md` in full. If
`environment/resources.yaml` exists, read it and resolve the listed resource
paths. Otherwise inspect the files actually present under `/input` and any
case-provided resource directory. Make a manifest in `/app/work/manifest.json`
with the case ID, input and source paths, byte sizes, SHA-256 hashes, and the
method used to read each file. For PDFs, slides, spreadsheets or images, use
the listed parser or renderer when available and retain the page/slide/sheet
locator. A text extraction alone is not evidence that a figure or table was
read correctly.

Read the task for the requested action, audience, language, genre, length,
format, required sections, citation style, source boundary and any human
approval requirement. Turn these into a short `case_plan.md` in `/app/work`
with explicit acceptance checks. If the task is ambiguous, choose the narrowest
interpretation supported by the text and record the ambiguity.

### 2. Select the smallest complete workflow

Classify the case as one or more of `create`, `revise`, `proofread`, `format`,
`cite`, `translate`, `structure`, `benchmark_design`, or `evaluation_report`.
Then apply only the relevant path below.

**Create or revise.** Extract a fact table first. Each row has `claim_id`,
`claim`, `source_locator`, `source_excerpt_or_paraphrase`, `confidence`, and
`allowed_transform`. Draft from this table. Keep a separate change log with
original text, revised text, reason and evidence. Do not improve a claim by
making it stronger than the source.

**Proofread or format.** Preserve meaning and citations. Report each change by
location and class it as spelling, grammar, style, formatting, terminology or
substantive. A substantive change requires a source-backed reason and is left
for human confirmation when the instruction does not authorize it.

**Citation work.** Build a citation ledger containing the claim, cited source,
locator, citation style, and verification state. Do not manufacture DOI, page,
author or year fields. Use an explicit `citation_missing` entry when the source
is not supplied.

**Translate or write bilingually.** Keep a bilingual alignment table. Mark
terms that require domain review. Numbers, units, named entities, negation,
modality and uncertainty must be checked side by side. Do not translate an
uncertain claim into a more certain one.

**Structure.** Produce the requested headings, tables or fields and retain
input identifiers. A structured result must be editable, machine-readable when
requested, and accompanied by a human-readable rendering.

**Benchmark design.** Define one focused writing task or a small task family.
For each item specify the input materials, instruction, audience, genre, length
and citation rules, must-have points, acceptable variants, substantive errors,
expected output fields, and completion criteria. Provide at least two
acceptable answer patterns when the facts permit more than one valid style.
Anchor every scoring criterion to an observable artifact. Include a calibration
procedure with two independent ratings, a blind disagreement record, and a
rule for revising anchors rather than changing a score to force agreement.

**Evaluation report.** Report one row per case or item with the requested score,
criterion-level evidence, failure class, source locations and next improvement.
Recompute totals from the rows. If a comparison condition was not actually run,
write `not_run` instead of estimating a gain.

### 3. Produce an auditable result

Create editable deliverables under `/app/output`. Use Markdown or plain text for
writing artifacts unless the case explicitly requires another format. If an
Office, slide or diagram artifact is required, also create a real rendered PDF
or PNG preview when the environment provides the renderer. Keep source files,
intermediate scratch files and final artifacts separate.

Create `/app/output/result.json` as UTF-8 JSON. Start from the exact keys in the
case's `output_contract` and preserve every key, even when its value is
`null`, `[]`, or an object with `status: "not_applicable"`. Add `case_id` with
the exact input value. Values may be strings, arrays or objects, but must be
specific enough for a reviewer to locate the artifact. A recommended shape is
shown in `templates/output-contract.schema.json`.

At minimum, the result must include:

- `case_id`, copied exactly from the input.
- `deliverable`, with the artifact path, format, audience and completion state.
- `preserved_facts`, listing key claims, values, units and their source locators.
- `evidence_map`, mapping each important claim, score or edit to source evidence.
- `change_log`, listing actions, reasons, authorisation and unresolved items.
- `status`, one of `complete`, `partial`, `blocked` or `needs_human_confirmation`.
- `sources`, the manifest entries actually used.
- `uncertainty`, including missing material, source conflicts and review needs.
- `reproducibility`, with input hash, skill version, command or procedure,
  deterministic settings and artifact hashes.

Do not put formal hidden-case answers, fabricated scores or a long transcript in
`result.json`. Link to concise editable artifacts. Keep the result valid even
when execution is partial.

### 4. Self-check before finishing

Run the local validator in `scripts/validate_result.py` if it is available, or
perform the equivalent checks manually. Confirm all of the following:

- the JSON parses and contains the exact `case_id`;
- every original `output_contract` key is present;
- every deliverable path exists under `/app/output` and is relative, with no
  traversal or symlink;
- each number, unit, quotation and citation in the deliverable has a source
  locator or an explicit uncertainty marker;
- required headings, length and format constraints are met;
- no source material was changed in place;
- totals and criterion scores in a report recompute from the item rows;
- conflicts, missing references, model refusal and material overflow are
  reported separately;
- the output is editable and contains no hidden answer key or formal test
  output.

If a check fails, repair the artifact and rerun the check. If it cannot be
repaired from supplied material, keep the partial artifact, set the status and
write the blocker. Never hide a failure by deleting evidence.

## Recommended report fields

For each item or case, use these fields where relevant:

`item_id`, `input_id`, `task_type`, `deliverable_path`, `criterion_scores`,
`total_score`, `evidence`, `failure_type`, `suggested_fix`, `source_locators`,
`uncertainty`, and `human_confirmation`.

For each rubric criterion, define an observable anchor with a maximum score,
full-credit evidence, partial-credit evidence, zero-credit evidence, and an
example of an acceptable variant. Keep the anchor version in the output so a
rerun can distinguish a changed rubric from a changed writing result.

## Failure handling

- **Missing or unreadable source**: stop claims that depend on it, preserve the
  available work, set `blocked` or `partial`, and list the exact path and error.
- **Conflicting sources**: quote both locators, apply an explicit task-provided
  precedence rule if one exists, otherwise mark human confirmation.
- **Ambiguous instruction**: state the selected interpretation and the rejected
  alternatives in `change_log`.
- **Overlong or malformed input**: preserve the raw identifier and relevant
  excerpts, process in bounded sections, and report omitted material.
- **Model or tool refusal/failure**: record the request stage, error class,
  retry count and remaining artifact state. Do not replace it with an invented
  result.
- **Citation or fact cannot be verified**: keep the claim qualified and add a
  `citation_missing` or `fact_unverified` entry.
- **Large binary or rendered artifact unavailable**: deliver the editable text
  and state which preview could not be produced.

## Minimal invocation example

This is an interface example, not a benchmark answer. From the skill runtime,
read the real case and write the result to the required output directory.

```text
Input: /input/case.json
Instruction: revise the supplied abstract for a defined audience and preserve citations
Procedure: inspect -> fact table -> revise -> evidence map -> validate
Output: /app/output/result.json and /app/output/deliverable.md
Status: complete | partial | blocked
```

Keep this Skill generic. The fixed evaluator cases supply their own materials,
answers and comparison conditions at runtime.
