#!/usr/bin/env python3
"""Check the text-only Skill package before it is handed to a runtime."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def main(argv=None) -> int:
    root = Path((argv or sys.argv[1:] or [Path(__file__).parents[1]])[0])
    required = [
        "SKILL.md",
        "SUBMISSION.md",
        "GITHUB_URL.txt",
        "PACKAGE_MANIFEST.json",
        "examples/minimal-input.json",
        "examples/minimal-output.json",
        "tools/validate_outputs.py",
        "tools/validate_package.py",
        "scripts/talk.py",
        "references/talk.md",
    ]
    errors = []
    for rel in required:
        p = root / rel
        if not p.is_file() or p.stat().st_size == 0:
            errors.append(f"missing or empty {rel}")
        elif p.suffix.lower() in {".md", ".txt", ".json", ".py"}:
            try:
                p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                errors.append(f"not UTF-8 text: {rel}")

    skill = (root / "SKILL.md").read_text(encoding="utf-8") if (root / "SKILL.md").is_file() else ""
    if not re.match(r"^---\nname:\s*[^\n]+\ndescription:\s*[^\n]+\n---\n", skill):
        errors.append("SKILL.md lacks valid name and description frontmatter")
    for token in ("/input/case.json", "/app/output", "presentation.pptx", "result.json", "content_map.json"):
        if token not in skill:
            errors.append(f"SKILL.md does not describe {token}")

    for p in root.rglob("*"):
        if p.is_file() and p.name != "PACKAGE_MANIFEST.json":
            if p.suffix.lower() not in {".md", ".txt", ".json", ".py"}:
                errors.append(f"non-text submission file: {p.relative_to(root)}")

    manifest_path = root / "PACKAGE_MANIFEST.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("challenge_id") != "ppt-6ad93034":
                errors.append("manifest challenge_id does not match this local run")
        except Exception as exc:
            errors.append(f"invalid PACKAGE_MANIFEST.json: {exc}")

    report = {"root": str(root), "errors": errors, "passed": not errors}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
