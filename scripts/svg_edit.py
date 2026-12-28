"""Byte-local edits to a trusted static SVG. Coordinates always refer to local user space."""
import re
from pathlib import Path
from xml.parsers import expat
from xml.sax.saxutils import escape
from fields import NUM, table, digest, location, number, require


TAG = re.compile(rb"""<(?:[^"'<>]|"[^"]*"|'[^']*')+>""")
ATTR = re.compile(rb"""([^\s=/>]+)\s*=\s*(["'])(.*?)\2""", re.S)


def nodes(raw):
    """Locate tags in the original UTF-8 byte stream. Never reserialize the source document."""
    text = raw.decode("utf-8-sig")
    require(not re.search(r"<!ENTITY|<\?xml-stylesheet|@import\b", text, re.I), "不接受实体声明或外部样式表")
    parser = expat.ParserCreate()
    stack, found = [], []
    parser.ExternalEntityRefHandler = lambda *args: 0
    def enter(name, attrs):
        tag = name.split(":")[-1]
        require(tag.lower() not in ("script","foreignobject","iframe","object","embed","animate","set","animatetransform","animatemotion"), f"请先核查元素 {tag}")
        for k,v in attrs.items():
            require(not k.split(":")[-1].lower().startswith("on") and k.lower() != "xml:base", f"不接受属性 {k}")
            if k.split(":")[-1].lower() in ("href", "src"):
                require(v.strip().lower().startswith(("#","data:image/png;base64,","data:image/jpeg;base64,")),
                        "源文件含外链，请先在工作副本嵌入经核实的本地素材")
        start = parser.CurrentByteIndex
        header = TAG.match(raw, start)
        require(header, "无法定位标签")
        node = dict(index=len(found), tag=tag, attrs=attrs, start=start, head_end=header.end(),
                    self_close=header.group().endswith(b"/>"), text="", leaf=True)
        node["ancestors"]=[x["attrs"].get("id") or "@"+str(x["index"]) for x in stack]
        node["transforms"]=[x["attrs"]["transform"] for x in stack if "transform" in x["attrs"]]
        if stack:
            stack[-1]["leaf"] = False
        stack.append(node)
        found.append(node)
    def leave(name):
        node = stack.pop()
        node["close"] = parser.CurrentByteIndex
        node["end"] = node["head_end"] if node["self_close"] else raw.index(b">",node["close"])+1
    def chars(value):
        if stack and stack[-1]["tag"] in ("text","tspan","title","desc","style"):
            stack[-1]["text"] += value
    parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = enter, leave, chars
    parser.Parse(raw, True)
    require(found and found[0]["tag"] == "svg", "输入不是 SVG")
    ids = [n["attrs"]["id"] for n in found if n["attrs"].get("id")]
    require(len(set(ids)) == len(ids), "存在重复 SVG id，请先核查")
    for n in found:
        values = list(n["attrs"].values()) + ([n["text"]] if n["tag"] == "style" else [])
        for v in values:
            require(not re.search(r"""url\s*\(\s*['"]?(?![#\s'"])""", v, re.I), "不支持外链 URL")
    return found


