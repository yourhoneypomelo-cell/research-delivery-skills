"""Build one immutable text snapshot and a separately editable reading order."""
from manuscript import inventory, extract, task_summary
from paperio import load, encode, source, case_id, require, digest, save_text, folder, clip
from structure import organize, write_map


def build(inp, work, options):
    case = load(inp/"case.json")
    key = case_id(case)
    manifest, skipped = inventory(inp,options.only)
    require("case.json" in manifest,"找不到 case.json")
    folder(work,True)
    rows,status = [],[]
    options.columns = [(name,int(a),int(b)) for name,a,b in options.columns]
    for name,a,b in options.columns:
        require(name in manifest and a>=1 and b>=a and name.lower().endswith(".pdf"),"--columns 需填写相对 PDF 路径、起止物理页")
    settings = dict(columns=options.columns,ocr=options.ocr,lang=options.lang,only=options.only)
    files = list(manifest) if options.only else sorted(manifest,key=lambda s:(s in {"case.json","task.md"},s))
    for rel in files:
        start = len(rows)+1
        warn = []
        try:
            for loc,txt,hint in extract(inp/rel,rel,warn,options):
                rows.append(dict(id=len(rows)+1,file=rel,loc=loc,heading=hint,text=txt))
        except Exception as exc:
            warn.append("提取未完成 "+type(exc).__name__+" "+str(exc)[:150]+"。检查损坏、加密、权限和工具支持")
        count = len(rows)-start+1
        if not count and rel!="case.json":
            warn.append("无可索引文字，核实原件")
        status.append(dict(file=rel,first=start if count else None,last=len(rows) if count else None,
                           count=count,warnings=list(dict.fromkeys(warn))))
    require(inventory(inp,options.only)==(manifest,skipped),"提取时材料变化，重新 start")
    idx = dict(case_id=key,files=manifest,skipped=skipped,settings=settings,status=status,rows=rows)
    text = encode(idx)
    old = work/"index.json"
    if old.exists() and source(old).read_text(encoding="utf8")!=text:
        print("索引变化。重核布局、编号和所有旧引文，勿复用旧稿中的裸段号。")
    save_text(old,text)
    save_text(work/"index.sha256",digest(old)+"\n")
    summary = []
    for e in status:
        span = f"[{e['first']}–{e['last']}]" if e["count"] else ("[见契约]" if e["file"]=="case.json" else "[无文本]")
        summary.append(span+" "+e["file"]+(" / "+"；".join(e["warnings"]) if e["warnings"] else ""))
    task = ""
    if "task.md" in manifest:
        try:
            task = source(inp/"task.md").read_text(encoding="utf-8-sig")
        except UnicodeError:
            task = "task.md 编码异常，单独打开"
    if not task.strip():
        task = "未读到根目录 task.md，核实任务范围和约束"
    contract = encode(case.get("output_contract"),True)
    parts = [("案例",encode(key)),("交付约定",contract),("任务原文",task),
             ("输入范围","\n".join(summary+skipped)),("案例概览，长值或数组须看原件",task_summary(case))]
    save_text(work/"brief.txt","\n\n".join("【"+k+"】\n"+v for k,v in parts)+"\n")
    print("\n".join("【"+k+"】\n"+clip(v,n) for (k,v),n in zip(parts,[120,2700,2300,1600,800])))
    mapping = write_map(organize(idx,work.parent),work)
    print("【候选章节、图表和限定语，需核原件】")
    print(clip(mapping,2600))
    print(f"{work} 下 brief.txt 看契约，outline.txt 查结构，route.txt 找各节线索，passages.txt 逐行读。共 {len(rows)} 段。")
    print("先读材料。写工作区 plan.json，make 预览，save 按 result 字段交付。")


def fetch(inp,work):
    stamp = digest(work/"index.json")
    require(stamp==source(work/"index.sha256").read_text(encoding="ascii").strip(),"索引不一致，重新 start 并重核引用")
    idx = load(work/"index.json")
    require((idx["files"],idx["skipped"])==inventory(inp,idx["settings"].get("only")),"输入集合、内容或版本变化，重建索引并重核旧引用")
    require(case_id(load(inp/"case.json"))==idx["case_id"],"索引不属于当前案例")
    idx["stamp"] = stamp
    return organize(idx,work.parent)
