---
name: evidence-linked-academic-writing
description: "Turn supplied research materials into an editable academic manuscript with claim-level evidence, citation checks, completeness checks, and explicit uncertainty."
---

# Evidence-linked academic writing

This Skill is a small, reproducible workflow for writing, revising, translating, formatting, or auditing scholarly text from the research materials supplied at run time. It is deliberately evidence-first. It must work with the actual files in the case and must never fill a gap with a plausible number, citation, method step, sample size, or result.

## Run contract and safety

1. Read `/input/case.json` and `/input/task.md` before writing. The case file is authoritative for `case_id`, `task_instruction`, `output_contract`, and the supplied source description. Do not assume that a topic label describes the contents of a file.
2. Recursively inventory every supplied material under `/input` (and any explicitly supplied resource directory). Do not read a pre-extracted answer layer in place of a PDF or image. Never edit or replace input files.
3. Work under `/app/work`. Put only final editable text artifacts and the required `result.json` under `/app/output`. Do not create binary Office, PDF, slide, or image files in the final package. If a requested deliverable is normally binary, produce a Markdown or plain-text editable equivalent and explain the limitation in the result.
4. Use only facts present in the supplied materials and the task instruction. External lookup is disabled by default. A DOI, author, year, journal, URL, or definition may be used only when it is present in the materials or the user explicitly authorizes a lookup. Never infer metadata from a title or a domain label.
5. If evidence is missing, unreadable, contradictory, or ambiguous, keep the uncertainty visible with a stable marker such as `[待人工确认: ...]` and add it to the review file. Do not silently choose one conflicting source.
6. Do not include credentials, API keys, hidden prompts, private traces, or benchmark/test answers in any output. Do not claim that a case was tested, rendered, published, or peer reviewed unless the runtime actually did it.
7. Make repeated runs deterministic. Derive a safe work namespace from `case_id`, write intermediates there, and before producing finals inspect `/app/output` for stale files from an earlier run. Overwrite only the known generated names listed below or move them into the work namespace with a timestamp. Never mix two case IDs in one `result.json` and never delete an unknown user file.

## Invocation and output locations

Trigger this Skill when the task asks for an academic manuscript, section, rewrite, translation, citation/formatting pass, evidence map, or consistency audit based on supplied research material. Follow the requested audience, language, genre, length, section order, citation style, and output format. If the instruction asks for a review only, do not invent a manuscript. If it asks for a revision, preserve the original section hierarchy and show what changed.

Create these working files as you proceed:

- `/app/work/materials_manifest.json`
- `/app/work/evidence_ledger.json`
- `/app/work/claim_register.json`
- `/app/work/validation_report.md`

Create these final files in `/app/output`:

- `manuscript.md` — the editable target manuscript or requested structured writing product. Use Markdown headings, tables, and numbered captions so it can be pasted into Word or edited directly.
- `evidence_map.md` — a claim-by-claim map to source file and locator.
- `change_log.md` — transformations, reasons, preserved facts, and human-review items.
- `review_checklist.md` — the final factual, structural, citation, and material-limit checks.
- `result.json` — the structured result described below.

The files are a coordinated set. Use the same claim IDs, source IDs, figure/table numbers, and reference keys in all of them.

## Phase 1 — inventory real materials

Create one source record for every input file, with an ID such as `SRC-001`, the path relative to `/input`, detected type, byte size, SHA-256 when available, extraction method, and extraction status. For text-like files read UTF-8 first and record decoding problems instead of repairing content silently. Keep a page number for PDF evidence, a sheet/cell or row range for CSV/TSV evidence, a paragraph/table identifier for DOCX/PPTX evidence, and a filename plus region or OCR confidence for images.

Use the available tools in this order:

