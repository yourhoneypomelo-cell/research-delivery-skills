# Translation and bilingual writing checklist

Use this checklist after drafting and before writing `result.json`.

## Intake

- [ ] The exact `case_id`, task action, audience, source language, target language, and output form are recorded.
- [ ] Every supplied input and resource has a path, hash, size, role, and read method.
- [ ] PDF, image, table, formula, footnote, and reference content has a locator or a stated extraction limitation.

## Source ledger

- [ ] Each important claim has a source ID and stable locator.
- [ ] Terms, abbreviations, named entities, symbols, numbers, units, ranges, citations, and uncertainty markers are listed.
- [ ] Missing or conflicting material is explicit and has a human-confirmation state when needed.

## Draft

- [ ] The requested sections and target-language version are complete.
- [ ] Source and target segments keep the same order and stable IDs.
- [ ] Equations, tables, captions, figure labels, footnotes, and reference entries remain editable and traceable.
- [ ] No new fact, citation, number, result, cause, or certainty was introduced.

## Audit

- [ ] Repeated terms match the terminology ledger or have a documented context rule.
- [ ] Numeric tokens, signs, decimal places, units, ranges, percentages, dates, exponents, and denominators match or have an authorized conversion record.
- [ ] Negation, modality, causal strength, comparisons, and limitation language preserve the source boundary.
- [ ] Every citation marker and reference entry is retained and mapped.
- [ ] Every required output exists and is editable.
- [ ] `result.json` preserves every original `output_contract` key and uses relative artifact paths.

