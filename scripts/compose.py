"""Compile an author's text and selected observations into linked, editable methods materials."""
from collections import defaultdict
from decimal import Decimal, localcontext
from pathlib import Path
import re
from mining import CELL, norm, candidates
from manuscript import fetch
from paperio import (require, encode, load, digest, save_text, folder, source, clip)

SLOT = re.compile(r"{{([^{}\n]+)}}")
NUMBER = re.compile(r"(?<![0-9.])[+\-−]?(?:\d+(?:\.\d+)*|\.\d+)(?:[Ee][+\-−]?\d+)?(?:[%％])?")
MEASURE = re.compile(r"^\s*(ms|μs|µs|us|ns|s|sec|min|h|Hz|kHz|MHz|GHz|[KMGT]i?B|mm|cm|kg|%|％|毫秒|秒|分钟|小时|天|周)(?![a-zA-Z])")
NA = "—"
FIELDS=("正文","输入","操作","输出","判断")
CLAUSE=re.compile(r"[，。！？；,;!?\n]|\.(?=\s|$)")
PHASES={
    "训练":re.compile(r"训练|拟合|(?i:(?<![a-z])(?:train(?:ing)?|fit(?:ting)?)(?![a-z]))"),
    "验证":re.compile(r"验证|选模|(?i:(?<![a-z])(?:val|valid(?:ation)?|select(?:ion)?|dev)(?![a-z]))"),
    "测试":re.compile(r"测试|留出集|(?i:(?<![a-z])(?:test(?:ing)?|holdout)(?![a-z]))")
}


def phase_note(fact,ev,paragraph,start):
    """Narrow cue, not a classifier. A clause can mention a stage without reporting its settings."""
    expected=set()
    for scope in [fact["scope"],*fact["shared_with"]]:
        names={name for k,v in ev.pins.get(scope,{}).items() if norm(k) in {"phase","stage","阶段"}
               for name,rx in PHASES.items() if rx.fullmatch(v)}
        if not names:
            return ""
        expected.update(names)
    left=0
    right=len(paragraph)
    for match in CLAUSE.finditer(paragraph):
        if match.end()<=start:
            left=match.end()
        elif match.start()>start:
            right=match.start()
            break
    actual={name for name,rx in PHASES.items() if rx.search(paragraph[left:right])}
    if len(actual)==1 and expected.isdisjoint(actual):
        return "所在分句出现“"+join(sorted(actual))+"”，记录标注为"+join(sorted(expected))+"。核对主语、否定和阶段"
    return ""


def txt(d, k):
    v=d.get(k)
    require(isinstance(v,str) and v.strip(), "需要非空字符串 "+k)
    return v


def each(d,k):
    a=d.get(k,[])
    require(isinstance(a,list), k+" 需为列表")
    return a


def unique(values):
    return list(dict.fromkeys(values))


def join(values):
    return "、".join(str(k) for k in unique(values))


def visible(value):
    return (str(value).replace("\\","\\\\").replace("|",r"\|")
            .replace("\r","").replace("\n"," ↲ ").strip() or NA)


def table(title, columns, rows):
    rows=list(rows)
    if not rows:
        return ""
    def line(values):
        return "| "+" | ".join(map(visible,values))+" |"
    return "\n".join(["## "+title,"",line(columns),line(["---"]*len(columns)),*map(line,rows)])+"\n"


def numeric_parts(text):
    return {m[0] for m in NUMBER.finditer(text)}


def bounded(text, phrase):
    """Don't silently cut a signed value, decimal, exponent, percent or version in two."""
    if not re.search(r"\d",phrase):
        return phrase in text
    blocked=set()
    for m in NUMBER.finditer(text):
        blocked.update(range(m.start()+1,m.end()))
    return any(m.start() not in blocked and m.end() not in blocked for m in re.finditer(re.escape(phrase),text))


