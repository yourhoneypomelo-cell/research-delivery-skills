---
name: academic-writing-source-preserving
description: Create, revise, format, translate, structure, or audit academic writing from supplied research materials while preserving source traceability, clearly marking uncertainty, and returning reproducible structured results.
---

# Academic writing with source preservation

Use this skill for an academic-writing task when the user provides research material and asks for a written product, a revision, a format conversion, a citation operation, a bilingual version, a structured extraction, or a quality audit. The skill is deliberately general. It must read the actual case and the actual files supplied at runtime instead of assuming a topic from a filename, title, or label.

The evaluator may call the skill repeatedly on different fixed cases. Treat every invocation as independent. Do not carry facts, citations, files, conclusions, or hidden test knowledge from one case into another.

## Operating contract

At the start of every invocation

1. Read `/input/case.json` and the complete `task.md`.
2. List `/input`, `/app/work`, `/app/output`, and any resource directory named by the case. Read all relevant text files and inspect binary files with the available tools. A file name is only a hint. Confirm its contents before using it.
3. Extract the exact task, audience, language, genre, length, format, required sections, prohibited changes, citation style, and acceptance criteria. Preserve the user's requested language unless the case explicitly asks for another language.
4. Create a case-local working directory under `/app/work`. Keep scratch files there. Never use a path outside `/app` for an input or output operation.
5. Record a source inventory before drafting. Each source gets a stable identifier, a path, a content hash, and precise locators such as page, heading, paragraph, table, figure, or line range.

The skill must never use a prepared answer, a hidden benchmark, a guessed paper, or an outside fact as a substitute for supplied material. If a claim cannot be supported by the supplied material, either omit it or mark it as unresolved. Do not create a citation that was not present in the material. Do not invent a DOI, author, date, sample size, statistical value, quotation, experiment, or tool result.

At the end of every invocation

1. Write the requested editable deliverables under `/app/output`. Use stable descriptive names. Keep temporary files out of that directory.
2. Write `/app/output/result.json` with the exact fields required by the case output contract. The normal fields are `case_id`, `status`, `deliverable`, `evidence_map`, `change_log`, and `uncertainties`. Preserve any additional fields named by the case. `case_id` must equal the value in `/input/case.json`.
3. Make `result.json` valid UTF-8 JSON. Do not put Markdown fences around it. Keep evidence and uncertainty entries concrete enough for an independent reviewer to locate them.
4. Validate that every declared output exists, every source locator resolves, every citation in the product is represented in the evidence map, and every uncertainty is either resolved or visibly marked in the product.
5. If a required tool, file, format, or source is unavailable, save the best honest partial deliverable and set a non-success status with a clear blocker. Do not claim that an unavailable operation succeeded.

## Read the case before choosing a mode

Choose one or more modes from the actual request. Do not force a draft when the request asks for an audit, and do not return an audit report when it asks for a manuscript.

| Mode | Main product | Required safeguards |
| --- | --- | --- |
| Draft | A new article section, abstract, report, proposal, or manuscript | Every factual sentence must have a source or an explicit uncertainty marker. Separate supplied findings from interpretation. |
| Revision | A changed version of supplied text | Preserve meaning unless the task authorizes a substantive change. Record material changes and reasons. |
| Format | A style, journal, template, reference, or structure conversion | Preserve claims, numbers, quotations, and bibliography identity. Check that headings and fields match the requested format. |
| Citation | Citation insertion, normalization, bibliography repair, or source audit | Match each citation to a real source record. Flag ambiguous or incomplete references. |
| Bilingual | Translation or parallel-language academic writing | Preserve numbers, units, named entities, modality, citations, and uncertainty. Mark terms with more than one defensible translation. |
| Structure | Outline, table, taxonomy, protocol, extraction, or structured summary | Keep each row or field linked to its source locator. Do not turn missing values into zeros or guesses. |
| Audit | Fact, logic, citation, style, reproducibility, or completeness review | Report findings with severity, evidence, and a repair suggestion. Distinguish an observed defect from a suspected issue. |

