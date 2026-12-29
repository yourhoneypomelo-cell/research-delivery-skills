# Academic source-grounded bilingual writing

This directory is a reusable Skill package for the academic translation and
bilingual writing challenge. It contains a generic workflow, a local result
validator, a lexical audit helper, and a result template. The package does not
contain any fixed test-case answer.

## Runtime layout

- `SKILL.md` is installed as the Skill entry point.
- `scripts/validate_result.py` checks the runtime result against the live case
  contract and prevents paths outside `/app/output`.
- `scripts/lexical_audit.py` compares source and target text for numeric tokens,
  units, citation markers, and repeated terminology. It is a diagnostic and
  does not replace semantic review.
- `templates/result.example.json` is an illustrative shape only. The live case
  contract always wins.
- `resources/translation_checklist.md` is a concise human and agent checklist.

## Use

Read the live case first. Work in `/app/work`, write editable results under
`/app/output`, preserve the exact `output_contract` keys, and run the validator
before declaring completion. Keep missing evidence and human review items
explicit.

## Dependencies

The scripts use Python 3.9 or later and the standard library only. Optional
parsers and renderers come from the evaluator image and are used only when
listed by the live case or its `environment/resources.yaml`.


## Public repository

This Skill is published in the independent branch `batch20-20261230-challenge-bb17a294` of `https://github.com/yourhoneypomelo-cell/research-delivery-skills`.

The challenge package is under the repository subdirectory `challenge-bb17a294/`. No branch commit or deeper file URL is asserted here.
