"""Portable outline, native tree, and editable text graph. Rendered views live in atlas.py."""
import re
import hashlib
from xml.etree import ElementTree as ET
from paperio import require


def single(s):
    return " ".join(s.split())


def md(s):
    s = re.sub(r'([\\\x60*_[\]<>|~$])', r'\\\1', single(s))
    return re.sub(r'^(\d+)\.',r'\1\\.',s)


def locator(e):
    return e["file"]+" · "+e["loc"]


def wording(doc, zh, en):
    return en if doc["lang"]=="en" else zh


def cite(e, english=False):
    parts=[locator(e)]
    if e["quote"]:
        parts.append("“"+e["quote"]+"”")
    if e["method"]=="manual":
        parts.append(("Manual location · " if english else "人工定位 · ")+e["note"])
    return "   ".join(parts)


def headline(n):
    return n["id"]+" · "+n["kind_label"]+"   "+n["label"]


def tree_text(n):
    refs=" ["+", ".join(n["refs"])+"]" if n["refs"] else ""
    return n["id"]+" · "+n["kind_label"]+refs+"   "+n["label"]


def mm_id(k):
    # Stable across moves, renames and branch reordering. Use ASCII IDs for older editors.
    return "ID_"+str(int(hashlib.sha256(k.encode("utf-8")).hexdigest()[:15],16))


def statement(e):
    arrow = " → " if e["directed"] else " — "
    return e["id"]+" · "+e["level_label"]+"   "+e["from"]+arrow+e["relation"]+arrow+e["to"]


def markdown(d):
    def tr(zh,en):
        return wording(d,zh,en)
    root=d["nodes"][0]
    lines=["# "+md(root["label"]),""]
    props=[tr("对象","Audience")+" · "+md(d["reader"]) if d["reader"] else "",
           tr("用途","Purpose")+" · "+md(d["purpose"]) if d["purpose"] else "",
           md(d["version"])]
    if any(props):
        lines.extend(["   /   ".join(filter(None,props)),""])
    lines.extend([tr("缩进表示主题归属，箭头从左端指向右端，短横线表示对称关系。方括号内为出处编号。",
                     "Indentation groups topics. Arrows point from source to target. Dashes are symmetric. Brackets identify sources."),""])
    def badge(row):
        return ("  ["+", ".join(row["refs"])+"]") if row["refs"] else ""
    for n in d["nodes"]:
        prefix="    "*(len(n["path"])-1)
        refs=tr("关系","Links")+" "+", ".join(n["links"]) if n["links"] else ""
        lines.append(prefix+"- **"+md(n["id"])+"** · "+n["kind_label"]+"　"+md(n["label"])+badge(n)+("  /  "+md(refs) if refs else ""))
        if n["note"]:
            lines[-1]+="  —  "+md(n["note"])
    if d["links"]:
        lines+=["","## "+tr("关系与依据","Relations and evidence"),""]
        names={n["id"]:n["label"] for n in d["nodes"]}
        for link in d["links"]:
            lines+=["- **"+md(statement(link))+"**"+badge(link),
                    "    - "+md(names[link["from"]])+(" → " if link["directed"] else " — ")+md(names[link["to"]]),
                    "    - "+md(link["reason"])]
    if d["evidence"]:
        lines+=["","## "+tr("出处与使用位置","Source index"),""]
        for e in d["evidence"]:
            lines.append("- **"+md(e["id"])+"** · "+md(cite(e,d["lang"]=="en"))+"  /  "+tr("用于 ","Used by ")+md(", ".join(e["used_by"])))
    for k,title in [("issues",tr("待核与限制","Open issues and limits")),("changes",tr("修订记录","Changes"))]:
        if d[k]:
            lines+=["","## "+title,""]+["- "+md(line) for line in d[k]]
    return "\n".join(lines)+"\n"


def xml(element):
    data=ET.tostring(element,encoding="unicode")
    ET.fromstring(data)
    return '<?xml version="1.0" encoding="UTF-8"?>\n'+data+"\n"


