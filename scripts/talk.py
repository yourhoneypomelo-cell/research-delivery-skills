#!/usr/bin/env python3
"""Inspect, rehearse and build an evidence-linked talk using real Office inputs."""
import argparse
import datetime
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
from package import Package
from shapes import inspect
from paperio import digest, require, separated, folder, save_text, unique, invalid, relative
from story import Story, clock
from compose import assemble
from proof import export, crop_pdf, fonts
from manuscript import inventory

VERSION = "3.0"


def dump(obj, compact=False):
    return json.dumps(obj,ensure_ascii=False,indent=None if compact else 2,allow_nan=False)+"\n"


def read(plan):
    return json.loads(plan.read_text(encoding="utf-8-sig"),object_pairs_hook=unique,parse_constant=invalid)


def publish(staged, root, dest, files):
    folder(dest,True)
    for name in files:
        source = relative(staged,name)
        path = dest/name
        if path.exists():
            relative(dest,name)
        with tempfile.NamedTemporaryFile(dir=dest,delete=False) as tmp:
            hold = Path(tmp.name)
            with source.open("rb") as fh:
                shutil.copyfileobj(fh,tmp)
        try:
            require(digest(hold)==digest(source),"copy failed "+name)
            hold.replace(path)
            require(digest(path)==digest(source),"publish failed "+name)
        finally:
            if hold.exists():
                hold.unlink()


