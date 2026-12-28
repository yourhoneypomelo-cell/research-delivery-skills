"""Inspect and patch trusted UTF-8 SVG without rebuilding unrelated XML."""
import math
import re
from xml.parsers import expat
from xml.sax.saxutils import escape
from chart import NUM, digest, number, require, table
from paths import reverse

TAG = re.compile(rb"""<(?:[^"'<>]|"[^"]*"|'[^']*')+>""")
ATTR = re.compile(rb"""([^\s=/>]+)\s*=\s*(["'])(.*?)\2""", re.S)


def nodes(raw):
    """Locate tags in the original UTF-8 byte stream. Never reserialize the source document."""
    text = raw.decode("utf-8-sig")
    require(not re.search(r"<!ENTITY|<\?xml-stylesheet|@import\b", text, re.I), "不接受实体声明或外部样式表")
    # Matplotlib's stock public doctype need not be fetched. Other doctypes require a clean local copy.
    if "<!DOCTYPE" in text:
        require(re.search(r'<!DOCTYPE\s+svg\s+PUBLIC\s+"-//W3C//DTD SVG 1\.1//EN"\s+"http://www\.w3\.org/Graphics/SVG/1\.1/DTD/svg11\.dtd"\s*>',text),
                "请核实 DTD，在工作副本移除外部声明后处理")
    parser = expat.ParserCreate()
    stack, found = [], []
    parser.ExternalEntityRefHandler = lambda *args: 0
    def enter(name, attrs):
        tag = name.split(":")[-1]
        require(tag.lower() not in ("script","foreignobject","iframe","object","embed","animate",
                "set","animatetransform","animatemotion","audio","video","include"), f"请先核查元素 {tag}")
        for k,v in attrs.items():
            require(not k.lower().startswith("on") and k.lower() != "xml:base", f"不接受属性 {k}")
            if k.split(":")[-1].lower() in ("href", "src"):
                require(v.strip().lower().startswith(("#","data:image/png;base64,","data:image/jpeg;base64,")),
                        "源文件含外链，请先在工作副本嵌入经核实的本地素材")
        start = parser.CurrentByteIndex
        header = TAG.match(raw, start)
        require(header, "无法定位标签")
        node = dict(index=len(found), tag=tag, attrs=attrs, start=start, head_end=header.end(),
                    parent=stack[-1]["index"] if stack else None,
                    self_close=header.group().endswith(b"/>"), text="", leaf=True)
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
        for css in (n["attrs"].get("style",""),n["text"] if n["tag"]=="style" else ""):
            require(not re.search(r"\\|@import|@font-face",css,re.I),"需先核查 SVG 样式及字体来源")
    return found


