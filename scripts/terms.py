"""Scope-aware term concordance. Never infer that two names are synonymous."""
import re
from collections import defaultdict
from paperio import require
from segments import string
from anchors import ATOM

def valid_list(items,name):
    require(type(items)is list and all(type(s)is str and s.strip() for s in items),name+" 用非空文本组成的数组")
    require(len(set(items))==len(items),name+" 含重复项")
    return items


def validate(rules,ids,original):
    require(type(rules)is dict,"rules 应为对象")
    unknown=set(rules)-{"terms","protect","actors","chains","starts","style","exceptions"}
    require(not unknown,"rules 未知键 "+str(sorted(unknown)))
    for s in valid_list(rules.get("protect",[]),"protect"):
        require(any(s in part["text"] for part in original),"受保护片段不在原稿 "+s)
    valid_list(rules.get("actors",[]),"actors")
    for sid in valid_list(rules.get("starts",[]),"starts"):
        require(sid in ids,"重计首现的起点不在原文 "+sid)
    for name in ("chains","exceptions"):
        require(type(rules.get(name,{}))is dict and set(rules.get(name,{}))<=ids, name+" 需按真实句号填写")
    terms=rules.get("terms",[])
    require(type(terms)is list,"terms 用数组")
    for t in terms:
        require(type(t)is dict and not (set(t)-{"use","variants","abbr","first","source","pair","ids"}),
                "术语键应为 use / variants / abbr / first / source / pair / ids")
        for k in ("use","source"):
            string(t.get(k),k)
        for k in ("abbr","first","pair"):
            if k in t:
                string(t[k],k)
        names=valid_list(t.get("variants",[]),"variants")
        require(t["use"] not in names and t.get("abbr") not in names,"规范词或缩写不应同时列作异写")
        if "ids" in t:
            require(bool(t["ids"]) and set(valid_list(t["ids"],"ids"))<=ids,"术语范围含未知句号或为空")


def term_rx(forms):
    # Longest phrase first so a disallowed short form inside a valid compound isn't counted twice.
    def part(word):
        left=r"(?<![A-Za-z0-9_])" if re.match("[A-Za-z0-9_]",word) else ""
        right=r"(?![A-Za-z0-9_])" if re.search("[A-Za-z0-9_]$",word) else ""
        return left+re.escape(word)+right
    return re.compile("|".join(part(w) for w in sorted(set(forms),key=lambda v:(-len(v),v))),re.I)


def names(term):
    return [term["use"],*term.get("variants",[])]+([term["abbr"]] if "abbr" in term else [])


def leads(rows,field):
    """Compact pointers for the editor to investigate, never an inferred glossary."""
    initial=re.compile(r"(?<![a-zA-Z0-9_])(?:[A-Z]{2,10}[0-9]*|[A-Z][a-z][A-Z][A-Za-z0-9]*)(?![a-zA-Z0-9_])")
    hyphen=re.compile(r"(?<![a-zA-Z])([a-zA-Z]{2,})[-‑–]([a-zA-Z]{2,})(?![a-zA-Z])")
    defs=defaultdict(list)
    seen=defaultdict(list)
    forms=defaultdict(dict)
    cleaned=[]
    for r in rows:
        if r["readonly"]:
            continue
        s=ATOM.sub(lambda m:" "*len(m[0]),r[field])
        cleaned.append((r["id"],s))
        for m in initial.finditer(s):
            name=m[0]
            if r["id"] not in seen[name][-1:]:
                seen[name].append(r["id"])
            lo,hi=m.span()
            if re.search(r"[(（]\s*$",s[:lo]) and re.match(r"\s*[)）]",s[hi:]):
                defs[name].append((r["id"],s[max(0,lo-56):hi+1].strip().replace("\n"," ")))
        for m in hyphen.finditer(s):
            forms[tuple(x.lower() for x in m.groups())][m[0]]=r["id"]
    lines=[]
    for word,ids in seen.items():
        clue=" ".join(k+"「"+v+"」" for k,v in defs[word][:3]) or "未见括号定义"
        lines.append(word+"　首现 "+ids[0]+"　"+str(len(ids))+" 句　"+clue)
    # Match only alternatives for two-word compounds actually hyphenated in the manuscript.
    if forms:
        look=defaultdict(list)
        for a,b in forms:
            look[a+b].append((a,b))
        candidates=re.compile(r"(?<![A-Za-z])(?=([A-Za-z]{2,})(?:[ \t\-‑–]([A-Za-z]{2,}))?(?![A-Za-z]))")
        for k,s in cleaned:
            for m in candidates.finditer(s):
                a,b=m.groups()
                for val,raw in [(a.lower(),a)]+([((a+b).lower(),s[m.start(1):m.end(2)])] if b else []):
                    for pair in look.get(val,[]):
                        forms[pair].setdefault(raw,k)
        lines+=["异写候选　"+" / ".join(w+" ["+k+"]" for w,k in d.items()) for d in forms.values() if len(d)>1]
    return "\n".join(lines)+"\n" if lines else "未命中缩写或连字符异写线索，仍需按稿件核术语。\n"


