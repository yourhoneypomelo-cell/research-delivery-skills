---
name: evidence-grounded-academic-writer
description: "Produce evidence-grounded academic writing from supplied research materials. Extract atomic claims, verify each claim against exact source passages, calibrate wording to evidence strength, and return an editable deliverable with an auditable claim ledger, source ledger, uncertainty and change records. Use for literature-supported drafting, revision, citation checking, structured academic writing, bilingual scientific writing, and evidence tables."
---

# Evidence-Grounded Academic Writer

Use this Skill when a case asks for a scientific or academic writing product whose factual
statements must be traceable to supplied papers, reports, tables, figures, or other research
materials. The Skill is a workflow and a set of conservative writing rules. It is not a library
of prepared answers and it must never substitute a topic label for the material in the case.

## Runtime contract

- Read `/input/case.json` and `/input/task.md` completely before drafting.
- Inspect every file under `/input` recursively. The actual materials, not filenames or labels,
  are the source of truth. Keep an inventory in `/app/work/inventory.json`.
- Work only in `/app/work` while analysing. Put the editable result and its audit files in
  `/app/output`.
- Create `/app/output/result.json`. Copy every key required by
  `case.json.output_contract` with the exact spelling and preserve `case_id` from the case. Add
  the common fields described below without deleting contract-specific fields.
- Do not submit a prepared answer, invent a formal test case, or claim to have read a source that
  is missing or unreadable. Synthetic examples in this Skill are interface examples only.
- Use UTF-8 text. Keep paths in result files relative to `/app/output`. Never use `..` in an
  output path.

## Required result shape

Start with the original output contract. If the contract contains the example fields used by this
challenge, populate them as follows.

- `case_id` is copied verbatim from the case.
- `deliverable` points to the editable manuscript or structured artifact, usually
  `deliverable.md` or a case-requested editable file.
- `preserved_facts` points to `evidence/source_ledger.json` or contains a concise list of the
  verified facts and their source IDs.
- `evidence_map` points to `evidence/claim_ledger.json` and
  `evidence/evidence_matrix.json`.
- `change_log` points to `change_log.json`.

Also include these common fields.

```json
{
  "status": "complete|partial|needs_review|blocked",
  "objective": "the requested writing action in one sentence",
  "artifacts": [{"path": "deliverable.md", "kind": "editable", "sha256": "..."}],
  "sources": [{"source_id": "S001", "path": "...", "locator": "...", "verified": true}],
  "claims": [{"claim_id": "C001", "text": "...", "support": "direct|partial|contradictory|unavailable"}],
  "checks": [{"name": "claim-source coverage", "status": "passed|failed|not_run", "evidence": "..."}],
  "uncertainty": [{"id": "U001", "kind": "missing_source|conflict|scope|interpretation", "text": "..."}],
  "human_confirmation": [{"id": "H001", "question": "...", "reason": "..."}],
  "runtime": {"tool_versions": [], "commands": [], "input_hashes": {}}
}
```

An artifact may be listed only after it exists and its SHA-256 has been measured. Use `partial`
or `needs_review` whenever a required source, format, check, or human decision is unavailable.

## Operating procedure

### 1. Intake and inventory

Read the complete task and case JSON. Extract the requested action, audience, language, genre,
length, structure, citation style, output format, and any explicit prohibitions. Copy the original
`output_contract` keys into the planned result structure. Recursively list input files with relative
path, byte size, SHA-256, extension or MIME, and a role such as task, manuscript, paper, table,
figure, supplementary data, or instruction. Save the inventory before drafting.

For PDFs, use a real text extraction and page rendering tool when available. For DOCX, ODT,
PPTX, or spreadsheets, inspect the document structure rather than relying on a screenshot. Use
OCR only for pages without a usable text layer and record the affected pages. If a source is only
an abstract, label it as abstract-only. If a parser loses equations, tables, footnotes, or reading
order, preserve the original file and record the loss.

### 2. Source ledger and identity check

Assign stable source IDs such as `S001`. For each supplied source record its exact relative path,
title, authors, year, venue, DOI or other identifier only when present in the material, source type
such as original study, review, guideline, preprint, or supplement, and the locations that were
actually inspected. Keep a short normalized hash of the extracted text for reproducibility.

Do not fill missing metadata from memory or an unrequested web search. If two supplied files appear
to be different versions, keep both IDs and describe the difference. A citation is not evidence
until the cited source identity and the supporting passage have been checked.

### 3. Atomic claim ledger

Before polishing prose, extract the substantive claims that the requested product will make or
retain. Split compound sentences when their parts could have different evidence. Assign IDs such
as `C001`, and record each claim in `evidence/claim_ledger.json` with this information.

```json
{
  "claim_id": "C001",
  "claim_text": "One independently judgeable statement",
  "claim_type": "descriptive|numeric|association|causal|mechanistic|recommendation|scope",
  "population_or_scope": "population, setting, time window, or null",
  "draft_location": "section and paragraph in deliverable",
  "source_ids": ["S001"],
  "support": "direct|partial|contradictory|unavailable",
  "evidence_strength": "E0|E1|E2|E3|E4",
  "strength_reason": "measured design, sample, replication, or wording from the source",
  "uncertainty_ids": ["U001"],
  "approved_wording": "wording whose certainty and scope match the evidence"
}
```

Every substantive sentence in the deliverable must map to one or more claim IDs. Pure signposting
can be marked `N/A`. Keep a claim narrow enough that a reviewer can answer whether the cited passage
supports it. Record the original sentence and an edit ID in `change_log.json` when rewriting an
existing manuscript.