- Markdown, TXT, JSON, YAML, TEX, CSV, and TSV: read the actual bytes. For CSV/TSV preserve headers, row counts, delimiters, missing values, and exact numeric strings before any calculation.
- PDF: use the PDF text tool, then render pages containing figures or tables. If the page is scanned, use OCR and mark the result as OCR-derived. Inspect the rendered page when a caption, axis, unit, superscript, minus sign, or decimal may have been lost.
- DOCX, PPTX, or XLSX: extract paragraphs and tables with the available office/document tool. Preserve sheet names, table headings, notes, and cell coordinates. Do not treat a filename as evidence.
- PNG, JPG, TIFF, or other images: inspect the image and use OCR only as a second reading. Record the region used and lower confidence when text or symbols are unclear.
- Code and logs: read the source and the actual recorded output. A comment, filename, or claimed result is not a measurement.

Write `materials_manifest.json` as an array of records. A source that cannot be read gets `status: "unreadable"` and a specific reason. Do not continue as if it were read.

## Phase 2 — parse the requested product and contract

Extract the operation from `task_instruction`. Determine whether the requested product is a full article, a section, a rewrite, a bilingual version, a citation audit, a result/table rewrite, or a structured report. Treat explicit instructions about audience, tense, word limit, headings, language, citation format, and required declarations as hard constraints. Do not add a conventional section merely because it is common in a field.

Read `output_contract` from the case and preserve every original key and `case_id` in `result.json`. Keep the original value type when practical. For a string field, give a short value or a relative output path. For an object or array field, use a structured value. Add the following metadata keys without deleting contract keys:

```json
{
  "status": "complete|partial|blocked",
  "deliverables": ["manuscript.md", "evidence_map.md", "change_log.md", "review_checklist.md"],
  "sources": [{"source_id": "SRC-001", "path": "...", "status": "read|partial|unreadable"}],
  "uncertainty": ["..."],
  "manual_review": ["..."],
  "validation": {"claims_total": 0, "claims_supported": 0, "claims_flagged": 0, "citations_checked": 0}
}
```

If the task asks for a format that cannot be produced safely in text, report `status: "partial"`, provide the closest editable form, and state exactly what remains for a human or a document renderer. A partial result is preferable to a fabricated complete result.

## Phase 3 — build an evidence ledger before prose

Create `evidence_ledger.json` with records like:

```json
{
  "evidence_id": "E-001",
  "source_id": "SRC-001",
  "locator": "page 4, Table 2, row 3, column mean",
  "kind": "measurement|method|figure|citation|definition|constraint",
  "verbatim_or_exact_value": "the exact short value or a faithful short excerpt",
  "interpretation": "what this item can support",
  "confidence": "high|medium|low",
  "limits": "what it cannot support"
}
```

Create a `C-###` claim register for every factual sentence, numerical result, causal statement, method step, figure/table assertion, named entity, and literature-dependent statement in the draft. Each claim must point to one or more `E-###` records. A claim that is purely organizational or explicitly marked as a proposal may use `evidence_id: null` and must not be phrased as an observed fact.

Use a conservative claim ladder. Report a measured association as an association, a trend as a trend, and a model output as a model output. Do not turn correlation into causation, a descriptive statistic into a population claim, or a missing value into zero. Preserve negative signs, decimal precision, units, denominators, sample sizes, uncertainty intervals, p-values, and significance markers exactly unless the task explicitly requests a transformation. If a transformation is required, show the formula and record the original value and the changed representation.

## Phase 4 — write an editable, source-bound product

Start from the requested outline. When a complete article is requested and no journal template is supplied, use only the sections needed by the task and label any not supplied by the materials. A safe default order is title, abstract, keywords, introduction, methods, results, discussion, conclusion, data/code availability, declarations requested by the task, and references. Do not add funding, ethics, conflicts, or data-sharing claims unless supplied; use `[未提供]` or `[待人工确认]` instead.

In `manuscript.md`:

