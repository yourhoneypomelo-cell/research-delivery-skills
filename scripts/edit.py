"""Compile actual editing decisions into a reversible manuscript and a sentence ledger."""
import sys
sys.dont_write_bytecode=True
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import re
from anchors import compare, differences, profile, hits, chain, optional_note, contrast_words, literals
from paperio import (require,folder,source,load,save_text,encode,digest,clip)
from segments import initialize, reload_source, position, rebuild, string, manuscript
from terms import validate, valid_list, scan, approved_variants, exact_term_edits, term_rx, leads


def fingerprint(obj):
    return hashlib.sha256(encode(obj).encode("utf-8")).hexdigest()


def inputs(root):
    # Decisions live in the work directory only. Never execute material as code.
    names=sorted(p.name for p in root.glob("plan*.json"))
    names+=["source.json"]+[n for n in ("rules.json","review.json") if (root/n).exists()]
    return {n:digest(root/n) for n in names}


def decisions(root,files,ids):
    plans={}
    batches=[]
    for name in files:
        if not name.startswith("plan"):
            continue
        obj=load(root/name)
        require(type(obj)is dict,name+" 应为以句号为键的 JSON 对象")
        for k,x in obj.items():
            if k=="_batch":
                require(type(x)is list,"_batch 应为数组")
                batches.extend(x)
                continue
            require(k in ids,name+" 句号不存在 "+k)
            require(k not in plans,name+" 已有决定 "+k+"，回原计划更改，勿重复追加")
            plans[k]=x
    for x in batches:
        require(type(x)is list and len(x)==5,"_batch 项为 [[句号],原片段,改片段,类型,依据]")
        keys=valid_list(x[0],"批量句号")
        require(keys and set(keys)<=ids,"核对批量句号")
        for k in keys:
            seq=plans.setdefault(k,[])
            require(type(seq)is list and (not seq or type(seq[0])is list),"批量项只能与局部替换合用 "+k)
            seq.append(x[1:])
    return plans


def rewrite(text,choice):
    if type(choice)is str:
        return "keep",text,"保留",string(choice,"保留理由"),[]
    if type(choice)is dict:
        require(set(choice)=={"ask"},"待作者核实用单键 ask 对象")
        return "ask",text,"待确认",string(choice["ask"],"待确认依据及问题"),[]
    require(type(choice)is list and choice,"整句用 [改文,类型,理由]，局部用二维数组")
    if type(choice[0])is str:
        require(len(choice)==3,"整句须为 [改文,类型,理由]")
        new,kind,reason=[string(v,"改文、类型或理由") for v in choice]
        require(new==new.strip() and new!=text,"去掉改文首尾空格，未改时仅写保留理由")
        return "edit",new,kind,reason,[]
    ops=[]
    for item in choice:
        require(type(item)is list and len(item) in (4,5),"局部须为 [原片段,改片段,类型,理由,可选第几次]")
        old,new,kind,why=item[:4]
        string(old,"原片段")
        require(type(new)is str and new!=old,"改片段应与原片段不同")
        string(kind,"类型")
        string(why,"理由")
        matches=[m.start() for m in re.finditer("(?="+re.escape(old)+")",text)]
        n=item[4] if len(item)==5 else (1 if len(matches)==1 else None)
        require(type(n)is int and 1<=n<=len(matches),
                "原片段 "+repr(old)+" 命中 "+str(len(matches))+" 次。按原文改准，重复则用第 5 项（从 1 起）定位")
        start=matches[n-1]
        ops.append(dict(start=start,end=start+len(old),before=old,after=new,kind=kind,why=why))
    ops.sort(key=lambda op:op["start"])
    cursor=0
    result=[]
    for op in ops:
        require(op["start"]>=cursor,"多个改动在原句中交叠，请合为一项")
        result.extend([text[cursor:op["start"]],op["after"]])
        cursor=op["end"]
    new="".join(result)+text[cursor:]
    require(new.strip() and new!=text and new==new.strip(),"局部修改后为空、无变化或边界有空格")
    reasons=list(dict.fromkeys(op["why"] for op in ops))
    return ("edit",new,"、".join(dict.fromkeys(op["kind"] for op in ops)),
            " ".join(reasons),ops)


