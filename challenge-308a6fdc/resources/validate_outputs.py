#!/usr/bin/env python3
"""Deterministic integrity check for the text-only academic-writing package."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
REQUIRED = ("SKILL.md", "SUBMISSION.md", "GITHUB_URL.txt")
FINAL = ("manuscript.md", "evidence_map.md", "change_log.md", "review_checklist.md", "result.json")


def main() -> int:
    errors: list[str] = []
    for name in REQUIRED:
        if not (BASE / name).is_file():
            errors.append(f"missing package file: {name}")
    runtime_output = Path("/app/output")
    package_only = "--package-only" in sys.argv[1:] or not (runtime_output / "result.json").is_file()
    if not package_only:
        for name in FINAL:
            if not (runtime_output / name).is_file():
                errors.append(f"missing runtime/final file: {name}")
    skill = (BASE / "SKILL.md").read_text(encoding="utf-8") if (BASE / "SKILL.md").is_file() else ""
    if not re.match(r"^---\nname:\s*[^\n]+\ndescription:\s*[^\n]+\n---\n", skill):
        errors.append("SKILL.md does not start with valid name/description frontmatter")
    output = runtime_output
    result_path = output / "result.json"
    if result_path.is_file() and not package_only:
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
            if not result.get("case_id"):
                errors.append("result.json has no case_id")
            for name in ("manuscript.md", "evidence_map.md", "change_log.md"):
                if not (output / name).is_file():
                    errors.append(f"result.json runtime check: missing {name}")
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"result.json is not valid UTF-8 JSON: {exc}")
    report = {"base": str(BASE), "package_only": package_only, "errors": errors, "ok": not errors}
    # ASCII escaping keeps the report printable even when the package lives in
    # a Windows path whose console code page cannot encode the directory name.
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
