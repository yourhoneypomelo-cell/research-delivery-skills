---
name: academic-presentation-template-adapter
description: Build an editable, evidence-mapped academic presentation from the actual source materials and the provided template, then validate rendering, provenance, and reproducibility.
---

# Academic presentation template adapter

## Purpose

Use this Skill when the input contains a research paper or research materials, a presentation template or starting deck, and a request to produce an academic presentation. The goal is an editable deck that follows the supplied template, keeps the paper's claims and figures traceable, and includes a rendered preview and an honest validation record. The Skill adapts the actual inputs. It must never replace an unavailable paper, figure, template, or measurement with invented content.

The evaluator supplies the real case at `/input/case.json` and `task.md`. It may also supply PDFs, source documents, images, spreadsheets, a template deck, a starting deck, fonts, or other material. Read the files that are present in the case. Do not infer their contents from filenames, topic labels, or the domain of the task.

## Operating rules

1. Inspect before editing. Read `case.json`, `task.md`, and `/input/environment/resources.yaml` if present. Enumerate every file under `/input` and identify its type from its signature and metadata. Treat the case's explicit instructions and `output_contract` as authoritative.
2. Use only the supplied material and tools available in the runtime. Record the tool name and version when it is observable. Do not download an unrelated template, reuse a hidden answer, or cite a source that was not read.
3. Preserve scientific meaning. Copy numbers, units, figure labels, table values, statistical qualifiers, and limitations from the source. Every nontrivial claim in the deck must have a source location or an explicit `derived` explanation. When text is unreadable or ambiguous, mark it as uncertain instead of guessing.
4. Make the deck genuinely editable. Keep text as text, tables as editable tables when practical, and charts as editable charts when the source and tool support it. When an original figure must remain an image, keep its aspect ratio and provide its source location. Do not flatten the entire deck into page images.
5. Use the supplied template as a real template. Start from the supplied deck or template file. Inspect its slide masters, layouts, placeholders, theme fonts, theme colors, page size, and existing notes before adding or modifying slides. Create slides with the matching layout and fill its placeholders where possible. Do not rebuild a blank deck with a similar color palette unless no template is supplied, and state that fallback in the result.
6. Never hide failure. If a required source, layout, font, converter, or output cannot be used, continue with the best valid partial artifact and report the exact limitation, affected pages, and recovery suggestion.
7. Do not claim an improvement over the baseline unless the case or runtime supplies a measured comparison. The deck itself and the local validation observations are evidence. They are not a benchmark score.

## Required execution sequence

### 1. Read the contract and inventory the case

Use a short Python or shell inspection command to print the keys and required fields of `/input/case.json` without dumping large binary files. Read the complete `task.md`. Inspect the case's `output_contract`, fixed slide count, audience, speaking time, template constraints, allowed output paths, and any required field names. Preserve all required fields in the final result.

Build an inventory with at least these columns in `/app/work/input_inventory.json`:

- relative path
- detected type and size
- source role such as paper, template, starting deck, figure, table, font, or instruction
- readable status
- extraction method and version when available
- notes about ambiguity or missing content

Read PDFs through the available PDF text tool or a local equivalent. Read the actual pages that contain figures, tables, captions, methods, results, and limitations. If a PDF has no text layer, use the available renderer and OCR tool, then mark OCR-derived strings as lower confidence. Inspect office documents and images with their available viewers or renderers. Do not rely on a pre-extracted answer layer when the contract says the original file is authoritative.

### 2. Establish a source ledger and narrative plan

Create `/app/work/source_ledger.json`. Each source entry should contain the file path, page or slide number, section, figure or table label if applicable, a short faithful description, and a confidence value of `high`, `medium`, or `low`. Keep exact numeric values and units in the ledger.

Create `/app/work/slide_plan.json` before editing. The plan must fit the fixed slide count and audience specified by the case. For each slide record:

- slide number and purpose
- one sentence page-level claim
- source references from the ledger
- proposed layout name
- visual or table to use
- speaking note
- uncertainty and validation checks

Prefer a compact scientific story. A typical sequence is title and question, context or gap, method, data or study design, main result, secondary result, limitations, and conclusion. Change the sequence when the supplied task or fixed slide count requires it. Do not add filler slides just to increase page count.

### 3. Inspect the template and choose an editing path

Before modifying a deck, inspect its page size, masters, layouts, placeholders, theme fonts, theme colors, footer rules, and existing slides. Save this as `/app/work/template_manifest.json`. Keep the original template unchanged in `/app/work/original_inputs/` when possible.

Use this decision order.

- If a starting deck is supplied, open it and adapt it in place while retaining its master and layout relationships.
- Else if a template deck is supplied, open it and add slides through its existing layouts.
- Else if only a theme or style specification is supplied, create a deck with the documented style and record the fallback.
- If a required layout is missing, choose the closest existing layout, record the mismatch, and avoid pretending that inheritance occurred.

Use an office automation tool or a slide library that is present in `resources.yaml`. A `python-pptx` path is acceptable for ordinary text and image placement. It is not a reason to discard masters or theme information. If a library cannot preserve a feature, keep the original feature and document the limitation. Do not use a screenshot of a page as the only slide content.

### 4. Apply layout, typography, and figures

For every slide, use the chosen layout and its placeholders first. Apply a consistent hierarchy derived from the template rather than an arbitrary global style. Keep body text readable at the supplied page size. Do not solve overflow by shrinking text below a legible size. If a title or paragraph is too long, shorten it faithfully, split the content, or change the layout. Record the change in `/app/work/change_log.json`.

For figures and charts:

