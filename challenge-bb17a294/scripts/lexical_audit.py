#!/usr/bin/env python3
"""Compare source and target text for high-risk lexical fidelity signals.

This is a diagnostic. It cannot establish semantic equivalence and deliberately
leaves translation quality to the source-grounded review in SKILL.md.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


NUMBER = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?%?(?![A-Za-z])")
# Require a non-letter boundary on both sides. This prevents the one-letter
# units `d`, `s`, `m`, and `g` from being counted inside ordinary words.
UNIT = re.compile(r"(?i)(?<![A-Za-z])(?:%|°[CFK]|(?:m|c|n|p|μ|u|k|M|G|T)?(?:Pa|Hz|mol|kg|g|cm|mm|ms|μs|us|s|min|h|d|mL|L|m|V|W|J|K))(?![A-Za-z])")
CITATION = re.compile(r"(?:\[[0-9][0-9,;–-]*\]|\([A-Z][A-Za-z-]+(?:\s+et al\.)?,?\s*\d{4}[a-z]?\)|doi:\S+)")
WORD = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,}")


def tokens(pattern, text):
    return [m.group(0) for m in pattern.finditer(text)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--terms", type=Path, help="UTF-8 JSON list or object of terms to inspect")
    args = parser.parse_args()
    source = args.source.read_text(encoding="utf-8")
    target = args.target.read_text(encoding="utf-8")
    report = {
        "source": str(args.source),
        "target": str(args.target),
        "numbers": {"source": tokens(NUMBER, source), "target": tokens(NUMBER, target)},
        "units": {"source": tokens(UNIT, source), "target": tokens(UNIT, target)},
        "citations": {"source": tokens(CITATION, source), "target": tokens(CITATION, target)},
        "line_counts": {"source": len(source.splitlines()), "target": len(target.splitlines())},
        "warnings": [],
    }
    if Counter(report["numbers"]["source"]) != Counter(report["numbers"]["target"]):
        report["warnings"].append("numeric token multiset differs and needs an authorized conversion record")
    if Counter(report["units"]["source"]) != Counter(report["units"]["target"]):
        report["warnings"].append("unit token multiset differs and needs review")
    if Counter(report["citations"]["source"]) - Counter(report["citations"]["target"]):
        report["warnings"].append("one or more source citation markers are absent from the target")
    if args.terms:
        terms = json.loads(args.terms.read_text(encoding="utf-8"))
        if isinstance(terms, dict):
            terms = list(terms)
        report["terms"] = []
        for term in terms:
            if not isinstance(term, str) or not term:
                continue
            report["terms"].append({"term": term, "source_count": source.count(term), "target_count": target.count(term)})
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
