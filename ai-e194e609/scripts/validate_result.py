#!/usr/bin/env python3
"""Validate the public result shape for faithful-scientific-rewriter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

OUTER = {"case_id", "result", "evidence", "status", "uncertainties"}
CHECKS = {
    "facts_objects_data",
    "research_status",
    "conditions_scope",
    "methods_directions",
    "evidence_and_citation",
    "claim_strength",
    "edit_goal",
    "source_anchor",
    "notes",
}
ALLOWED_STATUS = {"成功", "部分完成", "无法判断", "失败"}
SECRET = re.compile(r"(?i)(api[_-]?key|token|password|secret|authorization)\s*[:=]")


def fail(message: str) -> int:
    print(f"FAIL: {message}", file=sys.stderr)
    return 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("result", type=Path)
    ap.add_argument("--case-id", required=True)
    args = ap.parse_args()
    try:
        raw = args.result.read_text(encoding="utf-8")
        payload = json.loads(raw)
    except Exception as exc:
        return fail(f"cannot read UTF-8 JSON: {exc}")
    if SECRET.search(raw):
        return fail("credential-like key detected")
    if not isinstance(payload, dict) or set(payload) != OUTER:
        return fail(f"outer fields must be exactly {sorted(OUTER)}")
    if payload["case_id"] != args.case_id:
        return fail("case_id does not match requested case")
    if payload["status"] not in ALLOWED_STATUS:
        return fail("invalid status")
    result = payload["result"]
    if not isinstance(result, dict) or not isinstance(result.get("targets"), list):
        return fail("result.targets must be a list")
    targets = result["targets"]
    ids = [t.get("id") for t in targets if isinstance(t, dict)]
    expected = [f"E{i:02d}" for i in range(1, 9)]
    if ids != expected:
        return fail(f"targets must contain E01-E08 in order, got {ids}")
    for target in targets:
        if not isinstance(target, dict):
            return fail("target is not an object")
        for key in ("id", "source_location", "replacement", "checklist"):
            if key not in target:
                return fail(f"{target.get('id')}: missing {key}")
        if not isinstance(target["replacement"], str) or not target["replacement"].strip():
            return fail(f"{target['id']}: replacement is empty")
        checklist = target["checklist"]
        if not isinstance(checklist, dict) or not CHECKS.issubset(checklist):
            return fail(f"{target['id']}: incomplete checklist")
        for field in CHECKS:
            if not isinstance(checklist[field], str) or not checklist[field].strip():
                return fail(f"{target['id']}: checklist field {field} is empty")
    coverage = result.get("coverage")
    if not isinstance(coverage, dict) or coverage.get("expected") != 8 or coverage.get("present") != 8:
        return fail("coverage must report expected=8 and present=8")
    if not isinstance(payload["evidence"], list) or not isinstance(payload["uncertainties"], list):
        return fail("evidence and uncertainties must be lists")
    print(json.dumps({"ok": True, "case_id": args.case_id, "targets": 8}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
