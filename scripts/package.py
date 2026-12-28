"""Small OPC reader/editor for ordinary transitional PPTX/POTX. No installed Office SDK required."""
import hashlib
import posixpath
from pathlib import Path
from urllib.parse import unquote, quote
from xml.dom import minidom as dom
import re
from zipfile import ZipFile, ZIP_DEFLATED

from paperio import require

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PK = "http://schemas.openxmlformats.org/package/2006/relationships"
MIME = "application/vnd.openxmlformats-officedocument.presentationml."
MAIN = "ppt/presentation.xml"
CT = "[Content_Types].xml"
EMU = 914400
FACTORY = dom.Document()


def parse(raw):
    require(not re.search(br"<!\s*(?:DOCTYPE|ENTITY)", raw, re.I), "XML declarations not supported")
    return dom.parseString(raw).documentElement


def xml(node):
    return b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'+node.toxml(encoding="utf-8")


def tag(name, attrs=None, *children):
    el = FACTORY.createElement(name)
    for k, v in (attrs or {}).items():
        if v is not None:
            if k.startswith("r:"):
                el.setAttributeNS(R,k,str(v))
            else:
                el.setAttribute(k,str(v))
    for c in children:
        if c is not None:
            el.appendChild(FACTORY.createTextNode(c) if isinstance(c, str) else c)
    return el


def root(name, *children):
    return tag("p:"+name, {"xmlns:p":P, "xmlns:a":A, "xmlns:r":R}, *children)


def kids(n, name=None):
    return [x for x in n.childNodes if x.nodeType == dom.Node.ELEMENT_NODE
            and (name is None or x.tagName == name)] if n is not None else []


def one(n, name):
    return next(iter(kids(n, name)), None)


def allof(n, name):
    return list(n.getElementsByTagName(name)) if n is not None else []


def first(n, name):
    return next(iter(allof(n, name)), None)


def attr(n, key, default=""):
    return n.getAttribute(key) if n is not None and n.hasAttribute(key) else default


def add(n, child, before=()):
    nxt = next((x for x in kids(n) if x.tagName in before), None)
    n.insertBefore(child, nxt)
    return child


def drop(n):
    if n is not None and n.parentNode:
        n.parentNode.removeChild(n)


def textval(n):
    return "".join(x.data for x in n.childNodes if x.nodeType in (3, 4)) if n is not None else ""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def relfile(part):
    folder, name = posixpath.split(part)
    return posixpath.join(folder, "_rels", name+".rels")


def resolve(part, rel):
    target = unquote(attr(rel, "Target").split("#")[0])
    path = posixpath.normpath(posixpath.join(posixpath.dirname(part), target)).lstrip("/")
    require(path and not path.startswith("../"), "invalid internal target")
    return path


def retarget(part, rel, dest):
    rel.setAttribute("Target", quote(posixpath.relpath(dest, posixpath.dirname(part) or "."), safe="/._-"))


