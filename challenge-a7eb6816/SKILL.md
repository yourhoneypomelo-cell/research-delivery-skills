---
name: evidence-first-science-writer
description: "Transform supplied scientific source material into an audience-appropriate, editable research communication while preserving facts, evidence, terminology, claim strength, provenance, and an auditable change record. Use when a case asks for scientific rewriting, audience adaptation, genre conversion, structured writing, citation preservation, or a comparable research communication deliverable."
---

# Evidence-first science writer

This Skill is a small, case-driven workflow. It produces a usable writing artifact from the
materials supplied at runtime. It does not contain a prepared answer and it never treats a topic
label, filename, prior case, or general domain knowledge as evidence for a new scientific fact.

## Runtime contract

- Read `/input/task.md` and `/input/case.json` before making a claim about the case.
- Inspect the complete input tree, including files named by the case and the resource manifest at
  `/input/environment/resources.yaml` when it exists. A PDF, image, spreadsheet, or office file
  must be read with an appropriate available parser. Record when extraction is partial or OCR was
  needed.
- Work under `/app/work`. Keep inventories, ledgers, intermediate drafts, and validation logs
  there. Put final editable artifacts and `result.json` under `/app/output`.
- Do not submit prepared answers, hidden tests, benchmark scores, or formal test outputs. The
  fixed cases are supplied by the evaluator at runtime.
- Preserve every key in `case.output_contract` in `/app/output/result.json`, together with the
  original `case_id`. Extra fields are allowed and should make the result easier to audit.
- Use relative paths inside result files. Never put credentials, host-only paths, or invented
  URLs in an artifact.
- If a fact is missing, contradictory, inaccessible, unpublished, or outside the source, mark it
  for review. Do not silently fill the gap from memory or an internet search.

## When this Skill applies

Use it when the caller supplies a source and asks for an academic or scientific writing action.
Typical actions include an abstract-to-public article conversion, a technical-report summary, a
grant or project narrative, a bilingual or structured rewrite, citation or figure preservation,
and a style or audience adaptation. If the request is pure scientific analysis with no writing
or provenance task, report that the Skill is out of scope and preserve the source unchanged.

## One complete run

Run the following stages in order. Save a small JSON or Markdown record after each stage so a
long case can resume without guessing what was already read.

### 1. Intake and immutable source inventory

1. Parse `/input/case.json` as JSON. Derive `case_id` from the JSON and copy the original
   `output_contract` object into the working record.
2. Read `/input/task.md` through its final line. Extract the requested operation, audience,
   genre, language, length or layout limits, required sections, citation rules, and any explicit
   prohibition.
3. Recursively list `/input`. For every file record a relative path, byte size, SHA-256, MIME or
   extension, extraction method, and role. Roles include source manuscript, table, figure,
   citation list, template, instruction, example, and auxiliary data. Store this as
   `/app/work/inventory.json`.
4. Read the actual source content. For DOCX or ODT inspect package text and important style or
   reference structures. For PDF extract text and render pages when a renderer exists. For
   images use OCR only where no usable text layer exists. For spreadsheets preserve sheet names,
   cell coordinates, units, and formulas that support a claim. Record an extraction limitation
   instead of replacing unreadable material with a guess.

### 2. Case specification and evidence ledger

Create `/app/work/case_spec.json` with these fields:

```json
{
  "case_id": "from case.json",
  "task": "short exact description of the requested action",
  "audience": {"who": "", "knowledge": "", "purpose": "", "language": ""},
  "genre": {"name": "", "voice": "", "structure": [], "length_limit": null},
  "required_sections": [],
  "source_files": [],
  "constraints": [],
  "unresolved_questions": []
}
```

Then build `/app/work/fact_ledger.json`. Give every important source item a stable ID such as
`SRC-01`, `CLAIM-03`, `NUM-02`, `TERM-05`, `FIG-01`, `REF-04`, or `LIMIT-02`. A ledger entry
contains the exact source location, a short normalized statement, the original wording when it
is short enough, all numbers and units, its evidence type, and whether it is required in the
target. Keep separate entries for a result, its comparison baseline, its sample or uncertainty,
and its limitation. For a paragraph source, use a page, paragraph, heading, table, or cell
location rather than a vague file-level citation.

Classify claim strength before drafting. Use labels such as `definition`, `method`, `observed`,
`association`, `preliminary`, `causal`, `limitation`, and `implication`. A rewrite may preserve
or weaken a claim when the genre requires simplification. It must never strengthen an observed or
preliminary result into a causal or definitive claim.

### 3. Audience, genre, and terminology plan

Write `/app/work/transform_plan.json` before producing the final draft. It must include:

- the reader's assumed knowledge and information goal
- the target genre, voice, section order, language, and length limit
- a keep/compress/omit matrix for every major source section
- the explanation plan for abbreviations, formulas, units, comparisons, and necessary context
- a terminology table with one canonical term, its first expansion, permitted short forms, and
  forbidden or ambiguous alternatives
- a claim-strength policy that maps source labels to target phrasing
- an explicit rule that every number, unit, sample descriptor, figure or table reference, and
  citation must map to a ledger ID or be marked unresolved

Use the following default priority when the case does not specify another one.

1. Preserve the key result, comparison baseline, sample or population, method boundary,
   uncertainty, and source reference.
2. Preserve conditions that limit interpretation, including preliminary status, correlation,
   observational design, and material gaps.
3. Compress repeated motivation, routine procedural detail, and prose that carries no evidence.
4. Omit only material that the ledger marks as redundant. Do not omit evidence merely because it
   is difficult to explain.

### 4. Draft an editable deliverable from the source

