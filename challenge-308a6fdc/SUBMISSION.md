# Local submission package

## Good task

Research notes, data tables, figures, and references often arrive as separate files. A normal writing pass can produce fluent prose while silently changing a unit, dropping a sample-size qualifier, or attaching a citation that does not support the sentence. This Skill treats the task as evidence-linked editing. It makes a claim register and a source ledger before drafting, then leaves an editable manuscript plus an auditable map and a human-review list.

## Good work

Install `SKILL.md` as the Skill. At run time it reads the real `/input/case.json`, `/input/task.md`, and supplied material files. It inventories material paths and hashes, extracts page/cell/region locators, binds factual claims to evidence IDs, follows the requested article structure and language, and writes `manuscript.md`, `evidence_map.md`, `change_log.md`, `review_checklist.md`, and `result.json` under `/app/output`. Missing or conflicting evidence remains visible as a review marker. The optional `resources/validate_outputs.py` performs a deterministic package-integrity check.

## Good effect

The intended improvement over an unconstrained writing pass is measurable at the artifact level. Every factual claim can be traced to a source locator, every citation is checked against supplied metadata, required sections and declarations are checked against the task, and unsupported details are surfaced instead of invented. The package is text-only and editable, so a reviewer can inspect and continue the work without a proprietary document editor.

This local run prepared the package and its authorized public GitHub branch. No official Bohrium send or upload was performed. The public project URL is recorded in `GITHUB_URL.txt` as `https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-challenge-308a6fdc`. The Skill files are placed under the independent repository directory `challenge-308a6fdc/` on that branch.
