"""Read and write native DrawingML objects. Geometry reported in slide inches."""
import math
import re
import unicodedata
from package import (tag, kids, one, first, allof, attr, add, drop, textval, placeholder, sha, EMU,
                     require)


def shapes(node):
    return [x for x in kids(first(node,"p:spTree")) if x.tagName in
            ("p:sp","p:pic","p:graphicFrame","p:grpSp","p:cxnSp","mc:AlternateContent")]


def idof(sh):
    return int(attr(first(sh,"p:cNvPr"),"id","0"))


def nextid(node):
    return max([int(attr(x,"id","0")) for x in allof(node,"p:cNvPr")]+[1])+1


def ph(sh):
    return None if getattr(sh,"tagName","")=="p:grpSp" else first(sh,"p:ph")


def role(sh):
    return attr(ph(sh),"type","obj") if ph(sh) is not None else ""


def idx(sh):
    return int(attr(ph(sh),"idx","0")) if ph(sh) is not None else None


def geom(sh):
    trans = one(sh,"p:xfrm") or one(one(sh,"p:spPr"),"a:xfrm") or one(one(sh,"p:grpSpPr"),"a:xfrm")
    off, ext = one(trans,"a:off"), one(trans,"a:ext")
    if not off or not ext:
        return None
    return [round(int(attr(n,k,"0"))/EMU,4) for n,k in ((off,"x"),(off,"y"),(ext,"cx"),(ext,"cy"))]


def boxof(sh, layout=None, master=None):
    direct = geom(sh)
    if direct or ph(sh) is None:
        return direct
    if layout is not None:
        ls = next((s for s in shapes(layout) if idx(sh)==idx(s)),None)
        if ls is not None:
            return boxof(ls,None,master)
    roles = {"ctrTitle":"title","subTitle":"body","obj":"body","pic":"body","tbl":"body","chart":"body"}
    want = roles.get(role(sh),role(sh))
    return next((geom(s) for s in shapes(master) if role(s)==want and geom(s)),None)


def xfrm(box, name="a:xfrm"):
    require(box and len(box)==4 and min(box[2:])>0, "need a positive [x,y,width,height] in inches")
    x,y,w,h = [int(round(v*EMU)) for v in box]
    return tag(name,None,tag("a:off",dict(x=x,y=y)),tag("a:ext",dict(cx=w,cy=h)))


def move(sh, box):
    graphic = sh.tagName=="p:graphicFrame"
    parent = sh if graphic else one(sh,"p:spPr")
    require(parent is not None,"use a simple shape to set position")
    name = "p:xfrm" if graphic else "a:xfrm"
    old = one(parent,name)
    new = xfrm(box,name)
    if old is not None:
        for key in ("rot","flipH","flipV"):
            if old.hasAttribute(key):
                new.setAttribute(key,attr(old,key))
        parent.replaceChild(new,old)
    elif graphic:
        add(parent,new,("a:graphic","p:extLst"))
    else:
        parent.insertBefore(new,parent.firstChild)


def textof(sh):
    frame = one(sh,"p:txBody") or one(sh,"a:txBody")
    if frame is None:
        return ""
    return "\n".join("".join("\n" if x.tagName=="a:br" else textval(first(x,"a:t"))
                              for x in kids(p)) for p in kids(frame,"a:p"))


def note_text(pkg, part):
    links = pkg.targets(part,"notesSlide")
    if not links:
        return ""
    return "\n".join(textof(x) for x in shapes(pkg.node(links[0])) if role(x)=="body")


