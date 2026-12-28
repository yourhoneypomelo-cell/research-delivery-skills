#!/usr/bin/env python3
"""Read, draw or edit, then replay the field-to-object mapping from the saved files."""
import sys
sys.dont_write_bytecode=True
import argparse
import csv
import io
import json
import os
import platform
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from fields import VERSION, config, digest, dump, panels, require
from svg_edit import nodes, patch
from exports import export_svg, inspect_files

EXTS = (".svg",".map.csv",".spec.json",".png",".pdf",".audit.json")


def outfile(prefix):
    return lambda k: prefix.parent/(prefix.name+k)


def write_json(path,x):
    path.write_bytes((dump(x)+"\n").encode("utf-8"))


def setup(cfg):
    require(type(cfg) is dict, "配置须为 JSON 对象")
    dpi=cfg.get("dpi",300)
    require(type(dpi) is int and dpi>0,"dpi 应为正整数")
    return dict(versions=dict(chart=VERSION,python=platform.python_version()), sources=[], warnings=[], gaps=[],
                dpi=dpi,case_id=cfg.get("case_id"),provenance=cfg.get("provenance",[]),
                manual_checks=cfg.get("manual_checks",[]),uncertainty=cfg.get("uncertainty",[]))


def resolve(spec):
    cfg=config(spec)
    paths={spec.resolve(),Path(__file__).resolve()}
    def register(obj,key):
        if obj.get(key):
            p=(spec.resolve().parent/obj[key]).resolve()
            require(p.is_file(), f"找不到 {key} {p}")
            obj[key]=str(p)
            paths.add(p)
    for obj in [cfg]+cfg.get("panels",[]):
        for k in ("data","svg","font_file"):
            register(obj,k)
    for link in cfg.get("links",[]):
        register(link,"file")
    return cfg,paths


def sources(cfg,svg,audit):
    """Bind axis, legend, entity or relationship IDs to additional primary material."""
    if not cfg.get("links"):
        return
    ids={e.get("id"):e for e in ET.fromstring(svg).iter() if e.get("id")}
    cache={}
    pdfs={}
    refs=[]
    for link in cfg["links"]:
        file=Path(link["file"])
        if file not in cache:
            cache[file]=len(audit["sources"])+1
            audit["sources"].append(dict(source=cache[file],file=str(file),sha256=digest(file.read_bytes())))
        targets=link.get("ids",[link.get("id")])
        require(targets and all(k in ids for k in targets),f"links 目标不存在 {targets}")
        require(link.get("loc") and link.get("claim"),"links 请写明 loc 与 claim")
        for key in ("from","to"):
            if key in link:
                require(link[key] in ids, f"关系 {key} 对象不存在")
        if "expect_text" in link:
            for k in targets:
                require("".join(ids[k].itertext()).strip()==link["expect_text"], f"{k} 文字不是指定内容")
        checked=checked_page=False
        require(not ("line" in link and "page" in link),"links 的 line 和 page 只能选一个")
        if "line" in link:
            i=link["line"]
            lines=file.read_text(encoding="utf-8-sig").splitlines()
            require(type(i) is int and 1<=i<=len(lines) and link.get("quote","").strip() and link["quote"] in lines[i-1],
                    f"{file.name} 第 {i} 行未找到指定短引")
            checked=True
        if "page" in link:
            from manuscript import pdf_pages
            require(file.suffix.lower()==".pdf","page 指向 PDF 物理页")
            if file not in pdfs:
                pdfs[file]=pdf_pages(file,audit["warnings"])[0]
            pages=pdfs[file]
            i=link["page"]
            quote=" ".join(link.get("quote","").split())
            require(type(i) is int and 1<=i<=len(pages) and quote and quote in " ".join(pages[i-1].split()),
                    f"{file.name} PDF 物理页 {i} 文本层未匹配，回原页核对栏序、断词与引文")
            checked_page=True
        refs.append(dict(link,source=cache[file],targets=targets,checked_literal_line=checked,
                         checked_pdf_text=checked_page))
    audit["links"]=refs


