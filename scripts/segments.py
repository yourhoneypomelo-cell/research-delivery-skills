"""Read manuscript text without whitespace normalization. Absolute offsets are Unicode indices."""
import re
import os
from bisect import bisect_right
from pathlib import Path
from paperio import (source,load,save_text,encode,get,safe_pointer,require,digest)
from anchors import ATOM

TERMINAL = re.compile(r"[。！？!?]+|\.(?!\d)")
QUOTES = re.compile(r"""["”’'」』】）)\]]*""")
SHORT = re.compile(r"(?i)(?:\b(?:prof|dr|mr|mrs|ms|vs|no|nos|figs?|tables?|eqs?|sec|vol|pp?|refs?|approx|cf|al|supp|e\.g|i\.e|etc)|(?:\b[a-z]\.)+[a-z])\.$")
INITIAL = re.compile(r"(?:^|[\s(])[A-Z]\.$")
NEW_SENTENCE = re.compile(r"\s+(?:A|An|The|Group|Cohort|Condition|Panel|Site|Fig|Table|It|In|This|These|Those|We|Our|By|However|Thus|All|Both|As|Next|After|Before|Then|No|Only|Results)\b")
GROUP = re.compile(r"(?i)\b(?:group|class|cohort|site|condition|case|panel|method|model|protocol|set|sample|experiment|treatment|arm|type|region|category)\s+[a-z]\.$")
BLOCK = re.compile(r"(?ms)^[ \t]*(?P<f>\x60{3,}|~{3,})[^\n]*\n.*?(?:^[ \t]*(?P=f)[ \t]*\r?$|\Z)")
DISPLAY = re.compile(r"(?s)\$\$.*?\$\$|\\\[.*?\\\]|\\begin\{(?P<env>equation|align|gather|math|displaymath|verbatim|lstlisting)(?P<star>\*?)\}.*?\\end\{(?P=env)(?P=star)\}")
NEWLINE = re.compile(r"\r\n|\r|\n")


def string(v,name):
    require(type(v)is str and bool(v.strip()),name+" 需为非空文本")
    return v


def paths(obj,parts,actual=""):
    if not parts:
        yield actual
        return
    if parts[0]=="*":
        require(type(obj) in (dict,list) and obj,"* 处缺少非空数组或对象 "+actual)
        it = obj.items() if isinstance(obj,dict) else enumerate(obj)
        for key,v in it:
            yield from paths(v,parts[1:],actual+"/"+safe_pointer(key))
    else:
        sub="/"+parts[0]
        yield from paths(get(obj,sub),parts[1:],actual+sub)


def read_parts(path,pointers,key=None,heading=None):
    raw=source(path).read_bytes()
    if not pointers:
        require(path.suffix.lower()!=".json","JSON 需用 --pointer 指向稿件字符串，根字符串用空指针")
        require(key is None and heading is None,"--key 与 --heading 需配合 JSON 指针")
        txt=raw.decode("utf-8-sig")
        parts=[dict(pointer=None,source_id=None,text=string(txt,"原稿"))]
    else:
        data=load(path)
        parts=[]
        used=set()
        for pat in pointers:
            require(not pat or pat.startswith("/"),"指针应以 / 开头")
            for ptr in paths(data,pat.split("/")[1:]):
                require(ptr not in used,"重复指针 "+ptr)
                used.add(ptr)
                sid=None
                if key is not None:
                    sid=get(data,ptr.rpartition("/")[0]+"/"+safe_pointer(key))
                    require(type(sid) in (int,str) and str(sid).strip(),"检查父对象的原始 ID "+ptr)
                part=dict(pointer=ptr,source_id=sid,text=string(get(data,ptr),ptr))
                if heading is not None:
                    title_path=ptr.rpartition("/")[0]+"/"+safe_pointer(heading)
                    require(title_path!=ptr,"标题与正文应分开")
                    part.update(heading=string(get(data,title_path),title_path),heading_pointer=title_path)
                parts.append(part)
    for part in parts:
        require("\x00" not in part["text"] and "\ufffd" not in part["text"],"有 NUL 或替换字符，请核实编码并制作可追溯的工作副本")
    return parts


