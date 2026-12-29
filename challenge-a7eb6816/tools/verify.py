"""Independent readback for the default article packet. Validate other schemas separately."""
from pathlib import Path
import sys
import json
import math
import re

def read(path):
    def no_duplicates(pairs):
        if len(pairs)!=len(dict(pairs)):
            raise ValueError("repeated JSON field")
        return dict(pairs)
    obj=json.loads(path.read_text(encoding="utf-8-sig"),object_pairs_hook=no_duplicates)
    def finite(x):
        if isinstance(x,dict):
            return all(finite(v) for v in x.values())
        if isinstance(x,list):
            return all(finite(v) for v in x)
        return type(x)!=float or math.isfinite(x)
    if not isinstance(obj,dict) or not finite(obj):
        raise ValueError("need a finite JSON object")
    return obj

def require(test, reason):
    if not test:
        raise ValueError(reason)

def artifact(root, name):
    require(isinstance(name,str) and name and not re.search(r"[:\\\x00]",name)
            and not name.startswith("/") and all(p not in (".","..","") for p in name.split("/")),
            "invalid artifact path")
    file=root
    for part in name.split("/"):
        file=file/part
        require(not file.is_symlink(),"linked artifact")
    require(root in file.resolve().parents and file.is_file() and file.stat().st_size>0,
            "artifact missing or empty")
    return file

def present(x):
    return isinstance(x,str) and bool(x.strip())

def verify(case, folder):
    root=folder.resolve(strict=True)
    doc=read(artifact(root,"result.json"))
    cid=case["case_id"]
    require(cid is not None and str(cid).strip() and type(doc["case_id"]) is type(cid)
            and doc["case_id"]==cid,"wrong case")
    schema=case.get("output_contract",{})
    if isinstance(schema,list):
        names={x if isinstance(x,str) else x["name"] for x in schema}
    elif isinstance(schema.get("properties"),dict):
        names=set(schema["properties"]) | set(schema.get("required",[]))
    else:
        names=set(schema)
    require(names<=set(doc),"missing contract fields")
    require(doc.get("status") in ("complete","needs_review","partial","blocked"),"unknown status")
    if doc["status"]=="complete":
        require(all(doc[n] is not None and doc[n]!="" for n in names),
                "unfilled contract field")
        require(not doc["uncertainty"] and not doc["human_confirmation"],"unresolved issues")
        require(doc["checks"] and all(x["status"]=="passed" and x.get("evidence") for x in doc["checks"]),
                "missing check evidence")
    files=doc["artifacts"]
    expected={"article.md","review.md","evidence_map.json"}
    require(isinstance(files,list) and len(files)==len(set(files)) and expected<=set(files),
            "missing or duplicated artifact")
    paths={p:artifact(root,p) for p in files}
    article=paths["article.md"].read_text(encoding="utf-8").rstrip()
    require(present(article) and article==doc["deliverable"].rstrip(),"empty or stale article")
    require(len("".join(article.split()))==doc["nonspace"],"stale count")
    review=paths["review.md"].read_text(encoding="utf-8")
    cross=read(paths["evidence_map.json"])
    require(cross["case_id"]==cid and cross["entries"]==doc["evidence_map"]
            and cross["sources"]==doc["sources"],"stale map")
    facts={x["id"]:x for x in doc["sources"]}
    require(facts and len(facts)==len(doc["sources"]),"missing or repeated facts")
    for f in facts.values():
        require(all(present(f[p]) for p in ("source","where","force","fact","id"))
                and type(f["must"]) is bool,"incomplete source locator")
    parts,edits=doc["evidence_map"],doc["change_log"]
    require(parts and len(edits)>=len(parts),"missing edits")
    require("\n\n".join(p["text"] for p in parts).rstrip()==article,"unmapped text")
    used,omitted=set(),set()
    for i, edit in enumerate(edits):
        refs=edit["refs"]
        require(isinstance(refs,list) and refs and len(set(refs))==len(refs) and set(refs)<=set(facts),
                "missing, duplicate or unknown source ID")
        require(present(edit["operation"]) and present(edit["reason"]) and edit["reason"] in review,
                "missing rationale")
        require(edit["before"]==[facts[r]["fact"] for r in refs],"wrong source summary")
        if i>=len(parts):
            require(edit["target"]=="omitted" and edit["after"]=="","invalid omission")
            omitted.update(refs)
            continue
        p=parts[i]
        require(p["target"]==edit["target"]=="P%02d"%(i+1) and p["refs"]==refs and
                present(p["text"]) and p["text"]==edit["after"] and p["text"] in review,"paragraph mismatch")
        require(p["locations"]==[facts[r]["source"]+" · "+facts[r]["where"] for r in refs],
                "wrong location")
        used.update(refs)
    require(not used.intersection(omitted) and used|omitted==set(facts),"unexplained source loss")
    require(doc["preserved_facts"]==[f for r,f in facts.items() if r in used],"wrong fact set")
    gaps=sum(facts[r]["must"] for r in omitted)
    require(not gaps or doc["status"]!="complete","required fact omitted")
    return dict(rows=len(parts),groups=len(edits),support=len(used),samples=len(facts),
                valid=int(doc["status"]=="complete"),errors=gaps)

def main(args):
    if len(args)!=2 or "--help" in args:
        print("verify.py CASE.json OUTPUT_DIR")
        return 0 if "--help" in args else 2
    try:
        counts=verify(read(Path(args[0])),Path(args[1]))
        print(json.dumps(counts))
        return 0 if counts["valid"] else 1
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OSError,RuntimeError) as exc:
        print(json.dumps({"error":type(exc).__name__,"issue":str(exc)[:150]},ensure_ascii=False))
        return 2

if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