### 4. Evidence matrix

For each claim-source pair, create one row in `evidence/evidence_matrix.json`. Each row must contain
the source ID, exact locator, a short verbatim excerpt from the supplied material, the material
type, the support relation, and the reason for the judgment.

```json
{
  "claim_id": "C001",
  "source_id": "S001",
  "locator": "PDF p. 4, Results paragraph 2, or DOCX heading/paragraph",
  "excerpt": "Short exact passage, with ellipsis only at omitted boundaries",
  "support_relation": "direct|partial|contradicts|context_only|not_found",
  "scope_match": "full|narrower|broader|unclear",
  "design_or_provenance": "what the source says about design or source type",
  "judgment_reason": "why this passage does or does not support the claim",
  "verified_from_material": true
}
```

Use exact page, section, table, figure, paragraph, or line locations. A DOI, bibliography entry,
or abstract match without a supporting passage is `not_found` for the claim. Quote only enough text
to make the decision auditable and do not silently correct the source's language.

### 5. Strength and uncertainty calibration

Use the following ordinal scale only when the supplied material gives enough information to justify
it. The scale describes the support for the particular claim, not the prestige of a venue.

- `E0` means no usable supporting passage, unreadable source, or unresolved identity.
- `E1` means context or indirect evidence, a hypothesis, a single case, or an explicitly tentative
  statement.
- `E2` means direct evidence with important limits such as a small or selected sample, one study,
  observational design, proxy outcome, or incomplete method details.
- `E3` means direct evidence with stronger design, replication, comparison, or consistent results
  documented in the supplied material.
- `E4` means a supplied synthesis, guideline, systematic review, or multiple mutually consistent
  sources that directly cover the claim and its scope.

Never upgrade a claim because it sounds plausible. State the reason and the boundary that remains.
Record uncertainty for missing full text, abstract-only evidence, population mismatch, imprecise
numbers, unreported methods, conflicting sources, or interpretation beyond the source's wording.

### 6. Evidence-matched drafting

Write the requested genre and audience while preserving the following order of priority.

1. Do not add a number, causal mechanism, population, date, comparison, or citation absent from the
   supplied material.
2. Keep each citation attached to the exact claim it supports. A paragraph-level citation is not a
   substitute for claim-level mapping.
3. Use wording that matches the support relation. Prefer “was associated with”, “the authors
   reported”, “in this sample”, “may”, or “suggests” when the evidence is observational, narrow,
   preliminary, or indirect. Reserve causal or universal wording for material that directly
   establishes it and record the reason.
4. When sources disagree, state the conflict and its scope. Do not average, hide, or choose the
   favorable source without an explicit material-based reason.
5. Keep source findings, the writer's synthesis, and recommendations visibly distinct. Mark any
   inference as an inference and attach its supporting claims.
6. Preserve requested terminology and formatting. If the request is bilingual, keep paired source
   and translated segments and mark translations that need subject-matter review.

For a revision task, produce a useful final manuscript plus a change log. For a generation task,
produce the manuscript and the same audit ledgers. The final manuscript remains editable and does
not embed a fabricated evidence table in place of the requested prose.

### 7. Checks before completion

Run independent checks and record them in `result.json`.

- Every non-signposting substantive sentence has at least one claim ID.
- Every claim has a source row or an explicit `unavailable` reason.
- Every direct or partial support row has a real locator and excerpt from a supplied file.
- Numeric tokens, units, names, dates, and citation identifiers in the manuscript match the source
  ledger or are explained in the change log.
- Claim wording does not exceed the recorded scope or evidence strength.
- Contradictions, missing sources, abstract-only reads, and human decisions are visible in the
  uncertainty and confirmation lists.
- The requested genre, audience, language, headings, length, and format are satisfied.
- All required files exist, open as the declared type, remain editable where requested, and have
  measured hashes. Do a cold validation from a clean work directory when tools permit.

A structural pass does not certify scientific truth. If a visual renderer, PDF parser, external
identifier check, or source page is unavailable, mark that check `not_run` and explain the limit.

### 8. Failure handling

- Missing or unreadable material produces a partial result with the exact path and failure reason.
- A citation with no supporting passage is marked `unavailable` or `not_found`, never silently
  retained as proof.
- Conflicting source versions remain separate and trigger a human confirmation item when the case
  does not specify precedence.
- Unsupported output formats keep the best editable text artifact and report the format blocker.
- If the final manuscript cannot satisfy the requested factual boundary, use `needs_review` and
  preserve the claims, evidence rows, and unresolved wording instead of inventing a conclusion.

## Included resources

- `resources/claim_ledger.schema.json` describes the stable claim fields.
- `resources/evidence_matrix.schema.json` describes claim-to-source evidence rows.
- `resources/result_template.json` is an interface template. Fill it from the live case.
- `resources/checklist.md` is a reusable review checklist.
- `resources/minimal_call_example.md` is an illustrative call only and is not a formal test case.
- `tools/validate_result.py` performs local structural checks and never substitutes for scientific
  or visual review.

## Minimal call example

The following is illustrative. The caller supplies actual case files and the agent must inspect
them before writing anything.

```text
Use evidence-grounded-academic-writer. Read /input/case.json and /input/task.md, inventory the
actual research materials, extract atomic claims, verify each claim against exact source passages,
write the requested editable manuscript, and save result.json with the contract fields, source
ledger, claim ledger, evidence matrix, change log, uncertainty and checks under /app/output.
```
