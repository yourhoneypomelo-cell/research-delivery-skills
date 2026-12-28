"""Select an unambiguous table cell from indexed CSV/TSV or a simple Markdown pipe table."""
import csv
import re
import unicodedata as ud
from collections import defaultdict
from paperio import require


def record(row,mode):
    s = row["text"]
    at = row["file"]+" "+row["loc"]
    require("字符" not in row["loc"],at+" 超长或跨段，改用原件行列定位")
    if mode in (".csv",".tsv"):
        require(re.fullmatch(r"L\d+ 记录\d+",row["loc"]),at+" 非单行记录，请回原表核对并用手工定位")
        try:
            values=next(csv.reader([s],delimiter="," if mode==".csv" else "\t",strict=True))
        except csv.Error as exc:
            raise ValueError("无法解析 "+at+" "+str(exc)) from exc
    else:
        require(s.count("|")>=2 and "\\|" not in s and "\x60" not in s,at+" 不属于简单管道表")
        values=s.strip().strip("|").split("|")
    return [v.strip() for v in values]


def select(code,spec,raw):
    require(set(spec)=={"head","where","column"},code+" 表格定位用 head、where、column 三项")
    h=spec["head"]
    where=spec["where"]
    col=spec["column"]
    require(type(h)is int and 1<=h<=len(raw),code+" head 必须是表头的索引段号")
    require(type(where)is dict and where and all(isinstance(x,str) and x.strip() for x in where.values()),
            code+" where 请用非空文本写行条件，保留前导零")
    require(type(col)is str and col.strip() and col not in where,code+" column 应为行条件以外的结果列")
    header=raw[h-1]
    name=header["file"]
    mode="."+name.lower().rsplit(".",1)[-1]
    require(mode in (".tsv",".csv",".md",".txt"),code+" 表格定位仅支持 CSV、TSV 或简单 Markdown 表")
    names=record(header,mode)
    require(len(names)==len(set(names)) and all(names),code+" 表头重复或为空")
    require(set(where).union({col})<=set(names),code+" 找不到列，原表头为 "+" | ".join(names))
    hits=[]
    previous=header["loc"]
    for r in raw[h:]:
        if r["file"]!=name:
            break
        if mode in (".md",".txt"):
            if r["text"].count("|")<2 or not re.fullmatch("L[0-9]+",r["loc"]) or int(r["loc"][1:])!=int(previous[1:])+1:
                break
            previous=r["loc"]
        row=record(r,mode)
        if mode in (".md",".txt") and all(re.fullmatch(r":?-{2,}:?",v) for v in row):
            continue
        require(len(row)==len(names) and row!=names,code+" 行宽不同或表头重复 "+r["loc"]+"，需要原表核查")
        values=dict(zip(names,row))
        if all(values[k]==v.strip() for k,v in where.items()):
            hits.append((r,values[col]))
    require(len(hits)==1,f"{code} 行条件命中 {len(hits)} 条，应恰为一条。核对对象、时间、版本与分组列")
    r,value=hits[0]
    require(value,code+" 目标单元格空白，勿推作零")
    qualifier=" · ".join(k+"="+v.strip() for k,v in where.items())
    loc=r["loc"]+" · "+qualifier+" · "+col+f" [C{names.index(col)+1}, {header['loc']}]"
    return dict(file=name,method="cell",selector=spec,row=r["id"],loc=loc,quote=value),qualifier+" "+col+" "+value


def cues(s):
    """Use only reciprocal cues from two siblings. Never repair data automatically."""
    s=ud.normalize("NFKC",s).casefold()
    words=set(re.findall(r"(?<![a-z0-9])[a-z][a-z0-9_\-]+",s))
    for token in re.findall(r"[\u3400-\u9fff]{2,}",s):
        for width in (2,3,4):
            words.update(token[k:k+width] for k in range(len(token)-width+1))
    return words


def contrasts(nodes,children,citations,passages):
    alerts=[]
    axes=defaultdict(set)
    for item in citations.values():
        if item["method"]=="cell":
            for k,v in item["selector"]["where"].items():
                axes[item["file"],item["selector"]["head"],k].add(v.strip())
    def contains(value,label):
        if value.isascii() and value.isalnum():
            return re.search(r"(?<![a-zA-Z0-9])"+re.escape(value)+r"(?![a-zA-Z0-9])",label)
        return value in label
    for i,n in nodes.items():
        conditions=defaultdict(set)
        for code in n["refs"]:
            item=citations[code]
            if item["method"]=="cell":
                for k,v in item["selector"]["where"].items():
                    conditions[item["file"],item["selector"]["head"],k].add(v.strip())
        for axis,own in conditions.items():
            label=n["label"]+" "+n["note"]
            if any(contains(v,label) for v in own):
                continue
            other=[v for v in sorted(axes[axis]-own) if contains(v,label)]
            if other:
                alerts.append(i+" 文本含 "+"/".join(other)+"，所挂 "+axis[2]+"="+"/".join(sorted(own))+"。请查行条件")
    for group in children.values():
        facts=[i for i in group if nodes[i]["kind"] not in ("topic","group") and nodes[i]["refs"]]
        labels={i:cues(nodes[i]["label"])for i in facts}
        binds={i:cues(" ".join(passages[z] for z in nodes[i]["refs"])) for i in facts}
        for offset,a in enumerate(facts):
            if not binds[a]:
                continue
            missing=labels[a]-binds[a]
            if not missing:
                continue
            for b in facts[offset+1:]:
                a_in_b=(missing-labels[b]) & binds[b]
                if not a_in_b:
                    continue
                b_in_a=(labels[b]-labels[a]-binds[b]) & binds[a]
                if b_in_a:
                    def cue(v):
                        return sorted(v,key=lambda s:(-len(s),s))[0]
                    alerts.append(f"{a} 的“{cue(a_in_b)}”仅见于 {b} 所挂片段，{b} 的“{cue(b_in_a)}”仅见于 {a}。复核是否互换")
    return alerts
