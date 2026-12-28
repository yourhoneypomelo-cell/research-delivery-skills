"""Conservative, literal candidate extraction. No configuration or code is evaluated."""
from collections import defaultdict
from pathlib import Path
import re
from paperio import save_text, encode, clip

# This list affects navigation only. Joining two values requires review of the original owner.
SCOPE = re.compile(r"(?i)^(run(_?id)?|id|scope|stage|phase|task|arm|group|cohort|model|variant|"
                   r"split|subset|fold|seed|step|method|trial|experiment|exp|version|dataset|"
                   r"wave|treatment|period|site|condition|round|run_name|algorithm|scenario|"
                   r"编号|批次|阶段|模型|组别?|子集|轮次|波次|版本|实验|条件|方法|批号|运行编号|样本号)$")
KEY = r"[\w\u3400-\u9fff][\w./\-\u3400-\u9fff]*(?:[（(][^()\n（）]{1,15}[）)])?"
FIELD = re.compile(r'(?<![\w./-])(?:(?P<flag>--'+KEY+r')(?:[ \t]*=[ \t]*|[ \t]+)|'
                   r"""["']?(?P<k>"""+KEY+r""")["']?[ \t]*(?:=(?!=)|[:：])[ \t]*)"""
                   r"""(?:"(?P<d>[^"\n]*)"|'(?P<s>[^'\n]*)'|(?P<u>(?!--)[^\s,，;；、。#=}\])]+))""")
UNITS = re.compile(r"[ \t]*(?:ms|μs|µs|us|ns|min|hours?|sec(?:onds?)?|s|h|[KMGT]i?B|Hz|kHz|MHz|GHz|"
                   r"%|％|℃|°C|mm|cm|样本|条|人|次|轮|分钟|小时|毫秒|秒|天|周)(?!\w)")
CODE = {".py",".r",".jl",".sh",".do",".sql",".m",".ipynb"}
SETTINGS = {".toml",".ini",".cfg",".yaml",".yml",".conf",".properties"}
HEADER = re.compile(r"^(\s*)(?:-\s+)?("+KEY+r")\s*:\s*(?:#.*)?$")
ARG = re.compile(r"""add_argument\s*\(\s*['"](--?[\w-]+)['"]""")
CELL = re.compile(r"@([1-9]\d*)\.([1-9]\d*)$")


def norm(key):
    return key.casefold().lstrip("-").replace("-","_")


def column(key):
    return key.replace("~1","/").replace("~0","~")


def origin(file):
    ext = Path(file).suffix.lower()
    if ext in CODE:
        return "源码"
    if ext in SETTINGS:
        return "配置"
    if ext in {".csv",".tsv",".xlsx",".xlsm"}:
        return "表"
    if ext in {".json",".jsonl"}:
        return "字段"
    if ext in {".log",".out"}:
        return "日志"
    return "原文"


def literal_pairs(row):
    text = row["text"]
    arg = ARG.search(text) if row["file"].lower().endswith(".py") else None
    for m in FIELD.finditer(text):
        k = m["flag"] or m["k"]
        group = next(n for n in ("d","s","u") if m[n] is not None)
        a,b = m.span(group)
        v = text[a:b]
        if not v.strip() or len(v)>180 or v.startswith(("{","[","//")):
            continue
        if group=="u" and re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?",v):
            unit = UNITS.match(text,b)
            if unit:
                b = unit.end()
                v = text[a:b]
        if k=="default" and arg:
            k=arg[1]
        yield dict(k=k,v=v,at=f"段内字符{a+1}–{b}")


def short_context(pairs):
    return " ".join(k+"="+v for k,v in pairs if SCOPE.fullmatch(norm(k)) and len(v)<72)[:240]