- use the original figure when it is the most faithful representation
- preserve aspect ratio and crop only with a recorded crop box
- keep axes, legends, units, and labels readable
- never stretch an image to fill a placeholder
- assign stable figure identifiers such as `Fig. 1` and use the same identifier in the text and caption
- do not redraw a chart from approximate values
- if a chart is redrawn from an actual table, put the source table location and the transformation in the ledger

For tables, keep the exact values and units. Prefer an editable table for small tables. For large or complex tables, use a faithful image with a readable crop and an explicit source reference. Keep captions and citations close to the visual. Use speaker notes for the talk track when the chosen tool supports notes. If notes cannot be written safely, create `/app/output/speaker_notes.md` and identify that limitation in `result.json`.

### 5. Produce the editable artifact and provenance files

Work under `/app/work`. Place final runtime artifacts under `/app/output`.

At minimum, create:

- an editable presentation such as `/app/output/presentation.pptx`
- a rendered PDF such as `/app/output/presentation.pdf` when a converter is available
- rendered page previews such as `/app/output/previews/slide-001.png` when a renderer is available
- `/app/output/result.json` following the exact `output_contract` in the case
- `/app/output/evidence_map.json` with one entry per page
- `/app/output/source_ledger.json` or a copy of the work ledger
- `/app/output/change_log.json`
- `/app/output/validation.json`
- `/app/output/speaker_notes.md` when notes are separate or unsupported by the deck tool

The evidence map must include the slide number, claim, source file, page or section, figure or table identifier, and a short note about any transformation. It must distinguish `direct`, `derived`, and `uncertain` content. Do not call unverified content direct evidence.

The change log should state the input hash or stable file identity when available, template and tool versions, slide-level edits, font substitutions, figure crops, and any recovery after an error. It should not contain credentials or secret tokens.

### 6. Render and validate before finalizing

Convert the deck to PDF with the provided office renderer or an installed equivalent. Render representative pages and, when feasible, every page to PNG. Inspect the first page, a text-dense page, every figure page, and the conclusion. If a page preview shows clipping, overlap, missing glyphs, a distorted figure, a missing footer, a wrong page number, or a font substitution, repair the source deck and render again.

Run structural checks over the actual files. At minimum verify:

- the PPTX opens as a ZIP and has a nonzero slide count
- the slide count matches the contract or the deviation is reported
- every planned slide exists and has a page-level claim
- all figures and tables referenced by a slide exist and are readable
- all nontrivial claims have a source ledger entry
- the deck retains editable text objects and is not only page-sized images
- slide dimensions, master/layout references, footer and page numbering are consistent
- no text box extends outside the slide bounds according to the slide geometry
- no required placeholder remains empty unless the case allows it
- the PDF exists and its page count matches the deck when conversion succeeded
- preview files exist for the pages claimed as inspected
- `result.json` is valid JSON and contains every field required by `output_contract`

Use actual tool output for these checks. If a check cannot be performed, record `not_checked` with a reason. Never turn a missing check into `passed`.

### 7. Write the structured result

Read the output contract one more time immediately before writing `result.json`. Preserve all original contract fields and their expected types. Add the case identifier when required by the contract. Include honest fields for status, sources, uncertainty, and change records when the contract permits them. A recommended shape, which must be adapted to the actual contract, is:

```json
{
  "case_id": "<from case.json>",
  "status": "ok",
  "presentation": "presentation.pptx",
  "rendered_pdf": "presentation.pdf",
  "previews": "previews/",
  "evidence_map": "evidence_map.json",
  "sources": [{"path": "...", "location": "...", "confidence": "high"}],
  "uncertainty": [],
  "changes": [{"slide": 1, "change": "...", "reason": "..."}],
  "validation": "validation.json"
}
```

The example is a schema illustration only. Do not copy its placeholder values into a real result. Use `status: "partial"` if a required artifact or verification step is unavailable. Use `status: "error"` only when no usable artifact can be produced. Keep factual statements separate from interpretation and label derived claims.

## Recovery procedures

- Missing template. Continue with a documented fallback theme only if the case permits it. Set the result to `partial` when template fidelity is a required criterion.
- Missing or unreadable paper. Do not invent a narrative. Produce a minimal status artifact that names the missing source and stops content generation.
- Missing figure source. Keep the citation and placeholder only if the case permits placeholders. Otherwise mark the affected slide incomplete.
- Missing font. Use the closest available font only after checking the deck's fallback behavior. Record the requested and substituted fonts and inspect the rendered result.
- Overflow or overlap. Shorten faithfully, split the content, use a suitable existing layout, or reduce nonessential decorations. Do not reduce text to an unreadable size.
- Export failure. Preserve the editable deck, retry with the documented renderer, and report the failed conversion and its consequence. Do not claim PDF equivalence without a successful render check.
- Corrupt or non-editable output. Reopen the saved deck from a fresh process. If it cannot be reopened, keep the last valid artifact and mark the run partial.

## Minimal invocation example

The following is an example of an invocation pattern, not a fixed case answer. The actual file names and output fields come from the runtime case.

```text
Input
  /input/case.json
  /input/task.md
  /input/template.pptx
  /input/paper.pdf

Procedure
  inspect case and resources
  extract source ledger and slide plan
  load template.pptx and populate existing layouts
  save /app/output/presentation.pptx
  render /app/output/presentation.pdf and selected PNG previews
  write evidence_map.json, change_log.json, validation.json, and result.json

Example result status
  ok when the editable deck, render, evidence map, and required checks all pass
  partial when a required tool or source prevents a verified render or template match
```

## Final self-check

Before returning, list the exact output files and their sizes. Reopen the deck and result JSON from a clean process. Confirm that no file contains credentials, API keys, or hidden precomputed answers. Return a concise summary of the artifact paths, checked conditions, unresolved uncertainty, and any recovery needed by a human reviewer.
\n