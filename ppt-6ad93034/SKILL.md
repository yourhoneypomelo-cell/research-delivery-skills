---
name: academic-evidence-slides
description: Build an editable, template-preserving academic presentation from the files supplied at runtime. Preserve page-level evidence, speaker notes, rendering checks, version history, and honest uncertainty.
---

# Academic Evidence Slides

This Skill turns the actual runtime case into an editable academic presentation. It is a
workflow and a set of checks. It is not a prewritten answer to any paper or benchmark case.
Read the supplied files before making any scientific claim.

## When to use it

Use this Skill when the input asks for an academic slide deck, a revision of an existing deck,
a template-constrained presentation, a figure or table insertion, or a reproducible slide
iteration. It is suitable for review talks, group meetings, proposals, defenses, and conference
presentations. It is not a literature-review service, a scientific plotting package, or a PPT
application replacement.

## Runtime contract

At the start of every run, inspect the real files under `/input` and the available resources.
The common files are

- `/input/case.json`
- `/input/material.json` or the material files named by `case.json`
- `/input/artifacts/slide-workorder.json`
- `/input/environment/resources.yaml` when present
- a target template and, when adaptation is requested, an existing starting deck

The exact names and paths in the case take precedence over this list. Search the input tree
instead of relying on labels in a prompt. A PDF must be read with the provided PDF text tool,
and scanned pages must be sent through the OCR tool before using their contents. Figures and
tables must be opened or rendered from the actual source. Do not invent facts from a topic label,
an example file, a filename, or a missing figure.

The evaluator supplies the formal cases. Do not create hidden tests, whiteboards, fake papers,
fake figures, or precomputed formal answers. Do not claim a benchmark score. The runtime records
the model, source versions, native traces, budget, and service failures.

## Output contract

Work in `/app/work` and write final artifacts in `/app/output`. Keep each case isolated. The
minimum final tree for a successful case is

```text
/app/output/
  presentation.pptx
  presentation.pdf
  previews/slide-001.png ...
  result.json
  content_map.json
  source_index.json
  slide_plan.json
  change_log.jsonl
  run_log.txt
```

`presentation.pptx` must be a real editable Office presentation. `presentation.pdf` must be an
actual export of that deck. Preview images must be rendered from the final PDF or the final deck,
not screenshots of an editor. If the requested mode supplies a starting deck, preserve its
master, layouts, theme, page size, and existing editable objects unless the work order explicitly
allows a change. If a target template is supplied, inherit it rather than drawing a visually
similar replacement.

`result.json` must contain all fields listed by the runtime `output_contract`, including at least

```json
{
  "case_id": "the exact case_id from case.json",
  "status": "success | partial | failed",
  "editable_source": {"path": "presentation.pptx", "format": "pptx", "editable": true},
  "export_artifact": {"path": "presentation.pdf", "format": "pdf", "derived_from": "presentation.pptx"},
  "content_map": {"path": "content_map.json", "slide_count": 0},
  "compliance_checks": {},
  "exceptions": []
}
```

The root `case_id` must match the actual case. `status` must describe what really ran. A partial
or failed result must explain the missing input, failed tool, or unresolved limitation in
`exceptions` and must never be replaced by an optimistic success message.

## Required workflow

### 1. Inspect and freeze the input

1. Load `case.json` and record its `case_id`, requested mode, audience, duration, slide count,
   language, required sections, output fields, and any constraints on source preservation.
2. Read `material.json` and all material paths named by the case. Build a source inventory with
   stable source IDs, file hashes, page or section locations, figure and table numbers, captions,
   units, and extraction status.
3. Read `slide-workorder.json`. Treat its slide count, layout requirements, template path,
   starting-deck path, required notes, and output names as hard constraints.
4. Inspect `environment/resources.yaml` and use only installed or documented tools. Prefer the
   provided office renderer, PDF text and PDF render tools, OCR, font discovery, and scientific
   Python resources. If a tool is unavailable, record the failure instead of pretending it ran.
