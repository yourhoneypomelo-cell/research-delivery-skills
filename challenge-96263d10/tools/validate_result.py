#!/usr/bin/env python3
"""Validate the structural contract of a live academic-adaptation result.

This checker deliberately does not claim that formatting, scientific content, or visual
rendering is correct. It only catches missing fields, broken relative artifact paths, and
unsupported status values. It has no network access and reads no secrets.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List


ALLOWED_STATUS = {"complete", "partial", "needs_review", "blocked"}
REQUIRED_TOP = {
    "case_id",
    "status",
    "objective",
    "artifacts",
    "format_spec",
    "sources",
    "changes",
    "checks",
    "uncertainty",
    "human_confirmation",
    "runtime",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fail(errors: List[str], message: str) -> None:
    errors.append(message)


def validate(root: Path, result_path: Path) -> List[str]:
    errors: List[str] = []
    try:
        data: Dict[str, Any] = json.loads(result_path.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - defensive CLI boundary
        return [f"result.json is not valid UTF-8 JSON: {exc}"]

    missing = sorted(REQUIRED_TOP - set(data))
    if missing:
        fail(errors, "missing top-level fields: " + ", ".join(missing))
    if not isinstance(data.get("case_id"), str) or not data.get("case_id"):
        fail(errors, "case_id must be a non-empty string")
    if data.get("status") not in ALLOWED_STATUS:
        fail(errors, "status must be one of " + ", ".join(sorted(ALLOWED_STATUS)))
    for field in ("artifacts", "sources", "changes", "checks", "uncertainty", "human_confirmation"):
        if field in data and not isinstance(data[field], list):
            fail(errors, f"{field} must be an array")
    if not isinstance(data.get("format_spec"), dict):
        fail(errors, "format_spec must be an object")
    if not isinstance(data.get("runtime"), dict):
        fail(errors, "runtime must be an object")

    seen = set()
    for index, artifact in enumerate(data.get("artifacts", [])):
        if not isinstance(artifact, dict):
            fail(errors, f"artifacts[{index}] must be an object")
            continue
        rel = artifact.get("path")
        if not isinstance(rel, str) or not rel or Path(rel).is_absolute():
            fail(errors, f"artifacts[{index}].path must be a relative path")
            continue
        normalized = Path(rel)
        if any(part == ".." for part in normalized.parts):
            fail(errors, f"artifacts[{index}].path escapes /app/output")
            continue
        if rel in seen:
            fail(errors, f"duplicate artifact path: {rel}")
        seen.add(rel)
        target = root / normalized
        if not target.is_file():
            fail(errors, f"artifact does not exist: {rel}")
            continue
        recorded = artifact.get("sha256")
        if recorded is not None and recorded != sha256(target):
            fail(errors, f"artifact hash mismatch: {rel}")

    for index, check in enumerate(data.get("checks", [])):
        if not isinstance(check, dict):
            fail(errors, f"checks[{index}] must be an object")
            continue
        if not check.get("name") or check.get("status") not in {
            "passed", "failed", "not_run", "blocked", "inconclusive"
        }:
            fail(errors, f"checks[{index}] needs name and a supported status")

    return errors


def main(argv: List[str]) -> int:
    if len(argv) != 2:
        print("usage: validate_result.py /app/output", file=sys.stderr)
        return 2
    root = Path(argv[1]).resolve()
    result_path = root / "result.json"
    if not result_path.is_file():
        print(f"missing {result_path}", file=sys.stderr)
        return 2
    errors = validate(root, result_path)
    if errors:
        print("FAIL")
        for error in errors:
            print(f"- {error}")
        return 1
    print("PASS structural result contract")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