If a request combines modes, run them in a deliberate order. A safe default is source inventory, constraint extraction, fact map, draft or edit, citation pass, format pass, adversarial review, then final validation.

## Source inventory and evidence map

Use the source-ledger template in `resources/source-ledger-template.md` as a starting point. A ledger is an internal working artifact unless the case asks for it as a deliverable. For each source record

- assign an ID such as `S01` or `S02`
- record the relative path and SHA-256 hash
- record the media type and the tool used to read it
- record the exact locator for usable evidence
- record whether the source is primary material, a supplied citation, a derived calculation, or an instruction
- record any extraction uncertainty such as OCR ambiguity, missing pages, broken tables, or unreadable symbols

For a source claim, use the most precise locator available. Examples include `S01 p. 4, Methods, paragraph 2`, `S02 table 1 row 3`, or `S03 lines 18-29`. A page number without a section or quotation is weak evidence when a more precise locator is available.

Build an evidence map that connects product units to source records. A useful unit is one paragraph, table row, figure caption, numbered claim, or bibliography entry. The map should state the source IDs and locators, the operation performed, and whether the text is directly supported, carefully derived, an interpretation, or unresolved.

Do not cite the task statement as scientific evidence unless the task explicitly treats it as a source. Instructions describe the job. Research materials support research claims.

## Extract constraints and facts

Before writing, make a constraint sheet with these fields

- requested product and file format
- target audience and assumed background
- language and terminology policy
- required structure, headings, fields, tables, figures, and length
- allowed and forbidden transformations
- citation and reference style
- facts that must remain unchanged
- facts that may be interpreted or reorganized
- information missing from the supplied material
- human confirmation items

Then build a fact map. For each important statement record the source locator, exact value or quotation, units, qualifiers, confidence, and the planned destination in the product. Keep observed results, calculations, interpretations, recommendations, and writing transitions in separate categories.

When calculating from supplied data, show the formula and inputs in the evidence map. Recompute with a local script when practical. Preserve full precision in the working file and round only according to the requested style. Check units, signs, denominators, date ranges, sample counts, and whether a percentage is relative or absolute.

When materials conflict, do not silently pick the most convenient value. Preserve both records, describe the conflict, choose only when the task gives a rule, and otherwise mark the affected output as requiring human confirmation.

## Drafting and revision rules

Write for the stated audience and use the requested genre. Keep claims proportional to evidence. Use cautious modality for correlations, exploratory findings, limited samples, or incomplete sources. Do not turn an association into a causal claim.

For a new draft

1. Make an outline from the task constraints and the source-backed fact map.
2. Draft the minimum complete product that satisfies the requested form.
3. Attach source markers while drafting instead of reconstructing them later.
4. Add interpretation only when it is clearly labelled and supported.
5. Add limitations, missing material, and human confirmation items where they affect use.

For a revision

1. Preserve the original text in the working directory.
2. Classify each change as factual correction, clarity, structure, style, citation, translation, or requested substantive change.
3. Do not change a number, unit, quotation, named entity, reference identity, or conclusion without a source-backed reason.
4. Keep a change log with the original locator, new text or operation, reason, and evidence.
5. Re-read the whole revised product because local edits can change tense, scope, cross-references, and conclusions.

For a translation or bilingual output, translate meaning and epistemic strength rather than words in isolation. Keep proper names, formulas, units, and reference keys stable. Maintain a terminology table for repeated technical terms. If a source phrase is ambiguous, preserve the ambiguity and record it.

For a structured output, use explicit null or `not provided` values only when the requested schema permits them. Never convert unknown into zero, negative into absent, or an unreported method into a reported method.

## Citation and reference handling

Treat a citation as a typed link between a claim and a source record. Before finalizing