5. Create `/app/work/<case_id>/manifest.json` and `/app/work/<case_id>/source_index.json` before
   editing. Include hashes and a list of files actually read. Do not place credentials or hidden
   prompts in these records.

### 2. Build an evidence-backed slide plan

Create `slide_plan.json` before writing slides. Each planned page must have

- a stable slide ID and position
- one audience-facing claim in one sentence
- a narrative role such as question, gap, method, result, limitation, or takeaway
- the intended layout from the template
- the exact source IDs and locations for every factual statement, number, formula, figure, and
  table
- the visual treatment, including chart or figure identity and units
- speaker-note content and any uncertainty statement
- an acceptance check for readability and evidence correctness

Use one main claim per slide. Prefer a figure-first page for scientific evidence. Keep methods
to a small number of reproducible steps and move nuance into notes. Give limitations their own
place when they change interpretation. Do not create a slide solely to fill a requested count.
If the work order fixes the count, merge claims carefully while preserving the required roles.

### 3. Preserve the template and create editable content

Copy the target template or starting deck to a working path before editing it. Record the input
hash and the output hash. Edit text, tables, charts, and shapes as editable objects wherever the
format supports it. Do not flatten the deck into page images. Do not replace a supplied figure
with a placeholder, an invented curve, or a screenshot of a chart when the source figure is
available.

Use the supplied master and layouts. Keep the original page size, fonts, color roles, footer,
numbering, margins, and title hierarchy. A content change must not silently modify the master or
all other pages. For a new deck without a starting file, use a documented native presentation
library or the provided office tool and create an explicit theme with the same constraints.

For each slide

1. Put the planned claim in the title or title slot.
2. Use short, scannable body text. Keep equations and symbols exactly aligned with the source.
3. Insert the real source figure or a deterministic redraw from the source data. Preserve the
   original figure number, caption meaning, axes, units, and uncertainty markers.
4. Add a compact citation or source marker on the page and the full location in `content_map`.
5. Add speaker notes with the intended explanation, caveats, and the evidence IDs. Notes are
   part of the deliverable. If native notes cannot be written by the installed tool, create a
   clearly linked `speaker_notes.md`, mark the limitation in `exceptions`, and do not imply that
   the PPTX contains native notes.
6. Keep every text box inside its layout bounds. Never solve overflow by shrinking text below
   the work order minimum without recording the decision.

When the task requests a revision, make a new version in the case work directory. Record what
changed, why it changed, and how to restore the previous version. Keep the prior editable deck
untouched until the new version passes all checks.

### Optional bundled PPTX helper

When `python-pptx` and Pillow are available, the bundled `scripts/talk.py` provides a reproducible
native workflow. Read `references/talk.md` first. Use

```text
python3 scripts/talk.py inspect /path/to/real-template-or-starter.pptx --full
python3 scripts/talk.py build /app/work/<case_id>/talk.json /app/work/<case_id>/talk-v1 --render
```

The plan must be built from the actual case and source inventory. The helper preserves native
objects, records a design fingerprint, writes speaker notes, checks slide bounds and source
markers, and can attempt PDF and PNG rendering. Its audit is supporting evidence. Continue with
the source, content-map, output-contract, and visual checks in this Skill. If a dependency or
renderer is unavailable, follow the documented manual path and record the limitation.

### 4. Render and inspect

Export the final editable deck to PDF with the provided office renderer or the documented native
tool. Render every PDF page to PNG with the provided PDF render tool. Use font discovery when
font substitution is possible. Inspect all pages for

- slide count and order
- title and footer presence
- text overflow, clipping, overlap, and unreadable density
- missing glyphs or font substitution
- figure and table crop, aspect ratio, labels, units, and captions
- consistent master, color, and numbering
- notes and evidence markers

