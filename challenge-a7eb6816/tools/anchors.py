"""Check paired quantities, references and risky wording in UTF-8 writing drafts."""
import sys
import re
import json
from pathlib import Path

NUM = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
UNIT = (r"(?:percentage points?|个百分点|百分点|%|‰|°C|°F|℃|°|小时|分钟|摄氏度|"
        r"毫升|毫米|厘米|千米|公里|毫克|千克|克|天|年|例|次|人|名|份|种|个|组|秒|米|倍|"
        r"(?:(?:[fpnuμmkMGT]?(?:mol|m|g|L|l|s|Hz|Pa|A|V|J|W|F|N|eV|K)|"
        r"min|hr|h|dB|rpm|ppb|ppm|rad|Da)(?:\^?[-+]?\d+|[²³])?)(?![A-Za-z]))")
PAIR = (r"(?<![\d.])([<>≤≥=~±]*\s*[+-]?\s*"+NUM+r")\s*("+UNIT+r"(?:\s*/\s*"+UNIT+r")?)?")
REF = (r"(?i)(?:图|表|公式|附图|附表|Fig(?:ure)?\.?|Tab(?:le)?\.?|Eq(?:uation)?\.?)"
                 r"\s*[(（]?[A-Z]?\d+(?:[.\-]\d+)*[A-Za-z]?[)）]?|\[\d+(?:\s*[,、-]\s*\d+)*\]")
RISK = (r"导致|证实|证明了|因而|根治|彻底|首次|显著|普遍适用|确定有效|必然|"
                  r"\b(?:causes?|proves?|guarantees?|significantly|definitively|always)\b")

def collect(text):
    values = {}
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.translate(str.maketrans("％−–µ～＜＞", "%--μ~<>")).replace("℃","°C")
        line = re.sub(r"(?<=\d)-(?=\d)", " to ", line)
        line = line.replace("<=","≤").replace(">=","≥")
        for pattern in (REF, PAIR):
            parts = []
            last = 0
            for m in re.finditer(pattern, line):
                label = re.sub(r"\s+", "", m.group().replace(",","") if pattern is PAIR else m.group())
                values.setdefault(label, []).append(i)
                parts.extend((line[last:m.start()], " "))
                last = m.end()
            line = "".join(parts)+line[last:]
    return values

def review(source, draft):
    a, b = collect(source), collect(draft)
    return {
        "new_or_changed": {x:b[x] for x in b if x not in a},
        "omitted_or_changed": {x:a[x] for x in a if x not in b},
        "different_frequency": {x:[len(a[x]),len(b[x])] for x in a
                                if x in b and len(a[x]) != len(b[x])},
        "review_phrases": [[i, m.group()] for i, line in enumerate(draft.splitlines(),1)
                           for m in re.finditer(RISK,line,re.I)],
        "nonspace": len(re.sub(r"\s","",draft)),
        "han": len(re.findall(r"[\u3400-\u9fff]",draft)),
        "english_words": len(re.findall(r"[A-Za-z0-9]+(?:['.-][A-Za-z0-9]+)*",draft)),
        "codepoints": len(draft),
    }

def read(name):
    s = Path(name).read_text(encoding="utf-8-sig")
    if not s.strip():
        raise ValueError("empty file")
    return s

def selfcheck():
    pairs = [
        ("5 mg and 12 g", "5 g and 12 mg", {"5g","12mg"}),
        ("2 mg/L", "2 mg/mL", {"2mg/mL"}),
        ("原型A 5 mg", "原型A 5 mg，另增75%", {"75%"}),
        ("−0.32", "0.32", {"0.32"}),
        ("图 7", "表 7", {"表7"}),
        ("试验[3]","试验[4]",{"[4]"}),
        ("3%","3个百分点",{"3个百分点"}),
        ("p < 0.05", "p ≤ 0.05", {"≤0.05"}),
        ("1,200 μm", "1200µm",set()),
        ("1.4e-3 m","1.4e-2 m",{"1.4e-2m"}),
        ("1 mg, 1 mg","1mg",set()),
        ("图2a 示 3.5℃", "图 2a 示 3.5 °C",set()),
    ]
    trials=[set(review(a,b)["new_or_changed"])==want for a,b,want in pairs]
    trials.extend([bool(review("","导致")["review_phrases"]),
                   review("2 V","")["omitted_or_changed"]=={"2V":[1]},
                   review("","识别 12 g")["han"]==2,
                   review("","识别 12 g")["nonspace"]==5])
    print(json.dumps(dict(cases=len(trials),passed=sum(trials),failed=trials.count(False))))
    return int(not all(trials))

def main(args):
    if args==["--self-check"]:
        return selfcheck()
    if len(args)!=2 or "--help" in args:
        print("anchors.py SOURCE.txt DRAFT.md | --self-check")
        return 0 if "--help" in args else 2
    try:
        print(json.dumps(review(read(args[0]),read(args[1])),ensure_ascii=False,indent=2))
        return 0
    except (OSError,UnicodeError,ValueError) as exc:
        print(json.dumps({"error":type(exc).__name__, "hint":"Check both nonempty UTF-8 texts"}))
        return 2

if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
