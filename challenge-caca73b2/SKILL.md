---
name: evidence-first-results-discussion
description: "Turn supplied scientific materials into an editable Results and Discussion deliverable with auditable numeric provenance, calibrated claims, source mapping, and explicit uncertainty. Use for research writing, figure or table readout, results rewriting, discussion drafting, citation alignment, bilingual or structured manuscript output, and any case where facts must remain traceable to the supplied files."
---

# Evidence-first Results and Discussion

This Skill is a live writing workflow. It reads the files present in the current case and produces a manuscript from those files. It never contains a prepared scientific answer, a hidden benchmark case, or invented measurements. The central rule is simple. Every number, comparison, citation, and explanation in the deliverable must be traceable to supplied material or clearly marked as a proposed interpretation.

## Runtime contract

- Read `/input/task.md` and `/input/case.json` completely before writing. The JSON `case_id` is authoritative.
- Recursively inventory `/input` and read the actual materials named by the case. A filename, topic label, abstract, or domain tag is not evidence for a value.
- Work only in `/app/work` while inspecting or transforming inputs. Put final editable artifacts and `/app/output/result.json` under `/app/output`.
- Preserve every field required by the case `output_contract`. Add the fields in the result schema below when the contract does not specify a shape. Use paths relative to `/app/output` in the result.
- Do not submit a prewritten answer, a formal test case, a score, or a claim that a check was run when it was not.
- Keep all generated text UTF-8. Do not rely on a personal file, an unrecorded manual step, or a network source unless the case explicitly supplies or permits it.
- If a source is missing, unreadable, contradictory, or too low resolution to support a claim, return a useful partial artifact and name the exact limitation. Never fill the gap by guessing.

## What this Skill adds

The workflow has four linked ledgers.

1. **Source ledger** records the exact file and location that supports each fact.
2. **Observation ledger** records values, units, error-bar meaning, panel or row identity, and extraction confidence before prose is written.
3. **Claim ledger** separates observation, comparison, interpretation, literature relation, and limitation. Each claim points to observation or source IDs.
4. **Change ledger** records edits, conversions, translations, and unresolved human decisions.

The prose is generated from those ledgers, and the final checks read the ledgers back against the prose. This makes a polished paragraph less important than a reproducible paragraph.

## Trigger and scope

Use this Skill when the request mentions a Results section, Discussion section, manuscript paragraph, figure or table description, scientific rewriting, evidence-based interpretation, citations, limitations, units, error bars, statistical significance, bilingual academic writing, or a structured writing output. It is suitable for a single figure, a table, a whole paper section, or a requested rewrite.

Use only the applicable parts. A purely editorial request may need the source and change ledgers but no new interpretation. A data-heavy request must complete the observation ledger before drafting. A citation-only request must not invent a literature comparison. If the requested output is not academic prose, preserve the requested format while retaining the same provenance fields.

## Intake and inventory

1. Read the task and parse its requested audience, language, genre, tense, section boundaries, citation style, word or length limit, formatting rules, and required files. Copy the relevant instructions into `/app/work/request_spec.json` with a source location.
2. Parse `case.json` and save `/app/work/case_snapshot.json`. Record the original `case_id`, `output_contract`, material paths, versions, and any explicit restrictions.
3. List every input file recursively. Record relative path, byte size, SHA-256, extension or MIME, and role such as manuscript, figure, table, supplement, statistics output, citation file, or instruction. Save `/app/work/inventory.json`.
4. Open each material with the most faithful available reader. Use PDF text extraction for text layers, a renderer for figures or page layout, a spreadsheet reader for tables, and OCR only for an image region with no usable text. Record the tool and version. A text extraction is not proof that a chart, equation, annotation, or reading order was preserved.
5. Keep an immutable copy or hash of each source. Never overwrite the supplied file.

If the input is only plain text, create a source entry for each paragraph or stable line range. If a figure is supplied without machine-readable data, inspect the actual image and record only values that can be read with the axis, unit, legend, and scale visible. If that is not possible, record `unreadable` and carry the uncertainty into the result.

## Observation ledger before prose

Create `/app/work/observations.json` as an array. Each entry should contain at least

```json
{
  "observation_id": "OBS-001",
  "source_ids": ["SRC-003"],
  "location": "figure 2, panel B, x=10 min, blue series",
  "kind": "value|direction|comparison|statistic|unit|error_bar|negative_result|design",
  "label": "response",
  "value": 1.23,
  "unit": "mg/L",
  "uncertainty": "mean +/- SD, n=4",
  "comparison": null,
  "extraction": "read_from_table|read_from_figure|quoted_text|calculated_from_supplied_values",
  "calculation": null,
  "confidence": "high|medium|low|unreadable",
  "notes": "Keep the displayed precision; do not add a p value."
}
```

Rules for observations

