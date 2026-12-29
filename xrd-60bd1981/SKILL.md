---
name: xrd-figure-check-and-repair
description: Inspect and repair the fixed two-panel XRD SVG template from data.json, preserving curve geometry and producing a compliant SVG, PNG, and issues.json report.
---

# XRD 图稿自查与修复

Use this Skill only for the fixed two-panel XRD template described by the task. It
does not identify unknown phases, infer new materials conclusions, or rewrite
experimental curve data.

## Run

```text
python -X utf8 fix_figure.py <图稿包目录> <输出目录>
```

The input directory must contain `figure.svg`, `figure.png`, and `data.json`. The
submitted directory keeps `xrd_impl.py` beside the public `fix_figure.py` entry
point because the entry point imports that helper at runtime.
The output directory receives exactly the repaired `figure.svg`, a fresh
600-dpi `figure.png`, and `issues.json`. The image export uses the SVG physical
size and writes the DPI metadata.

## Checks and repairs

The script reads the ordered samples and peaks from `data.json`, then checks
semantic SVG groups by their stable IDs. It repairs sample names, legend text,
card names, one-decimal peak labels, axes labels, panel labels, and tick labels.
Tick values are derived from the declared panel range and the existing SVG
position. Peak labels are anchored to the corresponding curve path without
regenerating that path.

The first curve for each sample supplies its existing colour. The script makes
the matching panel curve, reference sticks, legend handle/text, sample name, and
card text use that colour. Chemical formula stoichiometric numbers are emitted
as SVG subscript `tspan` elements while `PDF#...` card numbers remain normal
text. Out-of-range semantic font sizes are normalized to the template's 6–8 px
working range.

Only text/style attributes are changed. Curve and card-stick path coordinates,
the canvas dimensions, and all existing SVG IDs are retained. `issues.json` is a
JSON array with one `{element, problem, fix}` object for each observed input
problem. The PNG entry is emitted only when the input image lacks 300-dpi
metadata or has a materially wrong physical width.

## Limits

The Skill assumes the organizer's documented IDs and two-panel layout. It does
not make reliable claims for arbitrary SVG artwork, missing semantic groups,
unknown phase labels, or a figure whose curve geometry is not derived from the
arrays in `data.json`.