def annotate(rows):
    """Use one physical CSV record, one JSON parent or one text line as context, never elapsed order."""
    parents=defaultdict(list)
    headers=defaultdict(dict)
    for r in rows:
        if "grid" in r:
            grid,ri,ci=r["grid"]
            if ri==1 and r["text"].strip() and len(r["text"])<=100:
                headers[r["file"],grid][ci]=r["text"],r["loc"]
    for group,header in headers.items():
        if len(header)<2 or len({k.strip() for k,_ in header.values()})!=len(header):
            header.clear()
    yaml_stack=[]
    previous=None
    for r in rows:
        file=r["file"]
        ext=Path(file).suffix.lower()
        if previous!=file:
            yaml_stack=[]
            previous=file
        table=r.pop("table",None)
        if file=="task.md":
            continue
        cells=[]
        place=""
        if "grid" in r:
            grid,ri,ci=r.pop("grid")
            header=headers[file,grid].get(ci)
            if header and ri>1 and len(r["text"])<=180 and not r["text"].lstrip().startswith("="):
                k,loc=header
                cells=[dict(k=k,v=r["text"],at="首行表头 "+loc)]
                parents[file,(grid,ri)].append(r)
        elif table:
            (start,end,header),values=table
            for j,(k,v) in enumerate(zip(header,values),1):
                if k.strip() and v.strip() and len(v)<=180 and len(k)<=100 and not v.lstrip().startswith("="):
                    pos=f"第{j}列 {k}（首记录 L{start}"+(f"–{end}" if end!=start else "")+"）"
                    cells.append(dict(k=k,v=v,at=pos,column=j))
        elif "pointer" in r:
            parent,_,last=r["pointer"].rpartition("/")
            name=column(last)
            if name.isdigit():
                name=column(parent.split("/")[-1])+"["+name+"]"
            if r["whole"] and not r["null"] and len(r["text"])<=180 and name:
                cells=[dict(k=name,v=r["text"],at="")]
                parents[file,parent].append(r)
            elif not r["null"]:
                cells=list(literal_pairs(r))
        elif ext not in {".csv",".tsv",".xlsx",".xlsm"} and not (
                ext==".docx" and re.match(r"T\d+R\d+C\d+",r["loc"])):
            if ext in {".yml",".yaml"}:
                ln=r["text"]
                depth=len(ln)-len(ln.lstrip())
                if not ln.lstrip().startswith("#"):
                    while yaml_stack and depth<=yaml_stack[-1][0]:
                        yaml_stack.pop()
                    top=HEADER.match(ln)
                    if top:
                        yaml_stack.append((depth,top[2]))
                place="/".join(item[1] for item in yaml_stack)
            cells=list(literal_pairs(r))
        if cells:
            r["cells"]=cells
            scope=short_context((c["k"],c["v"]) for c in cells)
            r["context"]=" ".join(filter(None,[place,scope]))
    for subset in parents.values():
        related=[(r["cells"][0]["k"],r["text"],r["id"]) for r in subset
                 if len(r["text"])<=100 and SCOPE.fullmatch(norm(r["cells"][0]["k"]))]
        # Sibling identifiers retain their own cell or pointer, never the value's location.
        if related:
            hint=short_context((k,v) for k,v,_ in related)
            for row in subset:
                row["context"]=hint
                row["siblings"]=[n for _,_,n in related[:24]]


def candidates(row):
    """An empty or long CSV field must never renumber a later column."""
    for j,c in enumerate(row.get("cells",[]),1):
        yield c.get("column",j),c


def preview(row):
    if not row.get("cells"):
        return ""
    parts=[f'@{row["id"]}.{i} {c["k"]}={encode(c["v"])}' for i,c in candidates(row)]
    return "\n  "+(row["context"]+" | " if row["context"] else "")+"  ".join(parts)


def reports(rows,work):
    groups=defaultdict(list)
    count=0
    for row in rows:
        for j,c in candidates(row):
            count+=1
            groups[norm(c["k"])].append((row,j,c))
    intro=f"发现 {count} 个字面候选。下列同名异值按拼写聚合，可能来自不同组、步骤、版本或数据行。先核对象再判冲突。"
    lines=[intro]
    small=[intro]
    for key,items in sorted(groups.items(),key=lambda p:(len(p[1]),p[0])):
        if len({c["v"] for _,_,c in items})<2:
            continue
        lines.append("\n"+key+"  ("+str(len(items))+")")
        brief=[]
        seen=set()
        for r,j,c in items:
            code=f'@{r["id"]}.{j}'
            lines.append(f'{code} {c["k"]}={encode(c["v"])}  [{origin(r["file"])}] {r["file"]} {r["loc"]} {c["at"]} {r["context"]}'.rstrip())
            if c["v"] not in seen and len(brief)<4:
                brief.append(code+"="+clip(encode(c["v"]),56))
                seen.add(c["v"])
        if len(small)<14:
            small.append(key+"  "+"  ".join(brief)+(" …" if len(items)>len(brief) else ""))
    save_text(work/"compare.txt","\n".join(lines)+"\n")
    return "\n".join(small)