- Preserve displayed precision and the source's unit. Convert units only when requested or necessary for a comparison, and record both the original and converted values plus the conversion factor.
- Record the denominator, sample size, and whether an error bar is SD, SE, CI, range, or unspecified. An unlabeled error bar stays `unspecified`.
- For a multi-panel figure, include figure number, panel label, series, x value or category, and legend identity. Never merge panels that use different scales.
- Distinguish an observed difference from a tested difference. A visual separation without a supplied test is not a significance claim.
- If a value is calculated, store the formula, input observation IDs, rounding rule, and result. Do not silently recompute a statistic with a different method.
- Record negative and null findings. Absence of a reported effect is not evidence of absence unless the supplied design and analysis support that statement.
- If source values conflict, keep both observations, mark the conflict, and do not choose one without a stated rule or human confirmation.

For tables, record the exact row and column. For plots, use the nearest defensible readout and state that it was read from a figure. Do not report more digits than the visual resolution supports. When a graph has no numeric labels, describe direction or overlap rather than inventing coordinates.

## Claim ledger and evidence calibration

Create `/app/work/claims.json`. Each claim has a stable ID and explicit type.

```json
{
  "claim_id": "CLM-001",
  "section": "results|discussion|limitations",
  "text": "The treated group had a higher response than the control at 24 h.",
  "type": "observation|comparison|statistical|interpretation|literature_relation|limitation|method",
  "evidence_ids": ["OBS-004", "OBS-005"],
  "source_ids": ["SRC-002"],
  "support": "direct|calculated|contextual|hypothesis|unsupported",
  "strength": "descriptive|associated|predictive|causal",
  "qualifier": "difference was descriptive because no inferential test was supplied",
  "status": "supported|needs_review|withheld"
}
```

Use these language rules.

- Results states what the supplied material shows. Prefer verbs such as `was`, `increased`, `decreased`, `overlapped`, `was higher`, or `was not different in the supplied test`. Keep interpretation out unless the request explicitly combines sections.
- Discussion explains what the observations may mean. Every explanation must point to the study data, a supplied source, or a clearly labeled hypothesis. Use `may`, `could`, `is consistent with`, or `is compatible with` when the evidence is correlational or incomplete.
- Use causal verbs such as `caused`, `led to`, or `demonstrated that` only when the design and supplied analysis support causality. Otherwise replace them with association, prediction, or compatibility language and record the reason in the claim ledger.
- A p value, confidence interval, effect size, sample size, or test name must be copied from a supplied source or calculated by a documented formula from supplied values. Never infer significance from bar overlap or asterisks whose legend is missing.
- A literature citation may support context or a comparison, but it does not validate the current case's number. Link each literature claim to the exact supplied reference and state whether the current result is consistent, inconsistent, or not comparable.
- Limitations must be concrete. Name the affected sample, measurement, design, missing statistic, resolution, or generalizability boundary. Avoid a generic sentence such as `more research is needed` without an identified reason.
- When a claim cannot be supported, set `status` to `needs_review` or `withheld`. It is preferable to omit an unsupported sentence than to make a confident but untraceable statement.

Before drafting, run a claim gate. Every planned sentence must be either a directly supported observation, a transparent calculation, a supported discussion relation, or an explicitly marked hypothesis or limitation. Claims with no evidence IDs are blocked from the final manuscript.

## Drafting procedure

1. Draft a compact fact table from the observation ledger. Keep the order requested by the case, usually by research question, figure, or table.
2. Draft the Results section first. For each result unit, state the comparison or pattern, include only supported values and units, include the error-bar meaning and statistical status when available, and point to the figure, table, or output. Do not explain mechanism in the same sentence unless the case requires an integrated section.
3. Draft the Discussion section from the claim ledger. For each major result, connect it to a supplied mechanism or literature source, state agreement or disagreement, give only evidence-calibrated alternatives, and close with the boundary of the inference. A paragraph should make clear which sentence is data, which is interpretation, and which is limitation.
4. Add a short limitations subsection whenever material is incomplete, a source conflict remains, the figure is unreadable, the statistical test is absent, or the design cannot support the requested causal wording.
5. Preserve the requested language and style. For bilingual output, keep a stable pairing between source and translated paragraphs and record terminology choices in the change ledger. Do not translate numeric units, p-value notation, figure IDs, or reference identifiers into ambiguous forms.
6. If the task asks for a rewrite, preserve the original meaning and record the before/after text, source location, and reason. If it asks for generation, do not pretend that generated context came from the source.
7. Use stable anchors such as `FIG-1`, `TAB-2`, `STAT-3`, `REF-4`, and the claim IDs in an internal ledger. The visible manuscript may use the case's preferred citation and cross-reference style.

The primary editable artifact can be Markdown or plain text when no office format is requested. If the case requests DOCX, ODT, LaTeX, or another editable format, create that format with a real parser or documented conversion and retain the source Markdown as an audit aid. If a renderer is available, render a preview. Do not rasterize an editable manuscript to hide a conversion loss.

## Required structured result

