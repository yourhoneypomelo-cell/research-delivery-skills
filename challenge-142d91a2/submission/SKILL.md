---
name: research-proposal-planner
description: "Builds an evidence-traceable research proposal or study plan from supplied source material and constraints. It extracts facts, narrows falsifiable questions, aligns objectives with methods and milestones, checks feasibility and risks, and produces editable artifacts with provenance and explicit uncertainty."
---

# Research proposal and study-plan skill

Use this skill when a user asks for a research proposal, opening report, study plan, grant-style plan, protocol outline, or a structured rewrite of such a document. The skill is a disciplined writing workflow. It does not replace source material with a prewritten answer, invent a literature record, or claim that a plan was experimentally validated when it was only drafted.

## Operating contract

1. Read the actual case and its contract before drafting. At minimum inspect `/input/case.json`, `/input/task.md`, and every file under `/input` or the material directory named by the case. Follow the case's `output_contract` exactly when it specifies field names or types. A label, filename, or domain tag is not evidence of the contents of a file.
2. Work under `/app/work` for notes and intermediate files. Put the editable deliverable and the final `result.json` under `/app/output`. Do not write hidden test cases, benchmark scores, or formal test answers into the submission.
3. Preserve the exact `case_id` from the input. Do not fabricate a DOI, URL, sample size, threshold, budget, date, citation, result, or software state. If a needed fact is absent or contradictory, mark it and either ask for confirmation or produce a clearly labelled partial plan.
4. Separate four kinds of statements throughout the work: **source fact**, **source-supported interpretation**, **proposal choice**, and **unresolved uncertainty**. Proposal choices may be useful, but they must not be presented as observed facts.
5. Use the source's language and requested audience unless the case asks for another language. Keep an editable Markdown source even when an additional office or PDF rendering is requested. If a renderer is available, render a preview and record its path. A preview never replaces the editable source.

## Input triage

Before writing, build a short intake record from the actual files.

- Identify the requested genre, audience, language, format, length, tone, and the required seven elements: background, problem definition, objectives, technical route, stage plan, risks, and expected outcomes.
- Extract hard constraints such as start or end date, total duration, budget, personnel, equipment, datasets, access restrictions, ethics or compliance rules, comparison conditions, and required metrics.
- Inventory each source by relative path, media type, version or modification marker, and a stable location scheme. For PDFs or scanned documents, use the available text, rendering, or OCR tool and keep page numbers. Never assume a pre-extracted answer layer exists.
- If the request is underspecified, ask for the smallest missing set that changes the plan. At a minimum this is the topic or decision, available material, time window, resources, target audience, and required output. If the harness does not permit a question, continue with a partial plan and list the missing inputs in `uncertainty` and `change_log`.

## Evidence ledger

Create an internal ledger before composing prose. Give every material claim a stable ID such as `F01`, `F02`, or `C01`.

| ID | Kind | Claim or value | Source location | Version or hash | Confidence | Use |
| --- | --- | --- | --- | --- | --- | --- |
| F01 | source fact | exact wording or normalized value with units | file, page/section/table/line | source marker | high/medium/low | background, constraint, metric |

Rules for the ledger:

- Copy numbers with units and date conventions intact. Normalize only in an adjacent field and show the conversion.
- Record contradictions as separate rows. Do not silently choose one. State which source has precedence and why, or mark human confirmation required.
- Distinguish a missing value from a value of zero, an unavailable source from a negative finding, and a proposed threshold from a measured threshold.
- A citation in the final plan must point to a ledger row and a precise source location. If a source has no page or section, use a deterministic locator such as a heading plus paragraph index.

## Narrow the research problem

Turn a broad topic into one coherent, falsifiable problem. Use a three-column gap statement.

| Known from the material | Unknown or contested | What this plan will test |
| --- | --- | --- |

The problem statement must identify the population or system, the intervention/exposure or design variable, the comparator or baseline, the outcome, and the time point or operating condition. Prefer one to three research questions. Each question must have a possible observation that could count against it. If a question cannot be answered with the available data and resources, label it as out of scope or replace it with a feasible question.

For each question create an alignment row.

| Question ID | Objective | Input and method | Comparator/control | Metric and decision rule | Output | Evidence source |
| --- | --- | --- | --- | --- | --- | --- |

Do not add an objective, method, milestone, or expected result that has no corresponding question. Do not leave a question without a method, metric, or stopping rule. Explain any qualitative judgement and its evidence instead of disguising it as a number.

## Technical route and feasibility

Describe the route as a dependency-aware chain. Every step states its input, action, output, validation, owner or required capability, and dependency. Mark independent work that can run in parallel. Include controls, calibration, data-quality checks, reproducibility steps, and a decision gate where they matter.

Check feasibility before polishing the prose.

