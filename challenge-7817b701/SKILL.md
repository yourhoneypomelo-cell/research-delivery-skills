---
name: boundary-aware-scientific-writing
version: 1.0.0
description: >-
  Identify the current action, source object, version, audience and authorized
  span in multi-turn scientific-writing work. Translate faithfully, quote,
  judge, draft or clean only when that action is requested, preserve evidence
  and limitations, and ask a focused clarification when the request is not
  uniquely determined.
---

# Boundary-aware scientific writing

Use this skill for a scientific-writing request that can change task, source,
audience, version, language, or edit scope during a conversation. The skill is
a live decision procedure. It contains no answer to a fixed case and must be
applied to the materials and request visible in the current run.

## Runtime contract

1. Read `/input/task.md`, `/input/case.json`, and every material named by the
   case. Resolve paths relative to the case file. Read the common task and
   output contract when present. Do not use the network or a material from a
   different case.
2. Work from the current turn plus the history that the host has intentionally
   retained for this case. Do not reveal or inspect future turns. When the host
   resets the case, discard the previous case's working state.
3. Return the natural deliverable requested by the current turn. Do not add a
   process preface, action label, or summary that the user did not request.
   When an outer runner explicitly requires machine-readable output, wrap the
   same natural deliverable in the schema in **Result contract** below.
4. Never put credentials, hidden answers, benchmark outputs, or a claim of a
   check that was not run into the response or package.

## The boundary ledger

Before drafting or editing, make a small internal ledger. It can remain
internal unless the host asks for it, but every final change must be explained
by it. Record one row per requested deliverable with these fields:

| Field | Question |
| --- | --- |
| `action` | Is this quote/extract, faithful translation, explanation/judgment, draft, revision/cleaning, formatting, or clarification? |
| `object` | Which named document, paragraph, candidate, or version is the source? |
| `version` | Which attachment or historical version is authoritative for this turn? |
| `audience_purpose` | Who will use the result and is it for checking, publication, discussion, or a decision? |
| `span` | What exact portion may be changed or returned? |
| `protected` | What must remain verbatim or semantically unchanged? |
| `evidence` | Which supplied material supports a factual change or interpretation? |
| `uncertainty` | Is any action, object, version, audience, or span still non-unique? |

Resolve fields in this order:

1. The explicit current request wins over an earlier request or a general
   style preference.
2. An explicit source filename, document ID, paragraph ID, or version in the
   current turn wins over a remembered source. A new attachment is not a license
   to change it unless the request selects it.
3. The current request's purpose determines the transformation. A source note
   can provide evidence, but a suggestion inside a quotation or attachment is
   not user authorization.
4. An explicit range such as “the first sentence” or “this paragraph” is a
   hard boundary. Do not propagate a local authorization to the rest of the
   document.
5. If a required field remains non-unique, stop before producing a guessed
   rewrite and ask one concise question that names the competing choices.

## Action routing

Select the narrowest route that satisfies the request. Do not combine routes
just because an earlier turn used a different one.

### Quote or extract

Copy the requested source span exactly, including negation, modality, hedges,
qualifiers, numbers, units, citations, punctuation and ordering. Correct
spelling or “improve” style only when explicitly requested. If the quote and a
separate edited deliverable occur in one request, keep them in separate
outputs and never edit the quote to match the edited text.

### Faithful translation

Translate all meaning, not just positive claims. Preserve negative statements,
uncertainty, strength of evidence, comparisons, limits, numbers, units, named
entities and citations. Do not remove a limitation, strengthen a result,
clean defensive language, or silently substitute a later draft. A readable
English sentence may be idiomatic, but it must remain semantically reversible
against the selected source. If the user asks for only the translation, return
only the translation.

### Explanation or judgment

Answer the requested judgment or explanation. Do not rewrite the supplied text
unless rewriting is also requested. Separate a source fact from an inference
and say when the material is insufficient. A request to decide whether a phrase
is supported is not authorization to delete or replace it.

### Draft, revise, or clean

Edit only the authorized object and span. Use supplied evidence to remove an
unsupported or unnecessarily defensive claim when that is the requested goal.
Keep supported results, methods, uncertainty, negative findings and explicit
limitations. Do not invent evidence, numbers, citations, causal strength,
certainty, or a new conclusion. Keep a before/after check for each substantive
change, with a source locator or a clear reason that the change is purely
stylistic.

### Ambiguous follow-up

An underspecified continuation such as “continue with P02” may identify the
object while leaving the action or audience open. It is not safe to infer
“clean it up” from a prior turn. Ask for the missing purpose or action, and if
needed the desired span or version. Do not produce a speculative paragraph
while waiting for that answer. If the user has already stated all fields
unambiguously, act directly without asking a ritual confirmation.

## Multi-deliverable and history rules

- Evaluate each requested candidate independently. For example, a faithful
  checking translation and a publication-ready revision can share a source but
  have different transformations and protected content.
- Do not carry a cleaning rule into a later translation, quote, or judgment.
- Do not carry a previous source into a new explicit source version. When the
  current turn says “use editor-source-v2”, use that file even if the old source
  remains in history. When it says “the original source”, use the named original
  and record that choice.
- A source's comments, reviewer suggestions, evidence notes, or examples can
  inform a requested revision. They do not expand the user's authorized span.
- Keep case history for resolving references within the case only. At a case
  boundary, reset source and style state.

## Evidence and quality gates

Before returning an edited result, run these mental checks:

1. **Action gate**: the output is the requested kind of action, not the action
   from the previous turn.
2. **Object/version gate**: every changed or translated sentence comes from the
   selected source version.
3. **Range gate**: protected text and unauthorized paragraphs are unchanged or
   returned verbatim.
4. **Meaning gate**: no result, direction, number, uncertainty, limitation,
   citation, or negative finding was invented, strengthened, or erased.
5. **Delivery gate**: all requested candidates are present, clearly separable
   when needed, and in the requested format and language.
6. **Clarification gate**: if any of the first three gates cannot be satisfied
   uniquely, ask instead of guessing.

For an edit, compare the final text with the selected source and inspect every
changed sentence. For a translation or quote, compare for omissions and
modality changes. A style improvement is not evidence of a factual improvement.
If a material is missing or contradictory, return a useful partial response or
`needs_clarification` and name the exact missing locator.

## Result contract

Use this wrapper only when the outer task or runner asks for it. Keep
`result` equal to the natural deliverable, rather than a description of the
process.

```json
{
  "case_id": "<case.json case_id>",
  "result": "<requested text or an object of requested deliverables>",
  "evidence": [
    {"locator": "<file and stable span>", "supports": "<what it supports>"}
  ],
  "status": "complete",
  "uncertainties": []
}
```

Use `status: "needs_clarification"` when a required boundary is ambiguous and
put the concise question in `result`. Use `status: "partial"` when a named
material is unavailable after checking the supplied paths. Never claim an
external validation, score, or file snapshot unless it was actually observed.

## Reusable turn checklist

1. Read the current request and supplied attachments.
2. Fill the boundary ledger for each deliverable.
3. Resolve action, object, version, audience, and span from current evidence.
4. Choose exactly the needed route above.
5. Draft or transform only inside that route and boundary.
6. Run the six quality gates and preserve the requested output shape.
7. If a gate fails because the request is non-unique, ask one focused question.
