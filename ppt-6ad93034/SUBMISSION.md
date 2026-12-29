# Academic Evidence Slides

## Good task

Academic researchers repeatedly translate a paper or a research report into a presentation. The
hard part is preserving the reasoning chain while selecting a page-level claim, placing the right
figure or table, keeping the supplied template, and leaving enough evidence for another person to
check the result. This Skill addresses that repeatable production problem without pretending that
a generic text outline is an editable presentation.

## Good work

`SKILL.md` defines an evidence-first workflow. At runtime it reads the real case, material,
work order, template, and starting deck. It creates a source inventory and slide plan, edits the
native deck while inheriting the supplied master, adds speaker notes and page-level evidence
references, exports and renders the final deck, and writes a structured `result.json` together
with a content map, change log, and run log. Missing material, OCR uncertainty, font failures,
template conflicts, and export failures are reported as partial or failed results instead of being
filled with invented content.

The bundled `tools/validate_outputs.py` performs a local structural check without third-party
packages. It verifies the required result fields, PPTX package structure, measured slide count,
PDF and preview presence, content-map coverage, and accidental credential strings.

The package also includes the reusable `scripts/talk.py` and `references/talk.md` helper from the
same research-delivery workflow. When the runtime has `python-pptx` and Pillow, it can inspect a
real template or starting deck, apply an evidence-linked plan, write native notes, and attempt
PDF and PNG rendering while retaining an audit record.

## Good effect

The expected improvement is reproducible process quality. A baseline agent may produce a text
outline or an untraceable deck. This Skill requires an editable source, an actual export, a
per-slide evidence map, version history, and measured render checks. It does not claim a formal
benchmark score. The official harness supplies the three fixed cases and performs the comparison.

The public repository branch for this work is recorded in `GITHUB_URL.txt` as
`https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-ppt-6ad93034`.
The second line identifies the independent repository directory `ppt-6ad93034`. The branch is
dedicated to this challenge and does not replace the repository main branch or another challenge.
No Bohrium official competition upload was performed.
