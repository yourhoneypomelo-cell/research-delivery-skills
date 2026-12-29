#!/usr/bin/env python3
"""Offline validation for an academic-writing Skill result."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path

REQUIRED = {"case_id", "deliverable", "preserved_facts", "evidence_map", "change_log", "status", "sources", "uncertainty", "reproducibility"}
STATUSES = {"complete", "partial", "blocked", "needs_human_confirmation"}

def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def relative_file(value: str, output: Path):
    p = Path(value)
    if p.is_absolute() or ".." in p.parts:
        return None
    target = (output / p).resolve()
    try:
        target.relative_to(output.resolve())
    except ValueError:
        return None
    return target

def artifact_paths(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        found = []
        for key in ("path", "paths", "artifact", "artifacts", "file"):
            if key in value:
                found.extend(artifact_paths(value[key]))
        return found
    if isinstance(value, list):
        found = []
        for item in value:
            found.extend(artifact_paths(item))
        return found
    return []

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("case", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    errors, warnings = [], []
    result_path = output / "result.json"
    if not output.is_dir():
        errors.append(f"missing output directory: {output}")
    if not result_path.is_file():
        errors.append("missing result.json")
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 2
    try:
        result = json.loads(result_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        errors.append(f"invalid result JSON: {exc}")
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 2
    try:
        case = json.loads(args.case.resolve().read_text(encoding="utf-8-sig"))
    except Exception as exc:
        errors.append(f"invalid case JSON: {exc}")
        case = {}
    expected = case.get("case_id", case.get("id"))
    if expected is not None and result.get("case_id") != expected:
        errors.append(f"case_id mismatch: expected {expected!r}, got {result.get('case_id')!r}")
    contract = case.get("output_contract") or {}
    missing_contract = sorted(set(contract) - set(result))
    if missing_contract:
        errors.append("missing original contract fields: " + ", ".join(missing_contract))
    missing = sorted(REQUIRED - set(result))
    if missing:
        errors.append("missing recommended fields: " + ", ".join(missing))
    if result.get("status") not in STATUSES:
        errors.append(f"invalid status: {result.get('status')!r}")
    for key in ("preserved_facts", "evidence_map", "change_log", "sources", "uncertainty"):
        if not isinstance(result.get(key), list):
            errors.append(f"{key} must be an array")
    paths = artifact_paths(result.get("deliverable"))
    if not paths:
        warnings.append("deliverable has no discoverable relative path")
    for raw in paths:
        if not isinstance(raw, str):
            errors.append(f"non-string artifact path: {raw!r}")
            continue
        target = relative_file(raw, output)
        if target is None:
            errors.append(f"unsafe artifact path: {raw}")
        elif not target.is_file():
            errors.append(f"missing artifact: {raw}")
        elif target.is_symlink():
            errors.append(f"symlink artifact: {raw}")
    report = {"ok": not errors, "case_id": result.get("case_id"), "status": result.get("status"), "result_sha256": digest(result_path), "checked_artifacts": paths, "errors": errors, "warnings": warnings}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 1

if __name__ == "__main__":
    raise SystemExit(main())

