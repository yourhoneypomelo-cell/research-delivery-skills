"""Apply reviewed, non-overlapping edits to exact source spans. Does not rewrite prose."""
from pathlib import Path
import argparse
from collections import Counter
import csv
import json
import re
import sys
sys.dont_write_bytecode=True
from paperio import source,folder,load,get,save_text,encode,require,digest

# Require an explicit comparison of the affected clause whenever a protected signal changes.
NUMBER=r"(?:[+\-−±~≈<>≤≥]=?\s*)?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][−+\-]?\d+)?"
UNITS=r"(?:%|％|‰|[kMGT]?Hz|[kmµμnu]?m(?:[²³]|ol)?|[µμmunk]?g|mL|[µμ]L|L|[mkM]?Pa|nM|[µμ]M|°C|℃|[kM]?W|[munµμ]?s|min|h|days?|年|天|小时|分钟|秒|人|例|次|倍|组)"
TESTS={
 "numbers": re.compile(NUMBER),
 "measurements":re.compile(NUMBER+r"\s*"+UNITS+r"(?![a-zA-Z])"),
 "refs":re.compile(r"\\(?:cite\w*|ref|eqref|label)\{[^}]+\}|\[[\d,\s–;:\-]+\]|(?:Fig(?:ure)?s?\.?|Tables?|Eq\.?|图|表|式)\s*[\(（]?[A-Za-z]?\d+[A-Za-z]?",re.I),
 "formula":re.compile(r"\$[^$\n]+\$|\\\(.+?\\\)|(?:https?://|10\.\d{4,9}/)[^ \t\n，。；]+"),
 "certainty":re.compile(r"\b(?:might|may|could|can|likely|only|all|some|none|at most|at least|neither|not|never|no|without|suggests?|proves?|associated|cause[sd]?|significantly|significant|if|unless)\b|不显著|无显著|不一定|不支持|无法|不能|未能|并非|不|仅|只限|可能|或许|相关|导致|因果|显著|部分|全部|至少|至多|所有|假如|若",re.I)
}


def changed(before,after,locked):
    out={}
    for name,rx in TESTS.items():
        a=rx.findall(before)
        b=rx.findall(after)
        if a!=b:
            out[name]={"before":a,"after":b}
    if locked:
        a=[(x,before.count(x))for x in locked]
        b=[(x,after.count(x))for x in locked]
        if a!=b:out["locked"]={"before":a,"after":b}
    return out


def nonempty(x,key):
    v=x.get(key)
    require(type(v)is str and v.strip(),"缺少 "+key)
    return v


def apply_text(text,plan):
    edits=plan.get("edits")
    require(type(edits)is list,"edits 为数组。若全文无需改动，留空并注明审核依据")
    locked=plan.get("protect",[])
    require(type(locked)is list and all(isinstance(t,str)and t and t in text for t in locked),"保护词未在原文中找到")
    rows=[];ids=set()
    for n,item in enumerate(edits,1):
        label=nonempty(item,"id")
        require(label not in ids,"重复标识 "+label)
        ids.add(label)
        before=nonempty(item,"before")
        after=nonempty(item,"after")
        why=nonempty(item,"why");kind=nonempty(item,"kind")
        matches=[m.start()for m in re.finditer("(?="+re.escape(before)+")",text)]
        require(matches,"原稿中未发现完整 before "+label)
        idx=item.get("occurrence",1 if len(matches)==1 else None)
        require(type(idx)is int and 1<=idx<=len(matches),f"{label} 在原文出现 {len(matches)} 次，需用 occurrence 明确第几次")
        lo=matches[idx-1];hi=lo+len(before)
        diff=changed(before,after,locked)
        check=item.get("review","")
        require(type(check)is str,"review 必须是说明文本")
        if "locked"in diff:
            raise ValueError(label+" 明确保护的原词数量发生变化，请撤回该处或按授权调整计划")
        rows.append(dict(id=label,action="keep" if before==after else "edit",kind=kind,
            line=1+text.count("\n",0,lo),start=lo,end=hi,before=before,after=after,why=why,signals=diff,
            needs_review=bool(diff and not check.strip()),review=check))
    segments=[];cursor=0;pos=0
    rows.sort(key=lambda z:z["start"])
    for x in rows:
        require(x["start"]>=cursor,"修改位置重叠 "+x["id"])
        prefix=text[cursor:x['start']]
        pos+=len(prefix)
        x['new_start']=pos
        pos+=len(x["after"])
        x['new_end']=pos
        segments.extend([prefix,x["after"]])
        cursor=x["end"]
    segments.append(text[cursor:])
    result="".join(segments)
    restored=result
    for x in reversed(rows):
        l=x['new_start'];r=x['new_end']
        require(restored[l:r]==x['after'],"成稿错位 "+x["id"])
        restored=restored[:l]+x['before']+restored[r:]
    require(restored==text,"逆向回放无法还原原文")
    global_diff=changed(text,result,locked)
    require("locked"not in global_diff,"跨边界修改了受保护原词")
    # Compare paragraph edges as well as edited spans, e.g. negation immediately before a replacement.
    boundary=[k for k in global_diff if not any(k in x["signals"]for x in rows)]
    missing=[x["id"]for x in rows if x['needs_review']]
    audit={"edits":rows,"unreviewed":missing,"whole_text_signals":global_diff,
           "boundary_check":boundary,"reversible":True,"protected":locked,
           "terms":plan.get("terms",[]),"limitations":plan.get("limitations",[])}
    return result,audit


def main():
    p=argparse.ArgumentParser(description="按原文坐标复原完整润色稿，同时标出数值、单位、引文或限定词变化")
    p.add_argument("source",type=Path)
    p.add_argument("plan",type=Path)
    p.add_argument("destination",type=Path)
    p.add_argument("--pointer",help="如原文储存在 JSON 字符串字段，指定它的 JSON Pointer")
    a=p.parse_args()
    require(a.source.resolve()!=a.plan.resolve(),"计划与原稿须分开")
    h=digest(a.source)
    if a.pointer is not None:
        text=get(load(a.source),a.pointer)
    else:text=source(a.source).read_bytes().decode("utf-8-sig")
    require(type(text)is str and text.strip()and chr(0)not in text,"只处理普通文本或 JSON 文字段")
    draft,record=apply_text(text,load(a.plan))
    require(h==digest(a.source),"源文件已更改")
    root=folder(a.destination,True)
    paths=[root/"revised.txt",root/"changes.json"]
    require(all(not f.exists()and not f.is_symlink()for f in paths),"请使用新的工作目录")
    record.update(source_name=a.source.name,source_pointer=a.pointer,source_sha256=h)
    save_text(paths[0],draft,replace=False)
    save_text(paths[1],encode(record,True)+"\n",replace=False)
    require(paths[0].read_bytes()==draft.encode("utf8") and load(paths[1])==record,"成品回读异常")
    print("全文已按原文顺序重建。修改与保留数量",dict(Counter(x["action"] for x in record["edits"])))
    print("待核条目",record["unreviewed"],"跨边界变化信号",record['boundary_check'])
    if record["unreviewed"] or record['boundary_check']:print("草稿含未核信号。先回到上下文复核，未处理前不要作为成稿。")
    print("核对数字与对象的对应、限定强弱、术语、因果关系和语义。脚本无法判断是否同义。")


if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,TypeError,AttributeError,IndexError,OSError)as exc:sys.exit("未完成　"+str(exc))
