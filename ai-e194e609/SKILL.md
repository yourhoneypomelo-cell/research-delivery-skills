---
name: faithful-scientific-rewriter
description: >-
  Rewrite only numbered, highlighted passages in a scientific manuscript while
  preserving facts, research status, conditions, citation ownership, evidence
  relations, comparison directions, and claim strength. Use when a Word
  manuscript contains E01-E08 editor targets and the deliverable must include
  paste-ready replacements plus a traceable fidelity checklist. Refuse to
  invent missing source text or turn plans, explanations, and constructed
  examples into completed findings.
---

# Faithful scientific rewriter

## Purpose and scope

Use this Skill for local editing of numbered, highlighted passages in a
scientific manuscript. The entire manuscript is read for context, but only
the numbered targets may be rewritten. Each target receives a drop-in
replacement and a fidelity checklist that points back to the source location.

This Skill does not translate an entire manuscript, rewrite unmarked prose,
fact-check against outside literature, add citations, fabricate missing text,
or make a study sound more conclusive than the source. If a source file,
comment, table, or target is unavailable, report the gap and leave the affected
target unresolved.

## Inputs and required outputs

Expected input is a case directory containing a Word file, any sidecar
materials, the common task instruction, and the common output requirements.
Read the Word body, tables, native comments, highlighted runs, and editor
instructions before drafting. The fixed cases use target IDs E01 through E08.
Public development material may contain E09.

Return one JSON object per case with exactly these outer concepts:

```json
{
  "case_id": "C01",
  "result": {
    "targets": [
      {
        "id": "E01",
        "source_location": "paragraph 12, editor marker E01",
        "replacement": "Paste-ready replacement text",
        "checklist": {
          "facts_objects_data": "preserved | changed | unresolved",
          "research_status": "preserved | changed | unresolved",
          "conditions_scope": "preserved | changed | unresolved",
          "methods_directions": "preserved | changed | unresolved",
          "evidence_and_citation": "preserved | changed | unresolved",
          "claim_strength": "preserved | changed | unresolved",
          "edit_goal": "what was removed or reorganized",
          "source_anchor": "verbatim short anchor or paragraph/run locator",
          "notes": "specific risk or justification"
        }
      }
    ],
    "coverage": {"expected": 8, "present": 8, "out_of_scope_edits": []}
  },
  "evidence": [
    {"kind": "source", "path": "materials/C01_固定案例.docx", "sha256": "..."},
    {"kind": "inspection", "path": "records/C01-extraction.json", "details": "..."}
  ],
  "status": "成功 | 部分完成 | 无法判断 | 失败",
  "uncertainties": []
}
```

The checklist is part of `result` and must remain target-specific. Do not use
the outer fields as a substitute for the replacements or checklist.

## Workflow

1. **Inventory and provenance**
   - Enumerate the case directory and identify the exact Word file named by the
     case metadata. Record its SHA-256, the file list, model/harness, random
     settings, and tool versions in the run record.
   - If the file is absent, record `status: 无法判断`, name the missing path,
     and do not infer any paragraph from the case title or metadata.

2. **Extract before editing**
   - Run `scripts/read_docx.py` on the Word file. It extracts paragraph and
     table text, run-level highlighting, comments, and stable paragraph/run
     locators without modifying the source.
   - Read the complete extracted text and every native comment. Build a target
     inventory for E01-E08 containing the exact paragraph, highlighted span,
     author request, locked text, and read-only context before drafting.
   - Treat the editor's highlighted span as the minimum edit area. You may
     repair sentence transitions inside the same numbered paragraph only.
     Never edit an unnumbered paragraph or a locked span.

3. **Diagnose each target**
   Classify the requested problem before changing wording. Typical diagnoses
   are repeated trend statements, formulaic framing, stacked nominalizations,
   vague evaluative claims, mechanical transitions, or unsupported elevation.
   Mark each statement in the source as observation, interpretation, plan,
   constructed example, assumption, or conclusion. Preserve that type.

4. **Draft a minimal replacement**
   - Keep the same subject, objects, data, comparison baseline, numbers, units,
     tense, modality, conditions, and citation location.
   - Remove only the diagnosed repetition or formulaic wording. Prefer a direct
     subject-verb structure, explicit logical order, and concrete nouns.
   - Preserve hedges such as `may`, `suggests`, `would`, `is intended to`, and
     `to be evaluated`. Do not replace them with `shows`, `demonstrates`, or a
     completed-research verb unless the source already does so.
   - Keep a citation attached to the same proposition. Do not move a citation
     so that it appears to support a new claim.
   - For English targets, edit in English. Keep technical terms and proper
     names stable unless the editor explicitly requests terminology cleanup.
   - For C01 E01, retaining a clear sentence is allowed. Explain why the
     unchanged sentence is already clear and confirm that no protected fact was
     altered.

5. **Run the six-part fidelity check**
   Compare source and replacement side by side for facts/objects/data,
   research status, conditions and scope, methods and directions, evidence and
   citation ownership, and claim strength. Also check that the requested AI
   feature was actually reduced. If any comparison cannot be established from
   the source, mark it `unresolved` and explain the missing evidence.

6. **Validate and record**
   - Write the case JSON and a human-readable run record. Use
     `scripts/validate_result.py` to check outer fields, all eight IDs,
     nonempty replacements, checklist coverage, and credential-like strings.
   - A complete run is `成功` only when all eight targets have a replacement and
     all six fidelity dimensions are marked `preserved`. Use `部分完成` when
     some targets are safe but others are unresolved. Use `无法判断` when the
     source is missing or unreadable. Use `失败` for an execution error after
     the source was available.
   - Keep the original input immutable. Store only text artifacts in the Skill
     package. Do not include DOCX, PDF, images, pre-made fixed-case answers, or
     credentials.

## Decision rules for high-risk edits

- A trend, correlation, association, or descriptive pattern remains a trend,
  correlation, association, or descriptive pattern. Never turn it into a
  causal effect.
- A planned experiment, proposed validation, or acceptance threshold remains
  future work. A constructed example remains an example.
- A comparison keeps its original direction and baseline. “Higher than” and
  “lower than” cannot be swapped during compression.
- A qualifier such as “in this sample”, “under these conditions”, or “for the
  measured traits” is substantive. Keep it even when it feels repetitive.
- A seed-quality exception, subgroup, null-model comparison, participant
  self-report, interaction sequence, or external citation is a protected
  proposition. Preserve it explicitly or report the target unresolved.
- When two clauses have different evidence status, do not merge them into one
  sentence unless the distinction remains explicit.

## Failure handling

If Word parsing fails, preserve the error text in the run record and stop that
case. If a comment or table cannot be read, identify the affected target and
do not silently proceed. If the output validator fails, repair the output and
run it again. Never manufacture a replacement from a title, hash, example, or
model memory.

## Reuse

Copy this package into a Skill directory, load `SKILL.md`, and point the agent
at a new case directory. Run `python scripts/read_docx.py <file> -o
extraction.json` before drafting and `python scripts/validate_result.py
result.json --case-id C01` after drafting. The helper scripts use only the
Python standard library. The runtime model may use its permitted Word/file
tools for visual review, but the JSON extraction remains the reproducible
record.