def occurrences(row,field,rx):
    if row["readonly"]:
        return []
    text=row[field]
    hidden=[m.span() for m in ATOM.finditer(text)]
    return [(m.start(),m[0]) for m in rx.finditer(text)
            if not any(a<=m.start()<b for a,b in hidden)]


def collisions(terms,ids):
    conflicts=[]
    scope={}
    for i,t in enumerate(terms):
        scope[i]=set(t["ids"]) if "ids" in t else ids
        for j,u in enumerate(terms[:i]):
            if t["use"]==u["use"] and t.get("abbr")==u.get("abbr") and t.get("first")==u.get("first"):
                continue
            common={s.casefold() for s in names(t)} & {s.casefold() for s in names(u)}
            both=scope[i]&scope[j]
            if both and common:
                conflicts.append((common,both,j,i))
    return conflicts


def approved_variants(rows,rules):
    """Only individually chosen edits using unambiguous, scoped, supplied mappings."""
    terms=rules.get("terms",[])
    ids={r["id"] for r in rows}
    clashes=collisions(terms,ids)
    ambiguous={(k,u) for _,both,i,j in clashes for k in both for u in (i,j)}
    locks=defaultdict(set)
    for common,both,i,j in clashes:
        for k in both:
            locks[k].update(common)
    by_id={}
    for i,t in enumerate(terms):
        for k in t.get("ids",ids):
            if (k,i) in ambiguous:
                continue
            for v in t.get("variants",[]):
                by_id.setdefault(k,{})[(v,t["use"])]=i+1
                if t.get("abbr"):
                    by_id[k][(v,t["abbr"])]=i+1
    return by_id,locks


def exact_term_edits(ops,allow,text,actors):
    """Normalize only literal, separately authorized substitutions, keeping other edits visible."""
    found=[]
    base=text
    for op in reversed(ops):
        pair=(op["before"],op["after"])
        if pair not in allow or any(name in word for name in actors for word in pair):
            continue
        if not any(m.span()==(op["start"],op["end"]) for m in term_rx([op["before"]]).finditer(text)):
            continue
        base=base[:op["start"]]+op["after"]+base[op["end"]:]
        found.append(allow[pair])
    return found[::-1],base


def scan(rows,rules):
    terms=rules.get("terms",[])
    ids={r["id"] for r in rows}
    data=[]
    todo=[]
    for common,both,i,j in collisions(terms,ids):
        rx=term_rx(common)
        places=[r["id"] for r in rows if r["id"] in both and
                (occurrences(r,"before",rx) or occurrences(r,"after",rx))]
        todo.append(dict(issue="conflict",terms=[i+1,j+1],forms=sorted(common),ids=places))
    for i,t in enumerate(terms,1):
        rx=term_rx(names(t))
        pair=term_rx([t["pair"]]) if "pair" in t else None
        source_rx=term_rx(names(t)+[t["pair"]]) if pair else rx
        scope=set(t["ids"]) if "ids" in t else ids
        abbr=t.get("abbr")
        use=t["use"]
        first=t.get("first")
        entry=dict(index=i,rule=t,before=[],after=[],firsts=[])
        seen=False
        for r in rows:
            k=r["id"]
            if k in rules.get("starts",[]):
                seen=False
            if k not in scope:
                continue
            before=occurrences(r,"before",source_rx)
            after=occurrences(r,"after",rx)
            for field,spans in (("before",before),("after",after)):
                if spans:
                    entry[field].append(dict(id=k,forms=[s for _,s in spans],offsets=[j for j,_ in spans]))
            if pair and occurrences(r,"before",pair):
                target=[s for _,s in after if s in (use,abbr)]
                entry.setdefault("alignment",[]).append(dict(id=k,original=t["pair"],target=target))
                if not target:
                    todo.append(dict(issue="unaligned",term=i,id=k,pair=t["pair"],expected=use))
            elif before and not after:
                todo.append(dict(issue="lost",term=i,id=k,forms=[w for _,w in before]))
            if not after:
                continue
            bad=[w for _,w in after if w not in (use,abbr)]
            if bad:
                todo.append(dict(issue="variant",term=i,id=k,forms=bad,use=use))
            if not seen:
                start=after[0][0]
                entry["firsts"].append(dict(id=k,offset=start))
                if first:
                    spans=[m.span() for m in re.finditer(re.escape(first),r["after"])]
                    ok=any(a<=start<b for a,b in spans)
                elif abbr:
                    ok=re.match(re.escape(use)+r"[ \t]*[（(][ \t]*"+re.escape(abbr)+r"[ \t]*[)）]",r["after"][start:]) is not None
                else:
                    ok=True
                if not ok:
                    todo.append(dict(issue="definition",term=i,id=k,expected=first or use+" ("+abbr+")"))
                seen=True
        if not entry["before"] and not entry["after"]:
            entry["note"]="所选范围内未命中，核实适用范围，无需为满足词表而添写内容"
        data.append(entry)
    return data,todo
