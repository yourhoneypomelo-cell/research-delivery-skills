"""Uncompressed diagrams.net XML: connected vertices, editable text and bounded link rows."""
from xml.etree import ElementTree as ET
from exports import xml, cite, wording
from paperio import require


def drawio(doc,layout):
    def tr(zh,en):
        return wording(doc,zh,en)
    root=ET.Element("mxfile",compressed="false")
    ev={e["id"]:cite(e,doc["lang"]=="en") for e in doc["evidence"]}
    nodes={n["id"]:n for n in doc["nodes"]}
    def notes(row):
        return "\n".join(filter(None,[row.get("note",row.get("reason",""))]+[s+" · "+ev[s] for s in row["refs"]]))
    def sheet(k,title,height):
        page=ET.SubElement(root,"diagram",id="p"+str(k),name=f"{k:02d}  {title}")
        model=ET.SubElement(page,"mxGraphModel",grid="1",gridSize="10",page="1",pageScale="1",
                            pageWidth="1440",pageHeight=str(height),background="#F6F8F9")
        layer=ET.SubElement(model,"root")
        ET.SubElement(layer,"mxCell",id="0")
        ET.SubElement(layer,"mxCell",id="1",parent="0")
        return layer
    def vertex(layer,uid,title,x,y,w,h,style,tip=""):
        params={"label":title,"id":uid}
        if tip:
            params["tooltip"]=tip
        obj=ET.SubElement(layer,"object",params)
        cell=ET.SubElement(obj,"mxCell",vertex="1",parent="1",
                           style="whiteSpace=wrap;overflow=visible;html=0;fontFamily=Helvetica;verticalAlign=middle;"+style)
        ET.SubElement(cell,"mxGeometry",{"x":str(x),"y":str(y),"width":str(w),"height":str(h),"as":"geometry"})
        return obj
    def edge(layer,uid,a,b,color,waypoints=(),label="",directed=False):
        style=("html=0;startArrow=none;endArrow="+("block" if directed else "none")+
               ";exitX=1;exitY=0.5;entryX=0;entryY=0.5;exitPerimeter=1;entryPerimeter=1;rounded=0;"
               "strokeWidth=2;strokeColor="+color+";fontSize=16;fontColor="+color+";labelBackgroundColor=#F6F8F9;")
        c=ET.SubElement(layer,"mxCell",id=uid,value=label,edge="1",parent="1",source=a,target=b,style=style)
        ge=ET.SubElement(c,"mxGeometry",{"relative":"1","as":"geometry"})
        if waypoints:
            pts=ET.SubElement(ge,"Array",{"as":"points"})
            for x,y in waypoints:
                ET.SubElement(pts,"mxPoint",x=str(x),y=str(y))
        return c
    text="text;align=left;whiteSpace=nowrap;strokeColor=none;fillColor=none;fontColor=#183448;"
    panel="rounded=1;arcSize=12;align=left;spacing=10;strokeWidth=1.5;"
    for data in layout["tree_sheets"]:
        section=data["section"]
        layer=sheet(data["page"],section,data["height"])
        for j,t in enumerate(data["labels"]):
            vertex(layer,"title"+str(j),t["s"],t["x"],t["y"]-t["size"]-3,t["w"],t["size"]+7,
                   text+"fontSize="+str(t["size"])+";")
        for item in data["boxes"]:
            i=item["id"]
            n=nodes[i]
            style=(panel+"strokeColor="+item["color"]+";fillColor="+item["fill"]+
                   ";fontSize=16;fontColor="+("#FFFFFF" if n["kind"]=="topic" else "#183448")+";")
            obj=vertex(layer,"v-"+i,item["text"],item["x"],item["y"],item["w"],item["h"],style,notes(n))
            obj.set("nodeID",i)
            obj.set("kind",n["kind"])
            obj.set("refs"," ".join(n["refs"]))
        for rec in data["routes"]:
            edge(layer,"edge-"+rec["b"],"v-"+rec["a"],"v-"+rec["b"],"#628392",rec["points"][1:-1])
    named={e["id"]:e for e in doc["links"]}
    for data in layout["relation_sheets"]:
        layer=sheet(data["page"],data["section"],data["height"])
        for j,t in enumerate(data["labels"]):
            vertex(layer,"title"+str(j),t["s"],t["x"],t["y"]-t["size"]-3,t["w"],t["size"]+7,
                   text+"fontSize="+str(t["size"])+";")
        for row in data["rows"]:
            i=row["id"]
            e=named[i]
            y,head,h=row["y"],row["head"],row["height"]
            for pos,side in enumerate(("from","to")):
                n=nodes[e[side]]
                obj=vertex(layer,i+"-"+side,row["ends"][pos],48+pos*896,y,448,head,
                           panel+"strokeColor=#457E85;fillColor=#FFFFFF;fontSize=16;fontColor=#183448;",notes(n))
                obj.set("refNode",n["id"])
            desc=i+"   "+e["level_label"]+"   "+e["relation"]
            c=edge(layer,"link-"+i,i+"-from",i+"-to",row["color"],label=desc,directed=e["directed"])
            c.set("linkID",i)
            c.set("relation",e["type"])
            v=vertex(layer,"reason-"+i,row["reason"],48,y+head,1344,h-head,text+"fontSize=16;",notes(e))
            v.set("refs"," ".join(e["refs"]))
    data=xml(root)
    read=ET.fromstring(data)
    allnodes=set()
    tree=set()
    linked={}
    for page in read:
        layer=page.find("mxGraphModel/root")
        ids={obj.get("id")for obj in layer}
        require(len(ids)==len(layer),"drawio 页内 ID 冲突")
        for obj in layer:
            if obj.get("nodeID"):
                allnodes.add(obj.get("nodeID"))
            if obj.get("edge"):
                a,b=obj.get("source"),obj.get("target")
                require(a in ids and b in ids,"drawio 连接丢失")
                if obj.get("linkID"):
                    linked[obj.get("linkID")]=(layer.find(f"object[@id='{a}']").get("refNode"),
                                              layer.find(f"object[@id='{b}']").get("refNode"),
                                              "endArrow=block" in obj.get("style"))
                else:
                    tree.add((a[2:],b[2:]))
    require(set(nodes)==allnodes and tree=={(e["from"],e["to"]) for e in doc["hierarchy"]},"drawio 层级与数据不符")
    require(linked=={e["id"]:(e["from"],e["to"],e["directed"]) for e in doc["links"]},"drawio 关系丢失")
    return data
