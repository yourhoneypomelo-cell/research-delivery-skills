"""Small local validator for the research-proposal Skill runtime contract.

It uses only the Python standard library. It checks the supplied case ID, the
common output-contract fields, the editable deliverable path, and basic
provenance shape. It does not judge scientific truth and it never invents a
missing value.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


COMMON_FIELDS = {"case_id", "deliverable", "preserved_facts", "evidence_map", "change_log"}
STATUSES = {"complete", "partial", "needs_human_input", "error"}


def fail(message: str) -> int:
    print(json.dumps({"ok": False, "error": message}, ensure_ascii=False))
    return 1


def load_json(path: Path):
    try:
        # utf-8-sig accepts ordinary UTF-8 and the BOM emitted by some
        # desktop editors while still rejecting any other encoding.
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ValueError(f"missing JSON file: {path}")
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON file {path}: {exc}")


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/app")
    case_path = root / "input" / "case.json"
    result_path = root / "output" / "result.json"
    try:
        case = load_json(case_path)
        result = load_json(result_path)
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("case.json has no non-empty case_id")
        if result.get("case_id") != case_id:
            raise ValueError("result.json case_id differs from input case_id")
        contract = case.get("output_contract") or {}
        if not isinstance(contract, dict):
            raise ValueError("output_contract must be an object")
        missing = sorted(set(contract) - set(result))
        if missing:
            raise ValueError("result.json is missing output_contract fields: " + ", ".join(missing))
        missing_common = sorted(COMMON_FIELDS - set(result))
        if missing_common:
            raise ValueError("result.json is missing common fields: " + ", ".join(missing_common))
        status = result.get("status", "partial")
        if status not in STATUSES:
            raise ValueError(f"unsupported status: {status}")
        deliverable = result.get("deliverable")
        if isinstance(deliverable, dict):
            rel = deliverable.get("path")
        else:
            rel = deliverable
        if not isinstance(rel, str) or not rel.strip():
            raise ValueError("deliverable must name an editable artifact")
        artifact = root / "output" / rel
        if root not in artifact.parents or not artifact.is_file() or not artifact.read_text(encoding="utf-8").strip():
            raise ValueError(f"editable deliverable is missing or empty: {rel}")
        for key in ("preserved_facts", "evidence_map", "change_log"):
            if not isinstance(result.get(key), list):
                raise ValueError(f"{key} must be a list")
        if "uncertainty" in result and not isinstance(result["uncertainty"], list):
            raise ValueError("uncertainty must be a list when present")
        if "validation" in result and not isinstance(result["validation"], list):
            raise ValueError("validation must be a list when present")
        print(json.dumps({"ok": True, "case_id": case_id, "deliverable": rel, "status": status}, ensure_ascii=False))
        return 0
    except ValueError as exc:
        return fail(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
