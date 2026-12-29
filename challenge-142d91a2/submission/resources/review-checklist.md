# Self-review checklist

Run this checklist after drafting and before writing `result.json`. Record each item as passed, failed, or not-applicable with a short evidence note.

## Required content

- [ ] Background states what is known and why it leads to the selected gap.
- [ ] Problem is specific, bounded, and falsifiable.
- [ ] There are one to three research questions, each with a population/system, variable, comparator, outcome, and time point.
- [ ] Objectives have measurable acceptance criteria and map one-to-one to questions.
- [ ] Technical route lists inputs, outputs, dependencies, controls, and reproducibility checks.
- [ ] Timeline has a declared calendar or relative `T0`, milestones, critical path, and parallel work.
- [ ] Duration, budget, people, data, and equipment agree across the plan.
- [ ] Risks cover relevant data, method, schedule, resource, ethics/compliance, and provenance issues.
- [ ] Every risk has an observable trigger, impact, mitigation, fallback, decision gate, and owner or confirmation target.
- [ ] Expected outcomes link to questions, metrics or artifacts, evidence, and explicit boundaries.

## Evidence and honesty

- [ ] Every number, date, threshold, technical term, and material claim points to an exact source location or is labelled as a proposal choice.
- [ ] Source versions and relevant file paths are recorded.
- [ ] Conflicts are visible and not silently averaged or selected.
- [ ] Missing material, unavailable tools, and human decisions are listed as uncertainty.
- [ ] No DOI, URL, result, benchmark score, sample size, budget, or software state was invented.
- [ ] Expected outcomes are not written as achieved results.
- [ ] A reviewer can follow the evidence map from a claim to a source and back to the section that uses it.

## Runtime and artifact checks

- [ ] `case_id` is copied exactly from `/input/case.json`.
- [ ] `result.json` contains every original `output_contract` key and no key is silently renamed.
- [ ] The editable document exists at the path named by `deliverable` and is non-empty.
- [ ] `status` truthfully reports `complete`, `partial`, `needs_human_input`, or `error`.
- [ ] `change_log`, `uncertainty`, and validation evidence identify unresolved work.
- [ ] Optional rendered previews are labelled as previews and do not replace the editable source.
- [ ] The result contains no hidden test case, formal test answer, private prompt, or secret.
