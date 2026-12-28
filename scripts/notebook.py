"""One authoring pass feeds the section digest, field index, provenance and native result."""
import re
from evidence import string, unique_list, usable, cite, cite_text, replace_cells, review, collect, bind_rows
from paperio import load, encode, require, save_text, clip
from structure import getrow, eligible

FIELDS = ("claim","conditions","limits","interpretation")
LABEL = {"conditions":"成立条件","limits":"边界","interpretation":"读者推断"}


def record(d,idx):
    key = string(d.get("id"),"id")
    require(re.fullmatch(r"[\w-]+",key),"笔记 id 用字母、汉字、数字、下划线或短横线")
    rec = dict(id=key,kind=string(d.get("kind"),"kind"),refs=[],cells=[],derived=[])
    require(not set(d)-set(FIELDS)-{"id","kind","refs","at","terms","uses","fields"},
            key+" 请核对字段拼写，使用 id kind claim at refs conditions limits interpretation terms uses fields")
    for k in FIELDS:
        s = d.get(k,"")
        require(type(s) is str,key+" "+k+" 需为文本")
        rec[k] = replace_cells(s,rec,idx)
    string(rec["claim"],key+" claim")
    raw = d.get("refs",[])
    require(type(raw) is list,key+" refs 需为列表")
    for ref in raw:
        collect(rec["refs"],cite(ref,idx))
    require(rec["refs"],key+" 需有本条直接证据，缺口放 gaps")
    rec["terms"] = unique_list(d.get("terms",[]),key+" terms")
    rec["uses"] = unique_list(d.get("uses",[]),key+" uses")
    rec["fields"] = d.get("fields",{})
    require(type(rec["fields"]) is dict,key+" fields 用可比较字段的对象")
    first = next((r["n"] for r in rec["refs"] if "n" in r),None)
    if rec["cells"]:
        first = rec["cells"][0]["row"]
    at = d.get("at",first)
    bind_rows(rec,idx)
    if at is not None:
        row = getrow(idx,at)
        usable(row,idx)
        rec["file"],rec["at"] = row["file"],at
        rec["section"] = idx["sections"][row["section"]]["title"]
        rec["start"] = row["section"]
    else:
        rec["file"] = rec["refs"][0]["file"]
        rec["at"] = rec["start"] = None
        rec["section"] = "图读 · "+rec["refs"][0]["loc"]
    return rec


def closure(key,by_id,trail=()):
    require(key in by_id,"引用了不存在的笔记 "+key)
    require(key not in trail,"相互依赖形成环 "+" → ".join(trail+(key,)))
    rec = by_id[key]
    if "support" in rec:
        return rec["support"]
    out = []
    for name in rec["uses"]:
        for k in [name]+closure(name,by_id,trail+(key,)):
            collect(out,k)
    rec["support"] = out
    return out


def full_refs(n,by_id):
    out = n["refs"][:]
    for key in n["support"]:
        for ref in by_id[key]["refs"]:
            collect(out,ref)
    return out


def gaps(plan,idx):
    raw = plan.get("gaps",[])
    require(type(raw) is list,"gaps 需为列表")
    result = []
    for gap in raw:
        if type(gap) is str:
            result.append(string(gap,"缺口及已查范围"))
        else:
            g = {k:string(gap.get(k),"gaps."+k) for k in ("state","issue","scope")}
            if gap.get("next"):
                g["next"] = string(gap["next"],"next")
            g["refs"] = [cite(x,idx) for x in gap.get("refs",[])]
            result.append(g)
    return result


def index_terms(notes,aliases):
    require(type(aliases) is dict,"aliases 用主词到别名列表的映射")
    names = {}
    for term,synonyms in aliases.items():
        for key in [string(term,"主词")]+unique_list(synonyms,"别名"):
            folded = key.casefold()
            require(folded not in names or names[folded]==term,"同一别名有多个含义，请分研究或条件标注 "+key)
            names[folded] = term
    terms = {}
    for note in notes:
        for t in note["terms"]:
            term = names.get(t.casefold(),t)
            entry = terms.setdefault(term,dict(aliases=aliases.get(term,[]),notes=[]))
            collect(entry["notes"],note["id"])
    return terms


