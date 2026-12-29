#!/usr/bin/env python3
"""Small, dependency-free helpers for the scientific-figure skill.

The helper never invents scientific content. It inventories files, validates an
SVG's basic structure, checks result paths, and can render a tiny semantic SVG
from JSON elements when a caller explicitly supplies the elements.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path
from typing import Any, Dict, Iterable, List


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inventory(root: Path, output: Path | None = None) -> Dict[str, Any]:
    root = root.resolve()
    rows: List[Dict[str, Any]] = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        if output is not None and output.resolve() in path.resolve().parents:
            continue
        rel = path.relative_to(root).as_posix()
        rows.append({
            "path": rel,
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "media_type": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
        })
    return {"root": str(root), "files": rows}


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def validate_svg(path: Path) -> Dict[str, Any]:
    result: Dict[str, Any] = {"path": str(path), "status": "pass", "checks": []}
    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except Exception as exc:  # pragma: no cover - depends on malformed input
        return {"path": str(path), "status": "fail", "error": f"XML parse failed: {exc}"}
    if _local_name(root.tag) != "svg":
        result["status"] = "fail"
        result["checks"].append("root element is not svg")
    for attr in ("width", "height", "viewBox"):
        if not root.attrib.get(attr):
            result["status"] = "fail"
            result["checks"].append(f"missing root {attr}")
    texts = [node for node in root.iter() if _local_name(node.tag) == "text"]
    groups = [node for node in root.iter() if _local_name(node.tag) == "g"]
    if not texts:
        result["status"] = "fail"
        result["checks"].append("no text elements")
    if not groups:
        result["status"] = "fail"
        result["checks"].append("no semantic groups")
    ids = [node.attrib.get("id") for node in root.iter() if node.attrib.get("id")]
    if len(ids) != len(set(ids)):
        result["status"] = "fail"
        result["checks"].append("duplicate element ids")
    if result["status"] == "pass":
        result["checks"] = ["well-formed XML", "width/height/viewBox present", "text present", "semantic groups present", "ids unique"]
    return result


def validate_result(result_path: Path, output_root: Path | None = None) -> Dict[str, Any]:
    try:
        data = json.loads(result_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return {"status": "fail", "error": f"result JSON unreadable: {exc}"}
    required = ["case_id", "status", "primary_result", "uncertainty", "validation"]
    missing = [key for key in required if key not in data]
    checks: List[str] = []
    if missing:
        return {"status": "fail", "missing_fields": missing}
    if output_root is None:
        output_root = result_path.parent
    paths: List[str] = []
    primary = data.get("primary_result") or {}
    if primary.get("source_file"):
        paths.append(primary["source_file"])
    for item in primary.get("exports", []) or []:
        if isinstance(item, dict) and item.get("path"):
            paths.append(item["path"])
    missing_paths = []
    for rel in paths:
        candidate = (output_root / rel).resolve()
        try:
            candidate.relative_to(output_root.resolve())
        except ValueError:
            missing_paths.append(f"outside output: {rel}")
            continue
        if not candidate.is_file():
            missing_paths.append(rel)
    if missing_paths:
        return {"status": "fail", "missing_artifacts": missing_paths}
    checks.append("required result fields present")
    checks.append("declared artifact paths exist below output")
    return {"status": "pass", "checks": checks, "case_id": data["case_id"]}


def render_svg(svg: Path, out_dir: Path) -> Dict[str, Any]:
    """Try installed renderers in a deterministic order, without network access."""
    out_dir.mkdir(parents=True, exist_ok=True)
    attempts = []
    for command in ("rsvg-convert", "inkscape", "magick"):
        executable = shutil.which(command)
        if not executable:
            continue
        try:
            if command == "rsvg-convert":
                png = out_dir / (svg.stem + ".png")
                pdf = out_dir / (svg.stem + ".pdf")
                subprocess.run([executable, str(svg), "-o", str(png)], check=True, capture_output=True, text=True)
                subprocess.run([executable, str(svg), "-f", "pdf", "-o", str(pdf)], check=True, capture_output=True, text=True)
            elif command == "inkscape":
                png = out_dir / (svg.stem + ".png")
                pdf = out_dir / (svg.stem + ".pdf")
                subprocess.run([executable, str(svg), "--export-type=png", f"--export-filename={png}"], check=True, capture_output=True, text=True)
                subprocess.run([executable, str(svg), "--export-type=pdf", f"--export-filename={pdf}"], check=True, capture_output=True, text=True)
            else:
                png = out_dir / (svg.stem + ".png")
                pdf = out_dir / (svg.stem + ".pdf")
                subprocess.run([executable, str(svg), str(png)], check=True, capture_output=True, text=True)
                subprocess.run([executable, str(svg), str(pdf)], check=True, capture_output=True, text=True)
            return {"status": "pass", "renderer": command, "outputs": [str(png), str(pdf)]}
        except Exception as exc:
            attempts.append({"renderer": command, "error": str(exc)})
    return {"status": "not_run", "reason": "no working SVG renderer", "attempts": attempts}


def _svg_text(x: float, y: float, text: str, element_id: str, size: int = 18, weight: str = "400") -> str:
    return f'<text id="{escape(element_id)}" x="{x:g}" y="{y:g}" font-family="DejaVu Sans,Arial,sans-serif" font-size="{size}px" font-weight="{weight}" fill="#111827">{escape(text)}</text>'


def make_svg(path: Path, spec: Dict[str, Any]) -> None:
    """Create a simple editable SVG from explicit elements in a JSON spec.

    This is a layout helper. Scientific relationships and values must be
    supplied by the caller with provenance and are never generated here.
    """
    width = int(spec.get("width", 1200))
    height = int(spec.get("height", 800))
    title = str(spec.get("title", "Scientific figure"))
    elements = spec.get("elements", [])
    metadata = json.dumps(spec.get("metadata", {}), ensure_ascii=False, sort_keys=True)
    chunks = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">']
    chunks.append(f"<title>{escape(title)}</title>")
    chunks.append(f"<metadata>{escape(metadata)}</metadata>")
    chunks.append('<style>.box{fill:#eef2ff;stroke:#334155;stroke-width:2}.line{stroke:#334155;stroke-width:2;fill:none}.muted{fill:#475569}</style>')
    chunks.append('<g id="background"><rect id="canvas" x="0" y="0" width="100%" height="100%" fill="#ffffff"/></g>')
    chunks.append('<g id="data-layer">')
    for item in elements:
        kind = item.get("kind", "box")
        eid = str(item.get("id", "element"))
        if kind == "box":
            x, y = float(item.get("x", 0)), float(item.get("y", 0))
            w, h = float(item.get("width", 180)), float(item.get("height", 80))
            chunks.append(f'<rect id="{escape(eid)}" class="box" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="10"/>')
            chunks.append(_svg_text(x + 12, y + 32, str(item.get("label", eid)), eid + "_label"))
        elif kind == "text":
            chunks.append(_svg_text(float(item.get("x", 0)), float(item.get("y", 0)), str(item.get("label", "")), eid, int(item.get("size", 18)), str(item.get("weight", "400"))))
    chunks.append('</g><g id="relationships">')
    for item in elements:
        if item.get("kind") == "line":
            eid = str(item.get("id", "line"))
            chunks.append(f'<line id="{escape(eid)}" class="line" x1="{float(item.get("x1", 0)):g}" y1="{float(item.get("y1", 0)):g}" x2="{float(item.get("x2", 0)):g}" y2="{float(item.get("y2", 0)):g}"/>')
    chunks.append('</g><g id="labels"><text id="figure_title" x="40" y="42" font-family="DejaVu Sans,Arial,sans-serif" font-size="26px" font-weight="700" fill="#0f172a">' + escape(title) + '</text></g>')
    chunks.append('</svg>')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(chunks) + "\n", encoding="utf-8")


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_inv = sub.add_parser("inventory")
    p_inv.add_argument("root", type=Path)
    p_inv.add_argument("--out", type=Path, required=True)
    p_val = sub.add_parser("validate")
    p_val.add_argument("--source", type=Path, required=True)
    p_val.add_argument("--result", type=Path, required=True)
    p_val.add_argument("--output-root", type=Path)
    p_render = sub.add_parser("render")
    p_render.add_argument("--source", type=Path, required=True)
    p_render.add_argument("--out-dir", type=Path, required=True)
    p_svg = sub.add_parser("svg")
    p_svg.add_argument("--spec", type=Path, required=True)
    p_svg.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "inventory":
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(inventory(args.root), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    if args.command == "validate":
        report = {"svg": validate_svg(args.source), "result": validate_result(args.result, args.output_root)}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if all(v.get("status") == "pass" for v in report.values()) else 2
    if args.command == "render":
        print(json.dumps(render_svg(args.source, args.out_dir), ensure_ascii=False, indent=2))
        return 0
    if args.command == "svg":
        make_svg(args.out, json.loads(args.spec.read_text(encoding="utf-8-sig")))
        print(json.dumps({"status": "pass", "output": str(args.out)}, ensure_ascii=False))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
