#!/usr/bin/env python3
"""Validate the structural contract of a live Skill result without judging science."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_output_path(root: Path, value: str) -> Path:
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        fail(f"invalid output path {value!r}")
    path = (root / value).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        fail(f"path escapes output root: {value}")
    return path


def main() -> int:
    output = Path(sys.argv[1] if len(sys.argv) > 1 else "/app/output").resolve()
    result_path = output / "result.json"
    if not result_path.is_file():
        fail("result.json is missing")
    try:
        result = json.loads(result_path.read_bytes().decode("utf-8-sig"))
    except Exception as exc:
        fail(f"result.json is not valid UTF-8 JSON: {exc}")
    if not isinstance(result, dict):
        fail("result.json must contain an object")
    if not result.get("case_id"):
        fail("case_id is missing")
    if result.get("status") not in {"complete", "partial", "needs_review", "blocked"}:
        fail("status must be complete, partial, needs_review, or blocked")
    for field in ("deliverable", "preserved_facts", "evidence_map", "change_log"):
        if field not in result:
            fail(f"required contract field is missing: {field}")
    paths: list[str] = []
    for key in ("deliverable", "preserved_facts", "change_log"):
        value = result[key]
        if isinstance(value, str):
            paths.append(value)
    evidence_map = result.get("evidence_map")
    if isinstance(evidence_map, str):
        paths.append(evidence_map)
    elif isinstance(evidence_map, list):
        paths.extend(p for p in evidence_map if isinstance(p, str))
    for artifact in result.get("artifacts", []):
        if not isinstance(artifact, dict) or not isinstance(artifact.get("path"), str):
            fail("every artifact needs a relative path")
        paths.append(artifact["path"])
        target = safe_output_path(output, artifact["path"])
        if not target.is_file():
            fail(f"artifact is missing: {artifact['path']}")
        if artifact.get("sha256") and artifact["sha256"] != sha256(target):
            fail(f"artifact hash mismatch: {artifact['path']}")
    for value in paths:
        target = safe_output_path(output, value)
        if not target.is_file():
            fail(f"declared output is missing: {value}")
    for key in ("sources", "claims", "checks", "uncertainty", "human_confirmation"):
        if key in result and not isinstance(result[key], list):
            fail(f"{key} must be an array")
    claim_ids = {c.get("claim_id") for c in result.get("claims", []) if isinstance(c, dict)}
    if len(claim_ids) != len([c for c in result.get("claims", []) if isinstance(c, dict)]):
        fail("claim IDs are duplicated or missing")
    print(json.dumps({"ok": True, "case_id": result["case_id"], "status": result["status"],
                      "checked_paths": len(set(paths))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
