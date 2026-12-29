# Pre-release checklist

Use this list after drafting and record the evidence for each item in `result.json`.

## Intake

- [ ] `case_id` comes from `/input/case.json`.
- [ ] `/input/task.md` and all case materials were read.
- [ ] Every input file has a path, size, hash, role, and read or unreadable status.
- [ ] Audience, genre, language, tense, format, length, and citation instructions are recorded.

## Measurements and sources

- [ ] Each reported number has a source location or an explicit calculation from supplied values.
- [ ] Units, displayed precision, sample size, denominators, and signs agree with the source.
- [ ] Error bars are labeled with their supplied meaning or remain unspecified.
- [ ] Multi-panel figures identify panel, series, category, and scale.
- [ ] Null, negative, inconsistent, and unreadable evidence is represented.
- [ ] No source was added from memory or from a filename.

## Claims and prose

- [ ] Results sentences state observations and supported comparisons.
- [ ] Discussion sentences identify interpretation, evidence, and boundary.
- [ ] Causal wording is supported by design and analysis or downgraded to association or hypothesis.
- [ ] Significance is reported only when a supplied test or documented calculation supports it.
- [ ] Each citation resolves to a supplied reference and the relation is stated.
- [ ] Every major conclusion has a claim ID and evidence IDs.
- [ ] Limitations name a concrete affected method, sample, measurement, statistic, or generalization.

## Output and checks

- [ ] Editable artifact exists at a relative path in `/app/output`.
- [ ] `result.json` preserves the original output contract and includes measured hashes.
- [ ] Source, observation, claim, and change ledgers are included or referenced.
- [ ] Structural, numeric, traceability, citation, boundary, and format checks are recorded.
- [ ] Unrun checks say `not_run` and explain why.
- [ ] Missing material, conflicts, and human confirmations are explicit.
- [ ] A clean-directory recheck was run when tools permitted it.