def intervals(s):
    """Local punctuation and whitespace never become independent edits."""
    masked=list(s)
    for m in ATOM.finditer(s):
        masked[m.start():m.end()]="X"*len(m[0])
    safe="".join(masked)
    p=0
    for m in TERMINAL.finditer(safe):
        i=m.end()
        if m[0]==".":
            if i<len(safe) and safe[i] in ".0123456789":
                continue
            if i<len(safe) and re.match("[A-Za-z]",safe[i]):
                continue
            prev=safe[max(p,i-19):i]
            if SHORT.search(prev):
                continue
            if (INITIAL.search(prev) and not GROUP.search(prev) and not NEW_SENTENCE.match(safe[i:]) and
                re.match(r"\s+(?:[A-Z][a-z]|[a-z]{3,}\b|[A-Z]\.)",safe[i:])):
                continue
            if re.fullmatch(r"[\t ]*(?:\d+[.]){1,5}",safe[p:i]):
                continue
        j=QUOTES.match(safe,i).end()
        if j<len(safe) and safe[j] in ",，;；:：":
            continue
        if j>p:
            yield p,j
            p=j
    if p<len(s):
        yield p,len(s)


def chunks(text,mode):
    if mode=="field":
        yield 0,len(text),False
        return
    # Protect complete fenced blocks and multiline TeX displays, including internal stops.
    locked=[m.span() for m in BLOCK.finditer(text)]
    locked.extend(m.span() for m in DISPLAY.finditer(text)
                  if "\n" in m[0] or "\r" in m[0] or m[0].startswith("\\begin{"))
    cursor=0
    sep = re.compile(r"(?:\r?\n[ \t]*){2,}") if mode in ("flow","paragraph") else NEWLINE
    for lo,hi in sorted(locked)+[(len(text),len(text))]:
        if lo<cursor:
            if hi>cursor:
                yield cursor,hi,True
                cursor=hi
            continue
        for match in sep.finditer(text,cursor,lo):
            yield cursor,match.start(),False
            cursor=match.end()
        yield cursor,lo,False
        if hi>lo:
            yield lo,hi,True
        cursor=hi


def units(parts,mode):
    result=[]
    for index,part in enumerate(parts):
        text=part["text"]
        lines=[0]+[m.end() for m in NEWLINE.finditer(text)]
        section=part.get("heading","")
        for start,stop,readonly in chunks(text,mode):
            piece=text[start:stop]
            if not piece.strip():
                continue
            heading=re.match(r"^\s*(?:#{1,6}\s+[^\r\n]+|\\(?:sub)*section\*?\{[^}\r\n]+\})\s*$",piece)
            if heading:
                section=heading[0].strip()[:120]
            auto=mode in ("sentence","flow") and not readonly and not heading
            spans=list(intervals(piece)) if auto else [(0,len(piece))]
            for l,r in spans:
                a=start+l
                b=start+r
                while a<b and text[a].isspace():
                    a+=1
                while b>a and text[b-1].isspace():
                    b-=1
                if a==b:
                    continue
                before=text[a:b]
                lock=readonly or bool(ATOM.fullmatch(before)) or bool(re.fullmatch(r"[|: \t\-]+",before))
                result.append(dict(id=str(len(result)+1),part=index,source_id=part["source_id"],
                                   pointer=part["pointer"],section=section,line=bisect_right(lines,a),
                                   end_line=bisect_right(lines,b-1),start=a,end=b,before=before,readonly=lock))
    require(result,"未发现可定位的稿件内容")
    return result


def refine(rows,parts,fix):
    require(type(fix)is dict and set(fix)<={"join","split"},"fix 只含 join 数组或 split 对象")
    joined,split=fix.get("join",[]),fix.get("split",{})
    ids={r["id"] for r in rows}
    require(type(joined)is list and type(split)is dict and set(joined)<=ids and set(split)<=ids and
            not (set(joined)&set(split)),"join、split 的键须为初始句号字符串，不能冲突")
    if not joined and not split:
        return rows
    result=[]
    lines=[[0]+[m.end() for m in NEWLINE.finditer(p["text"])] for p in parts]
    for row in rows:
        k=row["id"]
        idx=row["part"]
        text=parts[idx]["text"]
        if k in joined:
            require(result and result[-1]["part"]==idx and not row["readonly"] and not result[-1]["readonly"],
                    "不能跨字段或只读块合并 "+k)
            prev=result[-1]
            prev.update(end=row["end"],end_line=row["end_line"],before=text[prev["start"]:row["end"]])
            continue
        words=split.get(k,[])
        require(type(words)is list and (not row["readonly"] or not words),"split 仅用于可编辑的句子")
        cuts=[row["start"]]
        for word in words:
            string(word,"下一句的开头")
            require(row["before"].count(word)==1,"split 片段须在原句中唯一 "+k)
            at=row["start"]+row["before"].index(word)
            require(at>cuts[-1],"split 应按原文顺序指定下一句开头 "+k)
            cuts.append(at)
        for lo,hi in zip(cuts,cuts[1:]+[row["end"]]):
            while lo<hi and text[lo].isspace():
                lo+=1
            while hi>lo and text[hi-1].isspace():
                hi-=1
            require(lo<hi,"split 后有空句 "+k)
            result.append(dict(row,id=str(len(result)+1),before=text[lo:hi],start=lo,end=hi,
                               line=bisect_right(lines[idx],lo),end_line=bisect_right(lines[idx],hi-1)))
    return result