def csv_bytes(records):
    buf=io.StringIO(newline="")
    keys=list(dict.fromkeys(k for m in records for k in m))
    writer=csv.DictWriter(buf,fieldnames=keys)
    writer.writeheader()
    writer.writerows(records)
    return buf.getvalue().encode("utf-8-sig")


def describe(cfg,audit):
    if "svg" in cfg:
        raw,after,records=patch(cfg,audit)
        sources(cfg,after,audit)
        return dict(svg=cfg["svg"],original_sha256=digest(raw),protected=list(audit["protected"]),
                    added_ids=audit["added_ids"],changes=len(audit["changes"]),mapping_sample=records[:6])
    result=[]
    for d in panels(cfg,audit):
        ms=d["marks"]
        byseries=[dict(name=s["name"],count=len(s["marks"]),segments=len(s["segments"])) for s in d["series"]]
        src=audit["sources"][d["source"]-1]
        result.append(dict(panel=d["id"],kind=d["kind"],columns=src["columns"],selected=len(src["selected"]),
                           x_count=len(d["xs"]),x_first=d["xs"][:20],series=byseries[:20],marks=len(ms),
                           gaps=len(d["gaps"]),gap_sample=d["gaps"][:6],
                           extrema=[{k:m[k] for k in ("id","series","x","cell","raw","value")}
                                    for m in [min(ms,key=lambda z:z["value"]),max(ms,key=lambda z:z["value"])]]))
    return result


def summary(a,out):
    result=dict(audit=str(out(".audit.json")),status=a["status"],warnings=a["warnings"][:12],
                warnings_total=len(a["warnings"]),renderer=a.get("renderer"),mapped=a["mapped_records"],
                gaps=len(a["gaps"]),geometry=a.get("geometry"),files=list(a["files"]))
    if "png" in a:
        result.update(pixels=a["png"]["pixels"],pdf_rendered=a.get("pdf",{}).get("rendered",False))
        result.update(dpi=a["png"].get("dpi"),pdf_mm=a.get("pdf",{}).get("size_mm"),
                      svg_text=a["svg"]["text"],svg_images=a["svg"]["images"])
        samples={}
        for fmt in ("png","pdf"):
            sampled=a.get(fmt,{}).get("color_samples")
            if sampled:
                samples[fmt]={k:sampled[k] for k in ("matched","unconfirmed","skipped")}
        if samples:
            result["color_samples"]=samples
    if "visual_change" in a:
        result["visual_change"]=a["visual_change"]
    return result


def preview(dest,cfg,audit,proof):
    from exports import proof_pages
    require(audit["status"]!="partial","缺少 PNG 或 PDF，不能执行完整预览")
    info=proof_pages(dest,cfg,audit,proof)
    write_json(proof/"proof.json",info)
    return dict(directory=str(proof),previews=info["previews"],warnings=info["warnings"])


