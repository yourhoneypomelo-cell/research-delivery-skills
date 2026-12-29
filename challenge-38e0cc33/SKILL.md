---
name: scientific-figure-pipeline
description: Build source-bound, editable scientific figures from the actual case materials. Use for scientific overview, mechanism, process, schematic, and data-chart work. The skill inventories real inputs, preserves provenance, creates layered SVG sources and rendered previews, and returns an auditable result.json without fabricating missing data.
---

# Scientific figure pipeline

This skill is a reproducible workflow for turning the files in a case into a scientific figure or an edit of an existing figure. It is deliberately source-bound. Read the actual files supplied for the current case and never fill a gap from a topic label, memory, or a guessed value.

## When to use it

Use this skill when the request asks for a scientific schematic, mechanism diagram, workflow, overview figure, chart, or an edit of one of these. It also applies when the input is a paper, PDF, image, spreadsheet, CSV, JSON, slide, or an existing diagram that must be converted into an editable deliverable.

The current workorder is `scientific_overview`. A workorder can still contain several figure types. First classify the requested figure from the actual case and then choose the representation. Do not assume that every case is a biological diagram or that a filename describes its contents.

## Contract and locations

- Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` before drawing.
- Inspect every relevant file under `/input` and the paths named by `case.json`. Follow the supplied material paths, including files nested below the input directory. Do not use a hidden pre-extracted answer layer.
- Work only in `/app/work` while extracting, measuring, and iterating.
- Write final deliverables under `/app/output`. Keep intermediate probes out of that directory.
- The package must contain this `SKILL.md` and only the text resources or scripts it actually uses. It must not contain a prepared answer for any fixed case.
- Use the helper at `tools/figure_pipeline.py` when it is available. It uses only the Python standard library and is a convenience for inventory, SVG construction, and validation. It does not replace scientific judgment.

## Required execution protocol

### 1. Inventory before interpretation

Create `/app/work/input_manifest.json` with:

- `case_id`, the exact value from `case.json`;
- an inventory of every input file used, with relative path, byte size, SHA-256, media type, and a short purpose;
- the source version or page/row/column location when the material provides one;
- `missing_inputs`, `unsupported_inputs`, and `assumptions`, all explicit and initially empty when appropriate.

Read structured data with its native parser. For PDF, inspect the actual PDF pages with the supplied PDF text/render tools and use OCR only when the rendered page is genuinely image-only. For images, inspect dimensions and use the supplied image or browser tools where available. For Office files, render or parse the actual file. Never infer a number from a chart appearance when the source data is available.

Before making a visual decision, write a short extraction record in `/app/work/extraction.md` containing the entities, relationships, quantities, units, labels, required layout, and unresolved questions. Each factual bullet must have a source locator such as `path#page=3`, `path#row=12`, or `path#json=/table/0/2`.

### 2. Select the figure contract

Choose one primary type from `overview`, `mechanism`, `process`, `schematic`, `chart`, or `edit`. Record the choice and why in the extraction record. Then create a figure plan with:

- a list of semantic elements and stable IDs such as `entity_cell_01`, `arrow_signal_01`, or `series_measurement_01`;
- the relation or data mapping represented by each element;
- the exact source locator and source version for each key element;
- the visual encoding, units, scale, and legend entry;
- the required output format, canvas size, resolution, fonts, and color constraints;
- an explicit distinction between source facts, derived values, and visual annotations.

For charts, preserve the original rows and units, state the aggregation or transformation, and keep the raw values in a provenance table. For mechanisms and schematics, make arrow direction, causality, containment, and uncertainty visible. A decorative arrow must never imply a scientific relationship that the source does not state.

### 3. Produce an editable source first

Use layered SVG as the default editable source. SVG is text, inspectable, and portable. The root must have a valid `width`, `height`, and `viewBox`. Put elements into semantic groups with IDs and labels. Keep text as text, lines and shapes as vectors, and chart data in a `<metadata>` block or a sidecar provenance file. Avoid a single flattened screenshot.

Recommended groups are:

```text
<g id="background">
<g id="data-layer">
<g id="relationships">
<g id="labels">
<g id="legend">
<g id="annotations">
```

Use a consistent font stack with a documented fallback. Define colors once in `<style>` or CSS classes. Keep a safe margin around the drawing and use a viewBox that includes all labels. Add a compact legend and units where a reader needs them. If an existing source is edited, preserve its original file in `/app/work`, record the edit operations, and create a new editable source rather than silently overwriting the original.