class Package:
    def __init__(self, path):
        with ZipFile(path) as z:
            require(len(set(z.namelist())) == len(z.namelist()), "duplicate parts")
            self.raw = {name:z.read(name) for name in z.namelist() if not name.endswith("/")}
        require(MAIN in self.raw and CT in self.raw, "need an actual PPTX/POTX file")
        require(not any(k.lower().endswith(("vbaproject.bin","vbadata.xml")) for k in self.raw),
                "macro-enabled package unsupported")
        self.edited = {}
        self.rels = {}
        self.types = parse(self.raw[CT])
        self.main = self.edit(MAIN)
        require(self.main.tagName=="p:presentation" and attr(self.main,"xmlns:p")==P,
                "need transitional PPTX with standard p, a, r prefixes")
        self.ctype(MAIN, MIME+"presentation.main+xml")
        self.ids = one(self.main, "p:sldIdLst")
        if self.ids is None:
            self.ids = add(self.main, tag("p:sldIdLst"), ("p:sldSz","p:notesSz","p:defaultTextStyle","p:extLst"))
        self.slides = [(int(attr(x,"id")),self.byid(MAIN,attr(x,"r:id"))) for x in kids(self.ids,"p:sldId")]
        sz = one(self.main, "p:sldSz")
        self.size = tuple(round(int(attr(sz,k))/EMU,5) for k in ("cx","cy"))
        self.designs()

    def designs(self):
        self.masters = []
        self.layouts = {}
        for i, m in enumerate(kids(one(self.main,"p:sldMasterIdLst"),"p:sldMasterId")):
            master = self.byid(MAIN,attr(m,"r:id"))
            self.masters.append(master)
            for j, layout in enumerate(kids(first(self.node(master),"p:sldLayoutIdLst"),"p:sldLayoutId")):
                self.layouts[i,j] = self.byid(master,attr(layout,"r:id"))
        require(self.layouts,"template has no real master layouts")

    def style(self):
        parts = {}
        for i, m in enumerate(self.masters):
            parts["master%d"%i] = sha(self.raw[m])
            for t in self.targets(m, "theme"):
                parts["theme%d"%i] = sha(self.raw[t])
        for (i,j),p in self.layouts.items():
            parts[f"layout{i}.{j}"] = sha(self.raw[p])
            require(self.targets(p,"slideMaster")==[self.masters[i]],"broken layout -> master")
        return dict(inches=list(self.size), parts=parts)

    def edit(self, part):
        if part not in self.edited:
            self.edited[part] = parse(self.raw[part])
        return self.edited[part]

    def node(self, part):
        return self.edited[part] if part in self.edited else parse(self.raw[part])

    def new(self, part, node, typ):
        self.edited[part] = node
        self.ctype(part,MIME+typ+"+xml")

    def ctype(self, part, ctype=None):
        for x in kids(self.types,"Override"):
            if unquote(attr(x,"PartName"))=="/"+part:
                if ctype:
                    x.setAttribute("ContentType",ctype)
                return attr(x,"ContentType")
        if ctype:
            add(self.types,tag("Override",{"PartName":"/"+quote(part,safe="/._-"),"ContentType":ctype}))
            return ctype
        ext = part.rsplit(".",1)[-1].lower()
        return next((attr(x,"ContentType") for x in kids(self.types,"Default")
                     if attr(x,"Extension").lower()==ext),None)

    def links(self, part):
        if part not in self.rels:
            file = relfile(part)
            self.rels[part] = parse(self.raw[file]) if file in self.raw else tag("Relationships",{"xmlns":PK})
        return self.rels[part]

    def rel(self, part, kind=None):
        return [x for x in kids(self.links(part),"Relationship") if not kind or attr(x,"Type").endswith("/"+kind)]

    def targets(self, part, kind):
        return [resolve(part,x) for x in self.rel(part,kind) if attr(x,"TargetMode")!="External"]

    def byid(self, part, ident):
        x = next((x for x in self.rel(part) if attr(x,"Id")==ident), None)
        require(x is not None, f"{part} missing relationship {ident}")
        return resolve(part,x)

    def link(self, part, kind, dest, replace=False):
        if replace:
            for old in self.rel(part,kind):
                drop(old)
        taken = {attr(x,"Id") for x in self.rel(part)}
        rid = next("rId"+str(k) for k in range(1,len(taken)+2) if "rId"+str(k) not in taken)
        x = add(self.links(part),tag("Relationship",{"Id":rid,"Type":R+"/"+kind}))
        retarget(part,x,dest)
        return rid

    def unique(self, prefix, suffix=".xml"):
        i = 1
        while prefix+str(i)+suffix in self.raw or prefix+str(i)+suffix in self.edited:
            i += 1
        return prefix+str(i)+suffix

    def layout(self, part):
        dest = self.targets(part,"slideLayout")
        return next((key for key,name in self.layouts.items() if [name]==dest),None)

    def graft(self, other):
        """Keep the starting deck graph. Import template design dependencies under distinct names."""
        moved = {}
        def transplant(src):
            if src in moved:
                return moved[src]
            require(src.startswith(("ppt/slideMasters/","ppt/slideLayouts/","ppt/media/","ppt/theme/",
                                    "ppt/embeddings/","ppt/charts/","ppt/diagrams/")),
                    "complex design dependency "+src)
            stem, suff = posixpath.splitext(src)
            dest = src if src not in self.raw else self.unique(re.sub(r"\d+$","",stem),suff)
            moved[src] = dest
            self.raw[dest] = other.raw[src]
            self.ctype(dest,other.ctype(src))
            for old in other.rel(src):
                r = add(self.links(dest),old.cloneNode(True))
                if attr(r,"TargetMode")!="External":
                    retarget(dest,r,transplant(resolve(src,old)))
            return dest
        for x in self.rel(MAIN,"slideMaster"):
            drop(x)
        current = one(self.main,"p:sldMasterIdLst")
        for x in list(kids(current)):
            drop(x)
        for i, x in enumerate(kids(one(other.main,"p:sldMasterIdLst"),"p:sldMasterId")):
            y = add(current,x.cloneNode(True))
            y.setAttributeNS(R,"r:id",self.link(MAIN,"slideMaster",transplant(other.masters[i])))
        if other.targets(MAIN,"theme"):
            self.link(MAIN,"theme",transplant(other.targets(MAIN,"theme")[0]),True)
        for key in ["p:sldSz","p:defaultTextStyle"]:
            old, wanted = one(self.main,key), one(other.main,key)
            if wanted is not None:
                if old is not None:
                    self.main.replaceChild(wanted.cloneNode(True),old)
                else:
                    add(self.main,wanted.cloneNode(True),("p:extLst",))
        self.size = other.size
        self.designs()
        require(self.style()==other.style(), "design import mismatch")

    def order(self, ordered):
        copy_ids = {attr(el,"r:id"):el for el in kids(self.ids,"p:sldId")}
        for el in kids(self.ids):
            drop(el)
        paths = set(x[1] for x in ordered)
        links = {}
        for rel in self.rel(MAIN,"slide"):
            dest = resolve(MAIN,rel)
            if dest not in paths:
                drop(rel)
            else:
                links[dest] = attr(rel,"Id")
        for ident,path in ordered:
            rid = links.get(path) or self.link(MAIN,"slide",path)
            old = copy_ids.get(rid)
            add(self.ids,old if old and attr(old,"id")==str(ident) else tag("p:sldId",{"id":ident,"r:id":rid}))
        if ordered != self.slides:
            # Stale sections and custom shows otherwise reference removed slide identifiers.
            for el in allof(self.main,"p14:sectionLst"):
                ext = el.parentNode
                drop(ext if ext.tagName=="p:ext" else el)
            if paths != set(p for _,p in self.slides):
                drop(one(self.main,"p:custShowLst"))
        self.slides = ordered

    def reachable(self):
        seen, external = set(), []
        todo = [""]
        while todo:
            part = todo.pop()
            if part in seen:
                continue
            seen.add(part)
            if part:
                require(part in self.raw or part in self.edited,"missing dependency "+part)
            for rel in self.rel(part):
                if attr(rel,"TargetMode")=="External":
                    external.append((part,attr(rel,"Type").rsplit("/",1)[-1]))
                else:
                    todo.append(resolve(part,rel))
        return seen-{""}, external

    def save(self, path):
        # An old thumbnail can leak a sample/removed page.
        for rel in self.rel("","thumbnail"):
            drop(rel)
        live, external = self.reachable()
        extra = {p for p in live if p.startswith("ppt/slides/")} - {p for _,p in self.slides}
        require(not extra, "linked omitted slide retained, repair internal link: "+str(extra))
        for x in kids(self.types,"Override"):
            if unquote(attr(x,"PartName")).lstrip("/") not in live:
                drop(x)
        with ZipFile(path,"w",compression=ZIP_DEFLATED) as z:
            z.writestr(CT,xml(self.types))
            for p in sorted(live|{""}):
                if p:
                    data = xml(self.edited[p]) if p in self.edited else self.raw[p]
                    z.writestr(p,data)
                if self.rel(p):
                    z.writestr(relfile(p),xml(self.links(p)))
        return external


