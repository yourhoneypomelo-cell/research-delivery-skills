#!/usr/bin/env python3
"""Validate the structural contract of a live Skill result.

This checker is intentionally conservative about structure and deliberately does not claim that
the scientific content, wording, citations, or rendered layout are correct. It is safe to run
inside the evaluator image and has no network or platform side effects.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Iterable


VALID_STATUS = {"complete", "partial", "needs_review", "blocked"}


def load_json(path: Path, errors: list[str]) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append(f"missing JSON file: {path}")
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        errors.append(f"cannot read JSON file {path}: {exc}")
    return None


def as_path(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get("path"), str):
        return value["path"]
    return None


def iter_paths(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        path = value.get("path")
        if isinstance(path, str):
            yield path
    elif isinstance(value, list):
        for item in value:
            yield from iter_paths(item)


def safe_relative(path_text: str) -> bool:
    path = Path(path_text)
    if path.is_absolute() or path_text.startswith("/") or path_text.startswith("\\"):
        return False
    # Windows drive prefixes are absolute even when pathlib is running on Linux.
    if len(path_text) >= 2 and path_text[1] == ":":
        return False
    try:
        return not any(part == ".." for part in path.parts)
    except (TypeError, ValueError):
        return False


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", nargs="?", default="/app/output")
    parser.add_argument("--input-case", default="/input/case.json")
    args = parser.parse_args()

    output = Path(args.output_dir)
    case_path = Path(args.input_case)
    errors: list[str] = []
    warnings: list[str] = []
    case = load_json(case_path, errors)
    result_path = output / "result.json"
    result = load_json(result_path, errors)

    if not isinstance(case, dict):
        errors.append("case.json must contain a JSON object")
        case = {}
    if not isinstance(result, dict):
        errors.append("result.json must contain a JSON object")
        result = {}

    case_id = case.get("case_id", case.get("id"))
    if not isinstance(case_id, str) or not case_id:
        warnings.append("case.json has no string case_id or id")
    elif result.get("case_id") != case_id:
        errors.append(f"result case_id {result.get('case_id')!r} does not match {case_id!r}")

    status = result.get("status")
    if status not in VALID_STATUS:
        errors.append(f"status must be one of {sorted(VALID_STATUS)}, got {status!r}")

    contract = case.get("output_contract")
    if isinstance(contract, dict):
        for key in contract:
            if key not in result:
                errors.append(f"missing original output_contract field at result top level: {key}")
    else:
        warnings.append("case.json has no object output_contract")

    if not isinstance(result.get("objective"), str) or not result.get("objective", "").strip():
        warnings.append("objective is empty")

    for field in ("sources", "changes", "checks", "uncertainty", "human_confirmation"):
        if field in result and not isinstance(result[field], list):
            errors.append(f"{field} must be a list when present")

    for path_text in iter_paths(result.get("deliverable")):
        if not safe_relative(path_text):
            errors.append(f"deliverable path must be relative and stay inside output: {path_text}")
            continue
        target = output / path_text
        if not target.is_file():
            errors.append(f"deliverable file does not exist: {path_text}")
        elif isinstance(result.get("deliverable"), list):
            pass

    for field in ("evidence_map", "change_log"):
        value = result.get(field)
        path_text = as_path(value)
        if path_text is None:
            errors.append(f"{field} must provide a relative path")
            continue
        if not safe_relative(path_text):
            errors.append(f"{field} path must be relative: {path_text}")
            continue
        if not (output / path_text).is_file():
            errors.append(f"{field} file does not exist: {path_text}")

    evidence_value = result.get("evidence_map")
    evidence_path = as_path(evidence_value)
    if evidence_path and safe_relative(evidence_path):
        evidence_file = output / evidence_path
        if evidence_file.is_file() and evidence_file.suffix.lower() == ".json":
            evidence = load_json(evidence_file, errors)
            if isinstance(evidence, dict):
                entries = evidence.get("entries", evidence.get("mappings"))
                if entries is None:
                    warnings.append("evidence map has no entries or mappings field")
                elif not isinstance(entries, list):
                    errors.append("evidence map entries or mappings must be a list")

    change_value = result.get("change_log")
    change_path = as_path(change_value)
    if change_path and safe_relative(change_path):
        change_file = output / change_path
        if change_file.is_file() and change_file.stat().st_size == 0:
            warnings.append("change log is empty")

    if status == "complete" and result.get("human_confirmation"):
        warnings.append("complete result still lists human confirmation items")

    # Report artifact hashes when the result declares a hash. This catches accidental stale data.
    deliverables = result.get("deliverable")
    if isinstance(deliverables, list):
        for item in deliverables:
            if not isinstance(item, dict) or not isinstance(item.get("sha256"), str):
                continue
            path_text = item.get("path")
            if not isinstance(path_text, str) or not safe_relative(path_text):
                continue
            target = output / path_text
            if target.is_file() and item["sha256"] != sha256(target):
                errors.append(f"declared SHA-256 does not match deliverable: {path_text}")

    report = {"ok": not errors, "errors": errors, "warnings": warnings}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