def build(args):
    plan,inp,work,out = args.plan,args.input.resolve(),args.work.resolve(),args.out.resolve()
    separated(inp,work,out)
    cfg = read(plan)
    story = Story(cfg,inp,work)
    names = {"deck":"talk.pptx","pdf":"talk.pdf","map":"evidence.json","script":"speaker.md",
             "audit":"review.json","prefix":"slide",**cfg.get("files",{})}
    for k,name in names.items():
        require(isinstance(name,str) and name.casefold() not in ("","..",".","result.json","_plan.json") and Path(name).name==name
                and not re.search(r'[\\/:*?"<>|]',name),"simple file names only")
    require(names["deck"].lower().endswith(".pptx") and names["pdf"].lower().endswith(".pdf"),
            "deck and pdf extensions must match")
    require(len({n.casefold() for n in names.values()})==len(names),"duplicate output names")
    previews={names["prefix"].casefold()+"-"+str(n).zfill(3)+".png" for n in range(1,len(story.pages)+1)}
    previews.add(names["prefix"].casefold()+"-overview.png")
    require(not previews.intersection(n.casefold() for n in names.values()),"output name conflicts with preview")
    folder(work,True)
    runs = folder(work/"versions",True)
    dest = Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime("%Y%m%d-%H%M%S-"),dir=runs))
    deck = dest/names["deck"]
    native = assemble(story,deck)
    require(inventory(inp)[0]==story.files,"input version changed during build")
    aliases = {"deck":deck.name,"map":names["map"],"script":names["script"],"audit":names["audit"]}
    report = dict(case_id=story.case,version=VERSION,build=dest.name,status="partial",plan_sha256=digest(plan),
                  input_sha256=story.files,deck_sha256=digest(deck),**native,
                  brief={k:cfg[k] for k in ("audience","goal","strategy","count","template","starter","omit",
                         "changes","exclusions","constraints") if k in cfg},timing=story.timing,
                  pages=story.pages,alerts=story.alerts,gaps=story.gaps,files=aliases,render={"status":"not_attempted"},
                  limits="Mechanical checks. Inspect originals, preserved/deleted content, PDF, symbols, pacing and playback separately.")
    known = {v for row in story.pages for obj in row["shapes"] for v in obj.get("font",[])}
    report["declared_run_fonts"] = sorted(known)
    if native["external_relationships"]:
        story.alerts.append("External relationships present. Check links and offline availability.")
    save_text(dest/names["script"],story.handout())
    save_text(dest/"_plan.json",dump(cfg))
    # Checkpoints are built from the verified deck. Rendering never gates recovery of editable work.
    def commit(extra):
        mapped = [{k:v for k,v in row.items() if k not in ("shapes","notes_before","speaker_notes","changes")}
                  for row in story.pages]
        for item,row in zip(mapped,story.pages):
            item["objects"] = [{k:v for k,v in shape.items() if k in
                ("id","name","text","table","chart","image","group_text","sha256")} for shape in row["shapes"]]
        save_text(dest/names["map"],dump(dict(case_id=story.case,brief=report["brief"],timing=story.timing,
                                              pages=mapped,alerts=story.alerts,gaps=story.gaps)))
        save_text(dest/names["audit"],dump(report))
        use = [deck.name,names["map"],names["script"],names["audit"]]+extra
        publish(dest,work,out,use)
        latest = dict(report)
        latest["artifacts"] = {key:digest(out/key) for key in use}
        save_text(work/"talk-latest.json",dump(latest))
    prior = work/"talk-latest.json"
    old = read(prior) if prior.is_file() else None
    if old:
        require(old["case_id"]==story.case,"use a separate workspace for a different case")
        report["previous_build"] = old["build"]
        obsolete = [x for x in old.get("artifacts",{}) if (out/x).exists()]
        for name in obsolete:
            require(digest(relative(out,name))==old["artifacts"][name],
                    "existing output edited separately, use a clean out: "+name)
    for name in list(aliases.values())+[names["pdf"]]:
        require(not (out/name).exists() or (old and name in old["artifacts"]),
                "existing file not tracked, use a clean out: "+name)
    commit([])
    if old:
        for key in obsolete:
            if key not in aliases.values():
                # Only our own exact previous artifacts are retired. Each version is retained under work.
                prior_copy = runs/old["build"]/key
                require(prior_copy.is_file() and digest(prior_copy)==old["artifacts"][key],"prior backup unavailable")
                if digest(out/key)==old["artifacts"][key]:
                    (out/key).unlink()
    report["font_check"] = fonts(known)
    render = export(deck,dest/names["pdf"],story.pages,names["prefix"],args.timeout,args.engine)
    report["render"] = render
    extras = []
    if "pdf" in render:
        aliases["pdf"] = render["pdf"]
        extras.append(render["pdf"])
    if render["status"]=="rendered":
        report["status"] = "partial" if story.gaps else "review_required"
        aliases["png"] = render["png"]
        extras.extend(render["png"])
        if "overview" in render:
            aliases["overview"] = render["overview"]
            extras.append(render["overview"])
    for key in extras:
        require(not (out/key).exists(),"untracked file collision "+key)
    commit(extras)
    return dict(out=str(out),build=dest.name,status=report["status"],files=aliases,
                timing=story.timing,readback=report["readback"],render=render["status"],
                reason=render.get("reason"),alerts=story.alerts,gaps=story.gaps,
                check={r["page"]:r["warnings"] for r in story.pages if r["warnings"]},
                next_step="Inspect previews and evidence. Save result.json under the actual contract.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True,dest="cmd")
    see = sub.add_parser("inspect")
    see.add_argument("deck",type=Path,nargs="+")
    see.add_argument("--full",action="store_true")
    scan = sub.add_parser("view")
    scan.add_argument("pdf",type=Path)
    scan.add_argument("page",type=int)
    scan.add_argument("png",type=Path)
    scan.add_argument("--crop",type=float,nargs=4,default=[0,0,1,1])
    scan.add_argument("--dpi",type=int,default=135)
    sub.add_parser("clock").add_argument("plan",type=Path)
    make = sub.add_parser("build")
    make.add_argument("plan",type=Path)
    make.add_argument("--engine",choices=("office","powerpoint","skip"),default="office")
    make.add_argument("--timeout",type=int,default=85)
    for k,v in (("input","/input"),("work","/app/work"),("out","/app/output")):
        make.add_argument("--"+k,type=Path,default=Path(v))
    args = parser.parse_args()
    if args.cmd=="inspect":
        for p in args.deck:
            data = inspect(Package(p),args.full)
            print(dump({str(p):data},not args.full))
        return
    if args.cmd=="view":
        raw,blocks = crop_pdf(args.pdf,args.page,args.crop,args.dpi)
        require(args.png.suffix.lower()==".png" and args.png.resolve()!=args.pdf.resolve(),"need a separate PNG path")
        args.png.write_bytes(raw)
        print(dump(dict(image=str(args.png),physical_page=args.page,normalized_blocks=blocks)))
    elif args.cmd=="clock":
        total,pages = clock(read(args.plan))
        print(dump(dict(timing=total,pages=pages)))
    else:
        require(args.timeout>0,"positive timeout needed")
        print(dump(build(args)))


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except Exception as exc:
        print(dump(dict(status="failed",error=type(exc).__name__,reason=str(exc))),file=sys.stderr)
        sys.exit(2)
