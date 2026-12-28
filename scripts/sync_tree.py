"""Accept a bounded structural edit to our own FreeMind file. Preserve original claims and provenance."""
from collections import Counter
import re
from xml.etree import ElementTree as ET
from paperio import require, load, source, save_text, encode
from manuscript import fetch
from graph import compile_map, reopen
from exports import tree_xml, mm_id, tree_text
from bundle import delta


def read_tree(raw):
    require(len(raw)<=12_000_000,"树文件过大，请按来源人工更新 JSON")
    text=raw.decode("utf-8-sig")
    require(not re.search(r"<!\s*(?:DOCTYPE|ENTITY)",text,re.I),"不读取带外部声明的 XML")
    try:
        root=ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("树文件 XML 解析失败 "+str(exc)) from exc
    require(root.tag=="map" and len(root.findall("node"))==1,"需要单根 .mm")
    require(not any(n.tag in ("richcontent","script","hook") for n in root.iter()),
            "出现富文本、脚本或扩展节点。本入口只转移简单标题与层级，请人工核对")
    rows=list(root.iter("node"))
    by_id={n.get("ID"):n for n in rows}
    require(len(by_id)==len(rows) and None not in by_id,".mm 节点 ID 缺失或重复")
    parent={child.get("ID"):p.get("ID") if p.tag=="node" else None for p in [root]+rows for child in p.findall("node")}
    require(set(parent)==set(by_id),"出现无法识别的层级结构")
    links=Counter()
    meta={}
    for code,n in by_id.items():
        require(n.get("TEXT","").strip(), "节点缺少纯文字标题 "+code)
        meta[code]=Counter((e.get("NAME"),e.get("VALUE")) for e in n.findall("attribute"))
        for e in n.findall("arrowlink"):
            links[(code,e.get("DESTINATION"),e.get("STARTARROW","None"),e.get("ENDARROW","Default"))]+=1
    return by_id,parent,links,meta


def reconcile(plan,doc,raw):
    orig,_,oldlinks,oldattrs=read_tree(tree_xml(doc).encode("utf-8"))
    all_nodes,parent,links,attrs=read_tree(raw)
    require(set(orig)==set(all_nodes),"节点集合或 ID 变化。新增和删除须先在源稿明确出处，并复核受影响的边")
    require(links==oldlinks,"跨支箭头发生变化。请先在 links 中重核方向、理由和出处")
    require(attrs==oldattrs,"节点属性或证据有变化。请在 JSON 源稿核实更新，不自动覆盖")
    by_id={mm_id(n["id"]):n for n in doc["nodes"]}
    compact={n["id"]:n for n in plan["nodes"]}
    out=[]
    for code,node in all_nodes.items():
        row=by_id[code]
        updated=compact[row["id"]].copy()
        updated["parent"]=None if parent[code] is None else by_id[parent[code]]["id"]
        prefix=tree_text(row)[:-len(row["label"])]
        value=node.get("TEXT")
        if value!=tree_text(row):
            # Accept an unchanged metadata prefix or an entirely new plain title.
            if value.startswith(prefix):
                value=value[len(prefix):].strip()
            else:
                require(" · " not in value,"请保留编号与类型前缀，或只写新的纯标题 "+row["id"])
            require(value.strip(),"标题为空")
            updated["label"]=value.strip()
        out.append(updated)
    plan["nodes"]=out
    return plan


def sync(args,inp,work):
    require(re.fullmatch(r"[\w.-]+\.json",args.name),"--name 用工作目录下新的 JSON 文件名")
    path=work.parent/args.name
    require(not path.exists() and not path.is_symlink(),"已有同名源稿，换用 --name")
    idx=fetch(inp,work)
    prior=load(args.previous)
    doc,_=compile_map(prior,idx)
    require(encode(prior)==encode(doc), "请使用未编辑的同版导出 map.json 作为对照")
    candidate=reconcile(reopen(prior,idx),prior,source(args.edited).read_bytes())
    result,report=compile_map(candidate,idx)
    edits=delta(prior,result)
    save_text(path,encode(candidate,True)+"\n",replace=False)
    print("生成工作副本",path,"；未修改前版或已交付结果")
    print("结构差异",encode(edits)[:1800])
    for issue in report["review"][:5]:
        print("复核",issue)
    print("请回查改名、迁移后的条件与关系，更新 changes 和状态。复核后运行 map 新稿路径 --previous 前版路径。")
