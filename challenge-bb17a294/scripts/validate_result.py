#!/usr/bin/env python3
"""Validate a live case result without judging translation quality.

The evaluator supplies the case. This script checks contract preservation,
artifact containment, and basic provenance fields. It never manufactures a
result and it never reads another case.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        fail(f"cannot read JSON {path}: {exc}")


def contract_keys(contract, prefix=""):
    """Return only required object keys, preserving nested object contracts."""
    if isinstance(contract, dict):
        return {k: contract_keys(v, f"{prefix}.{k}".strip(".")) for k, v in contract.items()}
    return None


def require_keys(value, contract, path="result"):
    if not isinstance(contract, dict):
        return
    if not isinstance(value, dict):
        fail(f"{path} must be an object")
    for key, nested in contract.items():
        if key not in value:
            fail(f"missing contract key {path}.{key}")
        if isinstance(nested, dict):
            require_keys(value[key], nested, f"{path}.{key}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    case_path = Path(os.environ.get("CASE_JSON", "/input/case.json"))
    output_root = Path(os.environ.get("OUTPUT_ROOT", "/app/output"))
    result_path = output_root / "result.json"
    if not case_path.is_file():
        fail(f"case file not found: {case_path}")
    if not result_path.is_file():
        fail(f"result file not found: {result_path}")
    case = load_json(case_path)
    result = load_json(result_path)
    case_id = case.get("case_id", case.get("id"))
    if not case_id or result.get("case_id") != case_id:
        fail("result.case_id does not match the live case")
    contract = case.get("output_contract")
    if contract is not None:
        require_keys(result, contract, "result")
    if result.get("status") not in {"complete", "partial", "blocked", "needs_human_confirmation", "needs_review"}:
        fail("status is missing or unsupported")

    artifacts = result.get("deliverables", result.get("artifacts", []))
    if not isinstance(artifacts, list):
        fail("deliverables/artifacts must be a list")
    checked = []
    for item in artifacts:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            fail("each artifact must have a relative path")
        rel = Path(item["path"])
        if rel.is_absolute() or ".." in rel.parts:
            fail(f"artifact escapes output root: {rel}")
        path = (output_root / rel).resolve()
        root = output_root.resolve()
        if root not in path.parents and path != root:
            fail(f"artifact escapes output root: {rel}")
        if path.is_symlink() or not path.is_file():
            fail(f"artifact does not exist as a regular file: {rel}")
        measured = sha256(path)
        if item.get("sha256") and item["sha256"] != measured:
            fail(f"artifact hash mismatch: {rel}")
        checked.append({"path": rel.as_posix(), "sha256": measured})

    print(json.dumps({"ok": True, "case_id": case_id, "artifacts": checked}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
