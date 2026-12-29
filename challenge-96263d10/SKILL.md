---
name: academic-template-adapter
description: "Adapt an academic manuscript to a supplied template while preserving editable content, provenance, cross-references, and an auditable record of changes. Use when a case asks for academic formatting, template conversion, structured rewriting, citation or figure consistency, or export validation."
---

# Academic Template Adapter

Use this Skill for a real case supplied at runtime. It is a workflow and a set of checks,
not a collection of prepared answers. Read the actual case files before making any claim about
the manuscript, template, scientific result, citation, font, or page layout.

## Runtime contract

- The original case is `/input/case.json` and the task instructions are `/input/task.md`.
- Materials and templates are under `/input` or the locations named by `case.json`.
- Work only in `/app/work`. Put final editable artifacts, previews, and `result.json` in
  `/app/output`.
- Keep a machine-readable result at `/app/output/result.json`. It must contain the original
  `case_id`, a status, the main artifact paths, the source ledger, changes, checks, uncertainty,
  and human-confirmation items.
- Do not submit a prewritten answer or invent a formal benchmark case. Produce the result from
  the files present in this run.
- Use the supplied Liberation Serif revision when the case requests the organizer template font.
  If a requested font is absent, report that limitation and keep the editable source intact.

## When to use this Skill

Trigger for requests involving a supplied journal, thesis, conference, school, or publisher
template; heading hierarchy and numbering; table or figure captions; cross-references; citation
style; document conversion; bilingual or structured academic writing; or export and fidelity
checks. If the case is purely scientific analysis without a formatting or provenance task,
do not silently change the scientific content.

## Operating principles

1. **Facts come from files.** Never infer a result from a filename, topic label, or prior case.
   Preserve the original wording, numbers, units, symbols, citations, tables, equations,
   footnotes, comments, tracked changes, fields, and embedded objects unless the task explicitly
   asks for a content edit.
2. **Explicit rules win.** Record the rule source and version for every format decision. Resolve
   conflicts in this order: direct case instruction, current target-template rule, supplied
   institutional supplement, then a clearly labeled conventional default. If two supplied rules
   conflict and no precedence is stated, do not guess. Mark the item for human confirmation.
3. **Edit semantically.** Prefer named styles, numbering definitions, fields, anchors, and real
   caption/reference links. Do not make a heading look right by only changing bold or font size.
   Do not rasterize an editable manuscript to hide conversion loss.
4. **Every important change is traceable.** Use stable IDs for headings, figures, tables,
   equations, footnotes, references, and claims. For each changed item record before/after,
   reason, exact source location, and whether the change was formatting-only or content-bearing.
5. **Validate before declaring success.** Compare inventories before and after, render when the
   tool exists, and distinguish a structural check from a visual check. A missing renderer,
   unreadable object, uncertain font embedding, or unresolved conflict is a reported limitation,
   not a pass.
6. **Be honest about partial work.** Use `partial`, `blocked`, or `needs_review` when the
   materials or tools cannot support a complete result. Never fabricate scores, page counts,
   successful conversion, or source citations.

## Procedure

### 1. Intake and immutable inventory

Read `/input/task.md` completely and parse `/input/case.json`. Derive `case_id` from the JSON,
not from a filename. List every input file recursively, recording relative path, byte size,
SHA-256, MIME or extension, and whether it is a source manuscript, target template, supplement,
font, image, or auxiliary data. Store the inventory in `/app/work/inventory.json`.

Read the original manuscript and template through an appropriate parser. Examples include PDF
text plus page rendering, DOCX package XML plus an office renderer, ODT XML, LaTeX source and
compiled PDF, PPTX XML and slide rendering, or plain text/Markdown. Use OCR only for pages that
have no usable text layer and record that fact. Do not treat a PDF text extraction as proof that
fonts, fields, comments, or reading order survived.

### 2. Build a template specification

Create `/app/work/format_spec.json` with one entry for each observable requirement:

```json
{
  "source": "relative/path/to/template.docx#styles.xml",
  "version": "visible version or null",
  "property": "body.font.size",
  "value": "10.5 pt",
  "scope": "body",
  "evidence": "page 1, paragraph 3 or XML path",
  "confidence": "measured|read|inferred",
  "conflict": null,
  "human_confirmation": false
}
```

At minimum inspect page size and margins, columns, body font and language, paragraph spacing and
line height, heading levels and numbering, title/author block, captions, tables, equations,
footnotes, headers/footers, page numbering, references, links and cross-references, required
sections, output format, and editability. Record both explicit rules and values measured from a
rendered sample. Keep the two separate when they differ.

### 3. Make a content and anchor map

Assign stable IDs without changing visible content. A useful form is `H1-01`, `FIG-02`,
`TAB-01`, `EQ-03`, `FN-04`, `REF-12`, and `CLAIM-07`. For each ID record the source file,
paragraph/page/XML location, short label, and a normalized text hash. Build a cross-reference map
from each in-text reference to its target. Count headings, figures, tables, equations, footnotes,
references, comments, tracked revisions, fields, and embedded objects before editing.

If the task requests rewriting, separate content edits from layout edits. For a content edit,
preserve the original sentence and cite its source location in the change ledger. Do not add
scientific claims, values, citations, or interpretations that are absent from the supplied
material.

### 4. Plan and apply the adaptation

