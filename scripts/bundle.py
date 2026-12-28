"""Build reviewed artifacts locally; only selected outputs are allowed through save."""
from pathlib import Path
from xml.etree import ElementTree as ET
from tempfile import NamedTemporaryFile
import os
import shutil

from paperio import require, load, folder, digest, encode, save_text, get, source, relative
from manuscript import fetch
from graph import compile_map, FORMAT
from exports import markdown, tree_xml, mermaid, single, statement, headline, check_tree


def delta(old,doc):
    require(old.get("format")==FORMAT and encode(old["case_id"])==encode(doc["case_id"]),
            "前版需为同一案例导出的 map.json")
    diff=[]
    for group,fields in [
        ("nodes",["parent","kind","label","refs","note"]),
        ("links",["from","type","to","reason","refs","level"]),
        ("evidence",["file","loc","quote","note","method"])]:
        before={n["id"]:n for n in old[group]}
        after={n["id"]:n for n in doc[group]}
        for k in dict.fromkeys(list(before)+list(after)):
            a,b=before.get(k),after.get(k)
            if a is None or b is None:
                diff.append(dict(table=group,id=k,action="added" if b else "removed",before=a,after=b))
            else:
                changed={key:[a.get(key),b.get(key)]for key in fields if a.get(key)!=b.get(key)}
                if changed:
                    diff.append(dict(table=group,id=k,action="edited",fields=changed))
        if [k for k in before if k in after]!=[k for k in after if k in before]:
            diff.append(dict(table=group,action="order",before=list(before),after=list(after)))
    for field in ("reader","purpose","issues","changes","version","lang","source_files"):
        if old.get(field)!=doc.get(field):
            diff.append(dict(field=field,action="edited",before=old.get(field),after=doc.get(field)))
    return diff


def reading(doc,report):
    rows=[]
    for note in report["review"]:
        rows.append("! "+note)
    rows.append("\n原件清单。检查未挂接或提取不全的材料。")
    for f in report["coverage"]:
        rows.append(f'{f["file"]} ({f["rows"]} 段) → '+(", ".join(f["owners"]) or "未用"))
        rows.extend("  ! "+msg for msg in f["warnings"])
    rows.extend(report["skipped"])
    rows.append("\n按 ID 对读。自动定位展示段首，长段仍须回原件。")
    for rec in doc["nodes"]+doc["links"]:
        i=rec["id"]
        if "path" in rec:
            rows.append("\n["+i+"] "+" / ".join(rec["path"])+"   "+headline(rec)+"   "+rec["note"])
        else:
            rows.append("\n["+i+"] "+statement(rec)+"   "+rec["reason"])
        for r in report["bound"][i]:
            rows.append("    "+r["ref"]+" "+r["file"]+" "+r["loc"]+"   "+single(r["snippet"]))
    return "\n".join(rows)+"\n"


def generate(args,inp,work):
    dest=folder(work.parent/"build",True)
    plan=args.plan or work.parent/"map.json"
    require(dest.resolve() not in plan.resolve().parents,"把源稿放在 build 之外，防止覆盖。可把导出的 map.json 另存到工作目录后编辑")
    if args.previous:
        require(dest.resolve() not in args.previous.resolve().parents, "前一版须单独保存在 build 外")
    marker=dest/"manifest.json"
    save_text(marker,encode({"state":"building"}))
    idx=fetch(inp,work)
    plan_hash=digest(plan)
    doc,report=compile_map(load(plan),idx)
    require(digest(plan)==plan_hash,"读取期间源稿已变")
    info={"case_id":doc["case_id"],"input":idx["files"],"index":digest(work/"index.json"),
          "plan":str(plan.resolve()),"plan_sha256":plan_hash,"files":{}}
    def register(name):
        path=relative(dest,name)
        info["files"][name]=digest(path)
    def write(name,data,artifact=True):
        save_text(dest/name,data)
        if artifact:
            register(name)
    write("map.json",encode(doc,True)+"\n")
    require(load(dest/"map.json")==doc,"导图数据回读发生变化")
    write("map.md",markdown(doc))
    write("map.mm",tree_xml(doc))
    write("map.opml",tree_xml(doc,True))
    write("map.mmd",mermaid(doc))
    for name in ("map.mm","map.opml"):
        check_tree(doc,(dest/name).read_text(encoding="utf-8"),name=="map.opml")
    if args.previous:
        diff=delta(load(args.previous),doc)
        write("delta.json",encode(diff,True)+"\n")
        print("与前版对照",len(diff),"条变动。见 delta.json，解释实际原因后填 changes。")
    write("review.txt",reading(doc,report),False)
    print("根",doc["root"],"节点",len(doc["nodes"]),"直属边",len(doc["hierarchy"]),"跨接",len(doc["links"]),
          "出处",len(doc["evidence"]),"其中逐字匹配",sum(e["method"]=="literal"for e in doc["evidence"]),
          "表格唯一取值",sum(e["method"]=="cell"for e in doc["evidence"]))
    for note in report["review"][:10]:
        print("待核",note)
    if len(report["review"])>10:
        print("另有",len(report["review"])-10,"条见 review.txt")
    print("依据对读",dest/"review.txt",flush=True)
    # A native tree is useful even on a host with no plotting libraries.
    try:
        from atlas import Atlas
        from ink import render
        atlas=Atlas(doc,args.font)
        svg,layout=atlas.build()
        write("map.svg",svg)
        ET.parse(dest/"map.svg")
        write("layout.json",encode(layout,True)+"\n",False)
        try:
            from diagrams import drawio
            write("map.drawio",drawio(doc,layout))
        except (ImportError, ValueError, ET.ParseError) as err:
            report["review"].append("drawio 未生成 "+str(err))
            print(report["review"][-1])
        result=render(dest/"map.svg",dest,atlas.ty,args.preview,args.scale)
        report["render"]=result
        for name in result["rendered"]:
            register(name)
        print("预览",encode(result))
    except Exception as exc:
        report["render"]={"error":type(exc).__name__+" "+str(exc)}
        print("图形阶段未完成，不能沿用旧预览。",report["render"]["error"])
    write("report.json",encode(report,True)+"\n",False)
    require(digest(plan)==plan_hash and digest(work/"index.json")==info["index"],"生成期间源稿或索引变化")
    info["state"]="ready"
    save_text(marker,encode(info,True)+"\n")
    print("本次可选",", ".join(info["files"]),"\n目录",dest,"。按要求使用 save --files 选择附件，未列出的旧文件无效。")


