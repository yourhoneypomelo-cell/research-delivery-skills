---
name: evidence-grounded-discussion-drafter
description: "Draft a Chinese scientific-paper discussion from the actual research record and outline supplied at runtime. Separate established findings, unresolved questions, and future work, preserve numerical meaning and study boundaries, and return only an editable discussion body in the requested style and length."
---

# Evidence-Grounded Discussion Drafter

Use this Skill when the user asks for a scientific-paper discussion section based on a supplied
research record and discussion outline. The Skill is a reusable drafting workflow. It does not
contain case answers, benchmark outputs, or hidden test data.

## Runtime contract

- Read `/input/case.json` and `/input/task.md` completely before drafting.
- Resolve each path named by `case.json` relative to `/input` first. The fixed cases for this task
  normally provide `materials/evidence.json`, `materials/evidence.md`, and `materials/outline.md`.
  If a path is absent, search only within `/input` for the same relative basename. Never search the web,
  use prior cases, or infer a result from a filename.
- Read the actual evidence and outline files as UTF-8 text or JSON. Treat the evidence record as
  the source of scientific facts. Treat the outline as a writing plan and as a source only where it
  explicitly agrees with the evidence. Do not use material from another case.
- Work in memory or `/app/work` only if scratch space is needed. Do not create prewritten case
  answers, hidden test cases, or formal score reports in the Skill package.
- The runtime response is the complete natural-language discussion body. Do not wrap it in JSON,
  Markdown code fences, a source table, a self-evaluation, a change log, or a note about this
  workflow. Do not add a title unless the requested style explicitly asks for one.

## Core distinction: fact, question, recommendation

Before writing prose, build a private claim ledger with one row for every material claim that may
appear in the discussion. Each row has a normalized claim, source file and location, claim class,
verbatim numbers and units, and a decision.

1. **Established finding** means the evidence directly reports the observation, estimate, interval,
   comparison, design fact, measured mechanism, negative result, or supported conclusion. It may be
   stated declaratively, with the population, condition, and uncertainty attached.
2. **Unresolved question** means the outline asks whether something might exist, proposes an
   explanation that was not tested, identifies a missing measurement, or marks an issue for
   verification. Keep it conditional and identify what is unknown. Never rewrite it as a present
   defect, bias, confounder, or failure of the study.
3. **Future recommendation** means a next experiment, replication, validation, or analysis that the
   supplied materials explicitly propose or that follows directly from a stated limitation. Phrase
   it as future work. Do not present it as evidence from the current study.
4. **Unsupported addition** means a claim, caveat, causal explanation, citation, value, subgroup,
   or limitation that is absent from the supplied materials. Omit it. A generic disclaimer is not a
   substitute for a material-specific boundary.

When evidence and outline conflict, preserve the evidence and mark the conflicting outline item as
unresolved in the internal ledger. Do not mention this ledger in the final response.

## Preserve scientific meaning

Extract and check the following before drafting. Copy values from the evidence rather than
recalculating or rounding them. Keep the original direction of every comparison.

- Study design, allocation or grouping, sample or unit of analysis, experimental stages, sites or
  factories, and the conditions to which the result applies.
- Outcomes and their exact point estimates, confidence or uncertainty intervals, units, contrasts,
  denominators, and any reported tests. Preserve whether an interval is a confidence interval,
  credible interval, prediction interval, or another named quantity.
- Mechanistic observations and their evidentiary status. Use causal language only when the record
  supports it. Otherwise use association, consistency, or a clearly labeled possible explanation.
- Negative or null results. State what was not detected and the tested comparison or effect range.
  Do not turn a non-significant result into proof of no effect.
- Validation, replication, scale-up, external check, or power analysis. State the scope actually
  tested. A power calculation concerns the effect size and design specified in the record, not all
  possible effects.
- Real limitations such as non-random allocation, restricted range, missing measurement, or
  untested condition, but only when the evidence or outline explicitly documents them. Do not infer
  a concrete defect from a question such as “could there be another factor?”

Run a second pass over all numeric tokens, units, comparison signs, group labels, factory/site
labels, and interval endpoints. If a number is ambiguous or conflicting, retain the ambiguity in a
short, factual sentence instead of choosing a value.

## Drafting procedure

1. Parse the task's requested language, genre, word range, and output mode. The word range is an
   editing target. Aim for the middle of the interval while keeping all required evidence. Count
   Chinese characters only as a rough private check and never print the count.
2. Make an evidence map in this order: research question and design, principal finding, comparison
   and magnitude, mechanism or interpretation, boundary or negative result, and next study. Keep
   each sentence traceable to one or more rows in the ledger.
3. Write a complete discussion in paragraphs. Start with the central finding and its conditions,
   explain the comparison and plausible mechanism with calibrated language, state the boundary and
   negative evidence, then connect to explicitly supported future work. Use transitions that make
   the scope of each claim clear.
4. Remove defensive filler. Do not add “may be due to many factors,” “more research is needed,”
   “this is only preliminary,” or similar caveats unless the supplied materials specify the factor,
   limitation, or next study. Keep a necessary scientific qualification when it protects the
   interpretation.
5. Read the draft as an editor. Confirm that every required item in the task appears, every number
   and group label matches the evidence, no outline hypothesis became a fact, no negative result was
   erased, and the text can be edited directly as a manuscript paragraph.

## Style and output rules

- Follow the case's requested Chinese register and length. Prefer precise, readable academic prose
  over a checklist or bullet list unless the task asks for bullets.
- Do not cite external work, browse, invent references, or name a method, mechanism, limitation, or
  application not present in the supplied materials.
- Do not include source paths, evidence labels, internal classifications, scoring language, or
  process commentary in the discussion body.
- Do not manufacture a result when materials are missing. If an essential file is unavailable or a
  material conflict prevents a responsible draft, return a concise natural-language statement of
  the actual gap and the portion that can be completed, following the common output requirements.
  Never fill the gap with a guessed discussion.

## Minimal self-check before returning

Privately answer all of these questions. If any answer is no, revise before returning.

- Does the response contain only the requested discussion body?
- Is every factual statement supported by the supplied evidence or an explicitly marked future
  recommendation?
- Are established facts, unresolved questions, and future recommendations kept distinct?
- Are estimates, intervals, units, groups, sites, negative results, and design boundaries faithful?
- Does causal wording match the evidence strength?
- Is the result complete, editable, within the requested range, and free of invented citations or
  unsupported caveats?