def generate(spec,prefix,svg_only=False,proof=None):
    cfg,protected=resolve(spec)
    audit=setup(cfg)
    prefix=prefix.absolute()
    prefix.parent.mkdir(parents=True,exist_ok=True)
    dest=outfile(prefix)
    require(not any(dest(k).resolve() in protected or dest(k).is_symlink() for k in EXTS),
            "输入输出冲突，请换前缀")
    exts=list(EXTS)
    if svg_only:
        require("svg" in cfg,"--svg-only 仅用于保源编辑的部分交付")
        exts=[k for k in exts if k not in (".png",".pdf")]
        require(not dest(".png").exists() and not dest(".pdf").exists(),"部分输出请换新前缀，防止混用旧导出")
    with tempfile.TemporaryDirectory(dir=prefix.parent) as work:
        out=outfile(Path(work)/"draft")
        write_json(out(".spec.json"),cfg)
        if "svg" in cfg:
            raw,after,marks=patch(cfg,audit)
            if svg_only:
                out(".svg").write_bytes(after)
                audit["warnings"].append("仅保存源图、映射和修改记录，未渲染 PNG、PDF")
            else:
                export_svg(raw,after,cfg,out,audit)
        else:
            from draw import plot
            from geometry import verify_svg
            models=panels(cfg,audit)
            marks=plot(cfg,models,out,audit)
            audit["geometry"]=verify_svg(out(".svg").read_bytes(),models,audit)
        sources(cfg,out(".svg").read_bytes(),audit)
        out(".map.csv").write_bytes(csv_bytes(marks))
        if not svg_only:
            inspect_files(out,audit,cfg,marks if "svg" not in cfg else None)
        audit["mapped_records"]=len(marks)
        audit["files"]={dest(k).name:digest(out(k).read_bytes()) for k in exts if k!=".audit.json"}
        audit["warnings"]=list(dict.fromkeys(audit["warnings"]))
        audit["status"]="partial" if svg_only else ("needs_review" if audit["warnings"] else "rendered")
        write_json(out(".audit.json"),audit)
        # Commit the manifest last. A stale or interrupted delivery fails replay.
        for k in exts:
            os.replace(out(k),dest(k))
    report=summary(audit,dest)
    if proof:
        report["proof"]=preview(dest,cfg,audit,proof)
    return report


def replay(prefix,case_id=None,proof=None):
    out=outfile(prefix)
    prior=config(out(".audit.json"))
    require(prior["versions"]["chart"]==VERSION, "绘图工具版本不一致，请按原版本重跑")
    if case_id is not None:
        require(prior.get("case_id")==case_id and type(prior["case_id"])==type(case_id),"图稿与案例标识不一致")
    cfg=config(out(".spec.json"))
    audit=setup(cfg)
    audit["status"]=prior["status"]
    require(audit["case_id"]==prior.get("case_id"),"配置与记录的案例标识不一致")
    require(digest(out(".spec.json").read_bytes())==prior["files"][out(".spec.json").name],"配置发生变化")
    svg=out(".svg").read_bytes()
    if "svg" in cfg:
        _,after,marks=patch(cfg,audit)
        require(svg==after,"保源编辑与原件和修改记录重放结果不一致")
        for key in ("protected","retained_ids","added_ids","changes","unchanged_bytes"):
            require(prior[key]==audit[key],f"{key} 记录与原件重放不一致")
    else:
        from draw import colorize
        from geometry import verify_svg
        models=panels(cfg,audit)
        for d in models:
            colorize(d)
        audit["panels"]=prior["panels"]
        audit["geometry"]=verify_svg(svg,models,audit)
        require(audit["geometry"]==prior["geometry"],"几何记录改变")
        marks=[m for d in models for m in d["marks"]]
    sources(cfg,svg,audit)
    require(audit["sources"]==prior["sources"],"来源版本、表头或选行发生变化")
    require(audit.get("links")==prior.get("links"),"额外证据不一致")
    require(audit["gaps"]==prior["gaps"],"缺位归属改变")
    require(len(marks)==prior["mapped_records"] and out(".map.csv").read_bytes()==csv_bytes(marks),
            "实际映射与逐条重建的原表字段/对象不一致")
    exts=[k for k in EXTS if k!=".audit.json"]
    if prior["status"]=="partial":
        exts=[k for k in exts if k not in (".png",".pdf")]
    else:
        inspect_files(out,audit,cfg,marks if "svg" not in cfg else None)
    expected={out(k).name:digest(out(k).read_bytes()) for k in exts}
    require(expected==prior["files"],"文件与导出记录不一致 "+str([k for k,v in expected.items() if prior["files"].get(k)!=v]))
    report=summary(prior,out)
    report["replayed"]=True
    report["pdf_rendered"]=audit.get("pdf",{}).get("rendered",False)
    report["inspection_warnings"]=audit["warnings"][:12]
    if proof:
        report["proof"]=preview(out,cfg,audit,proof)
    return report,[out(k) for k in exts+[".audit.json"]]


