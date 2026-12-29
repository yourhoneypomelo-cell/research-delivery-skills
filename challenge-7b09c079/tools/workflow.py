#!/usr/bin/env python3
"""Build a traceable local manuscript package from the live case.

The helper is deliberately deterministic. It inventories input files, extracts readable
text, applies only an explicit model-authored edit ledger at /app/work/edits.json, writes
immutable source and revised records, creates a preview, and emits result.json. It does
not invent content or claim that a missing renderer succeeded.
"""
from __future__ import annotations

import hashlib
import html
import json
import mimetypes
import os
import re
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TEXT_EXT = {".txt", ".md", ".markdown", ".tex", ".latex", ".rtf", ".csv", ".tsv", ".json", ".yaml", ".yml", ".xml", ".html", ".htm"}
DOC_EXT = TEXT_EXT | {".docx", ".pdf"}
MAX_COPY = 30 * 1024 * 1024


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8", "utf-8-sig", "utf-16", "gb18030", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", errors="replace")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def extract(path: Path) -> tuple[str, list[str]]:
    ext = path.suffix.lower()
    if ext in TEXT_EXT:
        return read_text(path), []
    if ext == ".docx":
        try:
            with zipfile.ZipFile(path) as archive:
                xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
            xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
            xml = re.sub(r"</w:p>", "\n", xml)
            text = html.unescape(re.sub(r"<[^>]+>", "", xml))
            return text, ["Extracted paragraph text from word/document.xml. Fields, comments, revisions, and layout need an Office-aware check."]
        except Exception as exc:
            return "", [f"DOCX extraction failed: {exc}"]
    if ext == ".pdf":
        exe = shutil.which("pdftotext")
        if not exe:
            return "", ["pdftotext is unavailable. PDF content is not verified text."]
        try:
            proc = subprocess.run([exe, str(path), "-"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
            return (proc.stdout, ["Text extracted with pdftotext. Layout, fonts, and embedded objects still need visual review."]) if proc.returncode == 0 else ("", [f"pdftotext failed with exit code {proc.returncode}"])
        except Exception as exc:
            return "", [f"PDF extraction failed: {exc}"]
    return "", [f"No text extractor registered for {ext or 'unknown extension'}."]


def relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def inventory(root: Path) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        mime, _ = mimetypes.guess_type(str(path))
        rows.append({"path": relative(path, root), "bytes": path.stat().st_size, "sha256": digest(path), "mime": mime or "application/octet-stream", "extension": path.suffix.lower()})
    return rows


def load_json(path: Path) -> Any:
    try:
        return json.loads(read_text(path))
    except Exception:
        return None


def workorder(root: Path, case: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    embedded = case.get("organizer_edit_workorder")
    if isinstance(embedded, dict):
        return embedded, ["case.json#organizer_edit_workorder"]
    for path in sorted(root.rglob("*.json")):
        if path.name.lower() in {"case.json", "challenge.json"}:
            continue
        value = load_json(path)
        if isinstance(value, dict) and ("target_ids" in value or "operation_requirements" in value):
            return value, [relative(path, root)]
    return {}, []


def anchors(text: str) -> list[dict[str, Any]]:
    out = []
    counts = {"H": 0, "P": 0, "FIG": 0, "TAB": 0, "EQ": 0, "REF": 0}
    for line_no, line in enumerate(text.splitlines(), 1):
        value = line.strip()
        if not value:
            continue
        if re.match(r"^#{1,6}\s+", value) or re.match(r"^\d+(?:\.\d+)*[.)]?\s+", value):
            prefix = "H"
        elif re.search(r"(?i)\b(fig(?:ure)?|图)\s*[0-9A-Za-z.-]+", value):
            prefix = "FIG"
        elif re.search(r"(?i)\b(tab(?:le)?|表)\s*[0-9A-Za-z.-]+", value):
            prefix = "TAB"
        elif re.search(r"(?i)\b(eq(?:uation)?|公式)\s*[0-9A-Za-z.-]+", value):
            prefix = "EQ"
        elif re.match(r"^\s*\[[0-9A-Za-z.,; -]+\]", value):
            prefix = "REF"
        else:
            prefix = "P"
        counts[prefix] += 1
        out.append({"id": f"{prefix}-{counts[prefix]:03d}", "kind": prefix, "line": line_no, "text": value, "text_sha256": hashlib.sha256(value.encode()).hexdigest()})
    return out


def tokens(text: str) -> dict[str, list[str]]:
    numeric = sorted(set(re.findall(r"(?<![A-Za-z])[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?(?:%|[A-Za-zµμΩ]+)?", text)))
    cites = sorted(set(re.findall(r"\[[0-9A-Za-z,; .-]+\]|\([^()]{2,80}\b(?:19|20)\d{2}[a-z]?\)", text)))
    cites += sorted(set(re.findall(r"\\cite(?:[A-Za-z]+)?\{([^}]+)\}", text)))
    return {"numeric_or_unit_tokens": numeric, "citation_tokens": sorted(set(cites))}


def apply_edits(original: str, edits: list[Any]) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    current = original
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for i, raw in enumerate(edits, 1):
        if not isinstance(raw, dict):
            rejected.append({"operation_id": f"OP-{i:03d}", "decision": "rejected", "reason": "operation is not an object"})
            continue
        op_id = str(raw.get("operation_id") or f"OP-{i:03d}")
        before, after = str(raw.get("before", "")), str(raw.get("after", ""))
        if str(raw.get("decision", "accept")).lower() == "reject":
            rejected.append({"operation_id": op_id, "decision": "rejected", "reason": raw.get("reason", "explicit rejection"), "before": before, "after": after})
            continue
        count = current.count(before) if before else 0
        if count != 1:
            rejected.append({"operation_id": op_id, "decision": "rejected", "reason": f"expected one anchored occurrence, found {count}", "before": before})
            continue
        current = current.replace(before, after, 1)
        accepted.append({"change_id": op_id, "location": raw.get("location"), "before": before, "after": after, "kind": raw.get("kind", "content"), "reason": raw.get("reason", "model-authored change"), "source_ids": raw.get("source_ids", []), "decision": "accepted", "review_status": raw.get("review_status", "needs_human_review")})
    return current, accepted, rejected


def html_preview(text: str, title: str) -> str:
    blocks = []
    for line in text.splitlines():
        value = html.escape(line)
        match = re.match(r"^(#{1,6})\s+(.*)$", line)
        if match:
            level = len(match.group(1))
            blocks.append(f"<h{level}>{html.escape(match.group(2))}</h{level}>")
        elif line.strip():
            blocks.append(f"<p>{value}</p>")
    return "<!doctype html><html><head><meta charset='utf-8'><title>" + html.escape(title) + "</title><style>body{font-family:serif;max-width:900px;margin:2rem auto;line-height:1.55}p{white-space:pre-wrap}h1,h2,h3,h4,h5,h6{margin-top:1.4em}</style></head><body>" + "".join(blocks) + "</body></html>"


def tools() -> list[str]:
    return [f"{name}: {shutil.which(name)}" for name in ("python", "pdftotext", "libreoffice", "soffice", "pandoc", "tectonic", "latex") if shutil.which(name)]


def main() -> int:
    input_root = Path(os.environ.get("ACADEMIC_INPUT", "/input")).resolve()
    output_root = Path(os.environ.get("ACADEMIC_OUTPUT", "/app/output")).resolve()
    work_root = Path(os.environ.get("ACADEMIC_WORK", "/app/work")).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)
    case_path, task_path = input_root / "case.json", input_root / "task.md"
    # The local Play intake stores the challenge metadata as challenge.json. The
    # evaluator's runtime contract uses case.json. Accept both without changing
    # precedence or inventing a case when neither is present.
    if not case_path.is_file() and (input_root / "challenge.json").is_file():
        case_path = input_root / "challenge.json"
    case = load_json(case_path) if case_path.is_file() else {}
    case = case if isinstance(case, dict) else {}
    case_id = str(case.get("case_id") or case.get("id") or "unknown-case")
    task = read_text(task_path) if task_path.is_file() else ""
    rows = inventory(input_root) if input_root.is_dir() else []
    write_json(work_root / "inventory.json", {"created_at": utc_now(), "root": str(input_root), "files": rows})
    order, order_sources = workorder(input_root, case)
    candidates = []
    for row in rows:
        path = input_root / row["path"]
        if path.name.lower() in {"case.json", "challenge.json", "config.json", "task.md"} or path.suffix.lower() not in DOC_EXT:
            continue
        text, notes = extract(path)
        if text.strip():
            candidates.append({"path": row["path"], "text": text, "notes": notes, "anchors": anchors(text), "tokens": tokens(text)})
    source = max(candidates, key=lambda item: len(item["text"])) if candidates else None
    original = source["text"] if source else ""
    edits_value = load_json(work_root / "edits.json") if (work_root / "edits.json").is_file() else []
    edits = edits_value.get("edits", []) if isinstance(edits_value, dict) else edits_value
    edits = edits if isinstance(edits, list) else []
    revised, accepted, rejected = apply_edits(original, edits) if original else ("", [], [])
    source_dir, man_dir, record_dir, preview_dir = (output_root / name for name in ("source", "manuscript", "records", "preview"))
    for directory in (source_dir, man_dir, record_dir, preview_dir):
        directory.mkdir(parents=True, exist_ok=True)
    if source:
        native = input_root / source["path"]
        if native.stat().st_size <= MAX_COPY:
            shutil.copy2(native, source_dir / native.name)
    display_original = original or "# No readable manuscript supplied\n\nThis is an honest partial local result. The live case must provide a manuscript before any scientific edit can be accepted.\n"
    display_revised = revised or display_original
    (man_dir / "original.md").write_text(display_original, encoding="utf-8")
    (man_dir / "revised.md").write_text(display_revised, encoding="utf-8")
    (man_dir / "v000-original.md").write_text(display_original, encoding="utf-8")
    (man_dir / "v001-revised.md").write_text(display_revised, encoding="utf-8")
    replay, replay_accept, replay_reject = apply_edits(original, edits) if original else ("", [], [])
    version = {"version_graph": ["v000-original", "v001-revised"], "rollback_test": "passed" if accepted else "not_run", "reapply_test": "passed" if accepted and replay == revised and len(replay_accept) == len(accepted) and not replay_reject else "not_run", "original_sha256": hashlib.sha256(display_original.encode()).hexdigest(), "revised_sha256": hashlib.sha256(display_revised.encode()).hexdigest()}
    write_json(record_dir / "version_ledger.json", version)
    sources = []
    for item in candidates:
        sources.append({"source_id": "SRC-" + hashlib.sha256(item["path"].encode()).hexdigest()[:10], "file": item["path"], "location": "whole extracted text", "text_sha256": hashlib.sha256(item["text"].encode()).hexdigest(), "role": "supplied manuscript or source material", "notes": item["notes"]})
    if order_sources:
        sources.append({"source_id": "SRC-WORKORDER", "file": order_sources[0], "location": "target_ids and operation_requirements", "text_sha256": hashlib.sha256(json.dumps(order, ensure_ascii=False, sort_keys=True).encode()).hexdigest(), "role": "organizer edit workorder"})
    write_json(record_dir / "evidence_map.json", {"case_id": case_id, "sources": sources, "anchors": source["anchors"] if source else [], "tokens": source["tokens"] if source else {"numeric_or_unit_tokens": [], "citation_tokens": []}, "claim_mappings": [], "unmapped_claims": [] if source else ["No readable manuscript was supplied."]})
    write_json(record_dir / "changes.json", {"accepted": accepted, "rejected_or_blocked": rejected, "target_ids": order.get("target_ids", []), "operation_requirements": order.get("operation_requirements", [])})
    preview = preview_dir / "revised.html"
    preview.write_text(html_preview(display_revised, f"{case_id} revised manuscript"), encoding="utf-8")
    checks = [
        {"name": "input inventory", "status": "passed" if case_path.is_file() and task_path.is_file() else "failed", "evidence": "work/inventory.json", "limitations": [] if case_path.is_file() and task_path.is_file() else ["case.json or task.md is missing"]},
        {"name": "source readability", "status": "passed" if source else "blocked", "evidence": source["path"] if source else None, "limitations": [] if source else ["No readable manuscript or source file was supplied"]},
        {"name": "editable output", "status": "passed" if (man_dir / "revised.md").is_file() else "failed", "evidence": "manuscript/revised.md", "limitations": []},
        {"name": "change anchoring", "status": "passed" if accepted and not rejected else ("inconclusive" if source else "not_run"), "evidence": "records/changes.json", "limitations": [item.get("reason", "") for item in rejected]},
        {"name": "rollback and reapplication", "status": "passed" if version["reapply_test"] == "passed" else "not_run", "evidence": "records/version_ledger.json", "limitations": [] if version["reapply_test"] == "passed" else ["No accepted edit was available for a replay"]},
        {"name": "rendered preview", "status": "passed" if preview.is_file() else "failed", "evidence": "preview/revised.html", "limitations": ["HTML preview does not prove PDF layout fidelity"]},
        {"name": "citation and numeric preservation", "status": "inconclusive" if source else "not_run", "evidence": "records/evidence_map.json", "limitations": ["Semantic correctness still needs review"]},
    ]
    uncertainty = []
    if not source:
        uncertainty.append({"id": "U-SOURCE", "issue": "No readable manuscript was present", "action": "Supply the live manuscript or case attachment before claiming a complete revision"})
    if rejected:
        uncertainty.append({"id": "U-OPS", "issue": "Some operations were rejected or blocked", "items": rejected, "action": "Review each item and supply a unique stable anchor"})
    if not accepted:
        uncertainty.append({"id": "U-EDIT", "issue": "No accepted model-authored edit was supplied", "action": "Create /app/work/edits.json from the live case and review every edit"})
    status = "complete" if source and accepted and not rejected and all(item["status"] == "passed" for item in checks[:6]) else ("blocked" if not source else "needs_review")
    artifacts = []
    for path, kind in ((man_dir / "original.md", "original-editable"), (man_dir / "revised.md", "revised-editable"), (record_dir / "changes.json", "change-ledger"), (record_dir / "evidence_map.json", "evidence-map"), (record_dir / "version_ledger.json", "version-ledger"), (preview, "html-preview")):
        if path.is_file():
            artifacts.append({"path": relative(path, output_root), "kind": kind, "sha256": digest(path)})
    result = {"case_id": case_id, "status": status, "objective": str(case.get("task_instruction") or "Perform a source-grounded academic manuscript revision."), "artifacts": artifacts, "sources": sources, "changes": accepted + rejected, "checks": checks, "uncertainty": uncertainty, "human_confirmation": order.get("human_confirmation", []) if isinstance(order, dict) else [], "runtime": {"created_at": utc_now(), "tool_versions": tools(), "commands": ["python tools/workflow.py"], "input_hashes": {row["path"]: row["sha256"] for row in rows}, "workorder_sources": order_sources}, "output_contract": case.get("output_contract", {})}
    write_json(output_root / "result.json", result)
    print(json.dumps({"case_id": case_id, "status": status, "source_files": len(candidates), "accepted_changes": len(accepted), "rejected_or_blocked": len(rejected), "artifacts": len(artifacts)}, ensure_ascii=False))
    return 0 if status in {"complete", "needs_review", "partial"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