def permitted(text,new,overrides):
    """Only matching reference labels or spacing. No unit conversion, reordering or renumbering."""
    if not overrides:
        return text
    require(type(overrides)is list,"exceptions 按句列出三元组")
    def normalize(key):
        s=re.sub(r"\s+","",key)
        for family,rx in enumerate((r"(?i)fig(?:ure)?s?\.?|图",r"(?i)tables?\.?|表",r"(?i)eq(?:uation)?s?\.?|式")):
            m=re.match(rx,s)
            if m:
                return "ref"+str(family)+s[m.end():]
        return s
    for rule in overrides:
        require(type(rule)is list and len(rule)==3,"例外用 [原值,目标值,明确依据]")
        old,to,basis=[string(v,"例外") for v in rule]
        require(old!=to and text.count(old)==new.count(to)==1 and normalize(old)==normalize(to),
                "只接受唯一出现、仅空格或图表式前缀不同的同值替换")
        require(any(k in ("value","cite") and m[0]==old for k,m in hits(text)) and
                any(k in ("value","cite") and m[0]==to for k,m in hits(new)),"例外必须覆盖完整数值单位或指针")
        text=text.replace(old,to,1)
    return text


def check_row(orig,proposal,rules,reviews,accepted,conflicts):
    sid=orig["id"]
    text=orig["before"]
    action,new,kind,reason,ops=rewrite(text,proposal)
    require(not orig["readonly"] or action in ("keep","ask"),"只读块不接受改文")
    chain_items=rules.get("chains",{}).get(sid)
    path_error=chain(text,new,chain_items) if chain_items is not None else {}
    if action!="edit":
        return action,new,kind,reason,ops,{},None,text
    allow=rules.get("exceptions",{}).get(sid)
    base=permitted(text,new,allow)
    stop,warn=compare(base,new,rules)
    if conflicts:
        pattern=term_rx(conflicts)
        if pattern.findall(text)!=pattern.findall(new):
            stop["conflict"]=sorted(conflicts)
    if path_error:
        stop["chain"]=path_error
    if allow:
        warn["exceptions"]=allow
    if not stop and warn and optional_note(text,new,warn,rules):
        return action,new,kind,reason,ops,dict(note=warn),None,base
    authorized=[]
    if not stop and ops and accepted and warn and set(warn)<={"actors","wording","clause","order"}:
        eligible,canonical=exact_term_edits(ops,accepted,text,rules.get("actors",[]))
        if eligible and compare(canonical,new,rules)==({},{}):
            authorized=eligible
            warn={}
    signature=fingerprint([orig,proposal,rules,warn])[:12]
    proof=None
    discuss=contrast_words(warn)
    if not stop and warn:
        pair=reviews.get(sid)
        if type(pair)is list and len(pair)==2 and pair[0]==signature and type(pair[1])is str and pair[1].strip():
            mentioned={w for _,_,w in literals(pair[1].casefold(),discuss)}
            if set(discuss)<=mentioned:
                proof=pair[1]
    if stop or (warn and not proof):
        issue=dict(id=sid,issue="blocked" if stop else "review",before=text,proposed=new,
                   kind=kind,why=reason,blocked=stop,signals=warn)
        if not stop:
            issue["token"]=signature
            if discuss:
                issue["mention"]=discuss
        return "pending",text,"暂留原文","候选未通过保护或尚待核对",[],{},issue,text
    evidence={"term_rules":authorized} if authorized else {}
    if warn:
        evidence=dict(signals=warn,review=proof)
    return action,new,kind,reason,ops,evidence,None,base


def edit_rows(s,plans,rules,reviews):
    issues=[]
    rows=[]
    evidence=[]
    bases=[]
    accepted,conflicts=approved_variants(s["units"],rules)
    for unit in s["units"]:
        k=unit["id"]
        text=unit["before"]
        action,new,kind,why,ops="unread",text,"未审","尚未处理，暂存原文",[]
        extra={}
        issue=None
        base=text
        path=rules.get("chains",{}).get(k)
        if path is not None:
            # Reject a broken reference before processing any rewrite.
            chain(text,text,[x[0] if type(x)is list and x else x for x in path] if type(path)is list else path)
        if k in plans:
            try:
                action,new,kind,why,ops,extra,issue,base=check_row(unit,plans[k],rules,reviews,accepted.get(k,{}),conflicts.get(k))
            except ValueError as exc:
                action,kind,why="pending","暂留原文","修改操作需修复"
                issue=dict(id=k,issue="invalid",before=text,error=str(exc))
        elif unit["readonly"]:
            action,kind,why="lock","原样保护","代码、独立公式、标记或引用块不作语言改写"
        if action=="ask":
            issue=dict(id=k,issue="ask",before=text,reason=why)
        if issue:
            issues.append(issue)
        row=dict(unit,action=action,after=new,kind=kind,why=why)
        row["operations"]=ops if ops else []
        if action=="edit" and not ops:
            row["diff"]=differences(text,new)
        if "review" in extra:
            row["review"]=extra["review"]
        rows.append(row)
        bases.append(base)
        if unit["readonly"]:
            continue
        p=profile(text,rules)
        if p["events"] or p["fixed"] or path or extra:
            def markers(q):
                return dict(fixed=q["fixed"],cues=q["cues"],actors=q["actors"],binding=q["binding"],
                            ordered=[[pos,label] for pos,_,label in q["events"]])
            info=dict(id=k,source=position(unit),before=markers(p))
            if path:
                info["chain"]=path
                info["chain_checked"]=not bool(chain(text,new,path))
            if text!=new:
                info["after"]=markers(profile(new,rules))
            evidence.append(dict(info,**extra))
    return rows,bases,issues,evidence