def edit_svg(raw, edits, audit, keep=()):
    original = nodes(raw)
    patches, changes, touched = [], [], set()
    for edit in edits:
        selector = [k for k in ("id","index","match") if k in edit]
        require(len(selector) == 1, "一次修改只能用 id、index 或 match 中的一项定位")
        key = selector[0]
        hits = [n for n in original if {"id":n["attrs"].get("id"),"index":n["index"],
                                        "match":n["text"] if n["leaf"] else None}[key] == edit[key]]
        require(len(hits) == 1, f"定位 {key}={edit[key]!r} 命中 {len(hits)} 项，请用 --inspect")
        n = hits[0]
        require(n["index"] not in touched, f"同一元素多次定位，请合并修改 {n['index']}")
        touched.add(n["index"])
        attrs = n["attrs"]
        target = edit.get("bind",{}).get("target", "")
        if target in ("bar_x","bar_y"):
            require(n["tag"] == "rect", "柱高/柱宽绑定仅适用于原图 rect")
        if target in ("cx","cy"):
            require(n["tag"] in ("circle","ellipse"), "中心绑定仅适用于 circle 或 ellipse")
        before = {}
        for k, expected in edit.get("expect", {}).items():
            actual = n["text"] if k == "text" else attrs.get(k)
            require(actual == expected, f"源版本不符，{key}={edit[key]} 的 {k} 实为 {actual!r}")
        a, b, c = n["start"], n["head_end"], n["close"]
        updates = dict(edit.get("set", {}))
        if edit.get("delete"):
            require(n["index"] and (edit.get("expect") or edit.get("expect_hash")) and not
                    set(edit).intersection({"set","style","text","shift","reverse","append","bind"}),
                    "删除须单独操作并给 expect 或 expect_hash，不能删除根节点")
            if edit.get("expect_hash"):
                require(edit["expect_hash"]==digest(raw[a:n["end"]]),"待删对象哈希不符")
            patches.append((a,n["end"],b""))
            changes.append(dict(index=n["index"], id=attrs.get("id"), tag=n["tag"],
                                removed_sha256=digest(raw[a:n["end"]]), request=edit))
            continue
        if edit.get("reverse"):
            rev, ends = reverse(n)
            require(not set(rev).intersection(updates),"reverse 与 set 的几何属性冲突")
            updates.update(rev)
            edit = dict(edit, original_ends=ends, new_ends=ends[::-1])
            if "marker-" not in str(attrs) and "marker-" not in str(updates):
                audit["warnings"].append(f"{key}={edit[key]} 反转几何，未发现本元素的标记，请核对独立箭头及样式")
        if "shift" in edit:
            dx,dy = [number(v,"shift") for v in edit["shift"]]
            require("transform" not in updates and n["tag"] not in ("svg","defs"),"shift 与 transform 冲突或元素不适用")
            updates["transform"] = (f"translate({dx:.12g} {dy:.12g}) "+attrs.get("transform","")).strip()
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
        for k, v in list(updates.items()):
            require(k != "id" and re.fullmatch(r"[A-Za-z_][\w:.-]*", k), f"不能改此属性 {k}")
            if k != "style" and re.search(r"(?:^|;)\s*"+re.escape(k)+r"\s*:", attrs.get("style","")):
                raise ValueError(f"{k} 被内联样式覆盖，请用 style 字典修改")
            same_number = (edit.get("bind") and k in ("x","y","cx","cy","height","width","x1","y1","x2","y2")
                           and re.fullmatch(NUM,attrs.get(k,"")) and re.fullmatch(NUM,str(v))
                           and float(attrs[k])==float(v))
            if attrs.get(k)==str(v) or same_number:
                updates.pop(k)
                continue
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
            if str(edit["text"])!=n["text"]:
                patches.append((b, c, escape(str(edit["text"])).encode()))
        if "append" in edit:
            require(n["tag"] in ("svg","g","defs") and not n["self_close"], "append 只支持有闭标签的 svg、g 或 defs")
            patches.append((c, c, edit["append"].encode()))
        changes.append(dict(index=n["index"], id=attrs.get("id"), tag=n["tag"], before=before,
                            after={**updates,**({"text":edit["text"]} if "text" in edit else {})}, request=edit))
    cursor, pieces, kept = 0, [], 0
    for start, end, repl in sorted(patches, key=lambda x: x[0]):
        require(start >= cursor, "修改区间重叠，请合并同一元素的修改")
        pieces.extend((raw[cursor:start], repl))
        kept += start-cursor
        cursor = end
    patched = b"".join(pieces+[raw[cursor:]])
    checked = nodes(patched)
    require(not edits or raw != patched, "修改没有产生任何变化")
    def identity(content,items):
        return {v["attrs"]["id"]:digest(content[v["start"]:v["end"]]) for v in items if v["attrs"].get("id")}
    pre,post = identity(raw,original),identity(patched,checked)
    for key in keep:
        require(key in pre and pre[key]==post.get(key), "指定保护的子树被改写或不存在 "+key)
    def uses(nodeset):
        found = set()
        for item in nodeset:
            for k,v in item["attrs"].items():
                if k.split(":")[-1]=="href" and v.startswith("#"):
                    found.add(v[1:])
            for v in list(item["attrs"].values())+[item["text"] if item["tag"]=="style" else ""]:
                found.update(re.findall(r"""url\(\s*["']?#([^)"'\s]+)""",v))
        return found
    dangling = uses(checked)-set(post)
    require(not dangling-(uses(original)-set(pre)), "改后引用失效 "+str(sorted(dangling)[:6]))
    if dangling:
        audit["warnings"].append("原稿已有未解析引用 "+str(sorted(dangling)[:6]))
    audit["identity"] = dict(kept_sha256={k:post[k] for k in keep},
            unchanged_id_subtrees=sum(post.get(k)==v for k,v in pre.items()),
            changed_id_subtrees=[k for k,v in pre.items() if k in post and post[k]!=v],
            added=sorted(post.keys()-pre.keys()),removed=sorted(pre.keys()-post.keys()))
    audit["byte_ranges"] = [dict(start=a,end=b,before=digest(raw[a:b]),after=digest(repl),
                                  new_length=len(repl)) for a,b,repl in patches]
    audit.update(changes=changes, original_bytes=len(raw), unchanged_bytes=kept+len(raw)-cursor,
                 original_nodes=len(original), final_nodes=len(checked), patches=len(patches))
    return patched


