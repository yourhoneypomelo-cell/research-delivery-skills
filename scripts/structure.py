"""A reversible navigation layer. Nothing here decides what a paper found."""
import csv
from pathlib import Path
import re
from paperio import load, require, save_text, clip

CHAPTER = re.compile(
    r"(?:摘要|提要|引言|绪论|前言|背景|研究问题|相关工作|研究设计|方法|资料与方法|材料与方法|对象与方法|"
    r"数据(?:与方法|来源)?|实验(?:设置|设计|结果)?|结果(?:与讨论)?|分析|讨论|总结|结论(?:与展望)?|展望|局限性?|"
    r"补充材料|参考文献|致谢|abstract|summary|introduction|background|objectives?|related work|"
    r"design|study (?:design|population)|participants?|data(?: and methods)?|methods?|methodology|"
    r"materials? and methods?|experiments?|experimental (?:section|setup)|evaluation|statistical analysis|"
    r"results?(?: and discussion)?|findings|discussion|limitations?|conclusions?|acknowledg[e]?ments?|"
    r"references|bibliography|supplementary (?:information|materials?)|supporting information|"
    r"(?:appendix|附录)(?:\s*[A-Z0-9一二三](?:[ .:：].{1,64})?)?)\s*[:：]?$", re.I)
CAPTION = re.compile(r"^(?:附?[图表]|(?:supplementary\s+)?(?:fig(?:ure)?|table|scheme)\.?)\s*[ASB]?\d+",re.I)
EXCEPTION = re.compile(r"^(?:[*†‡※]|注[：: ]|[图表]注|note[s]?[.: ]|footnote|correction|erratum)|勘误|仅限|更正|排除|局限|未报告|无法推断|不能外推|"
                       r"\b(?:restricted to|excluded|cannot|only in|limitations?|not (?:measured|reported|significant)|adjusted for|except|corrigendum)\b",re.I)
RULE = re.compile(r":?-{2,}:?$")
SIGNALS = (
    ("问题",re.compile(r"研究问题|本文旨在|检验|假设|试图|我们问|\b(?:aims?|hypothes\w*|we (?:ask|test|investigate|propose))\b",re.I)),
    ("对象",re.compile(r"样本|纳入|剔除|排除|共计|基线|入组|数据集|\b(?:included|excluded|dataset|enrolled|participants?|sample size|baseline|n\s*=)",re.I)),
    ("定义",re.compile(r"定义|分母|记为|阈值|对照|假定|前提|采用|以.+为单位|\b(?:defined|denotes|computed|threshold|measured|assume|randomi[sz]\w*|denominator)\b",re.I)),
    ("比较",re.compile(r"高于|低于|升高|下降|显著|区间|表\s*\d|[0-9][%％]|[0-9]\s*±|\b(?:found|increased|decreased|differ\w*|compared|than|CI|p\s*[<=>])",re.I)),
    ("限定",EXCEPTION),
    ("收束",re.compile(r"综上|表明|提示|认为|结论|仍需|\b(?:conclude|suggests?|indicates?|implies|in summary|taken together)\b",re.I))
)


def title_level(row):
    t = row["text"].strip()
    if not t or len(t)>150 or "OCR待核" in row["loc"]:
        return 0
    if " JSON " in row["loc"] and not re.search(r" 值内",row["loc"]):
        if re.search(r"/(?:sections?|chapters?)/\d+/(?:title|heading|name|section|section_title)$",row["loc"],re.I):
            return 2
        if re.search(r"/(?:heading|section|section_title|paper_title|title)$",row["loc"],re.I):
            return 1
    if re.match(r"^#{1,6}\s+\S",t):
        return len(t)-len(t.lstrip("#"))
    if t == row["heading"] and row["file"].lower().endswith(".docx"):
        return 1
    tex = re.match(r"^\\((?:sub){0,2})section\*?\{", t)
    if tex:
        return 1 + len(tex[1])//3
    if CHAPTER.fullmatch(t):
        return 1
    if len(t)>92 or re.search(r"[。；;!！]|[?？].|[.]$|[.·]{3,}|\s{4,}\d+$",t) or CAPTION.match(t):
        return 0
    if re.match(r"^(第[一二三四五六七八九十百\d]+[章节篇]|[一二三四五六七八九十]+[、.]\s*\S|[IVX]+[.]\s+[A-Z])",t):
        return 1
    m = re.match(r"^(\d{1,2}(?:\.\d{1,2}){0,4})(?:[.、．)]\s*|\s+)([A-Za-z\u4e00-\u9fff].+)",t)
    if m and not re.match(r"^\d+\s{2,}",t):
        return m[1].count(".")+1
    return 0


