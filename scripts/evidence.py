"""Bind statements to spans, labelled cells, or explicitly human-read visual evidence."""
from decimal import Decimal, localcontext
import re

from paperio import require
from structure import getrow, eligible

NUMBER = re.compile(r"[<>≤≥≈~]?\s*[+−-]?(?:\d+(?:[.,]\d+)*|\.\d+)(?:[eE][+−-]?\d+)?(?:\s*[%％‰])?")
TOKEN = re.compile(r"\{\{([1-9]\d*):(\*|[1-9]\d*)(?:-([1-9]\d*):([1-9]\d*))?\}\}")
PCT = re.compile(r"([+−-]?\d+(?:\.\d+)?)\s*[%％]$")


def string(s,label):
    require(type(s) is str and s.strip(),"需要非空文本 "+label)
    return s


def unique_list(items,label):
    require(type(items) is list and all(type(x) is str and x.strip() for x in items),
            label+" 应为字符串列表")
    return list(dict.fromkeys(items))


def usable(r,idx):
    require(r["file"]!="task.md","任务说明不能充当论文依据")
    if r["file"]=="case.json":
        require(eligible(r,idx),"case.json 仅允许引用核过的原文，先在 layout.json 的 inline 指出字段路径")


def verify_span(r,q,idx):
    usable(r,idx)
    text = r["text"]
    string(q,"逐字短引")
    a = text.find(q)
    require(a>=0,f"[{r['id']}] 无此短引，核对标点、空格和换行")
    if not any(c.isdigit() for c in q):
        return
    ranges = [(m.start()+len(m[0])-len(m[0].lstrip()),m.end()) for m in NUMBER.finditer(text)]
    while a>=0:
        b = a+len(q)
        if not any(lo<a<hi or lo<b<hi for lo,hi in ranges):
            return
        a = text.find(q,a+1)
    raise ValueError(f"[{r['id']}] 短引截断了数字、符号或百分号，请带完整量值和对象")


def span(pair,idx):
    first,last = map(int,pair.split("-"))
    require(first<last<=first+11,"跨行引用用连续 2–12 段，长段分引")
    rows = [getrow(idx,n) for n in range(first,last+1)]
    for r in rows:
        usable(r,idx)
    require(len({r["section"] for r in rows})==1,"跨文件或跨节请分开引")
    require(not any("OCR待核" in r["loc"] or " JSON " in r["loc"] for r in rows),
            "带字段路径或 OCR 的材料请逐段引")
    if rows[0]["file"].lower().endswith(".pdf"):
        where = {(r["loc"].split(" ")[0],r["loc"][-1] if r["loc"][-1] in "左右" else "") for r in rows}
        require(len(where)==1,"跨页或跨栏请分开引")
    q = "\n".join(r["text"].strip() for r in rows)
    require(len(q)<=480,"连续行过长，改用多条短引")
    return dict(file=rows[0]["file"],loc=rows[0]["loc"]+" 至 "+rows[-1]["loc"],quote=q,
                role="原文",n=first,end=last,mode="连续提取行，保留换行")


def cite(ref,idx):
    if type(ref) is str and re.fullmatch(r"[1-9]\d*-[1-9]\d*",ref):
        return span(ref,idx)
    if type(ref) is dict:
        f,loc,seen = (string(ref.get(k),k) for k in ("file","loc","seen"))
        require(f in idx["files"] and f not in ("case.json","task.md"),"图读位置应指向实际文献或图片")
        return dict(file=f,loc=loc,role=string(ref.get("role","图读"),"role"),seen=seen,mode="人工读图，未逐字校验")
    if type(ref) is int:
        text = getrow(idx,ref)["text"].strip()
        require(len(text)<=220,f"[{ref}] 较长，请改用 [段号,逐字短引]")
        ref = [ref,text]
    require(type(ref) is list and len(ref) in (2,3),"refs 的每项用段号、[段号,短引,可选作用] 或图读对象")
    n,q = ref[:2]
    role = string(ref[2],"证据作用") if len(ref)==3 else "原文"
    r = getrow(idx,n)
    verify_span(r,q,idx)
    mode = "OCR候选，需核图" if "OCR待核" in r["loc"] else "文本层逐字"
    out = dict(file=r["file"],loc=r["loc"],quote=q,role=role,n=n,mode=mode)
    if r["heading"] and " JSON " in r["loc"]:
        out["context"] = r["heading"]
    return out


