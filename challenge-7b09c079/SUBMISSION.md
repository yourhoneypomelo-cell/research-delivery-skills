# Tracked academic revision Skill

This directory contains the reusable Skill package for challenge `challenge-7b09c079`.
It includes the Skill instructions, deterministic local workflow, result validator,
revision ledger schema, and inspection checklist. It does not contain a prepared answer
for any hidden fixed case.

## Published location

Repository URL

`https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-challenge-7b09c079`

The package is kept under the independent `challenge-7b09c079/` directory on that branch.
The branch is dedicated to this challenge. No claim is made about a merge, release tag,
or publication outside this branch.

## Runtime use

Install the contents of this directory as a Skill. At runtime, read `/input/case.json`
and `/input/task.md`, inspect the supplied manuscript and organizer workorder, and write
the live editable artifacts and `result.json` under `/app/output`. `tools/workflow.py`
only applies an explicit model-authored edit ledger and fails closed when the manuscript
is absent or an edit anchor is ambiguous.