def make_source(path,pointers,key,mode,fix,root,heading=None):
    path=source(path).resolve()
    h=digest(path)
    parts=read_parts(path,pointers,key,heading)
    rows=refine(units(parts,mode),parts,fix)
    require(digest(path)==h,"原稿在切分时改变")
    try:
        rel=Path(os.path.relpath(path,root.resolve())).as_posix()
    except ValueError:
        rel=path.as_posix()
    return dict(version=3,path=rel,sha256=h,pointers=pointers,key=key,heading=heading,mode=mode,fix=fix,
                parts=parts,units=rows)


def position(row):
    where=(row["pointer"] or "")+" L"+str(row["line"])
    if row["end_line"]!=row["line"]:
        where+="–"+str(row["end_line"])
    return where.strip()+" @"+str(row["start"])+":"+str(row["end"])


def initialize(args):
    dest=args.work
    s=make_source(args.source,args.pointer,args.key,args.unit,load(args.fix) if args.fix else {},dest,args.heading)
    require(not dest.exists() or dest.is_dir() and not any(dest.iterdir()), "init 需要空工作目录，分批继续请用 build")
    lines=[]
    for row in s["units"]:
        sid=" ID="+str(row["source_id"]) if row["source_id"] is not None else ""
        flag=" 锁定" if row["readonly"] else ""
        lines.append('['+row["id"]+'] '+position(row)+sid+flag+'  '+row["before"])
    save_text(dest/"source.json",encode(s),False)
    save_text(dest/"read.txt","\n".join(lines)+"\n",False)
    print(len(lines),"个定位单元，核实分句、只读块与 ID，全文见",dest/"read.txt")
    size=0
    for line in lines:
        if size+len(line)>args.limit:
            print("其余从",line.split(" ",1)[0],"续读。")
            break
        print(line)
        size+=len(line)


def reload_source(dest):
    s=load(dest/"source.json")
    check=make_source(dest/s["path"],s["pointers"],s["key"],s["mode"],s.get("fix",{}),dest,s.get("heading"))
    require(check==s,"原件、位置清单或分句版本有变。请用新目录 init，重新对齐。")
    return check


def rebuild(source_data,rows):
    outputs=[]
    groups=[[] for part in source_data["parts"]]
    for row in rows:
        groups[row["part"]].append(row)
    for i,part in enumerate(source_data["parts"]):
        text=part["text"]
        cursor=offset=0
        buf=[]
        selected=groups[i]
        for r in selected:
            a,b=r["start"],r["end"]
            require(a>=cursor and text[a:b]==r["before"],"原文定位错位 "+r["id"])
            buf.append(text[cursor:a])
            offset+=a-cursor
            r["new_start"]=offset
            offset+=len(r["after"])
            r["new_end"]=offset
            buf.append(r["after"])
            cursor=b
        buf.append(text[cursor:])
        new="".join(buf)
        cursor=0
        back=[]
        for r in selected:
            a,b=r["new_start"],r["new_end"]
            require(a>=cursor and new[a:b]==r["after"],"改文定位错位 "+r["id"])
            back.extend([new[cursor:a],r["before"]])
            cursor=b
        back.append(new[cursor:])
        require("".join(back)==text,"无法由改稿与记录还原原稿")
        outputs.append(dict(part,text=new))
    return outputs


def manuscript(outputs):
    # Preserve each field verbatim and never manufacture section names or labels.
    return "\n\n".join((part["heading"]+"\n\n" if "heading" in part else "")+part["text"]
                       for part in outputs)