Do not rely on a successful export command alone. Record the renderer command, tool version,
input and output hashes, page dimensions, and the per-page inspection result in `compliance_checks`
and `run_log.txt`. If a page fails, fix the source deck and re-render. If it cannot be fixed,
return `partial` or `failed` with a precise exception.

### 5. Write the evidence records

`content_map.json` must have one entry per slide. Each entry should include `slide_id`, `position`,
`claim`, `source_refs`, `figures`, `tables`, `notes_present`, and `render_check`. `source_refs`
must point to the source inventory rather than to a paraphrase. A claim that cannot be mapped to
the supplied material must be labeled as an interpretation or uncertainty.

`change_log.jsonl` records ordered actions with a timestamp, actor or tool, input hash, output
hash, and a short reason. `run_log.txt` records commands, return codes, tool versions, and the
paths of produced artifacts. `result.json` links to these records and summarizes the checks.

Use this shape for `compliance_checks` where the exact work order permits

```json
{
  "case_files_read": true,
  "source_hashes_recorded": true,
  "requested_slide_count": 0,
  "actual_slide_count": 0,
  "slide_count_matches": true,
  "template_inherited": true,
  "editable_source_valid": true,
  "pdf_export_valid": true,
  "preview_count": 0,
  "content_map_complete": true,
  "all_claims_have_sources": true,
  "font_check": "passed | partial | unavailable",
  "render_check": "passed | partial | failed"
}
```

Replace zero values with measured values. Do not mark a check as passed without a corresponding
file or command result.

## Evidence and accuracy rules

- Use exact values, signs, units, labels, and uncertainty from the source. Do not round a value
  merely to make a slide look cleaner.
- Keep figure and table numbering consistent with the original material. If a figure is redrawn,
  preserve data provenance and state that it is a redraw.
- Separate source fact, derived calculation, interpretation, and open uncertainty in the notes
  and the source map.
- When source extraction is ambiguous, show the ambiguity and request or retain the original
  image rather than guessing.
- Never fabricate results, citations, file states, renderer output, or comparison scores.
- Do not include API keys, account credentials, hidden prompts, or private task traces in any
  output or log.

## Failure handling

Use `partial` when a valid editable deck and some evidence are available but a required check or
artifact is unavailable. Use `failed` when the required source or template is missing, the deck
cannot be opened or exported, or a factual claim cannot be grounded. In either case, keep the
records that were successfully produced, list the exact blockers in `exceptions`, and identify
the next safe action. Never replace a missing artifact with a text-only promise.

Common cases

- Missing or unreadable paper. Preserve a source error and do not invent a narrative.
- Scanned PDF. Run OCR, retain the OCR confidence or status, and mark uncertain text.
- Missing figure data. Use the original figure as an image only when permitted, and say that
  values were not re-extracted.
- Template slots are insufficient. Keep the template, merge only compatible content, and record
  the affected claims and the readability trade-off.
- Font unavailable. Try the documented fallback, inspect the render, and report substitution.
- Export failure. Keep the editable deck and logs, return `partial` or `failed`, and explain the
  renderer error.
- Requested slide count is impossible without destroying evidence. State the conflict and keep
  the smallest defensible deck rather than silently deleting provenance.

## Self-check before finishing

Run the bundled `tools/validate_outputs.py` against `/app/output` when it is available. Then
manually confirm the following

1. The result has the exact case ID and all required root fields.
2. The PPTX opens as a ZIP package with presentation XML and the measured slide count.
3. The PDF exists and was produced from the final PPTX.
4. There is one preview per page and no page was skipped.
5. Every slide has a claim, evidence references, notes or an explicit notes limitation.
6. The source deck or template was inherited when required.
7. The final output contains no fabricated data or credentials.

The final response to the runtime should be short and factual. Point to `result.json`, state the
status, summarize measured checks, and list every exception. Do not claim an official benchmark
result because the evaluator owns that comparison.