The SVG metadata should include a JSON object with `case_id`, `figure_type`, `source_files`, `element_sources`, `data_mapping`, `transformations`, `created_at` if known, and `human_or_agent_checks`. Do not put secrets, hidden prompts, or made-up citations into metadata.

### 4. Render and inspect real exports

Render at least a PDF and a PNG preview when the available tools support them. Prefer the supplied renderer or a documented local tool such as Inkscape, CairoSVG, or ImageMagick. If a renderer is unavailable, keep the SVG and report the exact limitation in `result.json`; do not claim a render check passed.

Inspect the rendered preview, not only the source. Check:

1. every requested entity, relationship, data series, axis, legend, and annotation is present;
2. arrows and connectors do not cross labels or point in the wrong direction;
3. text is readable at the target size, with no clipping or overlap;
4. numeric values and units match the extracted source data;
5. colors are distinguishable in grayscale and have sufficient contrast;
6. the export opens successfully, has the intended dimensions and resolution, and contains no accidental debug text;
7. the source can be reopened and edited without depending on a private file or a hidden manual step.

Save the checks as `/app/work/validation.json` with one record per check, `status` set to `pass`, `fail`, or `not_run`, the method used, and evidence paths. A failed or unavailable check is honest partial status, not a reason to invent a pass.

### 5. Write the structured result

Read `case.json` and preserve every field required by its `output_contract`. Do not replace an existing required field with a different name. Add or populate the following fields when compatible with that contract:

```json
{
  "case_id": "exact value from case.json",
  "status": "complete | partial | failed",
  "primary_result": {
    "figure_type": "overview | mechanism | process | schematic | chart | edit",
    "source_file": "relative path to editable source",
    "exports": [{"path": "relative path", "format": "svg|pdf|png", "checks": ["..."]}]
  },
  "evidence": [{"claim": "...", "source": "relative path#locator", "artifact": "relative path"}],
  "sources": [{"path": "...", "sha256": "...", "version": "...", "used_for": "..."}],
  "data_mapping": [{"element_id": "...", "source_locator": "...", "value_or_relation": "...", "unit": "..."}],
  "uncertainty": ["..."],
  "change_log": [{"action": "...", "reason": "...", "source": "..."}],
  "validation": {"status": "pass | partial | fail", "report": "relative path"}
}
```

Write `/app/output/result.json` as UTF-8 JSON. Put the editable SVG and its sidecar provenance under `/app/output/source/`, previews under `/app/output/exports/`, and the manifest and validation report under `/app/output/evidence/`. Relative paths in `result.json` must point to files that really exist below `/app/output`. If there are several cases in one run, keep each case in a separate subdirectory and include the exact case ID in each result.

### 6. Self-check before finishing

Run the helper validator when possible:

```bash
python /skills/weekly-skill/tools/figure_pipeline.py validate \
  --source /app/output/source/figure.svg \
  --result /app/output/result.json
```

Also perform a final inventory of `/app/output`. Confirm that no prepared benchmark answer, hidden test, or unsupported claim was copied into the package. The final response to the caller should summarize the produced paths, factual limitations, and any `partial` or `not_run` checks.

## Failure handling

- Missing or unreadable material: preserve the exact path and error in `missing_inputs` or `unsupported_inputs`, make a partial deliverable if possible, and state what cannot be concluded.
- Ambiguous scientific relation: do not draw a definitive arrow. Mark it as uncertain, use a dashed or annotated relation, and cite the competing source passages.
- Missing chart values: do not estimate or digitize silently. Request the source data when interaction is possible, otherwise report the chart as partial.
- Unsupported export tool: retain the validated SVG, set the export check to `not_run`, and record the tool and error.
- Font substitution or layout overflow: choose a documented fallback, rerender, and record the change. Never claim that a font or color check passed without inspecting it.
- Runtime or permission error: save the manifest, extraction record, source if valid, and an honest `status: partial` result before stopping.

## Minimal invocation example

The following is an interface example only. It is not a test answer and must not be copied into a case result.

```text
Input: /input/case.json plus the files referenced by that case
Invoke: load this skill, inventory the files, build a source-bound SVG, render previews, and write /app/output/result.json
Example output: {"case_id":"example-case","status":"partial","primary_result":{"figure_type":"chart","source_file":"source/figure.svg","exports":[]},"uncertainty":["PNG renderer unavailable"],"validation":{"status":"partial","report":"evidence/validation.json"}}
```

## Boundaries

This skill does not manufacture scientific facts, replace missing primary material, promise a hidden benchmark score, or submit a ready-made answer for a fixed test. It improves the traceability and repeatability of actual figure work. Scientific interpretation remains an evidence-based judgment recorded in the result and provenance files.
