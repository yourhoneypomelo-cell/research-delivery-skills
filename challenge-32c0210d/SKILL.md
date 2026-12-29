---
name: thesis-traceable-editor
description: A source-grounded workflow for thesis and long-form academic writing. It plans, edits, audits and records chapter-level changes while preserving source facts, terminology, citations and rollback evidence.
---

# Thesis Traceable Editor

Use this skill when the input asks for a thesis, dissertation, review, method, results, discussion or other long academic document to be generated, revised, checked or structured. The skill is an editing workflow. It does not contain benchmark answers and it never treats a title, DOI or domain label as evidence.

## Non-negotiable rules

- Read the actual files before writing. The case description, task instructions, source files and organizer work order are the authority for this run.
- Keep every statement tied to a source locator. A locator names a file and a stable section, paragraph, table, figure, page or quoted span. If a source cannot be located, write `unverified` and place it in `uncertainty` or `human_confirmation`.
- Do not add an experiment, number, citation, interpretation, unit conversion or author intention that is absent from the supplied material. Do not use the network to fill a gap unless the task explicitly authorizes it.
- Preserve original text, tables, formulas, headings, citation keys and all unrequested blocks. Make the smallest edit that satisfies the work order.
- Every proposed edit is individually accepted or rejected. A rejected or unresolved edit remains visible in the change log and does not alter the revised manuscript.
- Keep the original and revised records. Demonstrate a real rollback and reapplication on a copied working tree. The final state must be the re-applied state, with hashes recorded.
- Treat malformed target IDs, duplicate targets, invalid spans, unsupported formats and missing sources as controlled invalid operations. The operation must fail without changing the manuscript, and the before and after hashes must be equal.
- Separate original research from new editorial annotations. Label each annotation as `editorial_annotation` and quote the exact supporting source text.
- Never claim a formal case result, score, comparison or human approval that was not observed in this run.

## Intake and file discovery

1. Read `/input/task.md` and `/input/case.json` completely.
2. Recursively inspect `/input` and `/app/work` for the actual manuscript, source PDF or text, tables, figures, reference files and `organizer-edit-workorder.json`. Read the bytes rather than relying on filenames or labels. For a PDF, use the installed PDF text and rendering tools and retain page locators.
3. Preserve the input identifier exactly as `case_id`. Read every existing `output_contract` field and keep its spelling in `result.json`.
4. Locate the organizer work order in the case object or supplied files. Record its `id`, `authority`, `target_ids`, `task`, `operation_requirements`, `consistency_scope`, `boundaries` and `source_fidelity`. If the work order is absent, set status to `blocked` with the missing path instead of inventing targets.
5. Build a source inventory before editing. Each row has a relative path, byte hash, format, section or page map and whether it is usable for factual claims.

## Controlled revision workflow

Work under `/app/work` and put final actual results under `/app/output`.

### Phase A, import and baseline

Create an import receipt with `case_id`, material version, input file hashes, detected chapters, target IDs and the exact task text. Split the manuscript into stable blocks. A block ID should include the chapter, heading path and paragraph or table index. Save the original manuscript byte-for-byte as `original/` and a machine-readable `original_blocks.json`.

Build a terminology and reference inventory from the supplied material. At minimum track defined terms, abbreviations, symbols, citation keys, figure and table labels, units, numeric values and conclusion statements. Mark each entry with a source locator. This inventory is for checking and is never a substitute for source reading.

### Phase B, target analysis

For each target ID, show the exact original block and its neighboring definition, method, result and conclusion blocks. Explain the requested scientific condition, limitation or clarification in a short proposal. The proposal must contain

- the target block ID and original text hash
- one exact source quote with a locator
- the proposed annotation text
- the reason the annotation is needed
- expected downstream effects on terms, citations, numbers, figures and conclusions
- a decision of `accepted`, `rejected` or `needs_human_confirmation`

Accept only a source-grounded proposal that leaves the original research claim intact. If the source is contradictory, preserve both statements, describe the conflict and use `needs_human_confirmation` unless the work order gives a resolution rule.

### Phase C, minimal application

Apply only accepted edits to a copy of the original. Prefer an adjacent editorial note or a clearly marked annotation block so that original prose stays visible. Do not silently normalize an ambiguous unit or rewrite a citation. Keep a machine-readable patch with old text hash, new text hash, block ID, operation, source locator and decision.

Run a cross-chapter audit after every accepted edit. Check terminology, definitions, symbols, numbering, citation keys, figure and table references, numeric values, units and conclusions. Report both affected and checked-but-unchanged blocks. A mechanical match is not scientific verification, so include the supporting source locator and the unresolved list.

### Phase D, rollback and invalid-operation proof

1. Snapshot the original and revised trees with SHA-256 hashes.
2. Roll back each accepted patch and verify that the original tree hash returns exactly.
3. Reapply the same accepted patches from the recorded patch file and verify that the revised tree hash returns exactly.
4. Execute at least one deliberate invalid operation such as an unknown target ID or an out-of-range span. Record the exception class, message, state hash before and after, and confirm the hashes are equal.
5. If any check differs, keep the run `partial` or `blocked`, show the failing path and do not hide the discrepancy.

### Phase E, outputs

Create these files under `/app/output`. Paths are relative to that directory.

- `result.json` with the original output contract fields, exact `case_id`, status, deliverable paths, source inventory reference, evidence-map reference, change-log reference, uncertainty list and human-confirmation list
- `manuscript/original/` containing the original editable material
- `manuscript/revised/` containing the revised editable material with annotations
- `records/import_receipt.json`
- `records/original_blocks.json`
- `records/patches.json`
- `records/rollback_reapply.json`
- `records/consistency_audit.json`
- `evidence/evidence_map.json`
- `evidence/source_inventory.json`
- `records/change_log.json`
- `records/human_confirmation.json`
- `records/output_manifest.json` with hashes and sizes for every final file

If the source is an editable office, slide or diagram file, retain the editable file and create a real rendered PDF or PNG preview when the installed renderer supports it. If rendering is unavailable, state that limitation in `result.json` and `human_confirmation.json`. A Markdown manuscript may use a rendered HTML or PDF preview when available, but the editable Markdown remains the primary deliverable.

## Evidence conventions

Every evidence-map row must include `claim_id`, `claim_type`, `text_or_summary`, `source_path`, `locator`, `exact_quote`, `input_block_ids`, `status` and `notes`. A quote may be empty only for a clearly marked structural fact such as a heading, and the notes must explain why.

Every change-log row must include `change_id`, `target_id`, `block_id`, `operation`, `decision`, `original_hash`, `revised_hash`, `source_refs`, `reason`, `downstream_checks`, `rollback_status` and `human_confirmation`. Use `rejected` or `needs_human_confirmation` when the edit was not applied.

`result.json` must report `ready` only when all accepted edits have source locators, the original and revised records exist, rollback and reapplication pass, the invalid-operation proof leaves state unchanged, and the final manifest verifies. Use `partial` when the deliverable is usable but a required check or rendering step is unavailable. Use `blocked` when the actual materials or work order are missing.

## Self-check before finishing

Run the bundled `scripts/check_output.py` against `/app/output` and the case file. It checks the contract keys, path safety, non-empty source locators, hash references, target decisions, unchanged-state invalid-operation proof and manifest consistency. Fix the reported issue or record it honestly. Do not create formal benchmark answers or hidden tests in the submission.

## Minimal invocation

The evaluator loads this file automatically. A typical call is

`Use thesis-traceable-editor. Read the actual case and materials, execute the organizer work order, and write the required output records under /app/output.`

The sentence above is an invocation example, not a prepared case answer.
