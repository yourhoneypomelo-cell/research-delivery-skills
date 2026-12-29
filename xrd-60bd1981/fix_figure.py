#!/usr/bin/env python3
"""Repair the fixed two-panel XRD SVG template from its data.json contract.

The program deliberately edits only semantic text/style attributes.  Curve and
reference-stick path coordinates are copied byte-for-byte from the input SVG.
"""

from __future__ import annotations

import json
import math
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable

from lxml import etree


NUM_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
ID_RE = re.compile(r"^([A-Za-z_-]+?)(\d+)(?:-(\d+))?$")
SEMANTIC_RE = re.compile(
    r"^(?:name-\d+|legend-\d+|card-\d+|plabel-\d+-\d+|"
    r"xtick-[ab]\d+|xlabel-[ab]|ylabel-[ab]|panel-[ab])$"
)


def _tag(element):
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def _group(root, ident):
    found = root.xpath("//*[@id=$ident]", ident=ident)
    return found[0] if found else None


def _text_node(group):
    if group is None:
        return None
    for element in group.iter():
        if _tag(element) == "text":
            return element
    return None


def _text_value(group):
    node = _text_node(group)
    return "" if node is None else "".join(node.itertext())


def _style_map(style):
    result = {}
    for part in (style or "").split(";"):
        if ":" in part:
            key, value = part.split(":", 1)
            result[key.strip()] = value.strip()
    return result


def _style_value(element, prop):
    style_value = _style_map(element.get("style"))[prop] if prop in _style_map(element.get("style")) else None
    return style_value if style_value is not None else element.get(prop)


def _set_style_value(element, prop, value):
    """Set one CSS property while retaining all other style declarations."""
    old = element.get("style", "")
    parts = []
    replaced = False
    for part in old.split(";"):
        if not part.strip():
            continue
        if ":" not in part:
            parts.append(part.strip())
            continue
        key, old_value = part.split(":", 1)
        if key.strip() == prop:
            parts.append(f"{prop}: {value}")
            replaced = True
        else:
            parts.append(f"{key.strip()}: {old_value.strip()}")
    if not replaced:
        parts.append(f"{prop}: {value}")
    element.set("style", "; ".join(parts))
    return old, element.get("style", "")


def _set_colour(element, prop, colour):
    """Set a stroke/fill in both CSS and presentation-attribute forms."""
    before = _style_value(element, prop)
    if element.get(prop) is not None:
        element.set(prop, colour)
    _set_style_value(element, prop, colour)
    return before, _style_value(element, prop)


def _colour(group, prop):
    if group is None:
        return None
    for element in group.iter():
        if _tag(element) in {"path", "line", "polyline", "text"}:
            value = _style_value(element, prop)
            if value and value.lower() not in {"none", "transparent"}:
                return value
    return None


def _colour_equal(a, b):
    if a is None and b is None:
        return True
    return (a or "").strip().lower() == (b or "").strip().lower()


def _set_group_colour(group, prop, colour):
    changed = False
    for element in group.iter():
        if _tag(element) not in {"path", "line", "polyline", "text"}:
            continue
        old = _style_value(element, prop)
        if prop == "stroke" and old in (None, "none") and _tag(element) == "text":
            continue
        if prop == "fill" and _tag(element) not in {"text"}:
            continue
        if not _colour_equal(old, colour):
            _set_colour(element, prop, colour)
            changed = True
    return changed


def _font_size(node):
    value = _style_value(node, "font-size")
    if not value:
        return None
    match = re.search(r"[-+]?\d+(?:\.\d+)?", value)
    return float(match.group(0)) if match else None


def _set_font_size(node, size):
    _set_style_value(node, "font-size", f"{size:g}px")


def _formula_fragments(value):
    """Yield plain/subscript fragments while leaving PDF card numbers plain."""
    prefix, separator, suffix = value.partition(" PDF#")
    fragments = []
    i = 0
    plain_start = 0
    while i < len(prefix):
        ch = prefix[i]
        is_number = ch.isdigit() and i > 0 and (prefix[i - 1].isalpha() or prefix[i - 1].isdigit() or prefix[i - 1] == ".")
        if not is_number:
            i += 1
            continue
        if plain_start < i:
            fragments.append((False, prefix[plain_start:i]))
        j = i + 1
        while j < len(prefix) and (prefix[j].isdigit() or prefix[j] == "."):
            j += 1
        fragments.append((True, prefix[i:j]))
        i = j
        plain_start = j
    if plain_start < len(prefix):
        fragments.append((False, prefix[plain_start:]))
    if not fragments:
        fragments.append((False, prefix))
    if separator:
        fragments.append((False, separator + suffix))
    return [(sub, text) for sub, text in fragments if text]