class Evidence:
    def __init__(self, index, plan):
        self.rows=index["rows"]
        self.registry={}
        self.saved={}
        self.pins=plan.get("pins",{})
        require(isinstance(self.pins,dict),"pins 需为对象")
        for scope,pairs in self.pins.items():
            require(isinstance(pairs,dict) and pairs and all(type(x)is str and x.strip() for x in pairs.values()),
                    scope+" 的 pins 需为字段到原值字符串的映射")
        self.warnings=[]
        self.private=plan.get("locations_only",False)
        require(type(self.private)is bool,"locations_only 需为布尔值")

    def row(self,n):
        require(type(n)is int and 1<=n<=len(self.rows),f"不存在段号 {n}，请 pick 核对")
        r=self.rows[n-1]
        require(r["id"]==n and r["file"]!="task.md",f"段 {n} 不是材料段，请引用原件")
        return r

    def anchor(self,ref,claim,as_value=False):
        key=where=quote=""
        if isinstance(ref,str) and CELL.fullmatch(ref):
            n,j=map(int,CELL.fullmatch(ref).groups())
            row=self.row(n)
            item=dict(candidates(row)).get(j)
            require(item is not None,claim+" 不存在候选 "+ref)
            key,quote,where=item["k"],item["v"],item["at"]
        elif isinstance(ref,list) and len(ref)==2 and isinstance(ref[1],str) and ref[1].strip():
            n,quote=ref
            row=self.row(n)
            require(quote in row["text"],f"{claim} 短引不在段 {n}，请核原文、计量和段号")
            if as_value:
                require(bounded(row["text"],quote),f"{claim} 段 {n} 取值截断了数字、符号、版本或百分号")
                if row["text"].count(quote)>1:
                    self.warnings.append(f"{claim} 在段 {n} 不止一次，核准列名或用 @段.项")
        else:
            require(type(ref)is int and not as_value,claim+" 需用 @段.项 或 [段号,逐字内容]，整段仅可作 src")
            n=ref
            row=self.row(n)
        token=(n,key,quote,where)
        if token not in self.saved:
            sid="E"+str(len(self.saved)+1)
            self.saved[token]=sid
            self.registry[sid]=dict(id=sid,row=n,file=row["file"],location=(row["loc"]+" "+where).strip(),
                                    field=key,quote=quote)
            if "OCR待核" in row["loc"] or row["file"]=="case.json":
                self.warnings.append(sid+" 需核原图或确认该字段确为材料，不能引用指令或标签作事实")
        return self.saved[token]

    def context(self,n):
        values=defaultdict(set)
        for j in unique([n]+self.row(n).get("siblings",[])):
            for cell in self.row(j).get("cells",[]):
                values[norm(cell["k"])].add((cell["v"],j))
        return values

    def bind(self,ids,scopes,claim):
        """Detect contradicting explicit pins. Mere co-occurrence does not establish ownership."""
        extra=[]
        for sid in ids:
            if not scopes or not all(s in self.pins for s in scopes):
                continue
            n=self.registry[sid]["row"]
            values=self.context(n)
            compatible=[]
            for s in scopes:
                matches=[]
                bad=False
                for k,wanted in self.pins[s].items():
                    present=values.get(norm(k))
                    if not present:
                        continue
                    if {v for v,_ in present}!={wanted}:
                        bad=True
                        break
                    matches.extend((j,wanted) for _,j in sorted(present) if j!=n)
                if not bad:
                    hit_count=sum(norm(k) in values for k in self.pins[s])
                    compatible.append((s,matches,hit_count))
            require(compatible,f"{claim} 段 {n} 的条件与 {join(scopes)} 的 pins 不符，回查组别/阶段/版本")
            best=max(c[2] for c in compatible)
            compatible=[c for c in compatible if c[2]==best]
            if len(compatible)>1:
                self.warnings.append(f"{claim} 段 {n} 不能单凭同记录字段区分条件，核对是否为共用说明")
            else:
                s,pairs,_=compatible[0]
                absent=[k for k in self.pins[s] if norm(k) not in values]
                if absent:
                    self.warnings.append(f"{claim} 段 {n} 未见同记录字段 {join(absent)}，需交叉核对")
                extra.extend(self.anchor([j,v],claim) for j,v in pairs)
        return unique(ids+extra)

    def sources(self,item,claim,scopes=()):
        return self.bind([self.anchor(x,claim) for x in each(item,"src")],scopes,claim)

    def support(self,ids):
        fragments=[]
        for sid in ids:
            a=self.registry[sid]
            fragments.extend([a["field"],a["quote"] or self.row(a["row"])["text"]])
        return "\n".join(fragments)


