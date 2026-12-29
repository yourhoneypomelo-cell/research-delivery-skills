# Thesis Traceable Editor

This package contains a reusable Skill for source-grounded thesis and long-document revision. It is designed for the runtime contract in the challenge statement and does not contain any fixed-case answer.

## Contents

- `SKILL.md` is the agent-facing workflow.
- `scripts/check_output.py` is a dependency-free structural and provenance checker for a completed `/app/output` directory.
- `templates/` contains field templates for the result, evidence map and change log.
- `examples/minimal_input.json` is an illustrative interface example only. It is not a benchmark case or a formal result.
- `GITHUB_URL.txt` records the public repository branch for this challenge. The package is intended to live under the independent `challenge-32c0210d/` directory on that branch.

## Runtime use

The evaluator installs the Skill and supplies the actual case and source materials. The agent reads the real files, creates a source inventory, applies only individually accepted source-grounded annotations, proves rollback and reapplication, exercises one invalid operation without state changes and writes the editable manuscript plus records under `/app/output`.

The checker can be run with

`python scripts/check_output.py --output /app/output --case /input/case.json`

The checker is a guardrail. A passing structural check does not turn an unsupported claim into a supported one. Scientific content still needs the source locator and exact quote recorded by the agent.