def cite_text(ref):
    part = "「"+ref["quote"]+"」" if "quote" in ref else ref["seen"]+"（"+ref["mode"]+"）"
    context = " "+ref["context"] if ref.get("context") else ""
    role = ref["role"]+" " if ref["role"]!="原文" else ""
    return f"{role}{ref['file']} {ref['loc']}{context} {part}"


def collect(target,x):
    if x not in target:
        target.append(x)
    return x


def cell(idx,rec,n,c,manual=False):
    require(n in idx["grid"],f"[{n}] 未能定位表行。用 table 核表头，复杂表改用多条短引")
    tab,row = idx["grid"][n]
    h = tab["header"]
    require(2<=c<=len(row) and row[c-1],f"[{n}] 第 {c} 列为空或越界，首列为行名")
    for key,role in ((h,"表头"),(n,"表行")):
        text = getrow(idx,key)["text"].strip()
        if manual and key==n:
            text = row[0]
            if any(r.get("n")==n and text in r.get("quote","") for r in rec["refs"]):
                continue
            role = "行名"
        if not any(r.get("n")==key and r.get("quote")==text for r in rec["refs"]):
            collect(rec["refs"],cite([key,text,role],idx))
    return collect(rec["cells"],dict(file=getrow(idx,n)["file"],header=h,header_loc=getrow(idx,h)["loc"],
                   row=n,row_loc=getrow(idx,n)["loc"],column=c,axis=tab["columns"][0],
                   row_label=row[0],column_label=tab["columns"][c-1],raw=row[c-1]))


def bind_rows(rec,idx):
    """Restore row/column meaning even when the author only quoted an original table row."""
    pairs = []
    explicit = {c["row"] for c in rec["cells"]}
    for ref in list(rec["refs"]):
        n = ref.get("n")
        if n not in idx["grid"] or n in explicit or "end" in ref:
            continue
        tab,raw = idx["grid"][n]
        labels = []
        for c,x in enumerate(raw[1:],2):
            if not x or x not in ref["quote"] or not re.search(r"\d",x):
                continue
            if NUMBER.fullmatch(x) and x.strip() not in [m[0].strip() for m in NUMBER.finditer(ref["quote"])]:
                continue
            bound = cell(idx,rec,n,c,manual=True)
            labels.append(bound["column_label"]+" "+bound["raw"])
        if labels:
            collect(pairs,raw[0]+"（"+"，".join(labels)+"）")
    rec["paired"] = pairs
    rows = {c["row"] for c in rec["cells"]}
    if len(rows)!=1:
        return
    # Only stop on a reciprocal exchange of two explicitly named, distinct scalar values.
    n = next(iter(rows))
    tab,columns = idx["grid"][n]
    scalar = {label:x for label,x in zip(tab["columns"][1:],columns[1:]) if NUMBER.fullmatch(x)}
    matched = {}
    if len(scalar)<2:
        return
    for label in scalar:
        reg = re.compile(r"(?<![A-Za-z0-9_])"+re.escape(label)+r"\s*(?:为|是|=|:|：|达)?\s*("+NUMBER.pattern+r")(?![\d.%％])")
        vals = {m[1].strip() for m in reg.finditer(rec["claim"])}
        if len(vals)==1:
            matched[label] = next(iter(vals))
    for a,x in matched.items():
        if scalar[a]==x:
            continue
        for b,y in matched.items():
            if a!=b and scalar[b]==x and y==scalar[a]:
                raise ValueError(f"[{n}] 两列取值疑似互换。原表 {columns[0]}（{a} {y}，{b} {x}）。核对行列或用 {{{{{n}:*}}}}，多来源冲突分条写")


