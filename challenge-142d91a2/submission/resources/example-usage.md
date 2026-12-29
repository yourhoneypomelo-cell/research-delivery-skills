# Synthetic usage example (not a test case)

This example illustrates the interface only. It must never be copied as a fixed answer.

## Input

```json
{
  "case_id": "EXAMPLE-NOT-A-TEST-CASE",
  "task_instruction": "Draft a 12-month study plan from the supplied source packet.",
  "constraints": {"duration_months": 12, "team": ["PI", "analyst"], "format": "markdown"},
  "source_files": ["brief.md", "pilot.csv", "ethics.md"]
}
```

The Agent reads the actual three files, creates fact IDs and source locations, and asks for any missing decision that changes the scope. It then writes `proposal.md` and `result.json` under `/app/output`.

## Illustrative result shape

```json
{
  "case_id": "EXAMPLE-NOT-A-TEST-CASE",
  "deliverable": "proposal.md",
  "preserved_facts": [{"id": "F01", "claim": "12-month window", "source": "case.json:constraints.duration_months"}],
  "evidence_map": [{"claim_id": "C01", "sources": ["F01"], "location": "case.json:constraints.duration_months"}],
  "change_log": [{"action": "bounded the study to the supplied pilot population", "reason": "brief.md", "human_confirmation": false, "unresolved": "none"}],
  "status": "partial",
  "sources": [{"path": "brief.md", "locator": "Background, paragraph 2", "version": "supplied"}],
  "uncertainty": ["A threshold was not supplied and remains a decision gate."],
  "validation": [{"check": "question-objective-method alignment", "status": "passed", "evidence": "resources/review-checklist.md"}]
}
```

The `partial` status is intentional because this synthetic packet omitted a threshold. A real case must use its own exact case ID and sources.
