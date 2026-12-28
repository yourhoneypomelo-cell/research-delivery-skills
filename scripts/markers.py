"""Expand simple start/end markers for MuPDF's rendering stream. Never rewrite the deliverable."""
import copy
import math
import re
from xml.etree import ElementTree as ET
from chart import require,NUM,number
from paths import curve,numbers,pair

NS="http://www.w3.org/2000/svg"


def prop(node,name,default=None):
    inline=re.findall(r"(?:^|;)\s*"+re.escape(name)+r"\s*:\s*([^;]+)",node.get("style",""))
    return (inline[-1] if inline else node.get(name,default))


def tangent(elem,start):
    """Return a local point and angle for a straight, polygonal or open Bézier end."""
    tag=elem.tag.rsplit("}",1)[-1]
    if tag=="line":
        ps=[tuple(number(elem.get(c+i,0),"line") for c in "xy") for i in "12"]
        if not start:
            ps.reverse()
    elif tag=="polyline":
        ps=pair(elem.get("points"))
        if not start:
            ps.reverse()
    elif tag=="path":
        d=curve(elem.get("d"))[0]
        if start:
            d=curve(d)[0]
        parts=re.split(r"\s+([LCQA])\s+",d)
        require(parts[1]!="A","备用后端无法确定圆弧端点切线")
        ps=[tuple(numbers(parts[0][1:]))]
        run=numbers(parts[2])
        ps+=list(zip(run[::2],run[1::2]))
    else:
        raise ValueError("备用后端只展开 line、polyline 和开放 path 的标记")
    x,y=ps[0]
    direction=next(((u-x,v-y) for u,v in ps[1:] if (u,v)!=(x,y)),None)
    require(direction,"标记切线退化")
    dx,dy=direction
    return x,y,math.degrees(math.atan2(dy,dx) if start else math.atan2(-dy,-dx))


def expand(raw):
    if not re.search(rb"\bmarker(?:-(?:end|start|mid))?\s*[:=]",raw):
        return raw,0
    ET.register_namespace("",NS)
    ET.register_namespace("xlink","http://www.w3.org/1999/xlink")
    root=ET.fromstring(raw)
    markers={n.get("id"):n for n in root.findall(".//{*}marker")}
    parents={v:g for g in root.iter() for v in g}
    count=0
    for obj in list(root.iter()):
        tag=obj.tag.rsplit("}",1)[-1]
        if tag=="style":
            require(not re.search(r"\bmarker(?:-\w+)?\s*:",obj.text or ""),"备用后端不支持样式表中的 SVG 标记")
        require(prop(obj,"marker","none")=="none" and prop(obj,"marker-mid","none")=="none",
                "备用后端不支持 marker 缩写或中间标记")
        for which in ("start","end"):
            name="marker-"+which
            ref=prop(obj,name,"none").strip()
            if ref=="none":
                continue
            m=re.fullmatch(r"""url\(\s*['"]?#([^'"\s)]+)['"]?\s*\)""",ref)
            require(m and m[1] in markers,"备用后端无法解析标记 "+ref)
            marker=markers[m[1]]
            parent=parents[obj]
            def inherited(key,default):
                node=obj
                while node is not None:
                    if prop(node,key) is not None:
                        return prop(node,key).strip()
                    node=parents.get(node)
                return default
            x,y,angle=tangent(obj,which=="start")
            orient=marker.get("orient","0")
            if orient=="auto-start-reverse":
                angle+=180 if which=="start" else 0
            elif orient!="auto":
                angle=number(orient.removesuffix("deg"),"orient")
            units=marker.get("markerUnits","strokeWidth")
            require(units in ("userSpaceOnUse","strokeWidth"),"未知 markerUnits")
            sw=number(inherited("stroke-width","1").removesuffix("px"),"stroke-width") if units=="strokeWidth" else 1
            rx,ry=[number(marker.get(k,"0"),k) for k in ("refX","refY")]
            sx=sy=1
            if marker.get("viewBox"):
                _,_,w,h=numbers(marker.get("viewBox"))
                require(min(w,h)>0,"标记 viewBox 无效")
                sx=number(marker.get("markerWidth","3"),"markerWidth")/w
                sy=number(marker.get("markerHeight","3"),"markerHeight")/h
                aspect=marker.get("preserveAspectRatio","xMidYMid meet")
                if aspect!="none":
                    sx=sy=(max if "slice" in aspect else min)(sx,sy)
            require(sx>0 and sy>0 and sw>0,"标记缩放退化")
            transform=(f"{obj.get('transform','')} translate({x} {y}) rotate({angle}) "
                       f"scale({sx*sw} {sy*sw}) translate({-rx} {-ry})").strip()
            group=ET.Element("{"+NS+"}g",dict(transform=transform))
            for field in ("opacity","display","visibility"):
                if prop(obj,field) is not None:
                    group.set(field,prop(obj,field))
            for field in ("stroke","fill","stroke-width","stroke-linecap","stroke-linejoin","style"):
                if marker.get(field) is not None:
                    group.set(field,marker.get(field))
            require(len(marker),"空标记")
            for v in marker:
                group.append(copy.deepcopy(v))
            for desc in group.iter():
                desc.attrib.pop("id",None)
                for key,val in list(desc.attrib.items()):
                    desc.set(key,val.replace("context-stroke",inherited("stroke","none")).replace(
                        "context-fill",inherited("fill","black")))
            # Remove original references in this rendering clone even if the backend later supports them.
            obj.attrib.pop(name,None)
            if "style" in obj.attrib:
                obj.set("style",re.sub(r"(^|;)\s*"+name+r"\s*:[^;]*",r"\1",obj.get("style")))
            parent.insert(list(parent).index(obj)+1,group)
            count+=1
    return ET.tostring(root,encoding="utf8"),count
