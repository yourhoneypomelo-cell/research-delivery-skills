# Local validation checklist

Run this checklist after the product is written and before returning the result.

- [ ] The case identifier in `result.json` matches `/input/case.json`.
- [ ] Every requested deliverable is present under `/app/output`.
- [ ] Every declared path is relative and stays under `/app/output`.
- [ ] Text files decode as UTF-8 and contain no hidden credentials or unrelated transcripts.
- [ ] The requested language, audience, genre, structure, length, and format are satisfied.
- [ ] Every factual claim, number, quotation, figure, table, and central conclusion has a source locator or a visible uncertainty marker.
- [ ] Every citation has a real matching source record and the requested reference style.
- [ ] Source conflicts, missing material, OCR ambiguity, and tool failures are visible.
- [ ] Calculations have checked inputs, units, rounding, and a reproducible formula or script record.
- [ ] Editable Office, slide, diagram, or LaTeX outputs have a real preview when the task requires one.
- [ ] `evidence_map` covers the product units and uses source IDs present in the ledger.
- [ ] `change_log` records material edits and their reasons.
- [ ] `uncertainties` lists unresolved items with impact and next action.
- [ ] `result.json` parses as JSON and contains all runtime-required fields.
- [ ] The final files were reopened from disk after writing.

If any item fails, repair it or use `partial` or `blocked` status. Never mark an unverified item as complete.