def inspect_shape(pkg, part, sh, layout, master, full=True):
    obj = dict(id=idof(sh),name=attr(first(sh,"p:cNvPr"),"name"),kind=sh.tagName.split(":")[-1],
               box=boxof(sh,layout,master))
    if ph(sh) is not None:
        obj.update(ph=idx(sh),role=role(sh))
    if textof(sh):
        obj["text"] = textof(sh) if full else textof(sh)[:85]
    if sh.tagName=="p:grpSp":
        obj["group_text"] = " ".join(textval(x) for x in allof(sh,"a:t"))
    if first(sh,"a:tbl"):
        rows = [[textof(c) for c in kids(r,"a:tc")] for r in kids(first(sh,"a:tbl"),"a:tr")]
        obj["table"] = rows if full else rows[:2]
    if first(sh,"c:chart"):
        chart = pkg.byid(part,attr(first(sh,"c:chart"),"r:id"))
        obj["chart"] = chart
        obj["chart_cache"] = [textval(v) for v in allof(pkg.node(chart),"c:v")][:400 if full else 8]
    blip = first(sh,"a:blip")
    if attr(blip,"r:embed"):
        image = pkg.byid(part,attr(blip,"r:embed"))
        obj["image"] = image
        obj["sha256"] = sha(pkg.raw[image])
    if full:
        obj["pt"] = sorted({int(attr(v,"sz"))/100 for t in ("a:rPr","a:defRPr")
                            for v in allof(sh,t) if attr(v,"sz").isdigit()})
        obj["font"] = sorted({attr(v,"typeface") for t in ("a:latin","a:ea") for v in allof(sh,t)})
    return obj


def read_slide(pkg, n, full=True):
    ident, part = pkg.slides[n-1]
    slide = pkg.node(part)
    pair = pkg.layout(part)
    require(pair is not None,f"slide {n} has no valid layout")
    layout,master = pkg.node(pkg.layouts[pair]),pkg.node(pkg.masters[pair[0]])
    notes = note_text(pkg,part)
    return dict(page=n,slide_id=ident,layout=list(pair),layout_name=attr(first(layout,"p:cSld"),"name"),
                hidden=attr(slide,"show") in ("0","false"), 
                shapes=[inspect_shape(pkg,part,s,layout,master,full) for s in shapes(slide)],
                notes=notes if full else notes[:120])


def inspect(pkg, full):
    result = dict(size_inches=pkg.size,masters=[],pages=[])
    for i, m in enumerate(pkg.masters):
        master = pkg.node(m)
        item = dict(master=i,layouts=[],fixed=[],styles={})
        for s in shapes(master):
            if not role(s) or full or role(s) in ("dt","sldNum","ftr"):
                item["fixed"].append(inspect_shape(pkg,m,s,None,None,full))
        for key in ("titleStyle","bodyStyle"):
            st = first(first(master,"p:"+key),"a:lvl1pPr")
            item["styles"][key] = dict(sz=attr(first(st,"a:defRPr"),"sz"),
                                        font=attr(first(st,"a:latin"),"typeface"))
        if pkg.targets(m,"theme"):
            theme = pkg.node(pkg.targets(m,"theme")[0])
            item["theme"] = {k:attr(first(first(theme,"a:"+k),"a:latin"),"typeface")
                             for k in ("majorFont","minorFont")}
            item["colors"] = {x.tagName[2:]:attr(kids(x)[0],"lastClr") or attr(kids(x)[0],"val")
                              for x in kids(first(theme,"a:clrScheme")) if kids(x)}
        for pair,p in pkg.layouts.items():
            if pair[0]!=i:
                continue
            layout = pkg.node(p)
            slots = [inspect_shape(pkg,p,s,None,master,full) for s in shapes(layout)]
            if not full:
                slots = [[s.get("ph"),s.get("role",s["name"]),s["box"]] for s in slots
                         if s.get("role") not in ("dt","ftr","sldNum")]
            item["layouts"].append(dict(layout=list(pair),name=attr(first(layout,"p:cSld"),"name"),
                                        type=attr(layout,"type"),slots=slots))
        result["masters"].append(item)
    for n in range(1,len(pkg.slides)+1):
        result["pages"].append(read_slide(pkg,n,full))
    return result


def span(text):
    return sum(1.0 if unicodedata.east_asian_width(c) in "FW" else
               .31 if c in " ,.'il!:;|()" else .82 if c in "W@M%" else .57 for c in text)


def fit(text, box, target, floor, pad=.20, leading=1.31):
    if not box:
        return target, True
    for pt in range(int(target),int(min(floor,target))-1,-1):
        width = max(1,(box[2]-pad)*72/pt)
        lines = sum(max(1, math.ceil(span(line)/width)) for line in text.split("\n"))
        if lines*pt*leading <= (box[3]-.06)*72:
            return pt,False
    return min(floor,target),True