def _set_text(group, value, formula=False):
    node = _text_node(group)
    if node is None:
        return
    for child in list(node):
        node.remove(child)
    node.text = None
    if not formula:
        node.text = value
        return
    fragments = _formula_fragments(value)
    first = True
    for subscript, text in fragments:
        if subscript:
            tspan = etree.SubElement(node, "{http://www.w3.org/2000/svg}tspan")
            tspan.set("baseline-shift", "sub")
            tspan.set("font-size", "70%")
            tspan.text = text
        elif first:
            node.text = text
        else:
            # A tail keeps the rendered string intact without changing the
            # parent style or introducing a new SVG group/id.
            previous = node[-1] if len(node) else None
            if previous is None:
                node.text = (node.text or "") + text
            else:
                previous.tail = (previous.tail or "") + text
        first = False


def _num(value):
    return f"{value:.6f}".rstrip("0").rstrip(".")


def _one_decimal(value):
    quantized = Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return format(quantized, ".1f")


def _path_points(group):
    if group is None:
        return []
    for element in group.iter():
        if _tag(element) == "path" and element.get("d"):
            numbers = [float(x) for x in NUM_RE.findall(element.get("d"))]
            return list(zip(numbers[0::2], numbers[1::2]))
    return []


def _axis_bounds(root, panel, fallback):
    axes = _group(root, "axes_1" if panel == "a" else "axes_2")
    if axes is not None:
        for element in axes.iter():
            if _tag(element) != "path" or not element.get("d"):
                continue
            points = _path_points(element)
            if len(points) >= 4:
                xs = [x for x, _ in points]
                lo, hi = min(xs), max(xs)
                if hi > lo:
                    return lo, hi
    return fallback


def _group_x(group):
    node = _text_node(group)
    try:
        return float(node.get("x"))
    except (AttributeError, TypeError, ValueError):
        return None


def _set_position(node, x=None, y=None):
    if x is not None:
        node.set("x", _num(x))
    if y is not None:
        node.set("y", _num(y))
    # Matplotlib uses this redundant rotation transform.  Keep it coherent
    # when a semantic label is moved.
    if x is not None or y is not None:
        xx = float(node.get("x"))
        yy = float(node.get("y"))
        node.set("transform", f"rotate(-0 { _num(xx) } { _num(yy) })")


def _snap_tick(value):
    for digits in range(0, 4):
        scale = 10**digits
        rounded = round(value * scale) / scale
        if abs(value - rounded) < 1e-5:
            if digits == 0:
                return str(int(round(rounded)))
            return f"{rounded:.{digits}f}"
    return _num(value)


def _tick_expected(x, left, right, x_range):
    if right == left:
        return ""
    value = x_range[0] + (x - left) / (right - left) * (x_range[1] - x_range[0])
    return _snap_tick(value)


def _normalise_png(path, width_cm):
    try:
        from PIL import Image

        with Image.open(path) as image:
            dpi = image.info.get("dpi")
            if isinstance(dpi, tuple):
                dx = float(dpi[0])
            else:
                dx = float(dpi) if dpi else 0.0
            ratio_cm = image.width / dx * 2.54 if dx else 0.0
            return dx, ratio_cm, image.width
    except Exception:
        return 0.0, 0.0, 0


def _export_png(svg_path, png_path, dpi=600):
    import pymupdf

    svg = svg_path.read_text(encoding="utf-8")
    if "<svg " in svg:
        svg = svg.replace("<svg ", '<svg stroke-linejoin="round" ', 1)
    document = pymupdf.open(stream=svg.encode("utf-8"), filetype="svg")
    try:
        pixmap = document[0].get_pixmap(dpi=dpi, alpha=False)
        pixmap.set_dpi(dpi, dpi)
        pixmap.save(str(png_path))
    finally:
        document.close()


def _issue(issues, element, problem, fix):
    item = {"element": element, "problem": problem, "fix": fix}
    if item not in issues:
        issues.append(item)