def getrow(idx,n):
    require(type(n) is int and 1<=n<=len(idx["rows"]),f"检查段号 {n}，从 1 开始")
    return idx["rows"][n-1]


def eligible(r,idx):
    if r["file"]=="task.md":
        return False
    if r["file"]!="case.json":
        return True
    ptr = r["loc"].partition(" JSON ")[2].partition(" 值内L")[0]
    return any(ptr==p or ptr.startswith(p+"/") for p in idx["inline"])


def cells(row, fmt):
    t = row["text"].strip()
    if "字符" in row["loc"] or "OCR待核" in row["loc"]:
        return []
    if fmt == "pipe":
        if "|" not in t or "\\|" in t:
            return []
        fields = t.removeprefix("|").removesuffix("|").split("|")
    elif fmt in ("csv","tsv"):
        try:
            fields = next(csv.reader([row["text"]],delimiter="," if fmt=="csv" else "\t", strict=True))
        except (csv.Error,StopIteration):
            return []
    else:
        fields = re.split(r" {2,}|\t",t)
    return [s.strip() for s in fields]


def make_tables(idx, manual):
    """Only rectangular, single-header records. Aligned PDF text requires explicit row selection."""
    rows = idx["rows"]
    tables = []
    grid = {}
    alerts = []

    def add(h,selected,fmt,explicit=False):
        header = getrow(idx,h)
        names = cells(header,fmt)
        valid = len(names)>=2 and all(names[1:]) and len(set(names[1:]))==len(names)-1
        if not valid or not selected:
            if explicit:
                raise ValueError(f"[{h}] 表头为空、重复或无法分列。改引表头、行和表注原句")
            alerts.append(f"[{h}] 未建立单层表，检查空列、重复表头或跨行")
            return
        tab = dict(header=h,columns=names,format=fmt,rows=[],explicit=explicit)
        for n in selected:
            r = getrow(idx,n)
            row = cells(r,fmt)
            if r["file"]!=header["file"] or n<=h or len(row)!=len(names) or not row[0]:
                if explicit:
                    raise ValueError(f"[{n}] 与表头 [{h}] 列数、来源或先后关系不符")
                alerts.append(f"[{n}] 无法和 [{h}] 逐列配对，查原表")
                continue
            require(n not in grid, f"[{n}] 重复归表")
            tab["rows"].append(n)
            grid[n] = (tab,row)
        if tab["rows"]:
            tables.append(tab)
    for group in manual:
        require(type(group) is list and len(group)>=2,"tables 每组填 [表头段号,数据段号,…]")
        head = getrow(idx,group[0])
        ext = Path(head["file"]).suffix.lower()
        fmt = {".tsv":"tsv",".csv":"csv"}.get(ext,"pipe" if "|" in head["text"] else "spaces")
        add(group[0],group[1:],fmt,True)
    for f in idx["status"]:
        if not f["count"] or f["file"]=="task.md":
            continue
        start,end = f["first"],f["last"]
        ext = Path(f["file"]).suffix.lower()
        if ext in (".tsv",".csv"):
            if any(start<=t["header"]<=end for t in tables):
                continue
            if any("（L" in r["loc"] or "字符" in r["loc"] for r in rows[start-1:end]) or f["warnings"]:
                alerts.append(f"{f['file']} 非规则单行记录，不自动分列")
                continue
            add(start,range(start+1,end+1),ext[1:])
            continue
        for divider in range(start+1,end):
            parts = cells(rows[divider-1],"pipe")
            if len(parts)<2 or not all(RULE.fullmatch(s) for s in parts):
                continue
            h = divider-1
            if any(t["header"]==h for t in tables):
                continue
            body = []
            for n in range(divider+1,end+1):
                if not cells(rows[n-1],"pipe"):
                    break
                body.append(n)
            if len(cells(rows[h-1],"pipe"))==len(parts):
                add(h,body,"pipe")
    idx["tables"],idx["grid"],idx["alerts"] = tables,grid,alerts