def observations(plan,ev):
    facts={}
    by_name=defaultdict(list)
    items=plan.get("facts",{})
    require(type(items)is dict,"facts 需为对象，每键为内部引用名")
    for key,it in items.items():
        require(re.fullmatch(r"[\w-]+",key) and isinstance(it,dict),"核对事实键 "+key)
        name=txt(it,"name")
        scope=txt(it,"scope")
        sid=ev.anchor(it.get("v"),key,True)
        val=ev.registry[sid]["quote"]
        ids=ev.bind([sid],[scope],key)
        shared=it.get("same",{})
        require(type(shared)is dict and scope not in shared,key+" same 需给出其他条件名与各自的原值定位")
        peers=[sid]
        for other,ref in shared.items():
            peer=ev.anchor(ref,key,True)
            require(peer not in peers and all(ev.registry[peer]["row"]!=ev.registry[x]["row"]
                    or (ev.registry[peer]["field"] and ev.registry[x]["field"]
                    and ev.registry[peer]["location"]!=ev.registry[x]["location"]) for x in peers),
                    key+" 不能用同一个出处证明两组相同")
            require(ev.registry[peer]["quote"]==val,
                    f"{key} 在 {scope} 与 {other} 的原值不同，不可共用。请分列并核对单位与口径")
            peers.append(peer)
            ids.extend(ev.bind([peer],[other],key))
        ids.extend(ev.sources(it,key))
        unit=it.get("unit","")
        require(type(unit)is str, key+" unit 需为原文单位字符串")
        if unit:
            support=ev.support(ids)
            unit_re=re.compile(r"(?<![A-Za-zμµ])"+re.escape(unit)+r"(?![A-Za-zμµ])")
            require(unit_re.search(support),
                    key+" 单位未见于原值、字段名或 src，请补表头出处或保留缺口")
            if shared and not all(unit_re.search(ev.support([x])) for x in peers):
                ev.warnings.append(key+" 各组原值相同，但单位不能逐组定位，请核对表头和量纲后再合写")
        if shared and len({norm(ev.registry[p]["field"]) for p in peers})>1:
            ev.warnings.append(key+" 的共用值来自不同字段名，需确认量纲和定义确实相同")
        origin=it.get("basis","")
        require(type(origin)is str,key+" basis 需要文字")
        if not origin:
            ev.warnings.append(key+" 未说明是配置、记录、草稿还是其他依据")
        if val.strip().casefold() in {"none","n/a","na","-","null","nan","未填","未知","?"}:
            ev.warnings.append(key+" 像缺值标记，勿写作已知设置")
        facts[key]=dict(id=key,name=name,scope=scope,shared_with=list(shared),value=val,unit=unit,basis=origin,
                        sources=unique(ids),parts=[])
        for s in [scope,*shared]:
            by_name[s,name].append(key)
    for (s,name),keys in by_name.items():
        if len({facts[k]["value"] for k in keys})>1:
            ev.warnings.append(s+" 的 "+name+" 存在不同字面值 "+join(keys)+"，区分候选、实用值或登记冲突")
    return facts


def sum_check(plan,facts,ev):
    for spec in each(plan,"sums"):
        require(type(spec)is list and len(spec)>=3 and all(k in facts for k in spec),
                "sums 每项为总数键与至少两个互斥分项键")
        require(len(spec)==len(set(spec)),"sums 重复使用同一项")
        vs=[facts[k]["value"] for k in spec]
        require(all(re.fullmatch(r"\d+(?:\.\d+)?",v) and len(v)<24 for v in vs),
                "sums 仅支持同单位非负十进制原数，比例、区间或不同分母需另核")
        require(len({facts[k]["unit"] for k in spec})==1,"sums 的单位不相同")
        with localcontext() as ctx:
            ctx.prec=50+len(str(len(spec)))
            total=sum(Decimal(v) for v in vs[1:])
        if total!=Decimal(vs[0]):
            ev.warnings.append(f"合计不符 {join(spec[1:])}={total}，{spec[0]}={vs[0]}。核对交集、排除、舍入和分母")


