"""Cross-link authored notes to real indexed spans and produce two reusable views."""
import argparse
from pathlib import Path
import re
import sys
sys.dont_write_bytecode=True
from manuscript import fetch
from paperio import load, require, encode, folder, save_text, separated


def value(n, key):
    s=n.get(key)
    require(type(s)is str and s.strip(),f"缺少 {key}")
    return s


def notes(request,index):
    title=value(request,"title")
    data=request.get("notes")
    require(type(data)is list and data, "请先写有原文支撑的笔记")
    items=[]
    ordered={}
    seen=set()
    for draft in data:
        key=value(draft,"id")
        require(key not in seen,"重复编号 "+key)
        seen.add(key)
        section=value(draft,"section")
        kind=value(draft,"kind")
        claim=value(draft,"claim")
        places=draft.get("anchors")
        require(type(places)is list and places,key+" 缺少出处，无法核实的内容放 gaps")
        checked=[]
        for p in places:
            num=p.get("n")
            quote=value(p,"q")
            require(type(num)is int and 1<=num<=len(index["rows"]),key+" 段号无效")
            raw=index["rows"][num-1]
            require(raw["id"]==num and quote in raw["text"],key+" 在该段找不到短引 "+str(num))
            require(raw["file"]!="task.md",key+" 任务说明不能作为文献证据")
            checked.append(dict(n=num,file=raw["file"],location=raw["loc"],quote=quote))
        entry={**draft,"anchors":checked}
        items.append(entry)
        ordered.setdefault(section,[]).append(entry)
    gaps=request.get("gaps",[])
    require(type(gaps)is list and all(type(g)is str and g.strip()for g in gaps),"gaps 应为待核说明列表")
    md=["# "+title,""]
    for section,bucket in ordered.items():
        md.extend(["## "+section,""])
        for note in bucket:
            md.append("- **"+note["id"]+" · "+note["kind"]+"**　"+note["claim"])
            for k,lab in (("conditions","条件"),("limits","边界"),("interpretation","读者推断")):
                if note.get(k):md.append("  - "+lab+"　"+str(note[k]))
            for a in note['anchors']:
                md.append(f"  - {a['file']} {a['location']}「{a['quote']}」")
        md.append("")
    if gaps:md+=["## 尚待核实",""]+["- "+x for x in gaps]
    return {"title":title,"notes":items,"gaps":gaps},"\n".join(md)+"\n"


def main():
    p=argparse.ArgumentParser(description="从已读原文和人工提炼的要点生成出处可核对的 JSON 与 Markdown")
    p.add_argument("plan",type=Path)
    p.add_argument("destination",type=Path)
    p.add_argument("--input",default=Path('/input'),type=Path)
    p.add_argument("--work",default=Path('/app/work'),type=Path)
    a=p.parse_args()
    separated(a.input,a.work/"evidence",a.destination)
    idx=fetch(a.input,a.work/'evidence')
    j,md=notes(load(a.plan),idx)
    dest=folder(a.destination,True)
    paths=[dest/'notes.json',dest/'notes.md']
    require(all(not f.exists()and not f.is_symlink()for f in paths),"请使用新目标，保留旧版本")
    save_text(paths[0],encode(j,True)+"\n",replace=False)
    save_text(paths[1],md,replace=False)
    require(load(paths[0])==j and paths[1].read_text(encoding="utf8")==md,"回读不一致")
    print(len(j["notes"]),"条笔记",len(set(x["section"]for x in j["notes"])),"个原文章节",
          sum(len(x["anchors"])for x in j["notes"]),"处短引",len(j['gaps']),"个待核项")
    print("核对通过仅指短引和位置。仍需检查笔记概括、数字、条件及要求的章节覆盖。")


if __name__=="__main__":
    try:main()
    except (ValueError,OSError,TypeError,KeyError,IndexError,AttributeError) as e:sys.exit("未完成　"+str(e))
