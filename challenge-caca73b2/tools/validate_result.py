#!/usr/bin/env python3
"""Validate the structural parts of a Skill run result.

This utility deliberately does not judge scientific truth. It checks paths, hashes,
ledger references, and preservation of output_contract keys when the case is present.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", default="/app/output/result.json")
    parser.add_argument("--output", default="/app/output")
    parser.add_argument("--case", default="/input/case.json")
    args = parser.parse_args()

    result_path = Path(args.result)
    output_root = Path(args.output).resolve()
    errors: list[str] = []
    warnings: list[str] = []
    if not result_path.exists():
        print(f"ERROR missing result {result_path}")
        return 2
    try:
        result = read_json(result_path)
    except Exception as exc:
        print(f"ERROR invalid result JSON: {exc}")
        return 2
    if not isinstance(result, dict):
        print("ERROR result must be an object")
        return 2

    case = None
    case_path = Path(args.case)
    if case_path.exists():
        try:
            case = read_json(case_path)
        except Exception as exc:
            warnings.append(f"could not read case JSON: {exc}")

    case_id = result.get("case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        fail(errors, "case_id is missing or empty")
    if case and case.get("case_id", case.get("id")) != case_id:
        fail(errors, "case_id does not match case.json")
    status = result.get("status")
    if status not in {"complete", "partial", "needs_review", "blocked"}:
        fail(errors, "status must be complete, partial, needs_review, or blocked")
    if not isinstance(result.get("objective"), str):
        fail(errors, "objective must be a string")

    if case and isinstance(case.get("output_contract"), dict):
        missing = sorted(set(case["output_contract"]) - set(result))
        if missing:
            fail(errors, "missing output_contract keys: " + ", ".join(missing))

    artifact_paths: list[Path] = []
    artifacts = result.get("artifacts", [])
    if not isinstance(artifacts, list):
        fail(errors, "artifacts must be a list")
    else:
        for index, artifact in enumerate(artifacts):
            if not isinstance(artifact, dict):
                fail(errors, f"artifact {index} is not an object")
                continue
            rel = artifact.get("path")
            if not isinstance(rel, str) or not rel or Path(rel).is_absolute():
                fail(errors, f"artifact {index} path must be relative")
                continue
            path = (output_root / rel).resolve()
            try:
                path.relative_to(output_root)
            except ValueError:
                fail(errors, f"artifact {index} escapes output directory")
                continue
            if not path.exists() or not path.is_file():
                fail(errors, f"artifact missing: {rel}")
                continue
            artifact_paths.append(path)
            expected = artifact.get("sha256")
            if expected:
                actual = sha256(path)
                if actual != expected:
                    fail(errors, f"hash mismatch for {rel}")

    def load_ledger(entry_name: str, id_key: str) -> tuple[list[dict[str, Any]], set[str]]:
        entry = result.get(entry_name)
        if not isinstance(entry, dict):
            return [], set()
        rel = entry.get("path")
        if not isinstance(rel, str):
            return [], set()
        path = (output_root / rel).resolve()
        try:
            path.relative_to(output_root)
        except ValueError:
            fail(errors, f"{entry_name} path escapes output directory")
            return [], set()
        if not path.exists():
            fail(errors, f"{entry_name} file missing: {rel}")
            return [], set()
        try:
            data = read_json(path)
        except Exception as exc:
            fail(errors, f"{entry_name} is not valid JSON: {exc}")
            return [], set()
        if not isinstance(data, list):
            fail(errors, f"{entry_name} file must contain a list")
            return [], set()
        ids: set[str] = set()
        for index, item in enumerate(data):
            if not isinstance(item, dict):
                fail(errors, f"{entry_name}[{index}] is not an object")
                continue
            ident = item.get(id_key)
            if not isinstance(ident, str) or not ident:
                fail(errors, f"{entry_name}[{index}] lacks {id_key}")
            elif ident in ids:
                fail(errors, f"duplicate {id_key}: {ident}")
            else:
                ids.add(ident)
        return data, ids

    observations, observation_ids = load_ledger("observations", "observation_id")
    claims, claim_ids = load_ledger("claims", "claim_id")
    source_ids: set[str] = set()
    sources = result.get("sources", [])
    if not isinstance(sources, list):
        fail(errors, "sources must be a list")
    else:
        for index, item in enumerate(sources):
            if not isinstance(item, dict):
                fail(errors, f"sources[{index}] is not an object")
                continue
            ident = item.get("source_id")
            if not isinstance(ident, str) or not ident:
                fail(errors, f"sources[{index}] lacks source_id")
            elif ident in source_ids:
                fail(errors, f"duplicate source_id: {ident}")
            else:
                source_ids.add(ident)

    for item in observations:
        for source_id in item.get("source_ids", []) if isinstance(item.get("source_ids", []), list) else []:
            if source_id not in source_ids:
                fail(errors, f"observation {item.get('observation_id')} references unknown source {source_id}")
    for item in claims:
        for evidence_id in item.get("evidence_ids", []) if isinstance(item.get("evidence_ids", []), list) else []:
            if evidence_id not in observation_ids and evidence_id not in source_ids:
                fail(errors, f"claim {item.get('claim_id')} references unknown evidence {evidence_id}")
        for source_id in item.get("source_ids", []) if isinstance(item.get("source_ids", []), list) else []:
            if source_id not in source_ids:
                fail(errors, f"claim {item.get('claim_id')} references unknown source {source_id}")

    checks = result.get("checks", [])
    if not isinstance(checks, list):
        fail(errors, "checks must be a list")
    if status == "complete" and any(c.get("status") == "failed" for c in checks if isinstance(c, dict)):
        fail(errors, "complete result contains a failed check")

    for warning in warnings:
        print(f"WARNING {warning}")
    if errors:
        for error in errors:
            print(f"ERROR {error}")
        return 1
    print(json.dumps({"ok": True, "artifacts": len(artifact_paths), "sources": len(source_ids), "observations": len(observations), "claims": len(claims)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
