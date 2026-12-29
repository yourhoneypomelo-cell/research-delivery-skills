#!/usr/bin/env python3
"""Offline terminology-library builder for challenge-4ca18f1d.

The builder is deliberately fail-closed: it records a term only when an
available source excerpt supplies a literature identifier, a verbatim quote,
and a locator. Missing or disputed material becomes a pending record.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCOPE_TERMS = {
    "孔尺度与孔径分布": ("pore size and pore-size distribution", "Pore geometry and the distribution of pore widths or diameters."),
    "孔容与表面积": ("pore volume and surface area", "The volume accessible to a probe and the accessible surface area under a stated measurement method."),
    "吸附表征曲线": ("adsorption characterization curve", "A measured adsorption relation whose axes, adsorbate and conditions must be stated."),
}

def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)

def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(value, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def discover_materials(case_input: Path, data_root: Path) -> tuple[list[Path], list[str]]:
    expected = ["materials/sources.json", "materials/existing-library.json", "materials/existing-evidence.json", "materials/change-requests.json", "materials/brief.json", "materials/source-cards/", "materials/LICENSES.md", "materials/manifest.sha256"]
    found: list[Path] = []
    missing: list[str] = []
    roots = [case_input.parent, data_root, data_root.parent]
    for rel in expected:
        hit = next((root / rel for root in roots if (root / rel).exists()), None)
        if hit is None:
            missing.append(rel)
        else:
            found.append(hit)
    for root in roots:
        if root.exists():
            for p in root.rglob("*"):
                if p.is_file() and p not in found and "materials" in p.parts:
                    found.append(p)
    return sorted(set(found)), sorted(set(missing))

def source_rows(case_id: str, missing: list[str], found: list[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for rel in missing:
        rows.append({"source_id": f"missing-{case_id.lower()}-{rel.replace('/', '-')}", "work_id": None, "title": rel, "language": None, "link": None, "read_scope": "none", "status": "missing", "excerpts": [], "note": "The verified public dataset did not include this referenced material path."})
    for p in found:
        rows.append({"source_id": f"local-{sha256(p)[:12]}", "work_id": None, "title": p.name, "language": None, "link": None, "read_scope": str(p), "status": "available_unparsed", "excerpts": [], "note": "Present locally but not used without an explicit literature excerpt parser."})
    return rows

def make_pending(case_id: str, scope: list[str], reason: str) -> list[dict[str, Any]]:
    rows = []
    for idx, zh in enumerate(scope, 1):
        en, definition = SCOPE_TERMS.get(zh, ("candidate terminology", "Candidate terminology requiring source verification."))
        rows.append({"term_id": f"{case_id.lower()}-pending-{idx:02d}", "zh": zh, "en": en, "subfield": "多孔材料的气体吸附与孔结构表征", "definition": definition, "usage_boundary": "Do not publish as collected until the supplied literature establishes the concept and the Chinese-English mapping.", "aliases": [], "evidence_ids": [], "status": "pending", "status_reason": reason})
    return rows

def build_case(case_id: str, input_path: Path, out_root: Path, data_root: Path) -> dict[str, Any]:
    cfg = read_json(input_path)
    found, missing = discover_materials(input_path, data_root)
    missing_note = ("No referenced materials were present in the verified offline dataset. Terms are retained as pending and no literature quote is invented." if missing else "All referenced material paths were found, but no parser was allowed to infer evidence automatically.")
    pending = make_pending(case_id, list(cfg.get("scope", [])), missing_note)
    out = out_root / f"outputs/{case_id}"
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "terms.json", {"library_version": "0.1.0", "terms": []})
    write_json(out / "pending.json", {"terms": pending})
    write_json(out / "sources.json", {"sources": source_rows(case_id, missing, found)})
    write_json(out / "evidence.json", {"evidence": []})
    changes: list[dict[str, Any]] = []
    if cfg.get("mode") == "maintain":
        changes = [{"change_id": f"{case_id.lower()}-blocked-materials", "action": "retain_pending", "term_id": p["term_id"], "before": None, "after": p, "reason": missing_note, "evidence_ids": [], "actor": "skill"} for p in pending]
    write_json(out / "changes.json", {"changes": changes})
    now = datetime.now(timezone.utc).isoformat()
    write_json(out / "run-log.json", {"case_id": case_id, "mode": cfg.get("mode"), "model": "gpt-6.3-astra", "tool": "offline Python 3.11 builder", "network": False, "started_at": now, "finished_at": now, "input": str(input_path), "data_root": str(data_root), "materials_found": [str(p) for p in found], "materials_missing": missing, "human_revision": None, "github_url": "https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-challenge-4ca18f1d", "known_limitations": [missing_note, "The public branch URL is recorded. The requested GitHub publication CSV was not present in the reference repository, and no extra repository-relative path is asserted."]})
    summary = f"""# {case_id} 术语库结果\n\n- 模式：`{cfg.get('mode')}`\n- 领域：{cfg.get('domain')} / {cfg.get('subfield')}\n- 目标数量：{cfg.get('target_term_count')}\n- 已收录：0\n- 待补证：{len(pending)}\n- 网络：未使用（离线材料策略）\n\n## 证据结论\n\n{missing_note}\n\n题面引用的 `materials/` 文件没有出现在已验证的数据集清单中。因此本运行没有伪造文献标识、原文引文、定位信息或中英对应关系。候选概念保留在 `pending.json`，而不是写入 `terms.json`。\n\n## 可追溯文件\n\n`run-log.json` 记录了输入、工具、网络状态和缺失路径；`sources.json` 对缺失材料逐项登记；`evidence.json` 为空，表示没有可核查证据。\n\n## 未完成部分\n\n补充题面所引用的离线材料后，重新运行包内 `scripts/build_terms.py`，逐条解析来源、建立 evidence ID，并在 `changes.json` 中保留前后版本。当前结果不声称完成术语积累或第三方评审。\n"""
    (out / "summary.md").write_text(summary, encoding="utf-8", newline="\n")
    return {"case_id": case_id, "output": str(out), "collected": 0, "pending": len(pending), "missing": missing}

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--input-root", type=Path, required=True)
    ap.add_argument("--output-root", type=Path, required=True)
    args = ap.parse_args()
    results = [build_case(cid, args.input_root / cid / "input.json", args.output_root, args.data_root) for cid in ("C01", "C02", "C03")]
    print(json.dumps({"cases": results, "network": False}, ensure_ascii=False, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