def organize(idx,work):
    path = work/"layout.json"
    spec = load(path) if path.exists() else {}
    require(type(spec) is dict and set(spec)<= {"headings","tables","inline"}, "layout.json 可用 headings、tables、inline")
    edits = spec.get("headings",{})
    for k,v in edits.items():
        getrow(idx,int(k))
        require(k==str(int(k)) and type(v) is int and 0<=v<=6,"层级填 1 到 6，取消填 0")
    idx["inline"] = spec.get("inline",[])
    require(type(idx["inline"]) is list and all(type(p) is str and p.startswith("/") and len(p)>1 for p in idx["inline"]),
            "inline 只填已核实为原文的 case.json 字段指针列表")
    sections = {}
    for f in idx["status"]:
        if not f["count"]:
            continue
        stack = []
        current = None
        for r in idx["rows"][f["first"]-1:f["last"]]:
            n = r["id"]
            # No chapters inferred from instructions or isolated spreadsheet cells.
            material = eligible(r,idx)
            level = 0 if not material or Path(f["file"]).suffix.lower() in (".csv",".tsv",".xlsx",".xlsm") else title_level(r)
            if level and current and stack[-1:]==[(level,r["text"].strip())] and " JSON " in r["loc"]:
                level = 0
            level = edits.get(str(n),level)
            if current and f["file"]=="case.json" and eligible(getrow(idx,n-1),idx)!=material:
                stack = []
                current = None
            if level or not current:
                if level:
                    while stack and stack[-1][0]>=level:
                        stack.pop()
                    stack.append((level,re.sub(r"^#{1,6}\s+","",r["text"].strip())))
                trail = " › ".join(v for _,v in stack) or "文件起始"
                current = dict(start=n,end=n,file=f["file"],loc=r["loc"],title=trail,level=level)
                sections[n] = current
            current["end"] = n
            r["section"] = current["start"]
    idx["sections"] = sections
    make_tables(idx,spec.get("tables",[]))
    return idx


def display(r,idx,show_title=True):
    n = r["id"]
    sec = idx["sections"][r["section"]]
    info = " · "+r["heading"] if r["heading"] and r["heading"] not in sec["title"] else ""
    title = "\n◆ "+r["file"]+"　"+sec["title"]+"\n" if show_title else ""
    return title+f"[{n}] {r['loc']}{info}  {r['text']}"


def table_text(idx,t,limit=5):
    h = t["header"]
    names = " | ".join(f"{i}={s}" for i,s in enumerate(t["columns"],1))
    lines = [f"表头 [{h}] {names}  · {len(t['rows'])} 行"]
    for n in t["rows"][:limit]:
        lines.append("  ["+str(n)+"] "+" | ".join(idx["grid"][n][1]))
    if len(t["rows"])>limit:
        lines.append(f"  …末行 [{t['rows'][-1]}]，用 read 续看")
    return "\n".join(lines)


def outline(idx):
    lines = []
    for f in idx["status"]:
        if not f["count"] or f["file"]=="task.md" or (f["file"]=="case.json" and not idx["inline"]):
            continue
        lines.append("◆ "+f["file"])
        for s in idx["sections"].values():
            if s["file"]==f["file"] and eligible(getrow(idx,s["start"]),idx):
                lines.append(f"  [{s['start']}–{s['end']}] {s['loc']}  {s['title']}")
        last = None
        for r in idx["rows"][f["first"]-1:f["last"]]:
            if not eligible(r,idx):
                continue
            last = r
            if CAPTION.match(r["text"].strip()) or EXCEPTION.search(r["text"]):
                lines.append(f"  · [{r['id']}] {r['text'].strip()[:112]}")
        for t in idx["tables"]:
            if f["first"]<=t["header"]<=f["last"]:
                lines.append(table_text(idx,t,2))
        if last:
            lines.append(f"  尾 [{last['id']}] "+last["text"].strip()[:100])
    return "\n".join(lines+idx["alerts"])


