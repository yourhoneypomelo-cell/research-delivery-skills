---
name: tracked-academic-revision
description: "Run a source-grounded academic manuscript revision workflow that preserves editable content, records every accepted or rejected edit, keeps citations and cross-references traceable, supports version rollback, and emits an auditable export package."
---

# Tracked Academic Revision

Use this Skill for a live manuscript revision task. It is a workflow, not a set of
prepared answers. Read the supplied case and manuscript before making any scientific
claim. Produce the result from the files present in the current run.

## Runtime locations

- Read `/input/case.json` and `/input/task.md` to the end.
- Read every file under `/input` and any path named by the case. Treat filenames and
  topic labels as hints only. The source bytes and the case instructions are authoritative.
- Work only in `/app/work` while analysing and applying edits.
- Put `result.json`, editable outputs, ledgers, and previews under `/app/output`.
- Never put a prepared answer for a hidden case in the Skill resources.

The case is a Skill-authoring task. The evaluator installs this Skill and supplies the
three live cases. Do not invent a manuscript, a score, a citation, a benchmark, or a
successful export when the corresponding input or tool is missing.

## What the Skill delivers

For each case, return a structured result with the original `case_id`, an honest status,
the main editable artifact, source and evidence mappings, accepted and rejected changes,
version information, checks, uncertainties, and human-confirmation items. Preserve all
fields from the case `output_contract` when they exist.

The normal output tree is

```text
/app/output/
  result.json
  manuscript/original.<ext>
  manuscript/revised.md
  manuscript/revised.<ext>       # when the input format can be edited safely
  records/inventory.json
  records/evidence_map.json
  records/changes.json
  records/version_ledger.json
  preview/revised.html
  preview/revised.pdf           # only after a real renderer succeeds
```

`revised.md` is always an editable fallback. Keep the original native document when it
exists. A PDF text extraction or an HTML preview never proves that Word fields,
comments, tracked changes, fonts, equations, tables, or embedded objects survived.

## Operating rules

1. Facts come from the supplied manuscript and source materials. Do not fill gaps with
   web searches or general knowledge unless the case explicitly supplies that source.
2. Preserve original wording, numbers, units, equations, tables, captions, references,
   footnotes, headings, headers, footers, and embedded objects unless the live instruction
   names that item for change.
3. Keep content edits separate from layout edits. Every content edit needs a stable
   location, exact before text, exact after text, a reason, and a source or an explicit
   statement that it is an editorial clarification rather than a new research fact.
4. Apply one edit at a time. Each edit is individually accepted or rejected. An edit whose
   anchor occurs zero or more than once is rejected and recorded as a deliberate invalid
   operation. Do not silently choose a different occurrence.
5. Use semantic heading, caption, footnote, equation, and citation anchors. Do not repair
   a numbering problem by changing visible digits alone when a live field or numbering
   definition is available.
6. Keep an immutable original and a separate revised version. Demonstrate rollback to the
   original bytes and reapplication of the accepted edit list. Record both results.
7. When a source conflict, missing attachment, encrypted document, unrecognised style,
   missing citation library, or failed renderer prevents a claim, mark it for review and
   keep the original intact.
8. A partial result is useful. Use `partial`, `needs_review`, or `blocked` when required
   material or checks are unavailable. Use `complete` only when the required source,
   edits, ledgers, and checks are present.

## Procedure

### 1. Intake and inventory

Read the task and parse `case.json`. Find `organizer-edit-workorder.json` or the embedded
`organizer_edit_workorder` object. Record its target IDs, operation requirements,
consistency scope, boundaries, and source-fidelity rule.

Inventory every input file with a relative path, byte size, MIME type, SHA-256, and role.
Identify source manuscript, working chapters, template, references, figures, fonts,
configuration, and auxiliary data. Save the inventory under `/app/work` and copy only
the necessary source snapshot to `/app/output/source`.

Use a format-aware reader. For DOCX, inspect package XML and preserve the native file.
For PDF, extract text only when a real PDF tool is available and separately report that
visual layout and embedded objects still need inspection. For Markdown, text, LaTeX, JSON,
CSV, and XML, use UTF-8 first and record any fallback decoding. Do not use OCR to invent
text from an unreadable page.

