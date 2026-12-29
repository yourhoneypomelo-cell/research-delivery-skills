#!/usr/bin/env python3
"""Validate the local result contract without judging scientific correctness."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

STATUSES = {"complete", "partial", "needs_review", "blocked"}
CHECK_STATUSES = {"passed", "failed", "not_run", "blocked", "inconclusive"}
REQUIRED = {"case_id", "status", "objective", "artifacts", "sources", "changes", "checks", "uncertainty", "human_confirmation", "runtime"}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def validate(root: Path) -> list[str]:
    errors: list[str] = []
    result_path = root / "result.json"
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"result.json is not valid UTF-8 JSON: {exc}"]
    missing = sorted(REQUIRED - set(result))
    if missing:
        errors.append("missing fields: " + ", ".join(missing))
    if not isinstance(result.get("case_id"), str) or not result.get("case_id"):
        errors.append("case_id must be a non-empty string")
    if result.get("status") not in STATUSES:
        errors.append("status is unsupported")
    for name in ("artifacts", "sources", "changes", "checks", "uncertainty", "human_confirmation"):
        if name in result and not isinstance(result[name], list):
            errors.append(f"{name} must be an array")
    seen: set[str] = set()
    for i, item in enumerate(result.get("artifacts", [])):
        if not isinstance(item, dict):
            errors.append(f"artifacts[{i}] must be an object")
            continue
        rel = item.get("path")
        if not isinstance(rel, str) or not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
            errors.append(f"artifacts[{i}] has an unsafe relative path")
            continue
        if rel in seen:
            errors.append(f"duplicate artifact path: {rel}")
        seen.add(rel)
        target = root / rel
        if not target.is_file():
            errors.append(f"missing artifact: {rel}")
        elif item.get("sha256") and item["sha256"] != digest(target):
            errors.append(f"hash mismatch: {rel}")
    for i, item in enumerate(result.get("checks", [])):
        if not isinstance(item, dict) or not item.get("name") or item.get("status") not in CHECK_STATUSES:
            errors.append(f"checks[{i}] needs a name and supported status")
    return errors


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: validate_result.py OUTPUT_DIR", file=sys.stderr)
        return 2
    errors = validate(Path(sys.argv[1]).resolve())
    if errors:
        print("FAIL")
        print("\n".join("- " + e for e in errors))
        return 1
    print("PASS structural result contract")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
