"""Compile one reviewed research tree and typed links. No inference from proximity."""
from collections import defaultdict
import re
import unicodedata as ud

from paperio import require, encode
from cells import select, contrasts

KINDS = {
    "topic": ("主题", "Topic"), "group": ("分组", "Group"),
    "fact": ("事实", "Fact"), "summary": ("概括", "Synthesis"),
    "infer": ("推断", "Inference"), "open": ("待确认", "Open"),
    "action": ("待办", "Action"), "decision": ("决定", "Decision"),
    "plan": ("计划", "Plan"), "proposal": ("建议", "Proposal"),
    "risk": ("风险", "Risk")
}
TYPES = {
    "supports": ("支持", "supports"), "limits": ("限定", "limits"),
    "refutes": ("反驳", "refutes"), "causes": ("导致", "causes"),
    "prereq": ("是其前提", "required for"), "before": ("先于", "precedes"),
    "cites": ("引用", "cites"), "tests": ("检验", "tests"),
    "addresses": ("回应", "addresses"), "conflict": ("冲突", "conflicts"),
    "compare": ("对比", "compare"), "association": ("相关", "association")
}
SYMMETRIC = {"conflict", "compare", "association"}
LEVELS = {"explicit": ("明示", "Explicit"), "inferred": ("推断", "Inferred")}
FREE = {"topic", "group", "open", "proposal"}
ID = re.compile(r"[\w.-]{1,42}")
BAD = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
CELL = re.compile(r"\{\{cell:([\w.-]+)\}\}")


def clean(v, at, blank=False):
    require(isinstance(v, str) and (blank or v.strip()) and not BAD.search(v), f"{at} 需填有效文本")
    return v.strip()


def key(v, at):
    require(isinstance(v, str) and ID.fullmatch(v), f"{at} 标识用 1–42 个字母、数字、汉字、_、. 或 -")
    return v


def parse(row, fields, minimum, loc):
    if isinstance(row, list):
        require(minimum <= len(row) <= len(fields), loc+" 列为 "+", ".join(fields))
        row = dict(zip(fields, row))
    require(isinstance(row, dict), loc+" 需要数组或对象")
    extra = set(row)-set(fields)
    require(not extra, loc+" 未识别字段 "+",".join(sorted(extra)))
    require(all(k in row for k in fields[:minimum]), loc+" 缺少 "+", ".join(k for k in fields[:minimum] if k not in row))
    return row


def compact(text):
    return re.sub(r"\s+", "", ud.normalize("NFKC", text).casefold()).replace("−", "-")


def numbers(text):
    s = ud.normalize("NFKC", text).replace("−", "-")
    return set(re.findall(r"(?<![A-Za-z0-9_.])(?:[<>≤≥]=?\s*)?[+±-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?(?:[ ]?(?:%|‰|°C|mmol|μmol|mg|kg|mL|ml|mm|cm|km|kPa|Hz|ms|小时|天|例|人|组|次|周|年|月|日))?", s))


def find_cycle(children, name):
    seen = set()
    def visit(v, path):
        if v in path:
            raise ValueError(name+" 有环 "+" → ".join(path[path.index(v):]+[v]))
        if v in seen:
            return
        for c in children.get(v, []):
            visit(c, path+[v])
        seen.add(v)
    for v in children:
        visit(v, [])


FORMAT = "research-mindmap/1"


def reopen(old,index):
    """The normalized delivery is also an editable source. Rebuild all derived fields."""
    require(old.get("format")==FORMAT, "请用 map.json 源稿或本工具导出的 JSON")
    fields=("case_id","lang","reader","purpose","version","changes","issues")
    p={k:old[k]for k in fields if k in old}
    p["refs"]={}
    for e in old["evidence"]:
        code=e["id"]
        require(code not in p["refs"], "重复出处 "+code)
        file=e["file"]
        require(file in index["files"] and old["source_files"].get(file)==index["files"][file],
                code+" 原材料版本变化，按新材料重读后再绑定")
        if e.get("method")=="cell":
            v,_=select(code,e["selector"],index["rows"])
            require(all(v[k]==e[k] for k in ("file","loc","row","quote")), code+" 行条件或值变化，请按原表重新选取")
            p["refs"][code]=e["selector"]
        elif e.get("method")=="manual":
            p["refs"][code]={k:e[k]for k in ("file","loc","note","quote") if k in e}
        else:
            n=e["row"]
            require(type(n)is int and 1<=n<=len(index["rows"]) and
                    (index["rows"][n-1]["file"],index["rows"][n-1]["loc"])==(file,e["loc"]),
                    code+" 行位发生变化，需重核")
            p["refs"][code]=[n,e["quote"]] if e.get("quote") else [n]
    for name,keys in [("nodes",("id","parent","kind","label","refs","note")),
                      ("links",("id","from","type","to","reason","refs","level"))]:
        p[name]=[{k:r[k]for k in keys if k in r} for r in old[name]]
    return p