def compile_record(plan,index):
    ev=Evidence(index,plan)
    facts=observations(plan,ev)
    sum_check(plan,facts,ev)
    parts={}
    issues=[]
    changes=[]
    uses=set()
    prose=[]
    previous=None
    mentions=[]

    def render(item,tag,fields,scopes,part=False):
        direct=ev.sources(item,tag,scopes if part else [])
        refs=direct.copy()
        if part and not refs:
            ev.warnings.append(tag+" 未单列操作或论断来源，参数出处未必支持整步")
        used=[]
        parents=[]
        raw=[]
        def replacement(match):
            token=match[1]
            if token.startswith("out:"):
                other=token[4:]
                require(other in parts and parts[other]["flow"] and parts[other]["flow"][2].strip(),
                        tag+" 需引用先前已定义的非空输出 "+other)
                parents.append(other)
                return parts[other]["flow"][2]
            key=token.removesuffix(".unit")
            require(key in facts,tag+" 未定义事实 "+key)
            f=facts[key]
            if scopes:
                require(any(s in scopes for s in [f["scope"],*f["shared_with"]]),
                        tag+" 未声明 "+key+" 的适用条件 "+f["scope"]+"，请核归属")
            elif part:
                ev.warnings.append(tag+" 未列 scope，无法检查与 "+key+" 的组别对应")
            used.append(key)
            if token!=key:
                require(f["unit"],key+" 没有可引用的单位")
                if f["value"].endswith(f["unit"]) and re.search(r"\d",f["value"]):
                    ev.warnings.append(tag+" 中 "+key+" 的原值可能已带单位，请核对是否再次插入")
                return f["unit"]
            tail=MEASURE.match(match.string[match.end():])
            if tail and (f["unit"]!=tail[1] or f["value"].endswith(tail[1])):
                ev.warnings.append(tag+" 在 "+key+" 后手写单位 "+tail[1]+"，请核单位、数量级和重复")
            return f["value"]
        rendered=[]
        for field_no,value in enumerate(fields):
            require(type(value)is str,tag+" 正文和流程需为字符串")
            left=SLOT.sub(" ",value)
            require("{{" not in left and "}}" not in left, tag+" 占位符未成对，需 {{键}}")
            raw.append(left)
            chunks=[]
            local=[]
            previous_end=position=0
            for match in SLOT.finditer(value):
                literal=value[previous_end:match.start()]
                previous_end=match.end()
                position+=len(literal)
                s=replacement(match)
                if part and not match[1].startswith("out:"):
                    key=match[1].removesuffix(".unit")
                    local.append(dict(part=item["id"],field="text" if not field_no else "flow/"+str(field_no-1),
                        key=key,component="unit" if key!=match[1] else "value",start=position,end=position+len(s),
                        text=s,sources=facts[key]["sources"]))
                chunks.extend([literal,s])
                position+=len(s)
            compiled="".join([*chunks,value[previous_end:]])
            rendered.append(compiled)
            for hit in local:
                require(compiled[hit["start"]:hit["end"]]==hit["text"],tag+" 取值位置不匹配")
                if hit["component"]=="value":
                    note=phase_note(facts[hit["key"]],ev,compiled,hit["start"])
                    if note:
                        ev.warnings.append(tag+" "+FIELDS[field_no]+" 的 "+hit["key"]+note)
            mentions.extend(local)
        used=unique(used)
        parents=unique(parents)
        uses.update(used)
        for k in used:
            if part:
                facts[k]["parts"].append(item["id"])
            refs.extend(facts[k]["sources"])
        refs=unique(refs)
        if part and not refs:
            ev.warnings.append(tag+" 未绑定任何材料，需补证或将断言降为待核")
        missing=numeric_parts("\n".join(raw))-numeric_parts(ev.support(refs))
        if missing:
            ev.warnings.append(tag+" 手写数字未在本段绑定文字中逐字出现 "+join(sorted(missing))+"，核推导、编号或改用事实键")
        return rendered,dict(facts=used,inputs_from=[parts[k]["id"] for k in parents],
                             direct_sources=direct,sources=refs)

    for obj in each(plan,"parts"):
        raw_id=obj.get("id")
        require(type(raw_id)is int or (type(raw_id)is str and raw_id.strip()),"步骤 id 需要整数或非空字符串")
        k=str(raw_id)
        require(k not in parts and k.strip()==k and "\n" not in k and not set(k)&set("{}"),"步骤或段落号无效/重复 "+k)
        scope=obj.get("scope",[])
        if type(scope)is str:
            scope=[scope]
        require(type(scope)is list and all(type(v)is str and v.strip() for v in scope),k+" scope 用字符串或字符串列表")
        flow=each(obj,"flow")
        require(len(flow) in (0,4),k+" flow 按输入、操作、输出、判断条件给四项")
        fields,links=render(obj,k,[obj.get("text","")]+flow,scope,True)
        para,flow=fields[0],fields[1:]
        require(para.strip() or any(v.strip()for v in flow),k+" 无正文或步骤")
        if flow and not all(v.strip()for v in flow):
            ev.warnings.append(k+" 流程有空项，请区分未报告与不适用")
        h=obj.get("heading","")
        require(type(h)is str,k+" heading 需为文字")
        parts[k]=dict(id=raw_id,heading=h or previous or "",scope=scope,text=para,flow=flow,**links)
        if para.strip():
            if h and h!=previous:
                prose.append("## "+h)
                previous=h
            prose.append(para)
    for field,group,keys in (("issues",issues,["problem","impact","ask"]),("changes",changes,["text"])):
        for obj in each(plan,field):
            label=field+str(len(group)+1)
            related=each(obj,"parts")
            require(all(str(k) in parts and type(k)is type(parts[str(k)]["id"]) for k in related),
                    label+" 关联的步骤或段落号不存在或类型不符")
            vals,links=render(obj,label,[txt(obj,k) for k in keys],[],False)
            entry=dict(zip(keys,vals))
            if field=="issues":
                entry["kind"]=txt(obj,"kind")
                if "冲突" in entry["kind"] and len(links["sources"])<2:
                    ev.warnings.append(label+" 冲突缺少两侧可定位的依据")
            group.append(dict(parts=related,**entry,**links))
    require(parts or facts or issues or changes,"没有可编排内容")
    idle=[k for k in facts if k not in uses]
    if idle:
        ev.warnings.append("仅见于参数表的事实 "+join(idle)+"，确认是否应进正文或删除")
    title=plan.get("title","")
    require(type(title)is str,"title 需为字符串")
    body="\n\n".join(prose)
    chapter=(("# "+title+"\n\n") if title and body else "")+body
    data=dict(title=title,chapter=chapter,parts=list(parts.values()),facts=list(facts.values()),
              issues=issues,changes=changes,sources=list(ev.registry.values()),mentions=mentions)
    for group in ("parts","facts","issues","changes"):
        for pos,obj in enumerate(data[group],1):
            for sid in obj["sources"]:
                uses=ev.registry[sid].setdefault("used_by",{})
                uses.setdefault(group,[]).append(obj.get("id",pos))
    if ev.private:
        for s in data["sources"]:
            s.pop("quote")
    return data,unique(ev.warnings)