def trace(args):
    out=outfile(args.trace)
    audit=config(out(".audit.json"))
    def emit(record):
        sid=record.get("source") or record.get("svg_source")
        if sid:
            source=audit["sources"][int(sid)-1]
            record["origin"]={k:source[k] for k in ("file","sheet","pointer","sha256") if source.get(k)}
        print(json.dumps({k:v for k,v in record.items() if v!=""},ensure_ascii=False))
    matches=0
    with out(".map.csv").open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            if args.id and args.id not in [v for k,v in row.items() if k=="id" or k.endswith("_id")]:
                continue
            if args.row is not None and str(args.row)!=row.get("row"):
                continue
            if args.source and str(args.source) not in (row.get("source"),row.get("svg_source")):
                continue
            matches+=1
            emit(row)
    for item in audit.get("gaps",[]):
        if args.id and item.get("gap_id")!=args.id:
            continue
        if args.source and item.get("source")!=args.source:
            continue
        if args.row is not None and item.get("row")!=args.row:
            continue
        matches+=1
        emit(dict(item,action="gap"))
    if args.id and args.row is None:
        for item in audit.get("links",[]):
            if args.id in item["targets"] and (not args.source or item["source"]==args.source):
                matches+=1
                emit(dict(item,action="evidence"))
    require(matches,"未在映射、缺位或 links 中命中，请核查源行、ID 与 changes")


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("spec",type=Path,nargs="?",help="JSON 配置，相对路径从配置所在目录算起")
    parser.add_argument("prefix",type=Path,nargs="?",default=Path("/app/work/figure"),help="输出前缀，不含扩展名")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--plan",action="store_true",help="仅查看选行、次序、缺位与极值或拟改动")
    mode.add_argument("--inspect",type=Path,metavar="SVG",help="列出已有 SVG 的元素")
    mode.add_argument("--verify",type=Path,metavar="PREFIX",help="从原件与已导出文件重放核对，不覆盖")
    mode.add_argument("--trace",type=Path,metavar="PREFIX",help="查 map，配合 --row、--id 或 --source")
    mode.add_argument("--svg-only",action="store_true",help="渲染受阻时仅保留已改 SVG、映射和修改记录")
    parser.add_argument("--labels",action="store_true",help="--inspect 时仅列出文字")
    parser.add_argument("--proof",type=Path,metavar="DIR",help="生成或 --verify 时另存独立 SVG/PDF 渲染预览到空目录")
    parser.add_argument("--row",type=int)
    parser.add_argument("--source",type=int)
    parser.add_argument("--id")
    args=parser.parse_args()
    require(not args.proof or args.verify or (args.spec and not any((args.plan,args.trace,args.inspect,args.svg_only))),
            "--proof 与正常生成或 --verify 一起用")
    if args.inspect:
        for n in nodes(args.inspect.read_bytes()):
            if args.labels and n["tag"] not in ("text","tspan","title","desc"):
                continue
            if args.id and n["attrs"].get("id")!=args.id:
                continue
            print(json.dumps({k:n[k] for k in ("index","tag","attrs","text","ancestors","transforms")},ensure_ascii=False))
        return
    if args.verify:
        print(dump(replay(args.verify,proof=args.proof)[0]))
        return
    if args.trace:
        trace(args)
        return
    if not args.spec:
        parser.error("请提供 spec.json 或 --inspect / --verify / --trace")
    if args.plan:
        cfg,_=resolve(args.spec)
        print(dump(describe(cfg,setup(cfg))))
    else:
        print(dump(generate(args.spec,args.prefix,args.svg_only,args.proof)))


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except Exception as exc:
        sys.exit(f"chart.py {type(exc).__name__} {exc}")