def tree(*shapes):
    return tag("p:spTree",None,tag("p:nvGrpSpPr",None,tag("p:cNvPr",{"id":1,"name":""}),
        tag("p:cNvGrpSpPr"),tag("p:nvPr")),tag("p:grpSpPr"),*shapes)


def placeholder(ident, typ, idx, name=None):
    return tag("p:sp",None,tag("p:nvSpPr",None,tag("p:cNvPr",{"id":ident,"name":name or typ}),
               tag("p:cNvSpPr"),tag("p:nvPr",None,tag("p:ph",{"type":typ,"idx":idx}))),
               tag("p:spPr"),tag("p:txBody",None,tag("a:bodyPr"),tag("a:lstStyle"),tag("a:p")))


def notes_frame(pkg, slide):
    masters = pkg.targets(MAIN,"notesMaster")
    if not masters:
        master = pkg.unique("ppt/notesMasters/notesMaster")
        def note_shape(i, role, idx, y, h):
            sh = placeholder(i, role, idx)
            size = first(pkg.main,"p:notesSz")
            w,h0 = int(attr(size,"cx","6858000")),int(attr(size,"cy","9144000"))
            add(one(sh,"p:spPr"),tag("a:xfrm",None,tag("a:off",{"x":w//12,"y":round(y*h0)}),
                                        tag("a:ext",{"cx":w*5//6,"cy":round(h*h0)})))
            return sh
        nm = root("notesMaster", tag("p:cSld",None,tree(note_shape(2,"sldImg",0,.05,.38),
                  note_shape(3,"body",1,.46,.50))),
                  tag("p:clrMap",dict(bg1="lt1",tx1="dk1",bg2="lt2",tx2="dk2",
                      hlink="hlink",folHlink="folHlink",**{"accent%d"%i:"accent%d"%i for i in range(1,7)})),
                  tag("p:notesStyle",None,tag("a:lvl1pPr",None,tag("a:buNone"),tag("a:defRPr",{"sz":1200}))))
        pkg.new(master,nm,"notesMaster")
        themes = pkg.targets(pkg.masters[0],"theme")
        if themes:
            # PowerPoint requires the notes master to own a separate theme part.
            source = themes[0]
            newtheme = pkg.unique("ppt/theme/theme")
            pkg.raw[newtheme] = pkg.raw[source]
            pkg.ctype(newtheme,pkg.ctype(source))
            for rel in pkg.rel(source):
                add(pkg.links(newtheme),rel.cloneNode(True))
            pkg.link(master,"theme",newtheme)
        rid = pkg.link(MAIN,"notesMaster",master)
        drop(one(pkg.main,"p:notesMasterIdLst"))
        add(pkg.main,tag("p:notesMasterIdLst",None,tag("p:notesMasterId",{"r:id":rid})),
            ("p:handoutMasterIdLst","p:sldIdLst","p:sldSz","p:notesSz"))
        masters = [master]
    roles = {attr(x,"type"):int(attr(x,"idx","0")) for x in allof(pkg.node(masters[0]),"p:ph")}
    dest = pkg.targets(slide,"notesSlide")
    if dest:
        name = dest[0]
        n = pkg.edit(name)
    else:
        name = pkg.unique("ppt/notesSlides/notesSlide")
        n = root("notes",tag("p:cSld",None,tree(placeholder(2,"sldImg",roles.get("sldImg",0)),
                 placeholder(3,"body",roles.get("body",1)))),
                 tag("p:clrMapOvr",None,tag("a:masterClrMapping")))
        pkg.new(name,n,"notesSlide")
        pkg.link(slide,"notesSlide",name)
        pkg.link(name,"slide",slide)
        pkg.link(name,"notesMaster",masters[0])
    for shape in allof(n,"p:sp"):
        if attr(first(shape,"p:ph"),"type")=="body":
            return shape
    ident = max([int(attr(x,"id")) for x in allof(n,"p:cNvPr")]+[1])+1
    return add(first(n,"p:spTree"),placeholder(ident,"body",roles.get("body",1)),("p:extLst",))
