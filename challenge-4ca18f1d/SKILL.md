---
name: bilingual-terminology-library
version: 0.1.0
description: Offline, evidence-first construction and maintenance of a Chinese-English scientific terminology library.
---

# Bilingual terminology library Skill

## Purpose and scope

Use this Skill for a declared scientific domain or sub-field when the input contains candidate terms and offline source material. It supports three modes.

- `build` creates a new table from source excerpts.
- `audit` checks an existing table and preserves stable IDs while moving unsupported entries to `pending`.
- `maintain` applies explicit change requests, records before and after values, and keeps unresolved requests pending.

The Skill is intentionally evidence-first. It does not use the network, invent a quotation, treat a keyword hit as a definition, or pad a quantity target.

## Required input

The case `input.json` declares `domain`, `subfield`, `scope`, `mode`, `target_term_count`, `network_policy`, and the relative material paths. The expected offline material layout is:

```text
materials/sources.json
materials/existing-library.json       # audit and maintain
materials/existing-evidence.json      # audit and maintain
materials/change-requests.json        # maintain
materials/brief.json                  # build, when supplied
materials/source-cards/*
```

Each material file must be present in the verified dataset. A missing file is recorded in `sources.json` with `status: missing` and cannot support a collected term.

## Procedure

1. Read the case input and verify that the mode and scope are explicit.
2. Discover the referenced material paths without network access. Record every missing or unread file.
3. Parse source records and excerpts. An excerpt needs a stable source/work ID, a short verbatim quote, and a specific locator such as page, section, table, or paragraph.
4. Map a candidate only when the excerpt supports both the scientific concept and the Chinese-English expression. Record a definition, usage boundary, aliases, evidence IDs, and `status: collected`.
5. Keep a disputed, incomplete, inaccessible, or concept-mismatched candidate in `pending.json` with a concrete `status_reason`. Do not silently delete it.
6. Merge inflectional or duplicate forms only when the evidence supports the same concept. Keep different concepts separate even when a keyword overlaps.
7. In `audit`, preserve the old term ID and record any correction in `changes.json`. In `maintain`, every accepted or deferred change has `before`, `after`, reason, and evidence IDs.
8. Write one independent output directory per case. Keep the raw input and run log alongside the results so another reviewer can reproduce the decision.

## Output contract

Every case directory contains these UTF-8 files.

- `terms.json` with `library_version` and `terms`; each term has `term_id`, `zh`, `en`, `subfield`, `definition`, `usage_boundary`, `aliases`, `evidence_ids`, `status`, and `status_reason`.
- `pending.json` with the same term fields and `status: pending`.
- `sources.json` with source/work metadata, language, link when supplied, read scope, status, and excerpt records.
- `evidence.json` with `evidence_id`, `term_id`, `source_id`, `excerpt_id`, exact quote, locator, `support_type`, and concept note.
- `changes.json` with additions, edits, merges, or deferrals and their before/after values.
- `run-log.json` with model, tool, mode, network state, timestamps, inputs, missing resources, human edits, and limitations.
- `summary.md` with counts, evidence decisions, key changes, and incomplete work.

The package also includes `SUBMISSION.md`, the public case inputs, this Skill, and the executable `scripts/build_terms.py`. `GITHUB_URL.txt` is left explicit when the user has not supplied a public link.

## Invocation

From the package root, run:

```bash
python scripts/build_terms.py \
  --data-root /path/to/offline/resources \
  --input-root case_inputs \
  --output-root stage
```

The script only writes `stage/outputs` and prints a deterministic JSON summary. For a new dataset, review the generated `sources.json` and `pending.json` before accepting any term. A later run with the missing source files can fill the collected table without changing the stable pending IDs.

## Failure handling and limits

- Missing materials, full text that cannot be accessed, conflicting mappings, and unsupported aliases remain pending.
- A schema check is not an academic verification. Reviewers must inspect each quote and locator.
- This package was run against a public dataset that omitted all referenced `materials/` files. It therefore contains no collected terms and makes no claim of literature validation.
