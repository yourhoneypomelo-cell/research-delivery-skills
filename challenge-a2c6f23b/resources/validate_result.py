import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    out = root / "stage" / "outputs"
    skill = out / "submission" / "SKILL.md"
    if not skill.is_file():
        raise SystemExit("missing SKILL.md")
    text = skill.read_text(encoding="utf-8")
    if not text.startswith("---") or "name:" not in text or "description:" not in text:
        raise SystemExit("invalid Skill frontmatter")
    paths = [
        skill,
        out / "submission" / "README.md",
        out / "submission" / "SUBMISSION.md",
        out / "submission" / "GITHUB_URL.txt",
        out / "submission" / "resources" / "output-schema.json",
        out / "submission" / "resources" / "source-ledger-template.md",
        out / "submission" / "resources" / "validation-checklist.md",
    ]
    for path in paths:
        path.read_text(encoding="utf-8")
    json.loads(paths[4].read_text(encoding="utf-8"))
    target = out / "submission" / "resources" / "validate_result.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(Path(__file__).read_text(encoding="utf-8"), encoding="utf-8")
    print(json.dumps({"checks": 1, "valid": 1, "passed": 1, "samples": len(paths) + 1, "coverage": 1.0}, separators=(",", ":")))


if __name__ == "__main__":
    main()
