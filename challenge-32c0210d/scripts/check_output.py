#!/usr/bin/env python3
"""Validate the traceable-editor output contract without external packages."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

REQUIRED_RESULT = {"case_id", "status", "deliverable", "preserved_facts", "evidence_map", "change_log"}
STATUSES = {"ready", "partial", "blocked"}
DECISIONS = {"accepted", "rejected", "needs_human_confirmation"}

def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--case", type=Path, required=True)
    args = ap.parse_args()
    out, errors = args.output, []
    if not out.is_dir():
        print(f"ERROR output directory missing: {out}")
        return 2
    try:
        case = read_json(args.case)
    except Exception as exc:
        print(f"ERROR cannot read case: {exc}")
        return 2
    result_path = out / "result.json"
    if not result_path.is_file():
        print("ERROR result.json missing")
        return 2
    try:
        result = read_json(result_path)
    except Exception as exc:
        print(f"ERROR result.json is invalid JSON: {exc}")
        return 2
    missing = REQUIRED_RESULT - set(result)
    if missing:
        errors.append("result.json missing keys " + ", ".join(sorted(missing)))
    expected_case = case.get("case_id", case.get("id"))
    if result.get("case_id") != expected_case:
        errors.append(f"case_id mismatch, expected {expected_case!r}")
    if result.get("status") not in STATUSES:
        errors.append("status must be ready, partial or blocked")
    for key in ("deliverable", "preserved_facts", "evidence_map", "change_log"):
        if key in result and not result[key]:
            errors.append(f"result field {key} is empty")
    for rel in result.get("deliverable", []) if isinstance(result.get("deliverable"), list) else []:
        p = out / rel
        if not p.is_file() and not p.is_dir():
            errors.append(f"deliverable path missing: {rel}")
    ev_path = out / "evidence" / "evidence_map.json"
    log_path = out / "records" / "change_log.json"
    rollback_path = out / "records" / "rollback_reapply.json"
    manifest_path = out / "records" / "output_manifest.json"
    for p in (ev_path, log_path, rollback_path, manifest_path):
        if not p.is_file():
            errors.append(f"required record missing: {p.relative_to(out).as_posix()}")
    try:
        evidence = read_json(ev_path)
        if not isinstance(evidence, list):
            errors.append("evidence_map.json must be a list")
        else:
            for i, row in enumerate(evidence):
                for key in ("claim_id", "source_path", "locator", "status"):
                    if not row.get(key):
                        errors.append(f"evidence row {i} missing {key}")
                if row.get("status") == "supported" and not row.get("exact_quote"):
                    errors.append(f"supported evidence row {i} has no exact_quote")
    except Exception as exc:
        errors.append(f"invalid evidence_map.json: {exc}")
        evidence = []
    try:
        changes = read_json(log_path)
        if not isinstance(changes, list):
            errors.append("change_log.json must be a list")
        else:
            for i, row in enumerate(changes):
                for key in ("change_id", "target_id", "decision", "rollback_status"):
                    if not row.get(key):
                        errors.append(f"change row {i} missing {key}")
                if row.get("decision") not in DECISIONS:
                    errors.append(f"change row {i} has invalid decision")
    except Exception as exc:
        errors.append(f"invalid change_log.json: {exc}")
        changes = []
    try:
        rollback = read_json(rollback_path)
        if rollback.get("rollback_passed") is not True or rollback.get("reapply_passed") is not True:
            errors.append("rollback and reapply must both pass")
        if rollback.get("invalid_operation", {}).get("state_unchanged") is not True:
            errors.append("invalid-operation proof must state state_unchanged=true")
    except Exception as exc:
        errors.append(f"invalid rollback_reapply.json: {exc}")
    try:
        manifest = read_json(manifest_path)
        rows = manifest.get("files", [])
        if not isinstance(rows, list) or not rows:
            errors.append("output_manifest.json has no files")
        for row in rows:
            rel = row.get("path")
            if not rel or rel.startswith("/") or ".." in Path(rel).parts:
                errors.append(f"unsafe manifest path: {rel}")
                continue
            p = out / rel
            if not p.is_file():
                errors.append(f"manifest file missing: {rel}")
            elif row.get("sha256") != sha256(p):
                errors.append(f"manifest hash mismatch: {rel}")
    except Exception as exc:
        errors.append(f"invalid output_manifest.json: {exc}")
    if errors:
        print("FAIL")
        for error in errors:
            print("- " + error)
        return 1
    print("PASS")
    print(json.dumps({"case_id": result.get("case_id"), "status": result.get("status"), "evidence_rows": len(evidence), "change_rows": len(changes)}, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