def compile_map(plan, index):
    """All IDs are stable author choices. References are resolved against the live index."""
    require(isinstance(plan, dict), "map.json 顶层应是对象")
    if plan.get("format")==FORMAT:
        plan=reopen(plan,index)
    allowed = {"case_id","lang","reader","purpose","version","changes","issues","refs","nodes","links"}
    require(not set(plan)-allowed, "map.json 未识别字段 "+", ".join(sorted(set(plan)-allowed)))
    require("case_id" not in plan or encode(plan["case_id"]) == encode(index["case_id"]), "map.json 的 case_id 与输入不符")
    lang = plan.get("lang","zh")
    require(lang in ("zh","en"), "lang 用 zh 或 en")
    en = int(lang=="en")
    doc = dict(format=FORMAT,case_id=index["case_id"], lang=lang)
    for field in ("reader","purpose","version"):
        doc[field] = clean(plan.get(field,""), field, True)
    for field in ("issues","changes"):
        value = plan.get(field,[])
        require(type(value) is list, field+" 应为字符串数组")
        doc[field] = [clean(item, field) for item in value]
    warn = []
    refs = plan.get("refs",{})
    require(type(refs) is dict, "refs 应为对象")
    raw = index["rows"]
    citations, passages, sources = {}, {}, {}
    rev = defaultdict(list)
    def locate(code, spec):
        key(code,"出处")
        require(not re.fullmatch(r"[0-9]+",code), "refs 的键不能为纯数字 "+code)
        info = {"id":code}
        if type(spec) is dict and "head" in spec:
            value,passages[code]=select(code,spec,raw)
            info.update(value)
            file=info["file"]
        elif type(spec) is dict:
            vals = parse(spec,["file","loc","note","quote"],3,code)
            file = clean(vals["file"],code+".file")
            require(file in index["files"], code+" 未找到原始相对文件 "+file)
            loc = clean(vals["loc"],code+".loc")
            quote = clean(vals.get("quote",""),code+".quote",True)
            passages[code] = quote
            info.update(file=file, loc=loc, quote=quote, method="manual", note=clean(vals["note"],code+".note"))
            warn.append(code+" 手工定位，须核查原件 "+file+" "+loc)
        else:
            if type(spec) is int:
                spec=[spec]
            require(type(spec) is list and 1<=len(spec)<=2,code+" 用 [段号,连续短引] 或手工定位对象")
            n=spec[0]
            require(type(n) is int and 1<=n<=len(raw) and raw[n-1]["id"]==n, code+" 段号越界 "+str(n))
            r=raw[n-1]
            quote = clean(spec[1],code+" 短引") if len(spec)>1 else ""
            require(quote in r["text"],f"{code} 摘录不在第 {n} 段，请 pick {n} 后逐字核实")
            file=r["file"]
            info.update(file=file,loc=r["loc"],row=n,quote=quote,method="literal" if quote else "location")
            passages[code]=quote or r["text"]
            if "OCR" in r["loc"]:
                warn.append(code+" 来自 OCR，须回图确认")
            if not quote and len(r["text"])>140:
                warn.append(code+" 长段定位，建议用连续的对象与限定语缩小范围")
            if file=="task.md":
                warn.append(code+" 为任务原文，核对是否含允许作证的实际材料")
        citations[code]=info
        sources[file]=index["files"][file]
    for k,spec in refs.items():
        locate(k,spec)

    def bind(value, owner, fields, needed=True):
        if type(value) is str:
            value = [v for v in re.split(r"[,，\s]+",value.strip()) if v]
        if type(value) is int:
            value = [value]
        require(type(value) is list and (value or not needed),owner+" 缺独立出处。无依据则删改断言，待确认项需说明缺口")
        ids = []
        for v in value:
            if type(v) is int or (isinstance(v,str) and re.fullmatch(r"[0-9]+",v)):
                v=int(v)
                code="S"+str(v)
                if code in refs:
                    require(citations[code].get("row")==v, f"数字 {v} 与 refs.{code} 定位冲突，请改代号")
                if code not in citations:
                    locate(code, v)
                v=code
            require(key(v,owner) in citations, f"{owner} 引用未定义出处 {v}")
            if v not in ids:
                ids.append(v)
                rev[v].append(owner)
        def fill(m):
            code=m[1]
            require(code in ids and citations[code]["method"]=="cell", owner+" 模板需引用已挂接的表格单元 "+code)
            return citations[code]["quote"]
        expanded=[CELL.sub(fill,v) for v in fields]
        require(all("{{cell:" not in v for v in expanded), owner+" 单元格插值未展开")
        text=" ".join(expanded)
        if ids:
            allowed_numbers = {compact(n) for code in ids for n in numbers(passages[code])}
            missing = sorted(n for n in numbers(text) if compact(n) not in allowed_numbers)
            if missing:
                warn.append(f"{owner} 数值或单位 {','.join(missing)[:120]} 未原样见于所挂片段 {' '.join(ids)}，查对象、符号、换算或表头")
        return ids,expanded

    items = plan.get("nodes")
    require(type(items) is list and items, "nodes 需含一个主题和实际分支")
    nodes, children, labels = {}, defaultdict(list), defaultdict(list)
    roots = []
    for pos,item in enumerate(items,1):
        it=parse(item,["id","parent","kind","label","refs","note"],4,"节点 "+str(pos))
        i=key(it["id"],"节点")
        require(i not in nodes,"重复节点 "+i)
        kind = it["kind"]
        require(isinstance(kind,str) and kind in KINDS, i+" kind 用 "+" ".join(KINDS))
        parent = it["parent"]
        require((parent is None)==(kind=="topic"), i+" 只有根可为 topic 且 parent 必须为 null")
        if parent is None:
            roots.append(i)
        else:
            children[key(parent,i+".parent")].append(i)
        title=clean(it["label"],i+".label")
        note=clean(it.get("note",""),i+".note",True)
        require(kind not in ("open","proposal","infer") or note, i+" 需在 note 说明判断依据或待确认动作")
        ids,(title,note)=bind(it.get("refs",[]),i,[title,note],kind not in FREE)
        nodes[i]=dict(id=i,parent=parent,kind=kind,kind_label=KINDS[kind][en],label=title,refs=ids,note=note,links=[])
        labels[compact(title)].append(i)
        if sum(2 if ud.east_asian_width(c) in "WF" else 1 for c in title)>86:
            warn.append(i+" 标题较长。条件、细节可移入 note，保持关键否定词和对象")
        if kind in ("group","topic") and numbers(title) and not ids:
            warn.append(i+" 组织标题带数字，核实是否遗漏事实出处")
    for p in children:
        require(p in nodes, children[p][0]+" 的父节点不存在 "+p)
    find_cycle(children, "层级")
    require(len(roots)==1,"应恰有一个根，当前 "+str(roots))
    root=roots[0]
    require(len(nodes)>1, "只有根，先落实一个有依据的分支")
    doc["root"]=root
    for same in labels.values():
        if len(same)>1:
            warn.append("同名 "+", ".join(same)+"。核实定义、对象和时间，相同命题仅留一个主位置")
    ordered, hierarchy = [], []
    def walk(i, ancestors):
        n=nodes[i]
        n["path"]=ancestors+[i]
        ordered.append(n)
        if ancestors:
            hierarchy.append({"from":ancestors[-1],"to":i,"type":"contains","basis":"organization"})
        if n["kind"]=="group" and not children[i]:
            warn.append(i+" 分组为空，补实质节点或改为有来源的命题")
        if len(children[i])>8:
            warn.append(f"{i} 有 {len(children[i])} 个直属子节点，检查是否可按同一维度归并")
        by_ref = defaultdict(list)
        for child in children[i]:
            c=nodes[child]
            if c["refs"]:
                by_ref[tuple(sorted(c["refs"]))].append(child)
            walk(child,n["path"])
        for bundle, siblings in by_ref.items():
            if len(siblings)>1:
                warn.append("同级 "+",".join(siblings)+" 共用 "+" ".join(bundle)+"。逐项确认该出处能区分对象，整体数不可分派")
    walk(root,[])
    require(len(ordered)==len(nodes),"有不可达分支")
    links, ids_seen, signatures = [], set(nodes), set()
    order=defaultdict(list)
    raw_links=plan.get("links",[])
    require(type(raw_links)is list, "links 应为数组")
    for pos,item in enumerate(raw_links,1):
        e=parse(item,["id","from","type","to","reason","refs","level"],6,"关系 "+str(pos))
        i=key(e["id"],"关系")
        require(i not in ids_seen,"节点或关系 ID 已使用 "+i)
        ids_seen.add(i)
        a,b=key(e["from"],i),key(e["to"],i)
        t=e["type"]
        require(a in nodes and b in nodes and a!=b,i+" 需两个存在且不同的端点 "+a+" / "+b)
        require(isinstance(t,str) and t in TYPES,i+" type 用 "+" ".join(TYPES))
        level=e.get("level","inferred")
        require(isinstance(level,str) and level in LEVELS, i+" level 用 explicit 或 inferred")
        directed=t not in SYMMETRIC
        sig=(t,(a,b) if directed else tuple(sorted([a,b])))
        require(sig not in signatures,i+" 关系重复，合并理由和出处或区分作用条件")
        signatures.add(sig)
        if t in ("prereq","before"):
            order[a].append(b)
        reason=clean(e["reason"],i+".reason")
        ids,(reason,)=bind(e["refs"],i,[reason])
        if t in ("conflict","compare","association") and len(ids)==1:
            warn.append(i+" 仅一处定位，核对是否同时给出可比的两端和适用范围")
        if t=="causes":
            warn.append(i+" 回查因果识别依据。仅有共现或时间顺序时应删改")
        for v in (a,b):
            nodes[v]["links"].append(i)
            if nodes[v]["kind"] in ("topic","group"):
                warn.append(i+" 指向组织标题 "+v+"，核实是否应接到具体命题")
        links.append({"id":i,"from":a,"to":b,"type":t,"relation":TYPES[t][en],"directed":directed,
                      "reason":reason,"refs":ids,"level":level,"level_label":LEVELS[level][en]})
    find_cycle(order,"前提或时序（循环流程请区分轮次）")
    require(not ids_seen.intersection(citations), "出处不要与节点或关系重名 "+",".join(sorted(ids_seen.intersection(citations))))
    for code,info in citations.items():
        if not rev[code]:
            warn.append(code+" 未挂接，不进入成果")
    evidence=[dict(citations[code],used_by=owners) for code,owners in rev.items() if owners]
    warn.extend(contrasts(nodes,children,citations,passages))
    doc.update(nodes=ordered,hierarchy=hierarchy,links=links,evidence=evidence,
               source_files={s:sources[s] for s in sorted({e["file"]for e in evidence})})
    coverage = []
    for entry in index["status"]:
        name = entry["file"]
        here = [e for e in evidence if e["file"]==name]
        coverage.append({"file":name,"rows":entry["count"],"warnings":entry["warnings"],
                         "used":[v["id"]for v in here],"owners":sorted({k for v in here for k in v["used_by"]})})
        if not here and name not in ("case.json","task.md"):
            warn.append(name+" 未挂接。确认是否属任务范围，勿为凑数补引")
    evidence_by_owner={v["id"]:[{"ref":z,"file":citations[z]["file"],"loc":citations[z]["loc"],
                                "snippet":passages[z][:340]} for z in v["refs"]]for v in ordered+links}
    return doc, {"review":warn, "coverage":coverage, "skipped":index["skipped"],"bound":evidence_by_owner}
