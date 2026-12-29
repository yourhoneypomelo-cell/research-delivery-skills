# Academic-writing benchmark Skill

This package contains a generic Skill, reusable templates and an offline result
validator. It intentionally contains no fixed-case answer, hidden test, score,
or formal benchmark output. The evaluator supplies the case at runtime.

## Files

- `SKILL.md` is the loadable Skill and the source of truth for the workflow.
- `templates/output-contract.schema.json` describes the recommended result shape.
- `templates/case-plan.md` is a planning worksheet for one supplied case.
- `templates/anchor-rubric.md` is an observable-anchor worksheet.
- `scripts/validate_result.py` checks a produced `/app/output` directory without
  contacting a service or changing the case inputs.

## Runtime use

1. Install or load `SKILL.md` under the requested Skill directory.
2. Give the agent the real `/input/case.json` and `/input/task.md`.
3. Let the agent read the supplied resources, make editable outputs under
   `/app/output`, and write `/app/output/result.json`.
4. Run the validator with the output directory and case JSON. Review any
   `partial`, `blocked`, or `needs_human_confirmation` status before use.

The templates are aids. The agent must follow the actual case contract when it
requires different fields or formats.