def replace_cells(text,rec,idx):
    """Inject labels together with original values. Derived gaps are always identified."""
    def put(m):
        row,col,other,ocol = m.groups()
        n = int(row)
        require(n in idx["grid"],f"[{n}] 无规则表，查看 outline.txt 或引原行")
        if col=="*":
            require(not other,"差值需明确两列")
            tab,raw = idx["grid"][n]
            labels = []
            for c in range(2,len(raw)+1):
                x = cell(idx,rec,n,c)
                labels.append(x["column_label"]+" "+x["raw"])
            return raw[0]+"（"+"，".join(labels)+"）"
        a = cell(idx,rec,n,int(col))
        if other is None:
            return a["row_label"]+"（"+a["column_label"]+" "+a["raw"]+"）"
        require((other==row)!=(col==ocol),"差值只允许同一行或同一列中两格，基准写在后面")
        b = cell(idx,rec,int(other),int(ocol))
        require(a["header"]==b["header"],"两格不属同一张表，不自动作差")
        shared,axis = ("row_label","column_label") if row==other else ("column_label","row_label")
        require(a[axis]!=b[axis],"两个标签相同，需结合分层和表注人工核实")
        matches = [PCT.fullmatch(x["raw"]) for x in (a,b)]
        require(all(matches),"差值只接受两个明示 % 的单值，范围、误差、脚标或换算需另行判断")
        with localcontext() as ctx:
            ctx.prec = max(32,len(a["raw"])+len(b["raw"])+2)
            u,v = [Decimal(t[1].replace("−","-")) for t in matches]
            diff = format(u-v,"+f")
        collect(rec["derived"],dict(operation="percentage_point_difference",fixed=a[shared],
                left=dict(row=n,column=int(col),label=a[axis]),right=dict(row=int(other),column=int(ocol),label=b[axis]),
                expression=a["raw"]+" − "+b["raw"],value=diff,unit="百分点"))
        return f"{a[shared]}的差值为 {diff} 个百分点（{a[axis]} − {b[axis]}，按表中显示值计算）"
    # Nested TeX braces are common. Only reserve numeric double-brace coordinates.
    leftover = TOKEN.sub("",text)
    require(not re.search(r"\{\{\s*\d+\s*(?::|\}\})",leftover),
            "未识别表格取值标记，使用 {{行段号:列号}}")
    return TOKEN.sub(put,text)


def figures(text):
    return {re.sub(r"\s","",m[0]).replace("−","-").replace("％","%") for m in NUMBER.finditer(text)}


def review(rec,allrefs,idx):
    """Flag unmatched literal numbers and uncited nearby notes. Never infer a missing finding."""
    hints = []
    evidence = " ".join(r.get("quote",r.get("seen","")) for r in allrefs)
    proof = figures(evidence) | {x["value"] for x in rec["derived"]}
    prose = " ".join(rec[k] for k in ("claim","conditions","limits","interpretation"))
    def values(x):
        if type(x) is dict:
            return " ".join(values(t) for t in x.values())
        if type(x) is list:
            return " ".join(values(t) for t in x)
        return str(x)
    extra = sorted(figures(prose+" "+values(rec["fields"]))-proof)
    if extra:
        hints.append("这些数或符号未在所引原句逐字出现，复算或补引 "+"、".join(extra))
    cited = {i for r in allrefs if "n" in r for i in range(r["n"],r.get("end",r["n"])+1)}
    for head in sorted({c["header"] for c in rec["cells"]}):
        table = next(t for t in idx["tables"] if t["header"]==head)
        bound = [c for c in rec["cells"] if c["header"]==head]
        values = {c["raw"] for c in bound}
        selected = {(c["row"],c["column"]) for c in bound}
        candidates = []
        for i in table["rows"]:
            row = idx["grid"][i][1]
            for j,raw in enumerate(row[1:],2):
                if raw in values and (i,j) not in selected:
                    candidates.append(f"[{i}:{j}] {row[0]} × {table['columns'][j-1]} {raw}")
                    if len(candidates)>=3:
                        break
            if len(candidates)>=3:
                break
        if candidates:
            hints.append("同值还在其他格，请按对象和列名区分　"+" ｜ ".join(candidates))
        for row in idx["rows"][table["rows"][-1]:table["rows"][-1]+3]:
            if row["file"]!=getrow(idx,head)["file"]:
                break
            if re.match(r"^(?:[*†‡※]|注[：: ]|表注|notes?\b|footnote|[a-z]\s{2,})",row["text"].strip(),re.I) and row["id"] not in cited:
                hints.append(f"表后 [{row['id']}] 可能限定结果，核对后补引或说明")
    if any("OCR" in ref["mode"] for ref in allrefs):
        hints.append("有 OCR 候选，先核图，未确认须标出")
    if len({ref["file"] for ref in allrefs})>1:
        hints.append("涉及多文件，核实同一研究、版次或明确比较关系")
    return hints
