#!/usr/bin/env python3
"""Report numeric and unit tokens that disappear from a text deliverable.

This is a screening aid for plain text or Markdown cases. It does not decide whether a number is
relevant, and it does not replace the fact ledger or human review. Binary documents should first
be extracted with the available format-specific tool and the extracted text should be passed here.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


NUMBER = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?%?(?![A-Za-z])")
UNIT = re.compile(
    r"(?<![A-Za-z])(?:nm|µm|μm|mm|cm|m|km|s|ms|µs|μs|Hz|kHz|MHz|GHz|Pa|kPa|MPa|K|°C|kg|g|mg|mol|mmol|mL|L|μL|µL|dB|V|mV|A|mA|W|kW|J|kJ|eV|keV)(?![A-Za-z])",
    re.IGNORECASE,
)


def text_of(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ""


def tokens(text: str) -> Counter[str]:
    values = [m.group(0).replace(",", "") for m in NUMBER.finditer(text)]
    values.extend(m.group(0).lower() for m in UNIT.finditer(text))
    return Counter(values)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="+", help="source text or extracted source files")
    parser.add_argument("--deliverable", required=True)
    parser.add_argument("--report", default="")
    args = parser.parse_args()

    source_counter: Counter[str] = Counter()
    source_files = []
    for raw in args.source:
        path = Path(raw)
        if path.is_dir():
            candidates = sorted(p for p in path.rglob("*") if p.is_file())
        else:
            candidates = [path]
        for candidate in candidates:
            text = text_of(candidate)
            if text:
                source_files.append(str(candidate))
                source_counter.update(tokens(text))

    output_path = Path(args.deliverable)
    output_text = text_of(output_path)
    target_counter = tokens(output_text)
    missing = []
    for token, count in sorted(source_counter.items()):
        if target_counter[token] < count:
            missing.append({"token": token, "source_count": count, "target_count": target_counter[token]})
    report = {
        "source_files": source_files,
        "deliverable": str(output_path),
        "source_token_count": sum(source_counter.values()),
        "target_token_count": sum(target_counter.values()),
        "missing_tokens": missing,
        "note": "Screening only. Review each missing token against the fact ledger because compression may legitimately remove redundant values.",
    }
    encoded = json.dumps(report, ensure_ascii=False, indent=2)
    print(encoded)
    if args.report:
        Path(args.report).write_text(encoded + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