def make_book(plan,idx):
    require(type(plan) is dict and type(plan.get("notes")) is list and plan["notes"],"plan.json 需要有实际内容的 notes 列表")
    require(not set(plan)-{"title","notes","focus","aliases","gaps","result"},"核对 plan 顶层字段 title notes focus aliases gaps result")
    title = string(plan.get("title"),"title")
    by_id = {}
    errors = []
    for i,d in enumerate(plan["notes"],1):
        try:
            n = record(d,idx)
            require(n["id"] not in by_id,"重复 id "+n["id"])
            by_id[n["id"]] = n
        except (ValueError,TypeError,IndexError,KeyError,AttributeError) as exc:
            errors.append(f"notes 第 {i} 条　{exc}")
    require(not errors,"\n".join(errors[:20]))
    focus = unique_list(plan.get("focus",[]),"focus")
    require(all(f in by_id for f in focus),"focus 只填已有的笔记 id")
    order = {f["file"]:i for i,f in enumerate(idx["status"])}
    notes = sorted(by_id.values(),key=lambda r:(order[r["file"]],r["at"] or 0))
    sections,kinds,edges,hints = {},{},{},[]
    for n in notes:
        key = n["id"]
        closure(key,by_id)
        if n["start"] is None:
            sec = dict(title=n["section"],file=n["file"],loc=n["refs"][0]["loc"])
            sk = (n["file"],n["section"])
        else:
            sec = idx["sections"][n["start"]]
            sk = n["start"]
            if not any("n" in ref and getrow(idx,ref["n"])["section"]==sk for ref in n["refs"]):
                hints.append(key+" 主节与直接证据不在同一节，核实 at 或附录归属")
        sections.setdefault(sk,{**sec,"notes":[]})["notes"].append(key)
        kinds.setdefault(n["kind"],[]).append(key)
        hints.extend(key+" "+s for s in review(n,full_refs(n,by_id),idx))
        for ref in n["refs"]:
            rkey = encode(ref)
            edges.setdefault(rkey,{**ref,"notes":[]})["notes"].append(key)
    unresolved = gaps(plan,idx)
    for i,g in enumerate(unresolved,1):
        if type(g) is dict:
            for ref in g["refs"]:
                edges.setdefault(encode(ref),{**ref,"notes":[]}).setdefault("gaps",[]).append(i)
    evidence = list(edges.values())
    sources = [dict(file=f,sha256=idx["files"][f]) for f in dict.fromkeys(e["file"] for e in evidence)]
    terms = index_terms(notes,plan.get("aliases",{}))
    book = dict(case_id=idx["case_id"],title=title,focus=focus,sections=list(sections.values()),
                notes=notes,by_kind=kinds,terms=terms,evidence=evidence,gaps=unresolved,sources=sources)
    touched = {getrow(idx,e["n"])["section"] for e in evidence if "n" in e}
    lines = ["【按原文查覆盖】首列为索引范围。旁证可能只支持条件，仍需判断是否缺主旨。"]
    for start,sec in idx["sections"].items():
        if not eligible(getrow(idx,start),idx):
            continue
        ids = sections.get(start,{}).get("notes",[])
        what = " ".join(ids) if ids else ("仅作旁证" if start in touched else "无笔记")
        lines.append(f"[{start}–{sec['end']}] {sec['file']} {sec['title']}　{what}")
    lines += ["","【回看】"]+(hints or ["未触发数字或表注提示。对象、方向、范围和科学语义仍要回原件判断。"])
    return book,"\n".join(lines)+"\n"


def note_text(n):
    parts = [n["claim"]]+[LABEL[k]+"　"+n[k] for k in LABEL if n[k]]
    parts += ["原列核对　"+p for p in n.get("paired",[])]
    return "　".join(parts)


def rich(n,by_id):
    refs = full_refs(n,by_id)
    return dict(n,text=note_text(n),all_refs=refs,cite=" ｜ ".join(cite_text(x) for x in refs),
                line=note_text(n)+"　"+" ｜ ".join(cite_text(x) for x in refs))


def mdplain(text):
    return re.sub(r"([\\*_\[\]<>"+chr(96)+r"])",r"\\\1",text.replace("\n"," "))


def markdown(book):
    by_id = {n["id"]:n for n in book["notes"]}
    lines = ["# "+mdplain(book["title"]),""]
    if book["focus"]:
        lines += ["## 核心判断",""]
        for key in book["focus"]:
            x = by_id[key]
            ref = x["refs"][0]
            origin = x["cells"][0]["row_loc"] if x["cells"] else ref["loc"]
            summary = "　".join(s for s in (x["claim"],x["conditions"],x["limits"]) if s)
            lines.append("- **"+key+"**　"+mdplain(summary)+"　（"+mdplain(ref["file"]+" "+origin)+"）")
        lines.append("")
    multi = len({sec["file"] for sec in book["sections"]})>1
    roots = {sec["title"].split(" › ")[0] for sec in book["sections"]}
    short = len(roots)==1 and not multi and all(" › " in sec["title"] for sec in book["sections"])
    for sec in book["sections"]:
        label = sec["title"].split(" › ",1)[1] if short else sec["title"]
        title = (sec["file"]+" · " if multi else "")+label
        lines += ["## "+mdplain(title),""]
        for key in sec["notes"]:
            n = by_id[key]
            lines += ["**"+key+" · "+mdplain(n["kind"])+"**　"+mdplain(n["claim"]),""]
            for k in LABEL:
                if n[k]:
                    lines.append("- "+LABEL[k]+"　"+mdplain(n[k]))
            for name,val in n["fields"].items():
                lines.append("- "+mdplain(name)+"　"+mdplain(val if type(val) is str else encode(val)))
            for pair in n.get("paired",[]):
                lines.append("- 原列核对　"+mdplain(pair))
            if n["uses"]:
                lines.append("- 关联　"+"，".join(k+"（"+mdplain(by_id[k]["kind"])+"）" for k in n["uses"]))
            for ref in n["refs"]:
                lines.append("- "+mdplain(cite_text(ref)))
            lines.append("")
    if book["gaps"]:
        lines += ["## 证据缺口",""]
        for g in book["gaps"]:
            if type(g) is str:
                lines.append("- "+mdplain(g))
            else:
                lines.append("- **"+mdplain(g["state"])+"**　"+mdplain(g["issue"])+"　已查 "+mdplain(g["scope"]))
                if g.get("next"):
                    lines.append("  - 复核　"+mdplain(g["next"]))
                lines += ["  - "+mdplain(cite_text(e)) for e in g["refs"]]
        lines.append("")
    lines += ["## 复用索引",""]
    for k,ids in book["by_kind"].items():
        lines.append("- "+mdplain(k)+"　"+" · ".join(ids))
    for k,t in book["terms"].items():
        lines.append("- "+mdplain(" / ".join([k]+t["aliases"]))+"　"+" · ".join(t["notes"]))
    return "\n".join(lines)+"\n"