def views(data):
    """Keep the manuscript readable. Evidence IDs and review notes belong to separate views."""
    ps,fs=data["parts"],data["facts"]
    placements=defaultdict(list)
    for m in data["mentions"]:
        if m["component"]!="value":
            continue
        location=FIELDS[0] if m["field"]=="text" else FIELDS[1+int(m["field"].split("/")[-1])]
        start=m["start"]+1
        pos=str(start) if start==m["end"] else f'{start}–{m["end"]}'
        placements[m["key"]].append(f'{m["part"]} {location} {pos}')
    step=table("步骤与条件",["原编号 / 段号","适用范围","输入","操作","输出","判断条件","承接","直接依据"],
               ([p["id"],join(p["scope"]),*p["flow"],join(p["inputs_from"]),join(p["direct_sources"])] for p in ps if p["flow"]))
    param=table("参数与材料",["键","对象与阶段","名称","原值","单位","记录性质","段号与字段内字符位置","依据"],
                ([f["id"],join([f["scope"],*f["shared_with"]]),f["name"],f["value"],f["unit"],f["basis"],
                  join(placements[f["id"]]) or join(f["parts"]),join(f["sources"])] for f in fs))
    query=table("需作者确认",["对应位置","类型","未定事项","影响与边界","请作者提供或确认","依据"],
                ([join(q["parts"]),q["kind"],q["problem"],q["impact"],q["ask"],join(q["sources"])] for q in data["issues"]))
    changes=table("修改记录",["位置","改动与理由","依据"],
                  ([join(d["parts"]),d["text"],join(d["sources"])] for d in data["changes"]))
    def opening(p):
        s=p["text"] or p["flow"][1]
        if len(s)>58:
            s=s[:56]+"…"
        return s.replace(chr(96),"")
    links=table("正文与步骤定位",["段号","小节","段首或操作","承接输出","事实键","直接依据"],
                ([p["id"],p["heading"],opening(p),join(p["inputs_from"]),join(p["facts"]),
                  join(p["direct_sources"])] for p in ps))
    refs=table("材料定位",["依据","材料","位置","字段","逐字摘录"],
               ([r["id"],r["file"],r["location"],r["field"],r.get("quote","")] for r in data["sources"]))
    sources="\n".join(s for s in (links,refs) if s)
    content=dict(chapter=data["chapter"],steps=step,parameters=param,queries=query,changes=changes,sources=sources)
    content["bundle"]="\n\n".join(s.rstrip() for s in content.values() if s)
    data["tables"]={k:s for k,s in content.items() if k not in ("chapter","bundle")}
    data["bundle"]=content["bundle"]
    files={k+".md":v.rstrip()+"\n" for k,v in content.items() if v.strip()}
    files["record.json"]=encode(data,True)+"\n"
    return files