def repair(package_dir: Path, output_dir: Path):
    package_dir = package_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    data = json.loads((package_dir / "data.json").read_text(encoding="utf-8"))
    source_svg = package_dir / "figure.svg"
    source_png = package_dir / "figure.png"
    parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False)
    tree = etree.parse(str(source_svg), parser)
    root = tree.getroot()
    issues = []

    curves_a = {i: _group(root, f"curve-a{i}") for i in range(1, len(data.get("samples", [])) + 1)}
    curves_b = {i: _group(root, f"curve-b{i}") for i in curves_a}
    points = {i: _path_points(group) for i, group in curves_a.items()}
    nonempty = [p for p in points.values() if p]
    left = min((p[0][0] for p in nonempty), default=0.0)
    right = max((p[-1][0] for p in nonempty), default=1.0)
    panel_bounds = {"a": _axis_bounds(root, "a", (left, right))}
    bpoints = [p for p in (_path_points(group) for group in curves_b.values()) if p]
    panel_bounds["b"] = _axis_bounds(
        root,
        "b",
        (
            min((p[0][0] for p in bpoints), default=left),
            max((p[-1][0] for p in bpoints), default=right),
        ),
    )

    # Curves carry the strongest colour evidence.  When the two panel curves
    # agree, use that colour.  If one curve was corrupted, a weighted consensus
    # over the other curve and semantic handles prevents propagating the bad
    # colour.  Paths are never regenerated, only their stroke colour can change.
    for i, sample in enumerate(data.get("samples", []), 1):
        observations = [
            (_colour(curves_a.get(i), "stroke"), 3),
            (_colour(curves_b.get(i), "stroke"), 3),
            (_colour(_group(root, f"sticks-{i}"), "stroke"), 2),
            (_colour(_group(root, f"leghandle-{i}"), "stroke"), 2),
            (_colour(_group(root, f"name-{i}"), "fill"), 1),
            (_colour(_group(root, f"legend-{i}"), "fill"), 1),
            (_colour(_group(root, f"card-{i}"), "fill"), 1),
        ]
        weights = {}
        display = {}
        for colour, weight in observations:
            if not colour:
                continue
            key = colour.strip().lower()
            weights[key] = weights.get(key, 0) + weight
            display.setdefault(key, colour)
        canonical = display[max(weights, key=weights.get)] if weights else "#000000"
        roles = [
            (f"curve-a{i}", "stroke"),
            (f"curve-b{i}", "stroke"),
            (f"sticks-{i}", "stroke"),
            (f"leghandle-{i}", "stroke"),
            (f"name-{i}", "fill"),
            (f"legend-{i}", "fill"),
            (f"card-{i}", "fill"),
        ]
        for ident, prop in roles:
            group = _group(root, ident)
            if group is None:
                continue
            old = _colour(group, prop)
            if not _colour_equal(old, canonical):
                _set_group_colour(group, prop, canonical)
                _issue(issues, ident, "样品颜色与同一样品曲线不一致", "统一为该样品曲线的颜色")

    # Text values are authoritative in data.json and in the fixed template.
    expected = {}
    formula_ids = set()
    for i, sample in enumerate(data.get("samples", []), 1):
        expected[f"name-{i}"] = sample.get("name", "")
        expected[f"legend-{i}"] = sample.get("name", "")
        formula_ids.update({f"name-{i}", f"legend-{i}"})
        for j, peak in enumerate(sample.get("peaks", []), 1):
            expected[f"plabel-{i}-{j}"] = _one_decimal(peak)
        if sample.get("card") is not None:
            expected[f"card-{i}"] = sample["card"].get("name", "")
            formula_ids.add(f"card-{i}")
    expected.update(
        {
            "xlabel-a": "2θ (°)",
            "xlabel-b": "2θ (°)",
            "ylabel-a": "Intensity (a.u.)",
            "ylabel-b": "Intensity (a.u.)",
            "panel-a": "(a)",
            "panel-b": "(b)",
        }
    )

    for ident, value in expected.items():
        group = _group(root, ident)
        if group is None:
            continue
        old = _text_value(group)
        if old != value:
            _set_text(group, value, formula=ident in formula_ids)
            _issue(issues, ident, "文字或数值与题目数据不一致", f"改为 {value}")
        elif ident in formula_ids and any(ch.isdigit() for ch in value):
            # A plain chemical formula is not compliant even when its visible
            # text is otherwise correct.  XML text remains identical after the
            # tspan conversion, so this check is deliberately structural.
            node = _text_node(group)
            has_subscript = any(_tag(child) == "tspan" and child.get("baseline-shift") == "sub" for child in node) if node is not None else False
            if not has_subscript:
                _set_text(group, value, formula=True)
                _issue(issues, ident, "化学式计量数未使用下标排版", "将化学式中的计量数设为下标，卡片号保持普通字体")

    # Repair numeric tick text from its physical SVG position and data range.
    for panel in ("a", "b"):
        x_range = data.get("panels", {}).get(panel, {}).get("x_range")
        if not x_range:
            continue
        panel_left, panel_right = panel_bounds[panel]
        tick_groups = []
        for k in range(1, 100):
            group = _group(root, f"xtick-{panel}{k}")
            if group is None:
                break
            tick_groups.append((k, group))
        for k, group in tick_groups:
            node = _text_node(group)
            if node is None:
                continue
            x = _group_x(group)
            if x is None:
                continue
            value = _tick_expected(x, panel_left, panel_right, x_range)
            if _text_value(group) != value:
                _set_text(group, value)
                _issue(issues, f"xtick-{panel}{k}", "坐标刻度文字与横坐标范围不一致", f"改为 {value}")

    # Keep text in the journal's 6--8 px working range (panel letters are
    # allowed the slightly larger matplotlib default used by the template).
    for element in root.xpath("//*[@id]"):
        ident = element.get("id")
        if not ident or not SEMANTIC_RE.match(ident):
            continue
        node = _text_node(element)
        if node is None:
            continue
        size = _font_size(node)
        lo, hi = (6.0, 10.0) if ident.startswith("panel-") else (6.0, 8.0)
        if size is None or size < lo or size > hi:
            _set_font_size(node, 8 if ident.startswith("panel-") else 7)
            _issue(issues, ident, "字号不符合 6–8 pt 排版要求", "调整为模板允许范围内的字号")

    # Peak labels are anchored to the corresponding data peak.  Only visibly
    # displaced labels are moved, which protects correct coordinates.
    xmin, xmax = data.get("panels", {}).get("a", {}).get("x_range", [0, 1])
    left, right = panel_bounds["a"]
    for i, sample in enumerate(data.get("samples", []), 1):
        curve_points = points.get(i, [])
        if not curve_points:
            continue
        for j, peak in enumerate(sample.get("peaks", []), 1):
            group = _group(root, f"plabel-{i}-{j}")
            node = _text_node(group)
            if group is None or node is None:
                continue
            expected_x = left + (float(peak) - xmin) / (xmax - xmin) * (right - left)
            near = [y for x, y in curve_points if abs(x - expected_x) <= max(2.0, (right - left) / 500.0)]
            if not near:
                near = [y for x, y in curve_points if abs(x - expected_x) == min(abs(px - expected_x) for px, _ in curve_points)]
            peak_y = min(near)
            current_x = _group_x(group)
            try:
                current_y = float(node.get("y"))
            except (TypeError, ValueError):
                current_y = math.nan
            displaced_x = current_x is None or abs(current_x - expected_x) > 1.5
            displaced_y = not math.isfinite(current_y) or current_y < peak_y - 14 or current_y > peak_y - 1
            if displaced_x or displaced_y:
                _set_position(node, expected_x, peak_y - 5.0)
                _issue(issues, f"plabel-{i}-{j}", "峰位标签未位于对应曲线峰顶上方", "按 data.json 峰位重新锚定标签")

    # A low-resolution/missing-DPI source image is a real input issue.  The
    # output is always freshly rendered at 600 dpi below.
    width_cm = float(data.get("width_cm", 0.0))
    source_dpi, source_ratio, _ = _normalise_png(source_png, width_cm)
    if source_dpi < 300 or abs(source_ratio - width_cm) > 0.03:
        _issue(issues, "figure.png", "原位图分辨率或尺寸元数据不符合 300 dpi 要求", "从修复后的 SVG 以 600 dpi 重新导出并写入 DPI 元数据")

    output_svg = output_dir / "figure.svg"
    output_png = output_dir / "figure.png"
    output_issues = output_dir / "issues.json"
    tree.write(str(output_svg), encoding="utf-8", xml_declaration=False, pretty_print=False)
    _export_png(output_svg, output_png, dpi=600)
    output_issues.write_text(json.dumps(issues, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return issues


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: python fix_figure.py <图稿包目录> <输出目录>", file=sys.stderr)
        return 2
    issues = repair(Path(argv[1]), Path(argv[2]))
    print(json.dumps({"issues": len(issues), "outputs": ["figure.svg", "figure.png", "issues.json"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