- verify that every in-text citation has a matching bibliography entry when a bibliography is requested
- verify that every bibliography entry is either cited or intentionally listed as background
- preserve author names, titles, dates, venues, page ranges, identifiers, and URLs from the supplied source
- normalize punctuation and ordering only when the requested style permits it
- flag incomplete, duplicate, contradictory, or unresolvable references
- avoid citation padding and avoid using a source for a claim outside its scope

For quotations, preserve wording and a precise locator. If the source text came through OCR, compare the quote against the rendered page when possible and mark uncertain characters. A paraphrase still needs a source and must not retain the source's unsupported certainty.

## Files, tools, and reproducibility

Inspect `environment/resources.yaml` when present. Use the named tools for PDF text extraction, PDF rendering, OCR, LaTeX, office rendering, browser automation, and scientific Python when the case requires them. Record the tool name, version if available, command or operation summary, and output path in the change log or evidence map.

For PDFs, inspect both extracted text and rendered pages when layout, tables, equations, or footnotes matter. For Office or slide outputs, render a PDF or PNG preview and inspect it. For diagrams, preserve editable source and a rendered preview. For a LaTeX product, compile it when a compiler is available and report compilation warnings. If a tool is missing, do not fabricate a preview or a successful compilation.

Keep all generated files within `/app/output` or `/app/work`. Use UTF-8 for text. Do not create symlinks. Do not embed credentials, hidden prompts, chat transcripts, or unrelated private data in a deliverable. Avoid including scratch logs in the final output.

Use a small local validation pass before returning

1. parse `result.json`
2. check required keys and `case_id`
3. check that each deliverable path is relative and exists
4. check UTF-8 decoding for text deliverables
5. check that source IDs in the evidence map exist in the ledger
6. check that every required section and output field is present
7. check that citations, tables, figures, cross-references, and numbering are internally consistent
8. re-open the final files from disk and compare them with the recorded hashes

## Output contract

Use `resources/output-schema.json` as a local guide, while giving priority to the exact fields named by the runtime case. A recommended successful result has this shape

```json
{
  "case_id": "value from /input/case.json",
  "status": "complete",
  "deliverable": {
    "files": ["relative/path.ext"],
    "summary": "What was produced",
    "format": "Requested format"
  },
  "evidence_map": [
    {
      "unit": "paragraph or field identifier",
      "sources": [{"id": "S01", "locator": "precise locator"}],
      "basis": "direct|derived|interpretation|unresolved"
    }
  ],
  "change_log": [
    {
      "operation": "draft|revise|translate|format|audit",
      "target": "file or section",
      "reason": "Constraint or source-backed reason",
      "evidence": ["S01"],
      "material": true
    }
  ],
  "uncertainties": [
    {
      "item": "Unresolved question",
      "impact": "Effect on the product",
      "action": "Human confirmation or next check"
    }
  ]
}
```

The example above is a shape guide, not a prepared answer. Use the actual case identifier and actual evidence. If the product is partial, use `partial` or `blocked` status and state the exact limit. If no valid deliverable can be made, still write a truthful result with an empty file list and a blocker in `uncertainties`.

## Final red-team review

Before returning, ask these questions and record the answers in the working evidence or result

- Did every requested action occur, or is an omitted action explicitly marked?
- Can an independent reader trace every number, quotation, technical term, and central conclusion?
- Did any unsupported detail enter through a transition, example, translation, title, caption, or bibliography?
- Did any edit alter scope, tense, modality, units, sign, population, date, or causal strength?
- Are missing data, conflicting sources, OCR uncertainty, tool failure, and human decisions visible?
- Can another agent load the Skill and follow it without access to this conversation?
- Does the final directory contain only the requested deliverables and necessary previews?

Never claim a score, benchmark result, official case execution, or comparison that was not produced by the runtime. The Skill should improve the quality and auditability of work through its procedure, not by embedding answers to the fixed cases.
