# Evidence-grounded writing checklist

Use this checklist after the actual case has been read. It is a review aid, not a test result.

## Intake

- [ ] `case_id` and the original `output_contract` were copied from `/input/case.json`.
- [ ] `/input/task.md` was read to its final line.
- [ ] Every input file was inventoried with size and SHA-256.
- [ ] Audience, genre, language, length, format, and explicit constraints are recorded.

## Evidence

- [ ] Every source has a stable `S###` ID and exact inspected locations.
- [ ] Every substantive sentence maps to an atomic `C###` claim.
- [ ] Every claim has a source passage or a visible unavailable reason.
- [ ] Direct and partial support rows include a short exact excerpt and locator.
- [ ] Bibliography metadata was not invented from memory.
- [ ] Scope, sample, design, numbers, units, and time windows match the source.
- [ ] Contradictory and abstract-only evidence is visible.

## Writing

- [ ] Wording does not imply a stronger design or broader population than the evidence.
- [ ] Causal language is reserved for directly supported causal claims.
- [ ] Synthesis, source findings, and recommendations are distinguishable.
- [ ] The requested language, structure, style, and output format are satisfied.
- [ ] All edits to supplied prose have a before/after reason in the change log.

## Release

- [ ] Required files exist and are editable where required.
- [ ] Hashes in `result.json` match the final files.
- [ ] Structural validation passed.
- [ ] Visual, parser, identifier, or other unavailable checks are marked `not_run` with reasons.
- [ ] `status` is `complete` only when the case requirements and checks support that claim.