def routes(idx):
    """Pick bookends and scattered reading leads per section; never turn them into claims."""
    for sec in idx["sections"].values():
        if not eligible(getrow(idx,sec["start"]),idx):
            continue
        a,b = sec["start"],sec["end"]
        data = idx["rows"][a-1+int(bool(sec["level"])):b]
        if not data:
            continue
        picks = {data[0]["id"]:"首",data[-1]["id"]:"尾"}
        for label,pattern in SIGNALS:
            candidates = reversed(data) if label in ("收束","限定") else iter(data)
            for r in candidates:
                if r["id"] not in picks and pattern.search(r["text"]):
                    picks[r["id"]] = label
                    break
        head = f"◆ {sec['file']} [{a}–{b}] {sec['title']}"
        block = [head]
        for i in sorted(picks):
            t = getrow(idx,i)["text"].strip()
            block.append(f"[{i}] {picks[i]}　"+(t if len(t)<=148 else t[:145]+"…"))
        yield sec,"\n".join(block)


def skim(idx,options):
    size = 0
    print("各节原行节选，仅作补读入口。标题存疑用 map 修正。")
    for sec,text in routes(idx):
        if sec["end"]<options.start or options.file and options.file!=sec["file"]:
            continue
        if size and size+len(text)>options.limit:
            print(f"后续从 --start {sec['start']} 继续")
            break
        print(text)
        size += len(text)+1


def write_map(idx,work):
    mapping = outline(idx)
    save_text(work/"outline.txt",mapping+"\n")
    save_text(work/"route.txt","按实际章节抽取的原行线索，省略处需补读。\n"+"\n\n".join(block for _,block in routes(idx))+"\n")
    # Compact for long documents. Keep evidence IDs distinct from original locations.
    stream = []
    for r in idx["rows"]:
        if r["section"]==r["id"]:
            stream.append("\n◆ "+r["file"]+"  "+idx["sections"][r["section"]]["title"])
        stream.append(f"[{r['id']}] {r['loc']}  {r['text']}")
    save_text(work/"passages.txt","\n".join(stream)+"\n")
    return mapping


def read_rows(doc, options):
    rows = doc["rows"]
    require(options.limit>=240,"显示上限至少 240 字符")
    if options.command=="read":
        first = options.start
        last = options.end if options.end is not None else first
        require(1<=first<=last<=len(rows),f"段号范围为 1–{len(rows)}")
        found = rows[first-1:last]
    elif options.command=="pick":
        found = [getrow(doc,i) for i in dict.fromkeys(options.ids)]
    elif options.command=="table":
        t = next((item for item in doc["tables"] if options.id==item["header"] or options.id in item["rows"]),None)
        require(t, "该段没有规则表。看 outline.txt，核图后可在 layout.json 选行")
        print(clip(table_text(doc,t,200),options.limit))
        found = [getrow(doc,i) for i in range(max(1,t["header"]-2),t["header"])]
        found += rows[t["rows"][-1]:t["rows"][-1]+3]
        found = [r for r in found if r["file"]==getrow(doc,t["header"])["file"]]
    else:
        terms = [s.casefold() for s in options.terms if s.strip()]
        require(terms,"需要搜索内容")
        hits = [r for r in rows if (not options.file or r["file"]==options.file)
                and r["id"]>=options.start and (all if options.all else any)(t in r["text"].casefold() for t in terms)]
        seen = set()
        for r in hits:
            for pos in range(max(1,r["id"]-options.context),min(len(rows),r["id"]+options.context)+1):
                if rows[pos-1]["file"]==r["file"]:
                    seen.add(pos)
        found = [rows[k-1] for k in sorted(seen)]
        print(f"命中 {len(hits)} 段，含同文件邻段。无命中不能证明不存在。")
    size,prior = 0,None
    for row in found:
        chunk = display(row,doc,row["section"]!=prior)
        prior = row["section"]
        if size and size+len(chunk)>options.limit:
            print(f"从 [{row['id']}] 继续或查 passages.txt。")
            break
        print(chunk)
        size += len(chunk)+1