def tree_xml(d, opml=False):
    """FreeMind 1.0.1 attributes carry details. OPML notes preserve endpoint IDs as text."""
    if opml:
        base=ET.Element("opml",version="2.0")
        ET.SubElement(ET.SubElement(base,"head"),"title").text=d["nodes"][0]["label"]
        parent=ET.SubElement(base,"body")
    else:
        base=parent=ET.Element("map",version="1.0.1")
    parts={None:parent}
    ev={e["id"]:cite(e,d["lang"]=="en") for e in d["evidence"]}
    edges={e["id"]:e for e in d["links"]}
    ids={n["id"]:mm_id(n["id"]) for n in d["nodes"]}
    require(len(set(ids.values()))==len(ids),"树文件内部标识冲突，请更换节点 ID")
    branches={}
    for n in d["nodes"]:
        k=n["id"]
        notes={}
        if not n["parent"]:
            for f in ("version","reader","purpose","issues","changes"):
                if d[f]:
                    notes[f]=" / ".join(d[f]) if isinstance(d[f],list) else d[f]
        if n["note"]:
            notes["note"]=n["note"]
        for code in n["refs"]:
            notes["source "+code]=ev[code]
        for j in n["links"]:
            edge=edges[j]
            notes["link "+j]=statement(edge)+" · "+edge["reason"]+" ["+", ".join(edge["refs"])+"]"
            for code in edge["refs"]:
                notes["source "+code]=ev[code]
        if opml:
            attr={"text":tree_text(n),"_note":"\n".join(a+" · "+b for a,b in notes.items())}
            parts[k]=ET.SubElement(parts[n["parent"]],"outline",attr)
            continue
        attrs={"ID":ids[k],"TEXT":tree_text(n)}
        if len(n["path"])==2:
            branches[k]=len(branches)
            attrs["POSITION"]="right" if branches[k]%2==0 else "left"
        parts[k]=node=ET.SubElement(parts[n["parent"]],"node",attrs)
        if n["parent"]:
            tone=("#08776c","#3c60a1","#92501c","#745397","#a6374b")[branches[n["path"][1]]%5]
            ET.SubElement(node,"edge",COLOR=tone,STYLE="bezier")
        if len(n["path"])<3:
            ET.SubElement(node,"font",NAME="SansSerif",SIZE="19" if not n["parent"] else "15",BOLD="true")
        for a,b in notes.items():
            ET.SubElement(node,"attribute",NAME=a,VALUE=b)
    if not opml:
        for j,edge in enumerate(d["links"]):
            ET.SubElement(parts[edge["from"]],"arrowlink",ID="Arrow_"+mm_id(edge["id"]),
                          DESTINATION=ids[edge["to"]],STARTARROW="None",ENDARROW="Default" if edge["directed"] else "None",
                          COLOR="#a33b38" if edge["type"] in ("conflict","refutes") else "#35637c")
    result=xml(base)
    check_tree(d, result, opml)
    return result


def check_tree(d, data, opml=False):
    tree=ET.fromstring(data)
    tag="outline" if opml else "node"
    parent=tree.find("body") if opml else tree
    rows=list(parent.iter(tag))
    require(len(rows)==len(d["nodes"]),tag+" 节点数不一致")
    match={obj:n["id"] for n,obj in zip(d["nodes"],rows)}
    pair={match[child]:match.get(obj) for obj in [parent]+rows for child in obj.findall(tag)}
    for obj,n in zip(rows,d["nodes"]):
        require(obj.get("text" if opml else "TEXT")==tree_text(n) and pair[n["id"]]==n["parent"],tag+" 内容或归属不一致 "+n["id"])
    if not opml:
        byid={v.get("ID"):k for v,k in match.items()}
        back=sorted((match[obj],byid[j.get("DESTINATION")],j.get("ENDARROW")=="Default")
                    for obj in rows for j in obj.findall("arrowlink"))
        require(back==sorted((e["from"],e["to"],e["directed"])for e in d["links"]), "mm 关系未对上")


def mermaid(d):
    """Editable flowchart source. No directives, external links or active content."""
    def literal(s):
        return re.sub(r'["<>&#{}\x60\\|%]',lambda m:"#"+str(ord(m[0]))+";",single(s))
    lines=["flowchart LR"]
    keys={}
    for j,n in enumerate(d["nodes"]):
        keys[n["id"]]="v"+str(j)
        title=headline(n)+("   ["+" ".join(n["refs"])+"]" if n["refs"] else "")
        lines.append('  '+keys[n["id"]]+'["'+literal(title)+'"]')
        if n["parent"]:
            lines.append("  "+keys[n["parent"]]+" --- "+keys[n["id"]])
    for e in d["links"]:
        arrow="-.->" if e["directed"] else "-.-"
        val=" · ".join([e["id"],e["level_label"],e["relation"]," ".join(e["refs"])])
        lines.append('  '+keys[e["from"]]+" "+arrow+'|"'+literal(val)+'"| '+keys[e["to"]])
    return "\n".join(lines)+"\n"