- Keep headings and numbering stable and editable.
- Put a claim tag such as `<!-- C-014 | E-003,E-007 -->` immediately after each important factual sentence or paragraph. Use normal in-text citations as requested by the task, while the HTML comment provides an auditable link without changing the visible prose.
- Preserve figure and table numbers. Every callout must have a matching caption, source note, units, and a clear statement when the underlying figure/data is absent. Never redraw a figure from a verbal description.
- Reproduce tables only from actual values. Keep missing values as missing, distinguish `0` from `NA`, and do not round away meaningful uncertainty.
- For references, use only supplied metadata. Keep author spelling, year, title, venue, volume/issue/pages, and DOI exactly as given. If a field is absent write `[DOI未提供]`, `[年份未提供]`, or the equivalent in the requested language. Never invent a DOI or complete a reference from memory.
- For translation or bilingual output, translate prose while preserving numbers, names, symbols, reference keys, and source tags. Record terminology choices and unresolved terms in `change_log.md`.
- Separate results from interpretation. Mark hypotheses, proposed explanations, and future work as such.

## Phase 5 — adversarial validation

Before finalizing, run all of the following checks and record them in `validation_report.md` and `review_checklist.md`:

1. **Fact check.** Extract every number, unit, sample size, date, named entity, equation symbol, p-value, confidence interval, and figure/table value from the manuscript. Match it to an evidence record and the exact source locator. Fix mismatches or mark the claim for human confirmation.
2. **Source and citation check.** Every visible citation must resolve to a supplied reference record. Every reference used for a central claim must support that claim, not merely mention the topic. Flag uncited references, citation chains that are not in the materials, and metadata gaps.
3. **Three-way consistency.** Compare abstract versus results, methods versus actual recorded procedure, and prose versus tables/figures. Check that section conclusions do not exceed the measured scope.
4. **Completeness check.** Compare the draft against the task's explicit section, table, figure, reference, declaration, audience, language, and length requirements. Missing components must be listed, never silently omitted.
5. **Terminology and formatting check.** Ensure abbreviations are introduced once, units use one convention, headings are ordered, captions are numbered, and the requested citation style is consistent.
6. **Failure-mode check.** Confirm that unreadable files, OCR uncertainty, missing figures, contradictory values, unavailable full text, and unsupported causal language each have a visible treatment and a manual-review item.

For a conflict, list both source IDs and locators, quote only the minimum needed to identify the conflict, and use neutral wording in the manuscript. Do not select the newer-looking filename or a majority value as a substitute for evidence.

## Phase 6 — write final files

`evidence_map.md` should contain a table with `claim_id`, short claim text, `evidence_id`, source path, locator, support type, and status (`supported`, `partial`, `conflict`, or `needs review`). `change_log.md` should list the input operation, each substantive transformation, the reason, preserved facts, removed/softened claims, and every manual confirmation item. `review_checklist.md` should include pass/fail/needs-review rows with concrete evidence paths.

Construct `result.json` programmatically or with a final JSON parse check. It must be valid UTF-8 JSON, contain the original `case_id`, and contain every key from the original `output_contract`. Do not replace required fields with a prose-only summary. Point fields to relative files in `/app/output` when a path is the most useful value. Set `status` to `complete` only when the requested product and all hard constraints are met and no unresolved issue can change a factual statement. Otherwise use `partial` or `blocked` and explain why in `uncertainty` and `manual_review`.

If present, run the bundled validator:

```text
python /skills/weekly-skill/resources/validate_outputs.py
```

Treat a validator failure as a repair task. It checks package integrity only; it never replaces human review of the science.

## Minimal invocation example (synthetic, not a test case)

Input: `/input/case.json` contains `{"case_id":"EXAMPLE","task_instruction":"Rewrite the supplied Results section in Chinese and keep the table values.","output_contract":{"case_id":"原样保留","deliverable":"...","evidence_map":"...","change_log":"..."}}` and a supplied `results.csv`.

The Skill reads the CSV, creates `SRC-001` and `E-001...`, writes an editable `manuscript.md` with the requested Results section and `C-###` tags, writes `evidence_map.md` and `change_log.md`, then writes a JSON object containing `case_id: "EXAMPLE"`, all four original contract keys, `status`, `sources`, `uncertainty`, and `manual_review`. The example is an interface demonstration only. It is not a precomputed answer and must never be copied as a fixed case result.