Write a short plan in `/app/work/plan.json` before altering the manuscript. Map source styles to
target styles by semantic role, for example `Heading 1` to the template's level-1 style and a
real caption style to the target caption style. Define numbering, keep-with-next, page breaks,
widow/orphan behavior, caption position, reference punctuation and language rules explicitly.

Apply changes with the most faithful available tool. Keep the original source and create an
editable adapted file. Preserve section breaks, fields, anchors, comments, revisions, equations,
footnotes, and embedded objects whenever the file format permits. If a conversion tool cannot
preserve one of these, stop that conversion path, keep the source, and report the loss rather
than silently flattening it.

For figures and tables, keep captions as editable text with stable IDs and update only the
numbering/reference fields. For references, format the presentation fields without changing DOI,
title, author, year, or other source facts. For bilingual output, keep source and translated
segments paired and mark any translation that needs subject-matter review.

### 5. Maintain the provenance and change ledgers

Write a source ledger and a change ledger in `result.json` or separate UTF-8 JSON files under
`/app/output`. Each source entry has `source_id`, file, exact location, extracted text or hash,
and the role it supports. Each change entry has `change_id`, stable object ID, before, after,
kind (`formatting`, `structure`, `content`, `reference`, or `conversion`), reason, source IDs,
and review status. A formatting-only change must say so explicitly. If a material is missing or
conflicting, add an uncertainty entry with the affected IDs and the action needed.

### 6. Run independent checks

Run these checks on the editable artifact and, when relevant, the rendered PDF/PNG preview:

- **Structure**. Required files exist, the file opens, and the output is editable. Headings,
  figures, tables, equations, footnotes, references, comments, revisions, fields, and embedded
  objects have no unexplained count loss. Use IDs and hashes, not visual impressions alone.
- **Template compliance**. Compare every populated `format_spec` item with the resulting styles,
  page geometry, columns, captions, references, headers/footers, and numbering. Mark measured,
  read, inferred, skipped, or failed.
- **Cross-reference integrity**. Every in-text figure/table/equation/reference link resolves to
  an existing target, numbering is monotonic within its scope, and no target is orphaned.
- **Content fidelity**. Compare normalized text and numeric/unit tokens before and after. Explain
  every difference in the change ledger. Check equations and footnotes separately because plain
  text extraction often omits them.
- **Visual/export**. Open the editable output and render at least the first, a middle, and the
  last page when a renderer exists. Check page size, margins, clipping, overflow, blank pages,
  font substitution, page numbers, table breaks, caption placement, and a usable table of
  contents. If a requested font cannot be embedded, report the actual inspected state.
- **Reproducibility**. Re-run the adaptation or validation from a clean `/app/work` subdirectory
  using only documented inputs. Record tool versions, commands, and hashes. A manual click that
  cannot be reproduced is a limitation.

Keep a check record with `name`, `method`, `status`, `evidence`, and `limitations`. A check that
was not possible is `not_run`, never `passed`.

### 7. Write the runtime result

Create `/app/output/result.json` with this minimum shape. Preserve additional case-specific
fields from the input `output_contract` when they exist.

```json
{
  "case_id": "<from /input/case.json>",
  "status": "complete|partial|needs_review|blocked",
  "objective": "one sentence copied or paraphrased from the case",
  "artifacts": [
    {"path": "adapted/manuscript.docx", "kind": "editable", "sha256": "..."},
    {"path": "preview/manuscript.pdf", "kind": "preview", "sha256": "..."}
  ],
  "format_spec": {"source": "format_spec.json", "items": []},
  "sources": [],
  "changes": [],
  "checks": [],
  "uncertainty": [],
  "human_confirmation": [],
  "runtime": {"tool_versions": [], "commands": [], "input_hashes": {}}
}
```

Use paths relative to `/app/output`. Include an artifact only after it exists and its hash has
been measured. `status=complete` requires all required checks to pass or a case rule that
explicitly waives a check. Otherwise use `partial` or `needs_review` and explain the blocker.

### 8. Failure handling

- Missing or unreadable manuscript/template: keep a partial `result.json` with the exact missing
  path and do not fabricate a formatted file.
- Unknown template version or conflicting rules: list both rules, their evidence, and the exact
  human decision needed. Apply only unambiguous rules.
- Missing font or renderer: produce the best editable artifact supported by available tools,
  record the substitution or unverified property, and mark the visual check accordingly.
- Conversion loss or a count mismatch: preserve the original, retain the failed artifact only in
  `/app/work`, and set `status=needs_review` or `blocked` with a loss report.
- Unsupported annotation, field, revision, or embedded object: identify the affected IDs and do
  not claim full fidelity.

## Minimal call example (illustrative only)

The following is an interface example, not a formal test result. The caller supplies the actual
case files and runs the Skill in the documented working directory.

```text
Input: /input/case.json and /input/template.docx plus /input/manuscript.docx
Call: "Use academic-template-adapter. Read the case and task, inventory both documents, extract
the target specification, adapt the editable manuscript, render a preview, and write
/app/output/result.json with sources, changes, checks, and uncertainty."
Output: /app/output/result.json, an editable adapted manuscript, and a preview when supported.
```

## Included resources

- `resources/format_checklist.md` is the reusable inspection checklist.
- `resources/result_template.json` is a blank result shape and must be filled from the live case.
- `tools/validate_result.py` performs local structural validation of a generated result and never
  substitutes for content, visual, or scientific review.

