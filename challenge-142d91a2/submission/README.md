# Research proposal planner

This directory contains the submitted Skill and its reusable text resources. The Skill is designed for source-grounded opening reports and research plans. It reads the actual case and material supplied at runtime, creates a fact ledger, aligns questions with methods and milestones, checks feasibility, and writes an editable proposal plus a structured result record.

## Use

1. Install or load `SKILL.md` as the weekly research-proposal Skill.
2. Give the Agent the task and source packet. The runtime case remains authoritative for output field names and paths.
3. Let the Skill read the supplied files before drafting. It should create intermediate notes under `/app/work` and final files under `/app/output`.
4. Review `proposal.md`, `result.json`, and the evidence map. Resolve every item marked for human confirmation before treating the plan as final.

The Skill does not include a fixed answer, hidden test case, benchmark score, or invented citation. The files in `resources/` are templates and checks, not formal case results. `GITHUB_URL.txt` records the dedicated branch URL. The repository layout keeps this work in an independent `challenge-142d91a2/` directory so it remains separate from other challenges.

## Included resources

- `resources/plan-template.md` is an editable structure with placeholders.
- `resources/review-checklist.md` is the self-review rubric used before returning a result.
- `resources/example-usage.md` is a synthetic invocation example, clearly marked as non-test data.
- `resources/validate_result.py` performs a local standard-library-only contract and provenance sanity check.

## Boundaries

The Skill cannot verify a claim whose source was not supplied. It does not make ethics, safety, authorship, legal, or funding decisions for a human. It reports those decisions as confirmation gates. The GitHub URL is kept as metadata and no branch, commit, or task-specific file path is asserted without verification.