Write `/app/output/result.json` after the first useful draft and refresh it after every major change. Preserve all original `output_contract` keys, then include at least

```json
{
  "case_id": "from /input/case.json",
  "status": "complete|partial|needs_review|blocked",
  "objective": "the requested writing task in one sentence",
  "artifacts": [
    {"path": "results_discussion.md", "kind": "editable", "sha256": "measured hash"}
  ],
  "sources": [
    {"source_id": "SRC-001", "path": "relative/input/path", "location": "page 2 or row 5", "role": "figure|table|text|reference", "hash": "sha256", "supports": ["OBS-001"]}
  ],
  "observations": {"path": "observations.json", "count": 0},
  "claims": {"path": "claims.json", "count": 0},
  "changes": [],
  "checks": [],
  "uncertainty": [],
  "human_confirmation": [],
  "runtime": {"tool_versions": [], "commands": [], "input_hashes": {}}
}
```

Use relative paths and measured SHA-256 hashes. Include `status=complete` only when the requested artifact exists, required source mappings resolve, and all relevant checks pass. Use `partial` for a usable result with a material gap and `needs_review` for an unresolved decision or conflict. `blocked` is reserved for missing or unreadable inputs that prevent the requested work.

The visible artifact should contain, when the task permits, a short provenance note and a `Source and evidence map` after the manuscript. If the requested format forbids such a note, keep the map in `result.json` and a separate editable `evidence_map.json`.

## Quality gates

Run the supplied validator in `tools/validate_result.py` after writing the result. Also perform the following independent checks and record each as `passed`, `failed`, or `not_run` with evidence and limitations.

- **Input coverage**. All supplied materials were inventoried and every relevant source was read or marked unreadable.
- **Numeric fidelity**. Every manuscript number has a source or calculation entry. Values, signs, units, precision, sample sizes, error-bar labels, and p-value or interval notation agree with the ledger.
- **Figure and table traceability**. Each figure, panel, table row, and statistical output mentioned in prose resolves to a source location.
- **Results/discussion separation**. Results contains observations and supported comparisons. Discussion contains interpretation with evidence IDs and calibrated strength. Unsupported causal language is absent or explicitly marked.
- **Citation integrity**. Each citation identifier resolves to a supplied reference. No reference was added from memory. A missing or unresolvable citation is reported.
- **Negative and boundary coverage**. Null, negative, inconsistent, or unreadable results and the relevant limitations are present when supplied.
- **Claim coverage**. Every major conclusion in the manuscript appears in the claim ledger and every supported claim has evidence IDs.
- **Format and editability**. The requested file exists, opens with the relevant parser, and remains editable. Any visual rendering or font limitation is reported.
- **Reproducibility**. Re-run the extraction or validator from a clean `/app/work/recheck` directory using only documented inputs and commands when tools allow it.

A check that cannot be run is `not_run`, never `passed`. If a validator reports a mismatch, fix the artifact or lower the status and state the exact mismatch.

## Failure and anomaly handling

- **Missing material**. Keep a partial manuscript with a clearly marked missing-source note, add the path to `uncertainty`, and do not invent content.
- **Unreadable chart or scan**. Describe only readable axes, labels, and direction. Mark exact values unavailable and request a higher-resolution figure or source table.
- **Unlabeled error bars**. Report them as error bars of unspecified meaning. Do not call them SD, SE, or CI.
- **Conflicting values**. Preserve both source locations, identify the conflict, and ask for a human decision unless the task supplies a precedence rule.
- **Missing statistics**. Say that inferential significance cannot be established from the supplied material. Do not infer it from visual appearance.
- **Unfindable citation**. Keep the citation as unresolved only if the source identifier is present in the material and mark it for confirmation. Never fabricate bibliographic details.
- **Unsupported causality**. Downgrade to association or hypothesis and record the downgrade in the change ledger.
- **Conversion loss**. Keep the editable source and failed conversion in `/app/work`, mark the output `needs_review`, and name the lost elements.
- **Tool failure**. Record the command, error, and fallback. A fallback that changes measurement fidelity is a limitation, not a silent success.

## Minimal call example

This is an interface example, not a test case or a prepared result.

```text
Input files: /input/task.md, /input/case.json, and the supplied manuscript, tables, figures, or references
Call: "Use evidence-first-results-discussion. Read the actual case, inventory every source, build observations and claim ledgers, write the requested editable Results and Discussion artifact, map every number and claim to evidence, run the quality gates, and write /app/output/result.json. Mark anything missing or unsupported instead of guessing."
Expected outputs: /app/output/result.json, an editable manuscript, and the evidence and claim ledgers when applicable.
```

## Included resources

- `resources/result_template.json` is a blank machine-readable result shape.
- `resources/observation_schema.json` and `resources/claim_schema.json` document the ledgers.
- `resources/quality_checklist.md` is a reusable pre-release checklist.
- `tools/validate_result.py` performs local structural validation and never substitutes for scientific or visual review.