def whole(s,rows,bases,rules,outputs):
    # Re-scan complete fields to catch matches that straddle two edit boundaries.
    normalized=rebuild(s,[dict(r,after=base) for r,base in zip(rows,bases)])
    for part,base,out in zip(s["parts"],normalized,outputs):
        for v in rules.get("protect",[]):
            require(part["text"].count(v)==out["text"].count(v),"跨边界保护片段变化 "+v)
        def locked(txt):
            return [(k,m[0]) for k,m in hits(txt)]
        a,b=locked(base["text"]),locked(out["text"])
        if a!=b:
            at=next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
            raise ValueError("跨句的数值、单位、公式或引用变化，核实分句后重做 "+str(part["pointer"] or "")+
                             " "+clip(encode([a[at:at+2],b[at:at+2]]),300))


def block(text):
    bars="~"*max(3,1+max((len(m[0]) for m in re.finditer("~+",text)),default=0))
    return "\n"+bars+"\n"+text+"\n"+bars


def render(rows,summary,name):
    labels={"edit":"修改","keep":"保留","lock":"只读","ask":"待作者确认","pending":"暂留","unread":"未审"}
    totals="、".join(labels[k]+" "+str(n)+" 条" for k,n in summary.items())
    result=["# 逐句对照","原件 "+name+"，共 "+str(len(rows))+" 条。"+totals+"。",
            "L 为原文行号。@ 后为原文从零起算的字符区间，右端不含。字段内分别计数。"]
    for row in rows:
        loc=position(row)
        if row["section"] and row["pointer"] is not None:
            loc+=" · "+row["section"]
        if row["source_id"] is not None:
            loc+=" · 原 ID "+str(row["source_id"])
        result.extend(["## "+row["id"]+" · "+loc+" · "+row["kind"],"原文"+block(row["before"]),
                       "改文"+block(row["after"])])
        if row["operations"]:
            for op in row["operations"]:
                result.append("- "+op["kind"]+"　"+encode(op["before"])+" → "+encode(op["after"])+"　"+op["why"])
        else:
            result.append(row["why"])
        if "review" in row:
            result.append("复核　"+row["review"])
    return "\n\n".join(result)+"\n"