def make(work,idx):
    plan = load(work/"plan.json")
    book,audit = make_book(plan,idx)
    md = markdown(book)
    view = work/"view"
    save_text(view/"notes.json",encode(book,True)+"\n")
    save_text(view/"notes.md",md)
    save_text(view/"review.txt",audit)
    require(load(view/"notes.json")==book and (view/"notes.md").read_text(encoding="utf8")==md,"视图回读失败")
    print(len(book["sections"]),"节",len(book["notes"]),"条",len(book["evidence"]),"处证据",len(book["gaps"]),"项缺口",view)
    print(clip(audit,1800))
    return plan,book,md


MARK = re.compile(r"\[\[([\w.-]+)\]\]")


def project(template,book,md):
    """Replace entire slots as typed JSON, interpolate only strings inside prose."""
    by_id = {n["id"]:n for n in book["notes"]}
    enriched = {k:rich(n,by_id) for k,n in by_id.items()}
    top = dict(book,book=book,md=md)
    def resolve(token,item):
        if "." not in token:
            require(token in top,"未识别字段 "+token)
            return top[token]
        key,field = token.split(".",1)
        n = enriched.get(key) if key else item
        for part in field.split("."):
            if type(n) is dict and part in n:
                n = n[part]
            elif type(n) is list and part.isdigit() and int(part)<len(n):
                n = n[int(part)]
            else:
                raise ValueError("笔记或字段不存在 "+token)
        return n
    def walk(x,item=None):
        if type(x) is dict:
            if set(x)=={"$each","as"} and x["$each"]=="notes":
                return [walk(x["as"],enriched[n["id"]]) for n in book["notes"]]
            return {k:walk(v,item) for k,v in x.items()}
        if type(x) is list:
            return [walk(v,item) for v in x]
        if type(x) is not str:
            return x
        m = MARK.fullmatch(x)
        if m:
            return resolve(m[1],item)
        def sub(m):
            return string(resolve(m[1],item),"嵌在文本中的 "+m[1])
        return MARK.sub(sub,x)
    return walk(template)


def query(book,args):
    by_id = {n["id"]:n for n in book["notes"]}
    hits = []
    for n in book["notes"]:
        if args.kind and n["kind"]!=args.kind:
            continue
        refs = full_refs(n,by_id)
        if args.at and not any("n" in r and r["n"]<=args.at<=r.get("end",r["n"]) for r in refs):
            continue
        names = [" ".join([k]+v["aliases"]) for k,v in book["terms"].items() if n["id"] in v["notes"]]
        body = " ".join([n["id"],n["file"],n["section"],n["kind"],note_text(n),encode(n["fields"])]+names+[cite_text(r) for r in refs])
        if all(t.casefold() in body.casefold() for t in args.terms):
            if args.jsonl:
                print(encode(dict(case_id=book["case_id"],paper=book["title"],note=n,
                                  context=[dict(id=k,text=note_text(by_id[k])) for k in n["support"]],
                                  evidence=refs,gaps=book["gaps"])))
                continue
            lines = [n["id"]+" · "+n["kind"]+" ｜ "+n["section"],note_text(n)]
            if n["fields"]:
                lines.append(encode(n["fields"]))
            lines += ["  ↳ "+k+" "+note_text(by_id[k]) for k in n["support"]]
            lines += ["  "+cite_text(r) for r in refs]
            hits.append("\n".join(lines))
    if args.jsonl:
        return
    print(book["title"],len(hits),"条相关记录。引用前连同整本 gaps 和原件复查。")
    if hits:
        print(clip("\n\n".join(hits),args.limit))