- Map the duration to months or quarters relative to a declared `T0`. If no calendar start is supplied, use relative periods and say so.
- Reconcile the number of people, equipment, data access, compute, and budget with the stated tasks. Do not assume an unlisted resource.
- Estimate work in observable units such as samples, runs, interviews, analyses, or review cycles. Mark estimates as estimates and state the basis.
- Identify the critical path and at least one dependency that could delay it. State which work can proceed while that dependency is unresolved.
- Attach a milestone to each objective. A milestone needs an artifact or measurement and an acceptance condition, not only an activity verb such as “study” or “explore”.
- If the requested period or resource envelope is impossible, preserve the requested goal, explain the conflict, and provide a reduced-scope fallback. Never make the numbers look feasible by omitting work.

## Risk register and alternatives

Cover data acquisition, method validity, schedule, resources, ethics/compliance, and citation or reproducibility risks when relevant. Use one row per risk.

| Risk ID | Category | Trigger signal | Affected claim or task | Impact | Mitigation | Fallback | Decision date/gate | Owner | Residual uncertainty |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

Triggers must be observable. A fallback must be executable with the stated resources or explicitly request a new resource. State what is lost under the fallback. Include a human-confirmation flag for ethical, legal, safety, authorship, or conflicting-domain decisions.

## Compose the editable plan

Use the following order unless the user or case specifies another structure.

1. Title, version, date basis, and one-paragraph abstract.
2. Scope, audience, and constraints.
3. Evidence-backed background and the known–unknown–to-validate gap.
4. Research problem and one to three research questions.
5. Objectives with measurable acceptance criteria.
6. Technical route, inputs, outputs, controls, and reproducibility procedure.
7. Stage plan with a relative or calendar timeline, dependencies, parallel work, milestones, and resource ledger.
8. Risks, triggers, mitigations, fallbacks, and decision gates.
9. Expected outcomes, each linked to a question, metric, evidence, and boundary. Do not report an outcome as achieved unless the input material reports it.
10. Source and evidence map, assumptions, open questions, and change log.

Use stable section numbering and keep tables editable. Put source markers such as `[F03]` next to claims. Add a short “Not established by the supplied material” subsection when the record is incomplete. A polished paragraph without a source marker is acceptable only for a clearly marked proposal choice or connective text.

## Self-check before writing the result

Run the checklist in `resources/review-checklist.md` against the finished plan. At minimum verify:

- all seven required elements are present and serve the same problem;
- every research question has an objective, method, comparator, metric, time point, milestone, expected result, and source or explicit proposal label;
- every important number, term, citation, and threshold maps to a ledger row;
- period, budget, people, data, and dependencies agree in the abstract, route, timeline, and outcomes;
- risks have triggers and executable alternatives;
- missing or conflicting material is visible and not silently repaired;
- the document is editable and the result can be recreated from the recorded sources;
- no hidden case answer, benchmark score, or unsupported claim was added.

If a check fails, repair the plan or report the failure. Do not hide it to obtain a cleaner-looking result.

## Required runtime outputs

Write the main editable document to `/app/output/proposal.md` unless the case requests another editable format. Write `/app/output/result.json` with every key named by the case's original `output_contract`, preserving `case_id`. For the common contract, include these fields:

```json
{
  "case_id": "exact value from /input/case.json",
  "deliverable": "proposal.md",
  "preserved_facts": [{"id": "F01", "claim": "...", "source": "..."}],
  "evidence_map": [{"claim_id": "C01", "sources": ["F01"], "location": "..."}],
  "change_log": [{"action": "...", "reason": "...", "human_confirmation": false, "unresolved": "..."}],
  "status": "complete",
  "sources": [{"path": "...", "locator": "...", "version": "..."}],
  "uncertainty": [],
  "validation": [{"check": "alignment and provenance review", "status": "passed", "evidence": "resources/review-checklist.md"}]
}
```

`deliverable` is the path to the editable artifact in this example. If the case contract requires the full content or a different type, follow that contract and still keep the editable artifact. Use `status` values `complete`, `partial`, `needs_human_input`, or `error`. A partial result must explain its limits. Do not claim a platform run, baseline comparison, score, or GitHub availability that did not occur.

## Failure handling

- **Missing material**: list the missing path or field, state which sections are affected, and produce only a partial plan from available evidence.
- **Conflicting material**: preserve both claims, identify the conflict, choose a provisional interpretation only when justified, and create a human-confirmation item.
- **Unreachable target or short schedule**: show the feasibility calculation, reduce scope or add a conditional fallback, and mark the decision gate.
- **Unavailable citation or tool**: cite the supplied source identifier only, do not invent bibliographic details, and mark verification pending.
- **Malformed or unsupported request**: return a structured error with the case ID and a repair request rather than drafting a fictional plan.
- **Rendering or file failure**: keep the Markdown and JSON, record the failed optional artifact and its cause, and do not call the plan complete if the required editable output is missing.

## Minimal invocation example

This is a synthetic example, not a fixed test case. A user supplies a topic, a source packet, a 12-month window, a two-person team, and a required Markdown plan. The skill reads those files, creates the ledger and alignment matrix, writes `proposal.md`, and returns `result.json` with the exact case ID, source mappings, change log, uncertainty, and validation status. It does not copy this example into a formal case result.