Create the requested artifact in an editable format. Markdown or plain text is acceptable when
the case does not require an office format. Keep headings and paragraph boundaries stable enough
to audit. If the requested format is DOCX, PPTX, or another office format, preserve an editable
source and add a rendered preview when the available tools support it.

Every paragraph in the main deliverable receives a stable ID such as `P-01`. The working copy or
companion record must map each paragraph to source IDs and identify its operation as `retain`,
`compress`, `reorder`, `translate`, `reframe`, or `add-context`. Context may be added only when it
is a definition or bridge that follows from the supplied source. Label it as context in the
change record.

Use explicit uncertainty language where appropriate. Examples include `the source reports`,
`was associated with`, `in this sample`, `the result is preliminary`, and `requires confirmation`.
Do not turn an association into a cause, a model assumption into a measured fact, or a proposed
application into a demonstrated outcome.

When the source contains a conflict, retain both values or statements in the evidence record,
state the exact locations, and put `[HUMAN CONFIRMATION REQUIRED: ...]` in the draft at the point
where a reader could otherwise be misled. Never choose a value only because it looks plausible.

### 5. Provenance and change records

Write `/app/output/evidence_map.json` and `/app/output/change_log.md`. The evidence map links
each important sentence, number, term, figure or citation in the deliverable to one or more source
IDs. The change log records one row per material edit with the paragraph ID, before or source
summary, after or target summary, operation, reason, source IDs, and review state. Keep a separate
list of omitted items and the reason for omission. A short edit is still recorded when it changes
claim strength, terminology, audience framing, or evidence visibility.

### 6. Self-check before writing `result.json`

Run the supplied `tools/validate_result.py` against `/app/output` and the live case. Also perform
these content checks manually or with a small script and record their result.

- **Task fit**. The output is a complete target artifact, not advice, an outline, or a few sample
  sentences. Audience, genre, language, and length constraints are satisfied or explicitly
  reported as unresolved.
- **Factual fidelity**. Numeric tokens, units, sample counts, comparison baselines, named
  methods, citations, and figure or table IDs in the output are present in the source ledger.
  Every changed token has a recorded reason.
- **Claim boundary**. No target sentence is stronger than its mapped source claim. Limitations and
  uncertainty survive the conversion.
- **Terminology lock**. A concept has one canonical term unless the plan records a deliberate
  genre-specific mapping. Abbreviations are expanded at first use when the audience needs it.
- **Traceability**. Every material paragraph has a source mapping and change operation. Every
  source item marked required is retained or has a documented reason and a human-confirmation
  item.
- **Usability**. The artifact is editable, opens from its relative path, and contains no
  unresolved placeholder that pretends to be a completed result.
- **Failure honesty**. Missing tools, unreadable material, source conflicts, and unverified visual
  properties are represented as `not_run`, `needs_review`, or `blocked`, never as a pass.

### 7. Result schema and completion status

Write `/app/output/result.json` with the original contract fields at top level. The following
shape is a guide. Preserve any case-specific fields and use the same names when the contract
already defines them.

```json
{
  "case_id": "original case_id",
  "status": "complete|partial|needs_review|blocked",
  "objective": "the requested transformation",
  "deliverable": [{"path": "deliverable.md", "kind": "editable"}],
  "preserved_facts": [{"id": "CLAIM-01", "source": "source.md#p4", "status": "retained"}],
  "evidence_map": {"path": "evidence_map.json", "entries": 0},
  "change_log": {"path": "change_log.md", "entries": 0},
  "sources": [],
  "changes": [],
  "checks": [],
  "uncertainty": [],
  "human_confirmation": [],
  "runtime": {"commands": [], "tool_versions": [], "input_hashes": {}},
  "output_contract": {"copied_keys": []}
}
```

The contract values may be paths, structured records, or the actual text when the live contract
requires text. Make the chosen representation explicit in `deliverable` and keep the full
editable artifact in `/app/output`. Set `status=complete` only when all required content checks
pass and no material uncertainty blocks use. Use `needs_review` for a usable draft with an
unresolved source conflict, missing citation, or unverified conversion property. Use `partial`
when the task is partly fulfilled. Use `blocked` when the source or required tool is unavailable.

## Minimal call example

This is an interface example rather than a formal case result.

```text
Input: the caller supplies `/input/case.json` and a source manuscript.
Call: "Use evidence-first-science-writer. Read the case, identify the audience and genre, build
the fact and terminology ledgers, write the complete target artifact, map every material claim to
the source, run the self-check, and write `/app/output/result.json`."
Output: `/app/output/deliverable.md`, `/app/output/evidence_map.json`,
`/app/output/change_log.md`, and `/app/output/result.json`.
```

## Included resources

- `resources/fact_ledger_template.json` provides the stable evidence fields.
- `resources/transform_plan_template.json` provides the audience, genre, and keep/compress/omit
  plan.
- `resources/terminology_template.tsv` provides a spreadsheet-friendly terminology lock table.
- `resources/change_log_template.md` provides the paragraph-level audit format.
- `resources/acceptance_checklist.md` provides a short release checklist for the author or reviewer.
- `resources/result_template.json` provides a contract-preserving result skeleton.
- `tools/validate_result.py` checks paths, contract keys, evidence references, and basic result
  integrity. It never substitutes for scientific or visual review.

## Version and maintenance

Version `1.0.0` is the initial reusable workflow for evidence-preserving research communication.
Keep the output contract and stable ledger IDs backward compatible when editing this Skill. Add a
new rule only when a case exposes a reproducible failure, and record the affected stage and a
small regression example outside the submitted package. Review the claim-strength vocabulary,
terminology table, and validator whenever a new document format or output contract is introduced.

