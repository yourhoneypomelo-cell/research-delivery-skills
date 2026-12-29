#!/usr/bin/env python3
"""Validate the structure and hashes of a live Skill result.

This tool deliberately does not judge scientific truth, citation quality, or whether a
human reviewer would accept the proposal. It checks only the durable file contract.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any


STATUSES = {"complete", "partial", "needs_review", "blocked"}
CHECK_STATUSES = {"passed", "failed", "not_run", "warning"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def load_json(path: Path, errors: list[str]) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        fail(errors, f"missing JSON file: {path}")
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        fail(errors, f"invalid JSON {path}: {exc}")
    return None


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    errors: list[str] = []
    result_path = root / "result.json"
    result = load_json(result_path, errors)
    if not isinstance(result, dict):
        fail(errors, "result.json must contain an object")
        result = {}

    required = {
        "case_id",
        "status",
        "objective",
        "deliverable",
        "preserved_facts",
        "evidence_map",
        "change_log",
        "artifacts",
        "checks",
        "uncertainty",
        "human_confirmation",
        "runtime",
    }
    for key in sorted(required - result.keys()):
        fail(errors, f"result.json missing required field: {key}")

    if not result.get("case_id"):
        fail(errors, "case_id must be non-empty")
    if result.get("status") not in STATUSES:
        fail(errors, f"invalid status: {result.get('status')!r}")
    for key in ("preserved_facts", "artifacts", "checks", "uncertainty", "human_confirmation"):
        if key in result and not isinstance(result[key], list):
            fail(errors, f"{key} must be a list")
    if "runtime" in result and not isinstance(result["runtime"], dict):
        fail(errors, "runtime must be an object")

    deliverable = result.get("deliverable")
    if not isinstance(deliverable, str) or not deliverable:
        fail(errors, "deliverable must be a relative path")
    elif Path(deliverable).is_absolute():
        fail(errors, "deliverable must be relative to /app/output")
    elif not (root / deliverable).is_file():
        fail(errors, f"deliverable does not exist: {deliverable}")

    for field in ("evidence_map", "change_log"):
        value = result.get(field)
        if not isinstance(value, str) or not value:
            fail(errors, f"{field} must be a relative path")
        elif Path(value).is_absolute():
            fail(errors, f"{field} must be relative to /app/output")
        elif not (root / value).is_file():
            fail(errors, f"{field} file does not exist: {value}")

    artifacts = result.get("artifacts", [])
    artifact_paths: set[str] = set()
    if isinstance(artifacts, list):
        for index, artifact in enumerate(artifacts):
            if not isinstance(artifact, dict):
                fail(errors, f"artifacts[{index}] must be an object")
                continue
            path_value = artifact.get("path")
            digest_value = artifact.get("sha256")
            if not isinstance(path_value, str) or not path_value:
                fail(errors, f"artifacts[{index}].path must be non-empty")
                continue
            if Path(path_value).is_absolute():
                fail(errors, f"artifacts[{index}].path must be relative: {path_value}")
                continue
            if path_value in artifact_paths:
                fail(errors, f"duplicate artifact path: {path_value}")
            artifact_paths.add(path_value)
            actual_path = root / path_value
            if not actual_path.is_file():
                fail(errors, f"artifact does not exist: {path_value}")
                continue
            if not isinstance(digest_value, str) or len(digest_value) != 64:
                fail(errors, f"artifact {path_value} has no SHA-256")
            elif sha256(actual_path) != digest_value:
                fail(errors, f"artifact hash mismatch: {path_value}")

    checks = result.get("checks", [])
    if isinstance(checks, list):
        if not checks:
            fail(errors, "checks must contain at least one record")
        for index, check in enumerate(checks):
            if not isinstance(check, dict):
                fail(errors, f"checks[{index}] must be an object")
                continue
            for key in ("name", "method", "status"):
                if not check.get(key):
                    fail(errors, f"checks[{index}] missing {key}")
            if check.get("status") not in CHECK_STATUSES:
                fail(errors, f"checks[{index}] has invalid status: {check.get('status')!r}")

    if result.get("status") == "complete":
        if any(isinstance(item, dict) and item.get("status") == "failed" for item in checks):
            fail(errors, "complete result cannot contain a failed check")
        if not isinstance(result.get("uncertainty"), list):
            fail(errors, "complete result must include an uncertainty list")

    summary = {
        "root": str(root),
        "status": result.get("status"),
        "artifact_count": len(artifacts) if isinstance(artifacts, list) else 0,
        "check_count": len(checks) if isinstance(checks, list) else 0,
        "valid": not errors,
        "errors": errors,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