def build(args):
    root=folder(args.work)
    files=inputs(root)
    s=reload_source(root)
    ids={r["id"] for r in s["units"]}
    rules=load(root/"rules.json") if "rules.json" in files else {}
    reviews=load(root/"review.json") if "review.json" in files else {}
    validate(rules,ids,s["parts"])
    require(type(reviews)is dict and set(reviews)<=ids,"review.json 需按真实句号填写")
    plans=decisions(root,files,ids)
    rows,bases,issues,evidence=edit_rows(s,plans,rules,reviews)
    outputs=rebuild(s,rows)
    whole(s,rows,bases,rules,outputs)
    terms,flags=scan(rows,rules)
    issues+=flags
    counts=dict(Counter(r["action"] for r in rows))
    unread=[r["id"] for r in rows if r["action"]=="unread"]
    inactive=[k for k in reviews if not any(r["id"]==k and "review" in r for r in rows)]
    state="partial" if unread or issues else "assembled"
    audit=dict(source=Path(s["path"]).name,sha256=s["sha256"],state=state,counts=counts,
               unread=unread,issues=len(issues),unused_reviews=inactive,reversible=True,
               evidence=evidence,style=rules.get("style",{}))
    pack={"changes.json":encode(rows,True)+"\n","texts.json":encode(outputs,True)+"\n",
          "clues.txt":leads(rows,"after"),
          "terms.json":encode(terms,True)+"\n","issues.json":encode(issues,True)+"\n",
          "audit.json":encode(audit,True)+"\n","comparison.md":render(rows,counts,audit["source"])}
    suffix=Path(s["path"]).suffix.lower() if outputs[0]["pointer"] is None else ".txt"
    pack["revised"+(suffix if suffix in (".txt",".md",".tex",".rst") else ".txt")]=manuscript(outputs)
    require(files==inputs(root),"计划在运行期间改变")
    area=folder(root/"built",True)
    for name,txt in pack.items():
        save_text(area/name,txt)
    receipt=dict(files=files,output={name:digest(area/name) for name in pack},state=state)
    save_text(root/"build.json",encode(receipt,True)+"\n")
    verify(root)
    print(state,encode(counts),"问题",len(issues),"详见",area)
    if unread:
        print("未审",len(unread),"句，前 24 句",",".join(unread[:24]))
    if inactive:
        print("未采用旧复核",",".join(inactive[:18]))
    notes=[r["id"] for r in evidence if r.get("note")]
    if notes:
        print("轻量回读（已入稿，核语序或标点）",",".join(notes[:32]),"共",len(notes),"处，见 audit.json 的 note。")
    for item in issues[:args.limit]:
        print(clip(encode({k:v for k,v in item.items() if k not in ("before","proposed","kind","why")}),540))
    if len(issues)>args.limit:
        print("仅显示部分，续读 built/issues.json")
    print("候选与原句见 issues.json。未审、待核、待确认句均保留原文。重建一致不代表语义等价。")


def verify(root):
    manifest=load(root/"build.json")
    require(inputs(root)==manifest["files"],"计划、原句或规则已变，重新 build")
    s=load(root/"source.json")
    require(digest(root/s["path"])==s["sha256"],"原稿版本已变，重新 init 后核对")
    area=root/"built"
    for name,sha in manifest["output"].items():
        require(digest(area/name)==sha,"产物已变 "+name+"，请在计划中修改后 build")
    rows=load(area/"changes.json")
    require(len(rows)==len(s["units"]) and all(all(row.get(k)==v for k,v in unit.items())
            for row,unit in zip(rows,s["units"])),"改动表覆盖或原始定位不符")
    spans=[(r["new_start"],r["new_end"]) for r in rows]
    out=rebuild(s,rows)
    require(load(area/"texts.json")==out and spans==[(r["new_start"],r["new_end"]) for r in rows],"回放失败")
    name=next(n for n in manifest["output"] if n.startswith("revised."))
    require(source(area/name).read_bytes()==manuscript(out).encode("utf-8"),"成稿与逐句改文不一致")
    return manifest["state"]


def main():
    parser=argparse.ArgumentParser(description="据原稿分句、按定位决定成稿、回放核对。仅操作自己的工作目录。")
    sub=parser.add_subparsers(dest="cmd",required=True)
    init=sub.add_parser("init",help="原稿转带位置的句清单")
    init.add_argument("source",type=Path)
    init.add_argument("work",type=Path)
    init.add_argument("--pointer",action="append",default=[],help="JSON 字符串指针，可重复，* 遍历一层")
    init.add_argument("--key",help="取字符串父对象中的 ID 字段")
    init.add_argument("--heading",help="将同一父对象的原有标题原样置入汇合稿")
    init.add_argument("--unit",choices=["sentence","flow","line","paragraph","field"],default="sentence")
    init.add_argument("--fix",type=Path,help="显式合并错断、切开误合，修改定位后重新核号")
    init.add_argument("--limit",type=int,default=6000)
    make=sub.add_parser("build",help="汇合 plan*.json 与可选 rules.json、review.json")
    make.add_argument("work",type=Path)
    make.add_argument("--limit",type=int,default=20)
    check=sub.add_parser("verify",help="重读改稿、原稿和改动表核对")
    check.add_argument("work",type=Path)
    args=parser.parse_args()
    if args.cmd=="init":
        initialize(args)
        clues=leads(load(args.work/"source.json")["units"],"before")
        save_text(args.work/"clues.txt",clues,False)
        print("术语线索，仅供核实，见 clues.txt\n"+clip(clues,560))
    elif args.cmd=="build":
        build(args)
    else:
        print(verify(args.work),"原稿、计划、改动表和落盘稿一致。仍需核对主张及任务字段。")


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError,KeyError,OSError,TypeError,AttributeError,IndexError,StopIteration,RecursionError) as exc:
        sys.exit("未完成。请勿沿用旧产物。"+str(exc))
