# Acceptance checklist

Use this checklist after drafting and before setting `status` in `result.json`.

- [ ] The target artifact is complete and editable, with the requested audience, genre, language, and length.
- [ ] Every important result, comparison baseline, sample descriptor, unit, citation, figure, and table has a source ID.
- [ ] The terminology table has one canonical form for each repeated concept and expands abbreviations when needed.
- [ ] No target claim is stronger than its source claim. Limitations and uncertainty remain visible.
- [ ] Every material paragraph has a source mapping and a recorded operation.
- [ ] Omitted or compressed evidence has a reason. Conflicts and missing material have human-confirmation items.
- [ ] `evidence_map.json`, `change_log.md`, and `result.json` use relative paths and agree with the delivered files.
- [ ] `tools/validate_result.py` passes on the live `/input/case.json` and `/app/output`.
- [ ] Any visual, conversion, or renderer check that could not run is marked `not_run` or `needs_review`.
