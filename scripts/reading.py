"""Source navigation, including candidate bibliographic lines from local records.
Heuristics for finding records, not an importer or source authority.
"""
from collections import defaultdict
from pathlib import Path
import re

from paperio import clip, save_text


ROLES = [
    ("研究问题",r"背景|难点|问题|挑战|制约|旨在|目的|目标|motiv|problem|challenge|objective|aim of"),
    ("设计与对照",r"基线|方法|对照|比较|对象|样本|评价|样区|纳入|划分|设计|实验|方法|回放|评估|baseline|versus|compar|sample|evaluat|method|dataset|cohort|experiment"),
    ("主要发现",r"结果|发现|图\s*\d|表\s*\d|报道|报告|\d\s*[%％]|result|finding|outcome|table\s*\d|fig(?:ure)?\.?\s*\d|interval|p\s*[<=>]"),
    ("限制与反例",r"仅[限在含有纳用做]|只[含在纳用]|局限|限制|外推|然而|例外|未[统计观报验测做记录覆盖]|不能|无法|尚[不无未]|despite|however|not\b|except|limitation|only\b|inconclusive|remains? (?:unclear|unknown)"),
    ("版本与书目",r"勘误|更正|修订|预印本|撤回|撤稿|参考文献|[Dd][Oo][Ii]\b|\b10\.\d{4,9}/|retract|errat|revis|corrig|preprint|references\b")
]
LOOK = [(name, re.compile(pattern, re.I)) for name, pattern in ROLES]


def chunks(block, rx):
    group = []
    for r in block:
        if rx.match(r["text"]):
            if group:
                yield group
            group = [r]
        elif group:
            group.append(r)
    if group:
        yield group


def records(path, block):
    ext = Path(path).suffix.lower()
    if ext in (".bib", ".ris"):
        pattern = (r"\s*@[a-zA-Z]+\s*[{(]" if ext==".bib" else r"\s*TY\s*-\s*")
        yield from chunks(block,re.compile(pattern))
    elif ext == ".json":
        groups = defaultdict(list)
        for r in block:
            # Keep each array element distinct, even inside a single case file.
            m = re.search(r"JSON ((?:/[^/]+)*?/\d+)(?=/| |$)",r["loc"])
            groups[m[1] if m else ""].append(r)
        for group in groups.values():
            yield group
    else:
        yield block


def bib_fields(text):
    """Take simple literal BibTeX values, including nested braces. Skip macros."""
    header = re.match(r"\s*@(?!comment\b|string\b|preamble\b)\w+\s*[{(]\s*([^,\s]+)\s*,",text,re.I)
    if not header:
        return "", {}
    found, pos = {}, header.end()
    while pos < len(text):
        field = re.match(r"[\s,]*([\w-]+)\s*=\s*", text[pos:])
        if not field:
            break
        name = field[1].lower()
        pos += field.end()
        if pos == len(text):
            break
        if text[pos] in '{"':
            quote = text[pos]=='"'
            depth = 0 if quote else 1
            start = pos+1
            pos = start
            while pos < len(text):
                ch = text[pos]
                if ch == "\\":
                    pos += 2
                    continue
                if quote and ch=='"' and depth==0:
                    break
                if ch=="{":
                    depth += 1
                if ch=="}":
                    depth -= 1
                    if not quote and depth==0:
                        break
                pos += 1
            if pos >= len(text):
                break
            value = text[start:pos]
            pos += 1
        else:
            literal = re.match(r"[\w.+:/-]+",text[pos:])
            if not literal:
                break
            pos += literal.end()
            if not literal[0].isdigit():
                continue
            value = literal[0]
        if text[pos:].lstrip().startswith("#"):
            break
        found.setdefault(name, value)
    return header[1], found


def candidate(path, group):
    ext = Path(path).suffix.lower()
    key = ""
    fields = {}
    if ext==".bib":
        key, fields = bib_fields("\n".join(r["text"] for r in group))
    if ext==".ris":
        authors = []
        for r in group:
            m = re.match(r"^\s*(\w\w)\s*-\s*(.+)", r["text"])
            if not m:
                continue
            if m[1]=="AU":
                authors.append(m[2].strip())
            fields.setdefault(m[1].lower(), m[2])
        if authors:
            fields["author"] = ", ".join(authors)
        key = fields.get("id","")
    if ext==".json":
        for r in group:
            m = re.search(r"JSON (/.+)$",r["loc"])
            if not m:
                continue
            k = m[1].rsplit("/",1)[-1].casefold()
            fields.setdefault(k, r["text"])
        key = fields.get("id","")
    def pick(*names):
        for name in names:
            if name in fields:
                return " ".join(fields[name].split()).replace("|","∣")
        return ""
    title = pick("title","ti","t1","题名","标题")
    author = pick("author","authors","a1","作者")
    year = pick("year","py","y1","年份")
    venue = pick("journal","booktitle","container-title","venue","jo","jf","t2","期刊","会议","publisher")
    if not title or not (author or year or venue):
        return None
    if ext==".ris" and re.match(r"^\d{4}(/|$)", year):
        year=year[:4]
    if not re.fullmatch(r"[\w.+/-][\w.:+/-]*",key) or key==".":
        key="W"+str(group[0]["id"])
    span=f'{group[0]["id"]}-{group[-1]["id"]}'
    if group[-1]["id"]-group[0]["id"]+1 != len(group):
        return None
    return "|".join(["@"+key,span,author or "?",year or "?",title,venue or "?"])


def navigation(rows, work):
    byfile = defaultdict(list)
    for r in rows:
        if r["file"]!="task.md":
            byfile[r["file"]].append(r)
    out = ["# 对读入口", "", "按文件或记录导航。行号只用于回读，同词不保证含义相同。"]
    candidates = []
    for name, block in byfile.items():
        out += ["", "## "+name]
        for group in records(name,block):
            start,end = group[0]["id"],group[-1]["id"]
            header = candidate(name,group)
            if header:
                candidates.append(header)
            out.append(f"\n[{start}–{end}] "+clip(header or group[0]["text"],140))
            for label,rx in LOOK:
                hits = [r for r in group if rx.search(r["text"])]
                if not hits:
                    continue
                chosen = hits if len(hits)<=3 else [hits[0],hits[len(hits)//2],hits[-1]]
                hints = [f'[{r["id"]}] '+clip(r["text"].strip(),105) for r in chosen]
                out.append(f"- {label} ({len(hits)}) "+" / ".join(hints))
    save_text(work/"readmap.md", "\n".join(out)+"\n")
    save_text(work/"catalog.txt", "# 自动候选，须查原记录、缺失字段及版本。元数据不能代替研究原文，按需补入正文段号。\n"+
              "\n".join(candidates)+"\n")
    return len(candidates)