def fontprops(rpr, spec):
    if spec.get("pt") is not None:
        rpr.setAttribute("sz",str(round(spec["pt"]*100)))
    if "bold" in spec:
        rpr.setAttribute("b","1" if spec["bold"] else "0")
    if spec.get("color"):
        color = spec["color"].lstrip("#")
        for c in kids(rpr):
            if c.tagName.endswith("Fill"):
                drop(c)
        kind = "srgbClr" if re.fullmatch("[0-9a-fA-F]{6}",color) else "schemeClr"
        add(rpr,tag("a:solidFill",None,tag("a:"+kind,{"val":color})),
            ("a:effectLst","a:latin","a:ea","a:cs","a:sym","a:hlinkClick","a:extLst"))
    if spec.get("font"):
        for fam in ("latin","ea"):
            ff = one(rpr,"a:"+fam)
            if ff is None:
                ff = add(rpr,tag("a:"+fam),("a:ea","a:cs","a:sym","a:hlinkClick","a:extLst"))
            ff.setAttribute("typeface",spec["font"])


def body(sh, text, spec):
    require(isinstance(text,str) and not re.search(r"[\x00-\x08\x0b-\x1f]",text),"plain text, use LF between paragraphs")
    frame = one(sh,"p:txBody") or one(sh,"a:txBody")
    require(frame is not None,"target is not a text object")
    if spec.get("find"):
        needle = spec["find"]
        require(textof(sh).count(needle)==1 and "\n" not in needle+text,"find needs one match in one paragraph")
        prior = textof(sh)
        for para in kids(frame,"a:p"):
            nodes = [one(r,"a:t") for r in kids(para,"a:r") if one(r,"a:t")]
            segment = "".join(textval(v) for v in nodes)
            if needle not in segment:
                continue
            start = segment.index(needle)
            end,pos = start+len(needle),0
            for node in nodes:
                s = textval(node)
                if pos < end and pos+len(s)>start:
                    new = s[:max(0,start-pos)] + (text if pos<=start else "") + s[max(0,end-pos):]
                    node.replaceChild(tag("a:t",None,new).firstChild,node.firstChild)
                pos += len(s)
            break
        require(textof(sh)==prior.replace(needle,text),"ambiguous rich text match, preserve object")
        return
    if not spec.get("replace_rich"):
        require(not any(first(frame,k) for k in ("a:hlinkClick","a:fld","m:oMath","a14:m")),
                "field/link/math in object, use find or preserve")
    bp = one(frame,"a:bodyPr")
    if spec.get("anchor") and bp:
        bp.setAttribute("anchor",spec["anchor"])
    if spec.get("tight") and bp:
        for k in ("lIns","rIns","tIns","bIns"):
            bp.setAttribute(k,"0")
        bp.setAttribute("wrap","square")
        for k in ("a:spAutoFit","a:normAutofit","a:noAutofit"):
            drop(one(bp,k))
        add(bp,tag("a:noAutofit"),("a:scene3d","a:sp3d","a:extLst"))
    prev = kids(frame,"a:p")
    for p in prev:
        drop(p)
    for i,line in enumerate(text.split("\n")):
        old = prev[min(i,len(prev)-1)] if prev else None
        pp, rp = one(old,"a:pPr"),one(one(old,"a:r"),"a:rPr")
        pp = pp.cloneNode(True) if pp is not None else tag("a:pPr")
        rp = rp.cloneNode(True) if rp is not None else tag("a:rPr")
        if spec.get("plain"):
            pp = tag("a:pPr",dict(marL=0,indent=0),tag("a:spcBef",None,tag("a:spcPts",dict(val=0))),
                tag("a:spcAft",None,tag("a:spcPts",dict(val=int(100*spec.get("gap",0)) if i+1<len(text.split("\n")) else 0))),
                tag("a:buNone"))
        if spec.get("align"):
            pp.setAttribute("algn",spec["align"])
        fontprops(rp,spec)
        if spec.get("lead") and i==0:
            rp.setAttribute("b","1")
        add(frame,tag("a:p",None,pp,tag("a:r",None,rp,tag("a:t",None,line))))
    require(textof(sh)==text,"text mismatch")