def set_vertices(original, target, indices, old, value):
    """Change only selected x or y tokens on a single absolute straight path."""
    require(isinstance(original,str),"缺少路径 d")
    tokens=list(re.finditer(NUM,original))
    grammar=re.sub(NUM,"#",original)
    require(re.fullmatch(r"\s*M\s*#[,\s]+#(?:[\s,]*L?\s*#[,\s]+#)*\s*[zZ]?\s*",grammar),
            "仅支持单段绝对 M/L 直线及闭合路径；曲线、相对命令或复合路径请另行处理")
    require(isinstance(indices,list) and indices and all(type(i) is int and 0<=i<len(tokens)//2 for i in indices)
            and len(indices)==len(set(indices)), "vertices 需给出唯一、有效的零基顶点序号")
    for i in sorted(indices,reverse=True):
        token=tokens[2*i+int(target=="vertex_y")]
        require(abs(float(token[0])-number(old,"old"))<1e-6,f"顶点 {i} 原坐标为 {token[0]}，请核实 old")
        original=original[:token.start()]+format(value,".14g")+original[token.end():]
    return original


def edit_svg(raw, edits, audit):
    original = nodes(raw)
    patches, changes = [], []
    for edit in edits:
        selector = [k for k in ("id","index","match") if k in edit]
        require(len(selector) == 1, "一次修改只能用 id、index 或 match 中的一项定位")
        key = selector[0]
        hits = [n for n in original if {"id":n["attrs"].get("id"),"index":n["index"],
                                        "match":n["text"] if n["leaf"] else None}[key] == edit[key]]
        require(len(hits) == 1, f"定位 {key}={edit[key]!r} 命中 {len(hits)} 项，请用 --inspect")
        n = hits[0]
        attrs = n["attrs"]
        require(not any(z["index"]==n["index"] for z in changes), "同一元素请合并为一条 edits，可用 binds")
        touched=set()
        for bnd in edit.get("resolved",[]):
            target=bnd["target"]
            if target in ("vertex_x","vertex_y"):
                require(n["tag"]=="path","顶点绑定仅适用于 path")
                updates=edit.setdefault("set",{})
                require(touched or "d" not in updates,"d 与顶点绑定重复")
                keys={(target,i) for i in bnd["vertices"]}
                require(not touched.intersection(keys),"同一顶点的同一坐标不可重复绑定")
                touched.update(keys)
                updates["d"]=set_vertices(updates.get("d",attrs.get("d")),target,bnd["vertices"],bnd["old"],bnd["position"])
            if target in ("bar_x","bar_y"):
                require(n["tag"]=="rect","柱长绑定仅适用于原图 rect")
            if target in ("cx","cy"):
                require(n["tag"] in ("circle","ellipse"), "中心绑定仅适用于 circle 或 ellipse")
            if target in ("x1","x2","y1","y2"):
                require(n["tag"]=="line","端点绑定仅适用于 line")
        before = {}
        for k, expected in edit.get("expect", {}).items():
            actual = n["text"] if k == "text" else attrs.get(k)
            require(actual == expected, f"源版本不符，{key}={edit[key]} 的 {k} 实为 {actual!r}")
        a, b, c = n["start"], n["head_end"], n["close"]
        updates = dict(edit.get("set", {}))
        if "style" in edit:
            require("style" not in updates, "style 修改重复")
            style = attrs.get("style","")
            for prop, val in edit["style"].items():
                require(re.fullmatch(r"[\w-]+", prop) and ";" not in str(val), "请逐项设置 style 属性")
                pattern = re.compile(r"((?:^|;)\s*"+re.escape(prop)+r"\s*:\s*)[^;]*", re.I)
                if pattern.search(style):
                    style = pattern.sub(lambda match: match[1]+str(val), style)
                else:
                    style += (";" if style and not style.rstrip().endswith(";") else "") + prop+":"+str(val)
            updates["style"] = style
        require(updates or "text" in edit or "append" in edit, "缺少修改内容")
        loc = {m[1].decode(): m.span(3) for m in ATTR.finditer(raw, a, b)}
        extra = []
        for k, v in updates.items():
            require(k != "id" and re.fullmatch(r"[A-Za-z_][\w:.-]*", k), f"不能改此属性 {k}")
            if k != "style" and re.search(r"(?:^|;)\s*"+re.escape(k)+r"\s*:", attrs.get("style","")):
                raise ValueError(f"{k} 被内联样式覆盖，请用 style 字典修改")
            before[k] = attrs.get(k)
            encoded = escape(str(v), {'"':"&quot;", "'":"&apos;"}).encode()
            if k in loc:
                patches.append((*loc[k], encoded))
            else:
                require(k not in attrs, f"无法定位属性 {k}")
                extra.append(b" "+k.encode()+b'="'+encoded+b'"')
        if extra:
            pos = b - (2 if n["self_close"] else 1)
            patches.append((pos, pos, b"".join(extra)))
        if "text" in edit:
            require(n["tag"] in ("text","tspan","desc","title") and n["leaf"] and not n["self_close"] and b"<" not in raw[b:c],
                    "text 仅替换无子元素的纯文本，请逐一定位 tspan")
            before["text"] = n["text"]
            patches.append((b, c, escape(str(edit["text"])).encode()))
        if "append" in edit:
            require(n["tag"] in ("svg","g","defs") and not n["self_close"], "append 只支持有闭标签的 svg、g 或 defs")
            patches.append((c, c, edit["append"].encode()))
        changes.append(dict(index=n["index"], id=attrs.get("id"), tag=n["tag"], before=before, request=edit))
    cursor, pieces, kept = 0, [], 0
    for start, end, repl in sorted(patches, key=lambda x: x[0]):
        require(start >= cursor, "修改区间重叠，请合并同一元素的修改")
        pieces.extend((raw[cursor:start], repl))
        kept += start-cursor
        cursor = end
    patched = b"".join(pieces+[raw[cursor:]])
    checked = nodes(patched)
    require(not edits or raw != patched, "修改没有产生任何变化")
    at={n["start"]:n for n in checked}
    for change in changes:
        old=original[change["index"]]
        shift=sum(len(v)-(b-a) for a,b,v in patches if a<old["start"])
        new=at[old["start"]+shift]
        req=change["request"]
        after={}
        for k,v in req.get("set",{}).items():
            after[k]=new["attrs"].get(k)
            require(after[k]==str(v),f"{change['index']} {k} 改后回读不符")
        if "style" in req:
            after["style"]=new["attrs"]["style"]
        if "text" in req:
            after["text"]=new["text"]
            require(after["text"]==str(req["text"]),"文字回读错误")
        change.update(after=after,final_index=new["index"],ancestors=new["ancestors"],transforms=new["transforms"])
    audit.update(changes=changes, original_bytes=len(raw), unchanged_bytes=kept+len(raw)-cursor,
                 original_nodes=len(original), final_nodes=len(checked), patches=len(patches))
    return patched


def resolve_edits(cfg, audit):
    requests=cfg.get("edits",[])
    require(all("resolved" not in item for item in requests),"resolved 保留给实际解析结果")
    if not any("bind" in e or "binds" in e for e in requests):
        return requests
    sid,rows=table(cfg,audit)
    data=dict(rows)
    resolved=[]
    for request in requests:
        e=dict(request)
        require(not ("bind" in e and "binds" in e),"bind 与 binds 二选一")
        refs=[e["bind"]] if "bind" in e else e.get("binds",[])
        require(not ("binds" in e and not refs),"binds 为空")
        e["resolved"]=[]
        for ref in refs:
            alias=ref.get("ref")
            if alias:
                common=cfg.get("bindings",{}).get(alias)
                require(common is not None and not {"row","where","domain","range"}.intersection(ref),
                        f"请在 bindings.{alias} 中唯一指定源行和坐标标定，不能在引用处覆盖")
                ref={**common,**ref}
            col=ref["column"]
            require(("row" in ref) != ("where" in ref),"bind 用 row 或唯一 where 定位一条记录")
            if "where" in ref:
                filters=ref["where"]
                hits=[i for i,r in rows if filters and all(r.get(k)==str(v) for k,v in filters.items())]
                require(len(hits)==1,f"{filters} 命中 {len(hits)} 条，补齐实体、系列、时间或版本")
                row=hits[0]
            else:
                row=ref["row"]
            require(row in data and data[row].get(col),f"绑定单元格缺失，第 {row} 行 {col}")
            raw=data[row][col]
            target=ref.get("target","text")
            info=dict(source=sid,row=row,value_field=col,cell=location(audit["sources"][-1],row,col),
                      raw=raw,target=target,unit=ref.get("unit",""))
            if alias:
                info["binding"]=alias
            if target=="text":
                require("text" not in e,"文字与绑定重复")
                shown=format(number(raw,col),ref["format"]) if "format" in ref else raw
                e["text"]=ref.get("prefix","")+shown+ref.get("suffix","")
                info["shown"]=e["text"]
            else:
                require(target in ("bar_y","bar_x","cx","cy","x","y","x1","x2","y1","y2","vertex_x","vertex_y"),
                        "绑定可用 text、柱、点或线段的坐标")
                d0,d1=[number(v,"domain") for v in ref["domain"]]
                s0,s1=[number(v,"range") for v in ref["range"]]
                require(d0!=d1 and s0!=s1, "标定范围退化")
                def transform(v):
                    f=(v-d0)/(d1-d0)
                    require(0<=f<=1, f"第 {row} 行 {col} 或基线超出原坐标轴")
                    return s0+f*(s1-s0)
                shift=number(ref.get("offset",0),"offset")
                require(shift==0 or target in ("x","y"),"offset 仅用于标签 x 或 y 偏移")
                pos=transform(number(raw,col))+shift
                info.update(value=number(raw,col),position=pos,domain_low=d0,domain_high=d1,range_start=s0,range_end=s1,offset=shift)
                if target.startswith("bar_"):
                    zero=transform(number(ref.get("baseline",0),"baseline"))
                    attrs={target[-1]:min(pos,zero),"height" if target=="bar_y" else "width":abs(pos-zero)}
                    info["baseline_pos"]=zero
                elif target.startswith("vertex_"):
                    attrs={}
                    require("vertices" in ref and "old" in ref,"顶点绑定需 vertices 与 old")
                    info.update(vertices=ref["vertices"],old=ref["old"])
                else:
                    attrs={target:pos}
                require(not set(attrs).intersection(e.get("set",{})),"绑定与修改属性冲突")
                e["set"]={**e.get("set",{}),**{k:format(v,".14g") for k,v in attrs.items()}}
            e["resolved"].append(info)
        resolved.append(e)
    return resolved


def patch(cfg,audit):
    source=Path(cfg["svg"])
    raw=source.read_bytes()
    sha=digest(raw)
    require(cfg.get("sha256",sha)==sha,"SVG 与指定版本不符")
    audit["sources"].append(dict(source=1,file=str(source),sha256=sha))
    original=nodes(raw)
    edits=resolve_edits(cfg,audit)
    patched=edit_svg(raw,edits,audit)
    final=nodes(patched)
    old={n["attrs"]["id"]:n for n in original if "id" in n["attrs"]}
    new={n["attrs"]["id"]:n for n in final if "id" in n["attrs"]}
    require(old.keys()<=new.keys(),"原 ID 不完整")
    protected={}
    for id_ in cfg.get("protect",[]):
        require(id_ in old,f"保护对象不存在 {id_}")
        a,b=old[id_],new[id_]
        before,after=raw[a["start"]:a["end"]],patched[b["start"]:b["end"]]
        require(before==after,f"不应修改受保护对象 {id_} 或其内部")
        protected[id_]=digest(before)
    audit.update(protected=protected,retained_ids=len(old),added_ids=sorted(new.keys()-old.keys()))
    mapping=[]
    for ch in audit["changes"]:
        req=ch["request"]
        node=dict(id=ch["id"] or "",index=ch["index"],final_index=ch["final_index"],tag=ch["tag"],
                  reason=req.get("reason",""),svg_source=1,action="append" if "append" in req else "edit")
        for item in req.get("resolved") or [{}]:
            mapping.append({**node,**item})
    if not edits:
        mapping.append(dict(id=original[0]["attrs"].get("id",""),index=0,final_index=0,tag="svg",
                            svg_source=1,action="export"))
    return raw,patched,mapping