def current(inp,work):
    root=folder(work.parent/"build")
    meta=load(root/"manifest.json")
    require(meta.get("state")=="ready","最近一次 map 未完成，先修正并重新生成")
    require(digest(Path(meta["plan"]))==meta["plan_sha256"],"源稿已改动，请重跑 map")
    idx=fetch(inp,work)
    require(meta["input"]==idx["files"] and meta["index"]==digest(work/"index.json"), "本次索引与图稿来源不符，请重新核实并生成")
    return meta,root


def artifact(meta,root,name):
    require(name in meta["files"], "本次没有生成 "+name+"。可选 "+", ".join(meta["files"]))
    f=relative(root,name)
    require(digest(f)==meta["files"][name],name+" 已变动，请修改源稿后重新 map，或另存为独立附件人工复核")
    return f


def uses_map(x):
    if type(x)is dict:
        return "$map" in x or any(uses_map(v) for v in x.values())
    if type(x)is list:
        return any(uses_map(v)for v in x)
    return False


def insert(x,doc,meta,root,files):
    if type(x)is list:
        return [insert(v,doc,meta,root,files)for v in x]
    if type(x)is dict:
        if "$map" in x:
            at=x["$map"]
            require(len(x)==1 and type(at)is str,"$map 需为单键对象，值为指针或 md / mmd / files")
            if at=="files":
                return files
            if at in ("md","mmd"):
                return artifact(meta,root,"map."+at).read_text(encoding="utf-8")
            return get(doc,at)
        return {k:insert(v,doc,meta,root,files) for k,v in x.items()}
    return x


def prepare(obj,files,inp,work):
    meta,root=current(inp,work)
    doc=load(artifact(meta,root,"map.json"))
    todo={}
    for token in files:
        key,sep,name=token.partition("=")
        if "." not in key:
            key="map."+key
        src=artifact(meta,root,key)
        if not sep:
            name=key
        require(name and name.casefold()!="result.json" and "\\" not in name and ":" not in name and
                not set(name.split("/")).intersection({".","..",""}), "附件应为安全相对文件名 "+name)
        require(Path(name).suffix.lower()==src.suffix.lower(), "重命名不能改变文件格式 "+name)
        require(name.casefold() not in {k.casefold() for k in todo},"附件重名 "+name)
        todo[name]=(src,meta["files"][key])
    return insert(obj,doc,meta,root,list(todo)),todo,meta["input"]


def publish(todo,out,work,replace,case_id):
    """Validate all destinations first. A completed prior delivery is never silently replaced."""
    if not todo:
        return
    folder(out,True)
    journal=work/"receipt.json"
    saved=load(journal) if journal.exists() else {}
    prior=dict(saved.get("artifacts",[])) if encode(saved.get("case_id"))==encode(case_id) else {}
    targets=[]
    for name,(src,sha) in todo.items():
        dest=out
        for part in name.split("/")[:-1]:
            dest=folder(dest/part,True)
        dest=dest/name.split("/")[-1]
        backup=None
        if dest.exists() or dest.is_symlink():
            old=digest(dest)
            if old==sha:
                continue
            require(replace and old==prior.get(name),name+" 已存在且有差异。仅 --replace 可更新本案回执匹配的附件")
            backup=work/("prior-"+old[:20]+dest.suffix)
            if backup.exists():
                require(digest(backup)==old,"附件备份冲突")
        targets.append((src,sha,dest,backup))
    for src,sha,dest,backup in targets:
        if backup and not backup.exists():
            with source(dest).open("rb") as a,backup.open("xb") as b:
                shutil.copyfileobj(a,b)
            require(digest(backup)==digest(dest),"附件备份未核实")
    for src,sha,dest,backup in targets:
        tmp=None
        try:
            with NamedTemporaryFile(dir=dest.parent,delete=False) as f,source(src).open("rb") as a:
                tmp=Path(f.name)
                shutil.copyfileobj(a,f)
            require(digest(tmp)==sha,"附件复制内容变化 "+src.name)
            if backup:
                require(digest(dest)==digest(backup),"目标在保存时发生变化")
                os.replace(tmp,dest)
            else:
                os.link(tmp,dest)
            require(digest(dest)==sha,"附件回读失败 "+dest.name)
        finally:
            if tmp and tmp.exists():
                tmp.unlink()