def textbox(ident, name, box):
    sh = placeholder(ident,"obj",0,name)
    drop(ph(sh))
    first(sh,"p:cNvSpPr").setAttribute("txBox","1")
    move(sh,box)
    return sh


def graphic(ident, name, box, oldph, desc):
    nv = tag("p:nvPr",None,oldph.cloneNode(True) if oldph else None)
    meta = tag("p:cNvPr",dict(id=ident,name=name,descr=desc))
    return meta,nv


def picture(pkg, part, ident, name, box, oldph, data, size, desc):
    x,y,w,h = box
    scale = min(w/size[0],h/size[1])
    dw,dh = size[0]*scale,size[1]*scale
    placed = (x+(w-dw)/2,y+(h-dh)/2,dw,dh)
    kind = "png" if data.startswith(b"\x89PNG") else "jpeg"
    asset = pkg.unique("ppt/media/image","."+kind)
    pkg.raw[asset] = data
    pkg.ctype(asset,"image/"+kind)
    rid = pkg.link(part,"image",asset)
    meta,nv = graphic(ident,name,box,oldph,desc)
    pic = tag("p:pic",None,tag("p:nvPicPr",None,meta,tag("p:cNvPicPr",None,
              tag("a:picLocks",dict(noChangeAspect=1))),nv),
              tag("p:blipFill",None,tag("a:blip",{"r:embed":rid}),tag("a:stretch",None,tag("a:fillRect"))),
              tag("p:spPr",None,xfrm(placed),tag("a:prstGeom",dict(prst="rect"),tag("a:avLst"))))
    return pic,round(1/scale)


def table(ident, name, box, oldph, rows, desc, spec, warnings):
    require(isinstance(rows,list) and rows and isinstance(rows[0],list) and rows[0] and
            all(isinstance(r,list) and len(r)==len(rows[0]) for r in rows),"need rectangular table")
    n,m = len(rows),len(rows[0])
    weights = spec.get("widths") or [max(3,min(20,max(span(str(r[j])) for r in rows)))**.72 for j in range(m)]
    require(len(weights)==m and min(weights)>0,"widths must give one positive weight per column")
    widths = [box[2]*w/sum(weights) for w in weights]
    size = spec.get("pt",19)
    for i,r in enumerate(rows):
        for j,v in enumerate(r):
            pt,risk = fit(str(v),[0,0,widths[j],box[3]/n],size,14)
            if risk:
                warnings.append("table R%dC%d may wrap, shorten or widen"%(i+1,j+1))
            if not spec.get("pt"):
                size = min(size,pt)
    meta,nv = graphic(ident,name,box,oldph,desc)
    grid = tag("a:tblGrid",None,*[tag("a:gridCol",{"w":round(w*EMU)}) for w in widths])
    tbl = tag("a:tbl",None,tag("a:tblPr",dict(firstRow=1,bandRow=1)),grid)
    for i,row in enumerate(rows):
        tr = add(tbl,tag("a:tr",{"h":round(box[3]*EMU/n)}))
        for j,v in enumerate(row):
            fill = tag("a:schemeClr",{"val":"accent1" if i==0 else "lt1"})
            if i and i%2==0:
                fill = tag("a:schemeClr",{"val":"accent1"},tag("a:tint",{"val":10000}))
            tc = add(tr,tag("a:tc",None,tag("a:txBody",None,tag("a:bodyPr"),tag("a:lstStyle")),
                tag("a:tcPr",dict(anchor="ctr",marL=65000,marR=65000,marT=20000,marB=20000),
                    tag("a:solidFill",None,fill))))
            body(tc,str(v),dict(pt=size,plain=True,font=spec.get("font"),bold=i==0 or j==0,
                color=spec.get("head_color","lt1") if i==0 else "dk1",align="l" if j==0 else "ctr"))
    return tag("p:graphicFrame",None,tag("p:nvGraphicFramePr",None,meta,tag("p:cNvGraphicFramePr"),nv),
               xfrm(box,"p:xfrm"),tag("a:graphic",None,tag("a:graphicData",
               {"uri":"http://schemas.openxmlformats.org/drawingml/2006/table"},tbl)))
