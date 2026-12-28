#!/usr/bin/env python3
"""One offline command for graph construction, original SVG revision and table-driven charts."""
import argparse
import json
import os
import platform
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True
from chart import dump, plot, write_json
from paperio import digest, require, source
from preserve import nodes, edit_svg, resolve_edits
from sources import Sources, config
from export import export, delta, check_files

VERSION = "2.0.0"


def inspect(path, args):
    raw = source(path).read_bytes()
    items = nodes(raw)
    from chart import digest as sha
    print(dump(dict(sha256=sha(raw),elements=len(items),root=items[0]["attrs"])))
    ids = set(args.id or [])
    for n in items:
        if args.labels and n["tag"] not in ("text","tspan","title","desc"):
            continue
        if ids and n["attrs"].get("id") not in ids:
            continue
        info = {k:n[k] for k in ("index","tag","attrs","text")}
        if not args.full:
            info["attrs"] = {k:(v[:210]+"…") if len(v)>215 else v for k,v in info["attrs"].items()}
        lineage = []
        parent = n["parent"]
        while parent is not None:
            obj = items[parent]
            a = obj["attrs"]
            lineage.append([parent,a.get("id"),a.get("transform")])
            parent = obj["parent"]
        info.update(ancestors=lineage[::-1],sha256=sha(raw[n["start"]:n["end"]]))
        print(json.dumps(info,ensure_ascii=False))


def for_replay(cfg,base):
    """A local replay spec. The original plan is never modified."""
    replay = json.loads(dump(cfg))
    for d in [replay]+replay.get("panels",[]):
        for k in ("data","svg","font_file","input","index"):
            if d.get(k):
                d[k] = str((base/d[k]).resolve())
    if "index" not in replay:
        replay["index"] = str((base/"evidence").resolve())
    def locations(x):
        if isinstance(x,dict):
            if "file" in x and "row" not in x and isinstance(x["file"],str):
                x["file"] = str((base/x["file"]).resolve())
            for v in x.values():
                locations(v)
        if isinstance(x,list):
            for v in x:
                locations(v)
    for k in ("refs","nodes","edges","groups","classes","provenance","edits","nodes_table","edges_table",
              "title_src","note_src"):
        locations(replay.get(k))
    return replay


def verify(path):
    report = config(path)
    for filename,sha in report["files"].items():
        require(Path(filename).name == filename and digest(path.parent/filename)==sha,
                "成品与审计记录不符 "+filename)
    print("已回读",len(report["files"]),"个文件，内容与记录的版本一致。原料、图意、版式另核。")


