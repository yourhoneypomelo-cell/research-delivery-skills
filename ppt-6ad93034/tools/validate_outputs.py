#!/usr/bin/env python3
"""Dependency-free structural checks for an academic slide Skill output.

This checker deliberately does not claim visual or scientific correctness. It checks the
artifacts that can be checked without opening an Office application and returns non-zero when a
required structural condition is absent.
"""

from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree


SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_ -]?key|access[_ -]?token|secret|password)\s*[:=]"),
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{16,}"),
]


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def pptx_slide_count(path: Path) -> int:
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        if "[Content_Types].xml" not in names or "ppt/presentation.xml" not in names:
            raise ValueError("missing Office presentation XML")
        slide_names = [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        # Validate at least the presentation XML is well formed.
        ElementTree.fromstring(zf.read("ppt/presentation.xml"))
        return len(slide_names)


def walk_text(root: Path):
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".json", ".md", ".txt", ".xml", ".log", ".jsonl"}:
            try:
                yield path, path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    root = Path(argv[0] if argv else "/app/output")
    result_path = root / "result.json"
    errors = []
    warnings = []
    required = {
        "case_id",
        "status",
        "editable_source",
        "export_artifact",
        "content_map",
        "compliance_checks",
        "exceptions",
    }
    result = None
    if not result_path.is_file():
        errors.append("missing result.json")
    else:
        try:
            result = read_json(result_path)
            missing = sorted(required.difference(result))
            if missing:
                errors.append("result.json missing fields: " + ", ".join(missing))
            if result.get("status") not in {"success", "partial", "failed"}:
                errors.append("result.json has invalid status")
            if not isinstance(result.get("exceptions"), list):
                errors.append("result.json exceptions must be an array")
        except Exception as exc:  # pragma: no cover - diagnostic path
            errors.append(f"invalid result.json: {exc}")

    pptx = root / "presentation.pptx"
    slide_count = None
    if not pptx.is_file():
        errors.append("missing presentation.pptx")
    else:
        try:
            slide_count = pptx_slide_count(pptx)
            if slide_count == 0:
                errors.append("presentation.pptx contains no slides")
        except Exception as exc:
            errors.append(f"invalid presentation.pptx: {exc}")

    pdf = root / "presentation.pdf"
    if not pdf.is_file() or pdf.stat().st_size == 0:
        errors.append("missing or empty presentation.pdf")

    previews = sorted((root / "previews").glob("slide-*.png")) if (root / "previews").is_dir() else []
    if slide_count is not None and len(previews) != slide_count:
        errors.append(f"preview count {len(previews)} does not match slide count {slide_count}")

    content_map_path = root / "content_map.json"
    if not content_map_path.is_file():
        errors.append("missing content_map.json")
    else:
        try:
            cmap = read_json(content_map_path)
            entries = cmap.get("slides") if isinstance(cmap, dict) else cmap
            if not isinstance(entries, list):
                errors.append("content_map.json must contain a slides array")
            elif slide_count is not None and len(entries) != slide_count:
                errors.append(f"content map entries {len(entries)} do not match slide count {slide_count}")
            else:
                for i, entry in enumerate(entries or [], 1):
                    if not isinstance(entry, dict):
                        errors.append(f"content map slide {i} is not an object")
                        continue
                    for field in ("slide_id", "claim", "source_refs"):
                        if not entry.get(field):
                            errors.append(f"content map slide {i} lacks {field}")
        except Exception as exc:
            errors.append(f"invalid content_map.json: {exc}")

    for path, text in walk_text(root):
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(f"possible credential string in {path.name}")
                break

    if result and slide_count is not None:
        declared = result.get("content_map", {}).get("slide_count") if isinstance(result.get("content_map"), dict) else None
        if declared is not None and declared != slide_count:
            errors.append(f"result declares slide_count={declared}, measured {slide_count}")

    summary = {
        "root": str(root),
        "measured_slide_count": slide_count,
        "preview_count": len(previews),
        "errors": errors,
        "warnings": warnings,
        "passed": not errors,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