def resolve_edits(cfg, base, audit):
    """Bind an existing text or rectangle to a source cell, in local SVG user units."""
    edits = cfg.get("edits", [])
    if not any("bind" in e for e in edits):
        return edits
    sid, records = table(cfg, base, audit)
    data = dict(records)
    resolved = []
    for item in edits:
        if "bind" not in item:
            resolved.append(item)
            continue
        ref = item["bind"]
        require(("row" in ref) != ("key" in ref),"绑定用 row 或 key 二选一")
        if "key" in ref:
            matches = [i for i,record in records if ref["key"] and
                       all(record.get(k)==str(v) for k,v in ref["key"].items())]
            require(len(matches)==1,f"绑定 {ref['key']} 命中 {len(matches)} 条")
            row = matches[0]
        else:
            row = ref["row"]
        col = ref["column"]
        require(row in data and data[row].get(col), f"绑定源单元格缺失，第 {row} 行 {col}")
        value = data[row][col]
        target = ref.get("target", "text")
        edit = dict(item, resolved=dict(source=sid, row=row, column=col, raw=value))
        def scaled(val, opts):
            d0,d1 = map(float, opts["domain"])
            s0,s1 = map(float, opts["range"])
            offset = number(opts.get("offset",0), "offset")
            require(d0 != d1 and s0 != s1 and all(map(math.isfinite,[d0,d1,s0,s1])), "标定范围退化")
            fraction = (val-d0)/(d1-d0)
            require(0 <= fraction <= 1, f"第 {row} 行 {col} 或基线超出原坐标轴")
            return s0+fraction*(s1-s0)+offset
        if target in ("fill","stroke"):
            mapped = ref["colors"].get(value)
            require(mapped and re.fullmatch("#[0-9A-Fa-f]{6}",mapped),f"类别 {value} 未给出 #RRGGBB")
            dest = "style" if ref.get("inline") else "set"
            require(target not in edit.get(dest,{}),"颜色绑定与手工属性修改冲突")
            edit[dest] = {**edit.get(dest,{}),target:mapped}
        elif target == "text":
            require("text" not in item, "text 与绑定重复")
            shown = format(number(value,col), ref["format"]) if "format" in ref else value
            edit["text"] = ref.get("prefix","")+shown+ref.get("suffix","")
            if "position" in ref:
                opts = ref["position"]
                attr = opts["attr"]
                require(attr in ("x","y") and attr not in edit.get("set",{}), "标签位置须为未另指定的 x 或 y")
                edit["set"] = {**edit.get("set",{}),attr:format(scaled(number(value,col),opts),".12g")}
        else:
            require(target in ("bar_y","bar_x","cx","cy","x","y","x1","x2","y1","y2"), "未知 bind.target")
            pos = scaled(number(value,col),ref)
            if target.startswith("bar_"):
                zero = scaled(number(ref.get("baseline",0), "baseline"),ref)
                attrs = {target[-1]:min(pos,zero), "height" if target == "bar_y" else "width":abs(pos-zero)}
            else:
                attrs = {target:pos}
            current = edit.get("set", {})
            require(not set(attrs).intersection(current), "绑定与手工属性修改冲突")
            edit["set"] = {**current, **{k:format(v, ".12g") for k,v in attrs.items()}}
        resolved.append(edit)
    return resolved
