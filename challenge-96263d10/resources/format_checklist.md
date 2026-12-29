# Academic template adaptation checklist

Use one row per requirement. Keep the evidence location and the observed value together.

## Intake

- [ ] `case_id` read from `/input/case.json`
- [ ] Task instructions read to the final line
- [ ] All input files inventoried with size, MIME, and SHA-256
- [ ] Manuscript, target template, supplements, fonts, and auxiliary files identified
- [ ] Tool versions and missing capabilities recorded

## Template specification

- [ ] Template version and rule source recorded
- [ ] Page size, orientation, margins, columns, and section breaks measured
- [ ] Body font, language, size, line height, paragraph spacing, and indentation recorded
- [ ] Title, author, abstract, keywords, and required section styles mapped
- [ ] Heading levels, numbering, keep-with-next, and table-of-contents behavior mapped
- [ ] Figure/table caption style, position, numbering, and cross-reference behavior mapped
- [ ] Equation, footnote, endnote, comment, and tracked-change behavior checked
- [ ] Header, footer, page number, hyperlink, and field rules checked
- [ ] Reference style, field order, punctuation, DOI/URL handling, and language mixing checked
- [ ] Export format, editability, font embedding, and preview requirements recorded
- [ ] Conflicts and human decisions listed instead of guessed

## Content preservation

- [ ] Heading IDs and text hashes captured before editing
- [ ] Figure, table, equation, footnote, reference, comment, revision, field, and object counts captured
- [ ] In-text cross-references mapped to stable target IDs
- [ ] Numeric tokens, units, symbols, and citation keys captured
- [ ] Every content difference has a source and change record
- [ ] No source-only fact was added to the adapted manuscript

## Adaptation

- [ ] Semantic styles used instead of appearance-only edits
- [ ] Numbering definitions and cross-reference fields remain live
- [ ] Captions remain editable and linked to their targets
- [ ] References remain editable and source facts unchanged
- [ ] Equations, footnotes, comments, revisions, and embedded objects remain available or are explicitly reported
- [ ] Original input remains untouched and output is in a separate directory

## Validation

- [ ] Output opens with the intended editor/parser
- [ ] Required headings and section order match the specification
- [ ] Counts and text hashes have no unexplained loss
- [ ] All cross-references resolve and numbering is coherent
- [ ] Page geometry, styles, tables, captions, headers, footers, and page numbers pass measured checks
- [ ] First, middle, and last pages were rendered when possible
- [ ] Font substitution/embedding was actually inspected or marked unverified
- [ ] A clean repeat of the documented workflow was attempted
- [ ] `result.json` paths, hashes, source ledger, change ledger, checks, and uncertainty are complete