### 2. Build anchors and evidence

Assign stable IDs to headings, paragraphs, figures, tables, equations, footnotes, and
references. Capture line or XML locations and normalized text hashes. Extract numeric,
unit, symbol, and citation tokens before editing. Build an evidence map from each changed
claim to an exact source file and location. If the material does not support a claim,
write `unverified` and add a human-confirmation item.

### 3. Plan the requested edits

Write a short plan before altering content. For each requested target, state the original
anchor, allowed operation, expected scope, source basis, and review status. Keep an edit
ledger with this shape

```json
{
  "change_id": "C01-EDIT-001",
  "location": "C01-P002, paragraph 3",
  "before": "exact original text",
  "after": "exact revised text",
  "kind": "content|formatting|reference|structure|conversion",
  "reason": "source-grounded clarification",
  "source_ids": ["SRC-001"],
  "decision": "accepted|rejected",
  "review_status": "accepted|needs_human_review"
}
```

Never submit a prewritten answer in place of the live case. If a deterministic helper is
used, it may only apply the model-authored edit ledger to the live source. The included
`tools/workflow.py` can create inventories, snapshots, ledgers, a rollback record, an
HTML preview, and a structural result. It does not write scientific edits by itself.

### 4. Apply and version

Keep `v000-original` immutable. Apply accepted operations in order to a copied editable
artifact. Write `v001-revised` and a machine-readable version ledger. Roll back to the
original, verify its hash, then reapply the accepted operations and verify that the
reapplied bytes match the revised version. Record rejected operations and unchanged state
for deliberate fault injections.

Update citation numbering and cross-references only through semantic anchors or a format
aware tool. When the format cannot preserve a field or revision, keep the native source,
write an editable fallback, and state the loss.

### 5. Export and validate

Create an editable revised file. Render a real PDF or PNG when an installed renderer can
do so. Otherwise provide an HTML preview and mark PDF or PNG rendering as not run. Check
the output in a clean directory using only documented inputs.

Run the included validator with

```text
python /skills/weekly-skill/tools/validate_result.py /app/output
```

The validator checks structure, relative artifact paths, hashes, and check statuses. It
does not certify scientific correctness or visual fidelity.

### 6. Result contract

Write `/app/output/result.json` with at least

```json
{
  "case_id": "from case.json",
  "status": "complete|partial|needs_review|blocked",
  "objective": "live task objective",
  "artifacts": [{"path": "manuscript/revised.md", "kind": "editable", "sha256": "..."}],
  "sources": [],
  "changes": [],
  "checks": [],
  "uncertainty": [],
  "human_confirmation": [],
  "runtime": {"tool_versions": [], "commands": [], "input_hashes": {}},
  "output_contract": {}
}
```

Use paths relative to `/app/output`. Include an artifact only after it exists and its
hash has been measured. A check that was not possible is `not_run`, never `passed`.

## Failure handling

- Missing manuscript or workorder. Preserve a partial `result.json` and name the exact
  missing path.
- Ambiguous or repeated edit anchor. Reject that operation, keep the source unchanged,
  and request a stable anchor.
- Conflicting scientific source. Preserve both source statements and request human review.
- Missing font, renderer, citation library, or office parser. Report the observed tool
  state and do not claim the unverified property.
- Conversion count mismatch. Retain the original, quarantine the failed conversion under
  `/app/work`, and set `needs_review` or `blocked`.

## Minimal call example

This is an illustrative interface, not a formal case result.

```text
Use tracked-academic-revision. Read /input/case.json, /input/task.md, and all supplied
manuscript materials. Apply only the requested source-grounded edits one by one. Preserve
the original, create an editable revised document, map every changed claim to evidence,
exercise rollback and reapplication, render a preview when possible, and write
/app/output/result.json.
```

## Included resources

- `resources/revision_checklist.md` provides the inspection and validation checklist.
- `resources/edit_schema.json` defines the optional model-authored edit ledger.
- `resources/result_template.json` provides a blank result shape.
- `tools/workflow.py` performs deterministic inventory, snapshot, ledger, version, preview,
  and result generation from the live input.
- `tools/validate_result.py` checks the structural result contract only.