def run(spec,prefix):
    spec,prefix = source(spec).resolve(),prefix.resolve()
    base,cfg = spec.parent,config(spec)
    require(type(cfg) is dict,"配置顶层为对象")
    dpi = cfg.get("dpi",300)
    require(type(dpi) is int and 0<dpi<=9600,"dpi 应为正整数并检查目标像素数")
    mode = "edit" if "svg" in cfg else "graph" if "nodes" in cfg or "nodes_table" in cfg else "chart"
    require(not ("svg" in cfg and ("nodes" in cfg or "nodes_table" in cfg)), "保源修改与新图使用不同配置")
    require(mode=="edit" or "edits" not in cfg,"edits 要指定原稿 svg")
    require(mode!="chart" or "panels" in cfg or "data" in cfg,"缺少 nodes / nodes_table、svg 或 data")
    required = [".svg",".png",".pdf",".spec.json",".audit.json"]
    optional = [".diff.png",".map.csv",".pdf.png",".partial.svg",".failed.json"]
    dest = lambda k:prefix.parent/(prefix.name+k)
    replay = for_replay(cfg,base)
    protected = {spec,Path(__file__).resolve()}
    for d in [replay]+replay.get("panels",[]):
        for key in ("data","svg","font_file"):
            if d.get(key):
                protected.add(Path(d[key]))
    for name in ("nodes_table","edges_table"):
        if name in replay:
            protected.add(Path(replay[name]["file"]))
    for ext in required+optional:
        target = dest(ext)
        require(not target.is_symlink() and target.resolve() not in protected, "输出与输入冲突 "+str(target))
    audit = dict(versions=dict(draw=VERSION,python=platform.python_version()),mode=mode,
                 case_id=cfg.get("case_id"),spec=str(spec),plan_sha256=digest(spec),dpi=dpi,
                 provenance=cfg.get("provenance",[]),manual_checks=cfg.get("manual_checks",[]),
                 uncertainty=cfg.get("uncertainty",[]),sources=[],warnings=[])
    refs = Sources(cfg,base,audit)
    prefix.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=prefix.parent) as stage:
        out = lambda k:Path(stage)/("figure"+k)
        write_json(out(".spec.json"),replay)
        try:
            if mode=="graph":
                from graph import Drawing
                graph = Drawing(refs.graph(),base,audit,refs)
                out(".svg").write_bytes(graph.xml())
                export(cfg,out,audit)
            elif mode=="chart":
                plot(cfg,base,out,audit)
            else:
                raw = refs.raw(cfg["svg"])
                path = (base/cfg["svg"]).resolve()
                version = audit["source_versions"][str(path)]
                audit["sources"].append(dict(source=1,file=str(path),sha256=version))
                require(cfg.get("sha256",version)==version,"原件与 sha256 不符，请重新 inspect")
                edits = resolve_edits(cfg,base,audit)
                patched = edit_svg(raw,edits,audit,cfg.get("keep_ids",[]))
                for item in audit["changes"]:
                    edit = item["request"]
                    mark = item["id"] or "original-index-"+str(item["index"])
                    if not edit.get("src") and edit.get("resolved"):
                        edit = dict(edit,src={"file":cfg["data"],"at":edit["resolved"]})
                    refs.bind(mark,edit,"edit")
                out(".svg").write_bytes(patched)
                export(cfg,out,audit)
                if edits:
                    delta(raw,cfg,out,audit)
            refs.finish()
            require(digest(spec)==audit["plan_sha256"],"配置已变化，请重新执行")
            for item in audit["sources"]:
                require(digest(Path(item["file"]))==item["sha256"],"源文件发生变化 "+item["file"])
            check_files(cfg,out,audit)
            ext = required[:-1]+[k for k in optional[:3] if out(k).is_file()]
            require(not any(dest(k).resolve() in refs.bytes for k in ext+[".audit.json"]),"输出与依据文件冲突，请换前缀")
            audit["files"] = {dest(k).name:digest(out(k)) for k in ext}
            audit["warnings"] = list(dict.fromkeys(audit["warnings"]))
            audit["status"] = "needs_review" if audit["warnings"] else "rendered"
            write_json(out(".audit.json"),audit)
            for k in ext+[".audit.json"]:
                os.replace(out(k),dest(k))
            verify(dest(".audit.json"))
        except Exception as error:
            if out(".svg").is_file() and not dest(".partial.svg").exists() and dest(".partial.svg").resolve() not in refs.bytes:
                try:
                    nodes(out(".svg").read_bytes())
                except Exception:
                    pass
                else:
                    os.replace(out(".svg"),dest(".partial.svg"))
                    print("暂存未通过完整导出的源图",dest(".partial.svg"),file=sys.stderr)
            if not dest(".failed.json").exists() and dest(".failed.json").resolve() not in refs.bytes:
                write_json(dest(".failed.json"),dict(mode=mode,plan_sha256=audit["plan_sha256"],
                           error=type(error).__name__+" "+str(error),warnings=audit["warnings"]))
            raise
    print(dump(dict(mode=mode,status=audit["status"],files=list(audit["files"]),audit=dest(".audit.json").name,
                    png=audit["png"]["pixels"],pdf_mm=audit.get("pdf",{}).get("size_mm"),
                    geometry=audit.get("geometry_readback"),diff=audit.get("pixel_diff"),
                    warnings=audit["warnings"][:14],warning_count=len(audit["warnings"]))))
    return audit


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec",nargs="?",type=Path)
    p.add_argument("prefix",nargs="?",type=Path,default=Path("/app/work/figure"))
    p.add_argument("--inspect",type=Path,help="列出 SVG 图元、上级及变换")
    p.add_argument("--id",action="append",help="inspect 时只列指定 ID，可重复")
    p.add_argument("--labels",action="store_true",help="inspect 时只列文字")
    p.add_argument("--full",action="store_true",help="inspect 时完整属性")
    p.add_argument("--verify",type=Path,help="回读 *.audit.json 和成品文件")
    args = p.parse_args()
    if args.inspect:
        return inspect(args.inspect,args)
    if args.verify:
        return verify(args.verify)
    if not args.spec:
        p.error("请给配置 JSON 和无扩展名的输出前缀")
    run(args.spec,args.prefix)


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except Exception as error:
        sys.exit(f"draw.py {type(error).__name__} {error}。本次未完整交付，请勿沿用同名前缀的旧结果。")