def build(inp,work):
    base=work/"evidence"
    index=fetch(inp,base)
    path=work/"plan.json"
    fingerprint=digest(path)
    plan=load(path)
    rev=digest(base/"index.json")
    require(plan.get("revision",rev[:12])==rev[:12],"材料索引版次与 plan 不同。请逐项核对来源、组别与值后再更新 revision")
    prior=load(base/"build.json") if (base/"build.json").is_file() else {}
    if prior and prior.get("index")!=rev:
        require(plan.get("revision")==rev[:12],"旧计划的索引已变化，请逐项回查所有段号和候选值后将 revision 设为 "+rev[:12])
    data,warnings=compile_record(plan,index)
    dest=folder(work/"view",True)
    payload=views(data)
    audit="\n".join(warnings+["只核对字面、显式条件与引用关系。请回查原件中的对象、阶段、单位及限定。"])
    payload["audit.txt"]=audit+"\n"
    for name,text in payload.items():
        save_text(dest/name,text)
    # Remove only our own obsolete, unchanged generated views in the dedicated work directory.
    obsolete={"chapter.md","steps.md","parameters.md","queries.md","changes.md","sources.md","bundle.md"}-set(payload)
    for name in obsolete:
        p=dest/name
        if p.is_file() and prior.get("files",{}).get(name)==digest(p):
            p.unlink()
    require(digest(path)==fingerprint,"编排期间计划已修改，重新 build")
    require(digest(base/"index.json")==rev,"编排时索引变化，请回核")
    meta=dict(plan=fingerprint,index=rev,files={k:digest(dest/k) for k in payload})
    save_text(base/"build.json",encode(meta,True)+"\n")
    print(f"{len(data['parts'])} 段/步，{len(data['facts'])} 个事实，{len(data['sources'])} 个定位，{len(data['issues'])} 项待核。")
    print(dest,", ".join(payload))
    print("回查提示",len(warnings))
    print(clip(audit,1700))


def verified(inp,work):
    base=work/"evidence"
    fetch(inp,base)
    meta=load(base/"build.json")
    require(meta["index"]==digest(base/"index.json") and meta["plan"]==digest(work/"plan.json"),
            "原件索引或 plan 已变，请核对后重新 build")
    for name,sha in meta["files"].items():
        require(Path(name).name==name and digest(work/"view"/name)==sha,
                "view 文件已改变 "+name+"。改 plan 后重建，原生编辑件需另行核对")
    return load(work/"view"/"record.json"),meta
