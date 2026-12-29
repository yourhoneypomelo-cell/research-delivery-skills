"""Assemble editable prose, a paragraph concordance and a revision record from one author packet."""
import json
import sys
from pathlib import Path

def ensure(condition, message):
    if not condition:
        raise ValueError(message)

def load(path):
    def unique(pairs):
        ensure(len(dict(pairs)) == len(pairs), "duplicate field")
        return dict(pairs)
    return json.loads(path.read_text(encoding="utf-8-sig"),object_pairs_hook=unique)

def save(folder, name, value):
    if not isinstance(value,str):
        value=json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)
    dest=folder/name
    temp=folder/(name+".writing")
    ensure(not temp.is_symlink() and not dest.is_symlink(),"refuse linked files")
    temp.write_bytes((value.rstrip()+"\n").encode("utf-8"))
    temp.replace(dest)

def fields(case):
    contract=case.get("output_contract",{})
    if isinstance(contract,dict) and isinstance(contract.get("properties"),dict):
        return set(contract["properties"]) | set(contract.get("required",[]))
    if isinstance(contract,list):
        return {x if isinstance(x,str) else x["name"] for x in contract}
    ensure(isinstance(contract,dict),"inspect the live contract before assembly")
    return set(contract)

def filled(t):
    return isinstance(t,str) and bool(t.strip())

def compose(case, data, folder):
    cid=case["case_id"]
    ensure(type(cid)==type(data["case_id"]) and cid==data["case_id"],"wrong case")
    facts={}
    for x in data["facts"]:
        ensure(all(filled(x.get(k)) for k in ("id","source","where","fact","force")),"incomplete source")
        ensure(x["id"] not in facts and type(x.get("must")) is bool,"duplicate fact or missing must")
        facts[x["id"]]=x
    ensure(bool(facts) and bool(data["parts"]),"need facts and actual prose")
    body,links,edits,used=[],[],[],set()
    def change(pid, part, text):
        refs=part["refs"]
        ensure(isinstance(refs,list) and refs and set(refs)<=set(facts),"unknown source")
        ensure(filled(part["why"]) and filled(part["edit"]),"missing change rationale")
        return dict(target=pid,refs=refs,operation=part["edit"],reason=part["why"],
                    before=[facts[r]["fact"] for r in refs],after=text)
    for n,part in enumerate(data["parts"],1):
        text=part["text"]
        ensure(filled(text),"empty paragraph")
        pid="P%02d"%n
        edits.append(change(pid,part,text))
        refs=part["refs"]
        body.append(text)
        used.update(refs)
        links.append(dict(target=pid,text=text,refs=refs,
                          locations=[facts[r]["source"]+" · "+facts[r]["where"] for r in refs]))
    omitted=set()
    for part in data.get("omit",[]):
        edits.append(change("omitted",part,""))
        omitted.update(part["refs"])
    ensure(not (omitted & used),"split mixed facts before marking omissions")
    ensure(used|omitted==set(facts),"unaccounted source")
    gaps=[r for r in facts if facts[r]["must"] and r not in used]
    draft="\n\n".join(body)
    length=len("".join(draft.split()))
    issues=list(data.get("uncertainty",[]))
    queries=list(data.get("human_confirmation",[]))
    if gaps:
        issues.append("Required facts missing: "+", ".join(gaps))
    cap=data.get("max_nonspace")
    if cap is not None:
        ensure(type(cap)==int and cap>0,"invalid length limit")
        if length>cap:
            issues.append("Nonspace limit exceeded by "+str(length-cap))
    state=data.get("status","partial")
    ensure(state in ("complete","partial","needs_review"),"invalid draft status")
    checks=data.get("checks",[])
    ensure(isinstance(checks,list),"expected checks list")
    if state=="complete" and (issues or queries or not checks or
                              any(x.get("status")!="passed" or not x.get("evidence") for x in checks)):
        state="needs_review"
        if not (issues or queries):
            issues.append("Review incomplete checks")
    result=dict(case_id=cid,status=state,deliverable=draft,
                preserved_facts=[x for r,x in facts.items() if r in used],
                evidence_map=links,change_log=edits,sources=list(facts.values()),checks=checks,
                uncertainty=issues,human_confirmation=queries,terms=data.get("terms",[]),
                target=data.get("target",{}),nonspace=length,version=data.get("version","1"),
                artifacts=["article.md","review.md","evidence_map.json"])
    extra=data.get("fields",{})
    ensure(not set(result).intersection(extra),"use a separate adapter for a different schema")
    result.update(extra)
    missing=fields(case)-set(result)
    if missing:
        result["status"]="partial"
        for name in sorted(missing):
            result[name]=None
            issues.append("Supply contract field "+name)
    review=["# 逐段复核"]
    for x in edits:
        review += ["## "+x["target"]+" · "+x["operation"],"原文要点"]
        for r in x["refs"]:
            f=facts[r]
            review.append("- "+r+" · "+f["source"]+" · "+f["where"]+" · "+f["fact"]+" ("+f["force"]+")")
        review.extend(["改稿",x["after"] or "已删去","理由",x["reason"]])
    if issues or queries:
        review+=["## 待核对",json.dumps(issues+queries,ensure_ascii=False,indent=2)]
    folder.mkdir(parents=True,exist_ok=True)
    save(folder,"article.md",draft)
    save(folder,"review.md","\n\n".join(review))
    save(folder,"evidence_map.json",dict(case_id=cid,entries=links,sources=list(facts.values())))
    save(folder,"result.json",result)
    return dict(rows=len(links),support=len(used),groups=len(edits),errors=len(issues),
                invalid=len(gaps),valid=int(result["status"]=="complete"))

def main(args):
    if len(args)!=3 or "--help" in args:
        print("compose.py CASE.json PACKET.json OUTPUT_DIR")
        return 0 if "--help" in args else 2
    try:
        case,packet,out=map(Path,args)
        ensure(not any((out/n).resolve() in (case.resolve(),packet.resolve()) for n in
                       ("article.md","review.md","evidence_map.json","result.json")),"overlapping files")
        counts=compose(load(case),load(packet),out)
        print(json.dumps(counts))
        return 0 if counts["valid"] else 1
    except (OSError,ValueError,TypeError,AttributeError,KeyError,IndexError) as exc:
        print(json.dumps({"error":type(exc).__name__,"issue":str(exc)[:120]},ensure_ascii=False))
        return 2

if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
