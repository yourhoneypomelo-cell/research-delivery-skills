# Tracked academic revision checklist

## Intake

- [ ] Read `case.json` and `task.md` through the final line
- [ ] Inventory every supplied file with size, MIME type, and SHA-256
- [ ] Identify the manuscript, working chapters, source material, workorder, templates, figures, references, and fonts
- [ ] Record unavailable parsers, renderers, citation libraries, and fonts

## Evidence and anchors

- [ ] Assign stable IDs to headings, paragraphs, figures, tables, equations, footnotes, and references
- [ ] Capture source locations and normalized text hashes
- [ ] Capture numeric, unit, symbol, and citation tokens before editing
- [ ] Map each changed claim to a source ID and exact location
- [ ] Mark unsupported or conflicting statements for human review

## Controlled editing

- [ ] Preserve the original native file and extracted editable text
- [ ] Plan each requested target before applying it
- [ ] Apply one anchored operation at a time
- [ ] Reject duplicate or missing anchors without guessing
- [ ] Keep formatting, structure, reference, and content edits distinct
- [ ] Record accepted and rejected operations with before, after, reason, source IDs, and review status

## Version and export

- [ ] Write immutable `v000-original` and `v001-revised`
- [ ] Roll back to the original hash and reapply the accepted operations
- [ ] Keep headings, captions, tables, equations, footnotes, references, and cross-references editable
- [ ] Render a PDF or PNG when a real renderer is available
- [ ] Otherwise provide an HTML preview and mark the missing render check

## Validation

- [ ] Result paths are relative to `/app/output`
- [ ] Every listed artifact exists and its hash matches
- [ ] Structural counts and numeric or citation tokens are reconciled
- [ ] Every unresolved issue appears in `uncertainty` or `human_confirmation`
- [ ] A clean repeat of the documented workflow was attempted
- [ ] `tools/validate_result.py` passes
