#!/usr/bin/env python3
"""Extract reproducible text, highlighting, tables, and comments from a DOCX.

This is deliberately dependency-free. It does not edit or re-save the source.
The output is a JSON object with stable paragraph and run indexes that can be
used as evidence locators in a faithful-rewrite result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
}
W = "{" + NS["w"] + "}"


def q(local: str) -> str:
    return W + local


def text_of(element: ET.Element) -> str:
    pieces: list[str] = []
    for node in element.iter():
        if node.tag == q("t"):
            pieces.append(node.text or "")
        elif node.tag == q("tab"):
            pieces.append("\t")
        elif node.tag in (q("br"), q("cr")):
            pieces.append("\n")
    return "".join(pieces)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def parse_comments(zf: zipfile.ZipFile) -> dict[str, str]:
    try:
        root = ET.fromstring(zf.read("word/comments.xml"))
    except KeyError:
        return {}
    out: dict[str, str] = {}
    for comment in root.findall("w:comment", NS):
        cid = comment.get(q("id"), "")
        out[cid] = text_of(comment)
    return out


def run_record(run: ET.Element) -> dict[str, object]:
    text = text_of(run)
    rpr = run.find("w:rPr", NS)
    highlight = None
    if rpr is not None:
        node = rpr.find("w:highlight", NS)
        if node is not None:
            highlight = node.get(q("val"), "default")
    return {"text": text, "highlight": highlight}


def paragraph_record(paragraph: ET.Element, index: int, comments: dict[str, str]) -> dict[str, object]:
    runs = [run_record(run) for run in paragraph.findall("w:r", NS)]
    text = text_of(paragraph)
    comment_ids: list[str] = []
    for start in paragraph.iter(q("commentRangeStart")):
        cid = start.get(q("id"))
        if cid is not None:
            comment_ids.append(cid)
    for run in paragraph.findall(".//w:r", NS):
        ref = run.find("w:commentReference", NS)
        if ref is not None and ref.get(q("id")) is not None:
            comment_ids.append(ref.get(q("id")))
    return {
        "index": index,
        "locator": f"paragraph[{index}]",
        "text": text,
        "runs": runs,
        "highlighted_text": "".join(r["text"] for r in runs if r["highlight"]),
        "comment_ids": sorted(set(comment_ids)),
        "comments": [comments[cid] for cid in sorted(set(comment_ids)) if cid in comments],
    }


def table_record(table: ET.Element, index: int) -> dict[str, object]:
    rows: list[list[str]] = []
    for row in table.findall("w:tr", NS):
        rows.append([text_of(cell) for cell in row.findall("w:tc", NS)])
    return {"index": index, "locator": f"table[{index}]", "rows": rows}


def extract(path: Path) -> dict[str, object]:
    with zipfile.ZipFile(path) as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
        comments = parse_comments(zf)
        body = root.find("w:body", NS)
        if body is None:
            raise ValueError("word/document.xml has no w:body")
        paragraphs: list[dict[str, object]] = []
        tables: list[dict[str, object]] = []
        p_index = 0
        t_index = 0
        for child in list(body):
            if child.tag == q("p"):
                paragraphs.append(paragraph_record(child, p_index, comments))
                p_index += 1
            elif child.tag == q("tbl"):
                tables.append(table_record(child, t_index))
                t_index += 1
        return {
            "source": {"path": str(path), "sha256": sha256(path), "bytes": path.stat().st_size},
            "paragraphs": paragraphs,
            "tables": tables,
            "comments": comments,
            "counts": {"paragraphs": len(paragraphs), "tables": len(tables), "comments": len(comments)},
        }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("docx", type=Path)
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args()
    try:
        payload = extract(args.docx)
    except (OSError, KeyError, ET.ParseError, zipfile.BadZipFile, ValueError) as exc:
        print(f"read_docx: {exc}", file=sys.stderr)
        return 2
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    else:
        sys.stdout.write(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
