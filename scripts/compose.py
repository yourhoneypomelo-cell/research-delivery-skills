"""Compile a story to native objects on actual template layouts, or patch a starting deck in place in memory."""
import uuid
import re
from package import (Package, MAIN, tag, root, tree, placeholder, one, first, allof, kids, attr, add, drop,
                     notes_frame, sha, require)
from shapes import (shapes,idof,idx,role,ph,nextid,boxof,move,inspect_shape,textof,note_text,
                    read_slide,fit,table,picture,textbox,body,span)
from proof import art
from paperio import relative


def within(o, size):
    x,y,w,h = o
    return min(x,y)>=-.01 and min(w,h)>0 and x+w<=size[0]+.01 and y+h<=size[1]+.01


def risks(row,size):
    visible = []
    for s in row["shapes"]:
        if not any(s.get(k) for k in ("text","image","table","chart","group_text")):
            continue
        box = s["box"]
        k = s["id"]
        if not box or not within(box,size):
            row["warnings"].append(f"shape {k} outside slide or geometry unknown")
            continue
        x,y,w,h = box
        for oid,(a,b,c,d) in visible:
            overlap = max(0,min(x+w,a+c)-max(x,a))*max(0,min(y+h,b+d)-max(y,b))
            if overlap > .04*min(w*h,c*d):
                row["warnings"].append(f"check overlap between {oid} and {k}")
        visible.append((k,box))
    if not visible:
        row["warnings"].append("no measured visible objects")
    if row["hidden"] and not row["backup"]:
        row["warnings"].append("main slide hidden from playback")


def pick(shapes_, key, val):
    found = [s for s in shapes_ if (idof(s) if key=="id" else idx(s))==val]
    require(len(found)<=1,f"ambiguous {key}={val}, use shape id")
    return found[0] if found else None


def patch_table(s, rows, spec):
    trs = kids(first(s,"a:tbl"),"a:tr")
    require(trs and len(rows)==len(trs),"native table size differs, use replace:true to rebuild it")
    for tr,row in zip(trs,rows):
        cells = kids(tr,"a:tc")
        require(len(row)==len(cells),"native column count mismatch")
        for c,v in zip(cells,row):
            if v is not None:
                require(not any(attr(c,k) for k in ("gridSpan","rowSpan","vMerge","hMerge")),
                        "preserve merged cells with null")
                body(c,str(v),spec)


class Page:
    def __init__(self, pkg, part, pair, story, p, row, old):
        self.pkg,self.part,self.pair = pkg,part,pair
        self.story,self.p,self.row = story,p,row
        self.cfg = story.cfg
        self.slide = pkg.edit(part)
        self.tree = first(self.slide,"p:spTree")
        self.layout = pkg.node(pkg.layouts[pair])
        self.master = pkg.node(pkg.masters[pair[0]])
        self.slots = shapes(self.layout)
        self.warn = row["warnings"]
        self.touched = set()
        self.old = old
        self.row["changes"] = []
        self.font = p.get("font",self.cfg.get("font"))
        self.w,self.h = pkg.size
        self.pt = {**dict(title=31 if self.w>=12 else 27,body=21,caption=13,table=18),
                   **self.cfg.get("pt",{}),**p.get("pt",{})}

    def target(self,spec):
        keys = [k for k in ("id","ph","box") if k in spec]
        require(len(keys)==1,"use one target: id, ph or box")
        k = keys[0]
        if k=="box":
            return None,spec["box"]
        s = pick(shapes(self.slide),k,spec[k])
        if s is None and k=="ph":
            slot = pick(self.slots,k,spec[k])
            require(slot is not None,f"no layout placeholder {spec[k]}")
            s = placeholder(nextid(self.slide),role(slot),idx(slot),attr(first(slot,"p:cNvPr"),"name"))
            ph(s).parentNode.replaceChild(ph(slot).cloneNode(True),ph(s))
            add(self.tree,s,("p:extLst",))
        require(s is not None,f"no shape {k}={spec[k]}")
        return s,spec.get("move") or boxof(s,self.layout,self.master)

    def apply(self,spec,kind="item"):
        modes = [k for k in ("text","image","pdf","table","remove","keep") if k in spec]
        require(len(modes)==1,f"choose text, image, pdf, table, remove or keep: {list(spec)}")
        mode = modes[0]
        s,box = self.target(spec)
        ident = idof(s) if s else max(nextid(self.slide),max(self.touched or [0])+1)
        require(ident not in self.touched,f"duplicate object {ident}, use title:null to edit title directly")
        self.touched.add(ident)
        old = next((o for o in self.old.get("shapes",[]) if o["id"]==ident),None)
        change = dict(id=ident,operation=mode if old else "add "+mode)
        if old and mode!="keep":
            change["before"] = old
        if mode=="remove":
            require(s is not None and spec["remove"] is True,"remove requires existing object and true")
            require(not any(attr(x,"spid")==str(ident) for x in allof(self.slide,"p:spTgt")),
                    "animation targets this object, preserve or repair it manually")
            drop(s)
            self.row["changes"].append(change)
            return
        refs = self.story.refs(spec,self.row["refs"])
        self.row["all_refs"] += refs
        name = spec.get("name") or attr(first(s,"p:cNvPr"),"name") or f"{kind} {ident}"
        desc = spec.get("alt") or self.story.caption(refs)
        binding = dict(id=ident,role=kind,refs=refs,sources=self.story.locs(refs))
        if mode=="keep":
            require(s and spec["keep"] is True,"keep requires existing object and true")
            if spec.get("move"):
                move(s,box)
                change["operation"] = "move"
        elif mode=="text":
            fresh = s is None
            if fresh:
                s = add(self.tree,textbox(ident,name,box),("p:extLst",))
            elif spec.get("move"):
                move(s,box)
            require(s.tagName=="p:sp","text target is not a simple text shape")
            text = spec["text"]
            style = dict(spec)
            if not spec.get("find"):
                if self.font:
                    style.setdefault("font",self.font)
                if fresh or spec.get("auto"):
                    style.setdefault("tight",True)
                    style.setdefault("plain",True)
                    style.setdefault("anchor","ctr")
                    style.setdefault("align","l")
                    if fresh or self.cfg.get("color"):
                        style.setdefault("color",self.cfg.get("color","tx1"))
                target = style.get("pt") or self.pt.get(kind,self.pt["body"])
                floor = min(target,{"caption":11,"title":20}.get(kind,16))
                available = list(box) if box else None
                if available:
                    available[3] -= style.get("gap",0)*text.count("\n")/72
                size,risky = fit(text,available,target,floor,pad=.05 if style.get("tight") else .24)
                if fresh or spec.get("auto"):
                    style.setdefault("pt",size)
                if risky or (spec.get("pt") and size<spec["pt"]):
                    self.warn.append(f"shape {ident}: predicted text wrap/overflow, shorten or enlarge")
            body(s,text,style)
        else:
            require(box is not None,"missing geometry, supply move or box")
            oldph = ph(s)
            if mode=="table":
                ts = {"font":self.font,**spec}
                themes = self.pkg.targets(self.pkg.masters[self.pair[0]],"theme")
                if themes and not ts.get("head_color"):
                    theme=self.pkg.node(themes[0])
                    accent=attr(first(first(first(theme,"a:clrScheme"),"a:accent1"),"a:srgbClr"),"val")
                    if len(accent)==6:
                        rgb=[int(accent[i:i+2],16)/255 for i in (0,2,4)]
                        lum=sum((v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)*w
                                for v,w in zip(rgb,(.2126,.7152,.0722)))
                        ts["head_color"]="lt1" if lum<.179 else "dk1"
                if "table" in self.cfg.get("pt",{}) or "table" in self.p.get("pt",{}):
                    ts.setdefault("pt",self.pt["table"])
                if first(s,"a:tbl") and not spec.get("replace"):
                    patch_table(s,spec["table"],ts)
                    if spec.get("move"):
                        move(s,box)
                    placed = s
                else:
                    placed = table(ident,name,box,oldph,spec["table"],desc,ts,self.warn)
            else:
                data,dims,origin = spec.get("_loaded") or art(self.story.inp,spec)
                placed,ppi = picture(self.pkg,self.part,ident,name,box,oldph,data,dims,desc)
                binding["asset"] = {**origin,"ppi":ppi}
                if ppi<120:
                    self.warn.append(f"object {ident} low display resolution {ppi} ppi, inspect fine labels")
                if not any(a["file"]==origin["file"] for r in refs for a in self.story.evidence[r]["anchors"]):
                    self.warn.append(f"image {ident} needs explicit source linkage to "+origin["file"])
                elif "physical_page" in origin:
                    locs=[a["loc"] for r in refs for a in self.story.evidence[r]["anchors"]
                          if a["file"]==origin["file"]]
                    pp={int(v) for loc in locs for v in re.findall(r"(?i)(?:^|\s)p\.?\s*(\d+)\b",loc)}
                    if pp and origin["physical_page"] not in pp:
                        self.warn.append(f"image {ident} crop page {origin['physical_page']} vs source pages {sorted(pp)}")
            if placed is not s:
                if s is not None:
                    self.tree.replaceChild(placed,s)
                else:
                    add(self.tree,placed,("p:extLst",))
            s = placed
        self.row["bindings"].append(binding)
        if change["operation"]!="keep":
            self.row["changes"].append(change)

    def title(self):
        title = self.p.get("title",self.row["claim"])
        if title is None:
            return
        slot = next((s for s in shapes(self.slide) if role(s) in ("title","ctrTitle")),None)
        if slot is None:
            slot = next((s for s in self.slots if role(s) in ("title","ctrTitle")),None)
        target = {"ph":idx(slot)} if slot else {"box":[.055*self.w,.28,.89*self.w,.82]}
        style = {**self.cfg.get("title_style",{}),**self.p.get("title_style",{})}
        if "title" in self.cfg.get("pt",{}) or "title" in self.p.get("pt",{}):
            style.setdefault("pt",self.pt["title"])
        if slot is None:
            style.setdefault("bold",True)
        elif not self.old and "pt" not in style:
            # Keep the template type system if possible, but long titles require deliberate fitting.
            area = boxof(slot,self.layout,self.master)
            if area and span(title)*36 > 72*(area[2]-.2):
                style.setdefault("pt",fit(title,area,self.pt["title"],20)[0])
        self.apply({**target,"text":title,**style},"title")

    def flow(self):
        p = self.p
        points = p.get("points",[])
        if isinstance(points,str):
            points = points.splitlines()
        visual = p.get("visual")
        cap = p.get("caption")
        if visual and visual.get("fallback") and ("pdf" in visual or "image" in visual):
            try:
                data=art(self.story.inp,visual)
                visual={**visual,"_loaded":data}
            except Exception as exc:
                name=visual.get("pdf") or visual.get("image")
                gap=dict(page=self.row["page"],asset=name,
                         status="missing_material" if name not in self.story.files else "read_failed",
                         reason=str(exc)[:280],used="supplied fallback")
                self.story.gaps.append(gap)
                self.warn.append(f"{name}: {gap['status']}, used supplied alternative. Review every mention.")
                visual=visual["fallback"]
                cap=visual.get("caption")
                require("table" in visual and "refs" in visual,"fallback needs verified table and refs")
        if not (points or visual or cap):
            return
        if self.old and not p.get("region"):
            require(p.get("reuse") is not None,"on from pages use targeted items, or specify reuse:ph or free region")
        slots = [s for s in self.slots if role(s) in ("obj","body","subTitle","pic","tbl","chart")
                 and boxof(s,None,self.master)]
        slots.sort(key=lambda s:boxof(s,None,self.master)[0])
        if p.get("reuse") is not None:
            slots = [pick(self.slots,"ph",p["reuse"])]
            require(slots[0] is not None,"reuse slot not found")
        if p.get("region"):
            slots = []
        default = [.055*self.w,1.45,.89*self.w,self.h-2.14]
        areas = [boxof(s,None,self.master) for s in slots]
        dual = len(areas)>=2 and points and visual and areas[0][0]+areas[0][2]<=areas[1][0]+.05
        area = list(p.get("region") or (areas[0] if areas else default))
        if not dual and len(areas)>=2 and areas[1][2]*areas[1][3]>areas[0][2]*areas[0][3]:
            area,slots = list(areas[1]),slots[1:]
        x,y,w,h = area
        refs = self.story.refs(visual or {},self.row["refs"])
        if cap is None and (visual or self.cfg.get("cite",True)) and not (slots and role(slots[0])=="subTitle"):
            cap = self.story.caption(refs)
        caph = .40 if cap else 0
        h -= caph
        require(h>.28,"content slot too small, set region or items")
        if dual:
            vb = list(areas[0])
            tb = list(areas[1])
            if role(slots[1]) in ("pic","tbl","chart"):
                vb,tb = tb,vb
                slots = [slots[1],slots[0]]
            vb[3] -= caph
            tb[3] -= caph
            vs,ts = slots[:2]
            capbox = [min(vb[0],tb[0]),max(vb[1]+vb[3],tb[1]+tb[3])+.055,
                      max(vb[0]+vb[2],tb[0]+tb[2])-min(vb[0],tb[0]),.33]
        else:
            vb,tb = [x,y,w,h],[x,y,w,h]
            vs = slots[0] if slots and not points else None
            ts = slots[0] if slots and role(slots[0]) not in ("pic","tbl","chart") else None
            if points and visual:
                split = p.get("split",.59)
                require(.28<split<.81,"split is visual width fraction")
                gap = min(.42,w*.04)
                vb = [x,y,w*split-gap/2,h]
                tb = [x+w*split+gap/2,y,w*(1-split)-gap/2,h]
                if slots and ts is None:
                    vs = slots[0]
            capbox = [x,y+h+.055,w,.33]
        def target(slot, box):
            return dict(ph=idx(slot),move=box) if slot is not None else dict(box=box)
        if visual:
            if "table" in visual:
                ht = min(vb[3],max(1,len(visual["table"])*.67))
                vb[1] += (vb[3]-ht)/2
                vb[3] = ht
            self.apply({**target(vs,vb),**visual},"visual")
        if points:
            require(isinstance(points,list) and all(isinstance(x,(str,dict)) for x in points),
                    "points is a list of strings or {text,refs}")
            msg,lines,all_refs=[],[],[]
            for j,x in enumerate(points,1):
                item=x if isinstance(x,dict) else dict(text=x)
                rr=self.story.refs(item,self.row["refs"])
                all_refs.extend(rr)
                msg.append(item["text"])
                lines.append(dict(point=j,text=item["text"],refs=rr,sources=self.story.locs(rr)))
                missing=self.story.unknown(item["text"],rr)
                if missing:
                    self.warn.append(f"point {j} numbers to review against {rr}: {missing}")
            msg = "\n".join(msg)
            style = dict(auto=True,lead=True,gap=14)
            if "body" in self.cfg.get("pt",{}) or "body" in p.get("pt",{}):
                style["pt"] = self.pt["body"]
            if ts is not None and role(ts)=="subTitle":
                style.update(align="ctr",lead=False)
            self.apply({**target(ts,tb),"text":msg,"refs":list(dict.fromkeys(all_refs)),**style,**self.cfg.get("body_style",{}),
                        **p.get("body_style",{})},"body")
            self.row["bindings"][-1]["points"]=lines
        if cap:
            self.apply(dict(box=capbox,text=cap,refs=refs,**self.cfg.get("caption_style",{})),"caption")

    def page_number(self):
        wanted=self.p.get("number",self.cfg.get("number",False))
        current=next((s for s in shapes(self.slide) if role(s)=="sldNum"),None)
        number=int(attr(self.pkg.main,"firstSlideNum","1"))+self.row["page"]-1
        if current is not None:
            # Update cached field values after reordering, leaving static text untouched.
            for fld in allof(current,"a:fld"):
                if attr(fld,"type").lower()=="slidenum" and first(fld,"a:t"):
                    val=first(fld,"a:t")
                    new=tag("a:t",None,str(number))
                    val.parentNode.replaceChild(new,val)
                    self.touched.add(idof(current))
                    self.row["changes"].append(dict(id=idof(current),operation="refresh slide number"))
            return
        if not wanted:
            return
        slot=next((s for s in self.slots if role(s)=="sldNum"),None)
        if not slot:
            self.warn.append("number requested but no sldNum layout slot. Position an item explicitly.")
            return
        current,_=self.target({"ph":idx(slot)})
        par=first(current,"a:p")
        add(par,tag("a:fld",{"id":"{"+str(uuid.uuid4()).upper()+"}","type":"slidenum"},
                    tag("a:rPr"),tag("a:t",None,str(number))))
        self.touched.add(idof(current))
        self.row["changes"].append(dict(id=idof(current),operation="add native slide number"))

    def compile(self):
        if "hidden" in self.p:
            self.slide.setAttribute("show","0" if self.p["hidden"] else "1")
        if self.p.get("map_ph"):
            for s in shapes(self.slide):
                key = str(idx(s))
                if key not in self.p["map_ph"]:
                    continue
                dest = self.p["map_ph"][key]
                slot = pick(self.slots,"ph",dest)
                require(slot is not None and ph(s) is not None,"map_ph needs a real target slot")
                ph(s).parentNode.replaceChild(ph(slot).cloneNode(True),ph(s))
                if self.p.get("align_ph") and s.tagName=="p:sp":
                    drop(one(one(s,"p:spPr"),"a:xfrm"))
                self.row["changes"].append(dict(id=idof(s),operation="remap slot",old=key,new=dest))
        self.title()
        self.flow()
        for j,item in enumerate(self.p.get("items",[]),1):
            try:
                self.apply(item)
            except Exception as ex:
                raise ValueError(f"items #{j}: {ex}") from ex
        self.page_number()
        for s in shapes(self.slide):
            if idof(s) not in self.touched and (textof(s) or s.tagName in ("p:pic","p:graphicFrame","p:grpSp")):
                if role(s) not in ("dt","sldNum","ftr"):
                    self.warn.append(f"retained object {idof(s)} not specifically bound, review or use keep")
            if ph(s) and not any(idx(x)==idx(s) for x in self.slots):
                self.warn.append(f"orphan placeholder {idx(s)} on shape {idof(s)}, inspect map_ph")
        self.row["speaker_notes"] = self.story.finalize(self.row)
        body(notes_frame(self.pkg,self.part),self.row["speaker_notes"],dict(plain=True,replace_rich=True))
        if self.old:
            self.row["notes_before"] = self.old["notes"]

    def validate(self,actual):
        require(actual["notes"]==self.row["speaker_notes"],"speaker notes readback mismatch")
        self.row.update({k:v for k,v in actual.items() if k!="notes"})
        byid = {s["id"]:s for s in actual["shapes"]}
        require(len(byid)==len(actual["shapes"]),"duplicate shape ids")
        for link in self.row["bindings"]:
            obj = byid[link["id"]]
            if "asset" in link:
                require(obj.get("sha256")==link["asset"]["embedded_sha256"],"image changed")
            if link["role"]=="caption":
                continue
            values = [obj.get("text",""),obj.get("group_text","")]
            values += [v for r in obj.get("table",[]) for v in r]+obj.get("chart_cache",[])
            nums = self.story.unknown("\n".join(values),link["refs"])
            if nums:
                self.warn.append(f"object {link['id']} numbers to reconcile {nums[:12]}")
        for obj in self.old.get("shapes",[]):
            if obj["id"] not in self.touched:
                now = byid[obj["id"]]
                for key in ("text","table","group_text","chart_cache","sha256"):
                    require(now.get(key)==obj.get(key),"untouched object changed "+str(obj["id"]))
        risks(self.row,self.pkg.size)
        for surface,layer in (("master",self.master),("layout",self.layout)):
            if surface=="master" and any(attr(n,"showMasterSp") in ("0","false") for n in (self.slide,self.layout)):
                continue
            for fixed in shapes(layer):
                if role(fixed) or not (textof(fixed) or fixed.tagName in ("p:pic","p:grpSp")):
                    continue
                area=boxof(fixed)
                if not area or area[2]*area[3]>.28*self.w*self.h:
                    continue
                x,y,w,h=area
                for obj in actual["shapes"]:
                    if not obj.get("box") or not any(obj.get(k) for k in ("text","table","image","chart")):
                        continue
                    a,b,c,d=obj["box"]
                    overlap=max(0,min(x+w,a+c)-max(x,a))*max(0,min(y+h,b+d)-max(y,b))
                    if overlap>.05*min(c*d,w*h):
                        self.warn.append(f"{surface} fixed object {idof(fixed)} may overlap shape {obj['id']}")


def assemble(story,path):
    cfg,inp = story.cfg,story.inp
    base = cfg.get("starter") or cfg.get("template")
    require(base,"supply template or starter; inspect first")
    pkg = Package(relative(inp,base))
    edits = bool(cfg.get("starter"))
    old = list(pkg.slides)
    keep = [x["from"] for x in cfg["pages"] if "from" in x]
    omit = cfg.get("omit",[])
    require(all(type(i) is int and 1<=i<=len(old) for i in keep+omit)
            and len(keep+omit)==len(set(keep+omit)),"from and omit need distinct original 1-based page numbers")
    if edits:
        require(sorted(keep+omit)==list(range(1,len(old)+1)),"account for every starter slide with from or omit")
    source = {i:read_slide(pkg,i) for i in keep}
    if edits and cfg.get("template"):
        tpl = Package(relative(inp,cfg["template"]))
        if pkg.style()!=tpl.style() or cfg.get("rebase"):
            require(cfg.get("rebase"),"different template; inspect and specify rebase:true and layout on each page")
            require(all("layout" in p for p in cfg["pages"]),"rebase needs layout on each page")
            if tpl.size!=pkg.size:
                require(cfg.get("resize"),"different sizes; set resize:true after remapping free objects")
                story.alerts.append("Page size changed. Inspect all retained free objects and groups.")
            pkg.graft(tpl)
    expected = pkg.style()
    pages,ordered = [],[]
    new_id = max([255]+[k for k,_ in old])+1
    for n,(p,row) in enumerate(zip(story.plans,story.pages),1):
        try:
            if "from" in p:
                src = p["from"]
                sid,part = old[src-1]
                original = source[src]
                pair = tuple(p.get("layout",original["layout"]))
                row.update(original_page=src,original_layout=original["layout"])
            else:
                pair = tuple(p["layout"])
                sid,part = new_id,pkg.unique("ppt/slides/slide")
                original = {}
                new_id += 1
                pkg.new(part,root("sld",tag("p:cSld",None,tree()),
                    tag("p:clrMapOvr",None,tag("a:masterClrMapping"))),"slide")
                row["original_page"] = None
            require(pair in pkg.layouts,"invalid layout [master,layout] "+str(pair))
            if pkg.targets(part,"slideLayout")!=[pkg.layouts[pair]]:
                pkg.link(part,"slideLayout",pkg.layouts[pair],True)
            page = Page(pkg,part,pair,story,p,row,original)
            page.compile()
            pages.append(page)
            ordered.append((sid,part))
        except Exception as e:
            raise ValueError(f"page {n}: {e}") from e
    if old!=ordered and (first(pkg.main,"p14:sectionLst") or first(pkg.main,"p:custShowLst")):
        story.alerts.append("Reordered deck: check original sections and custom shows. Stale groupings may be removed.")
    pkg.order(ordered)
    externals = pkg.save(path)
    actual = Package(path)
    require(expected==actual.style(),"template master/theme/layout design changed")
    require(actual.slides==ordered,"slide order or IDs did not survive")
    actual.reachable()
    for n,page in enumerate(pages,1):
        slide = read_slide(actual,n)
        require(tuple(slide["layout"])==page.pair,"layout binding lost")
        require(slide==read_slide(pkg,n),f"page {n} readback differs")
        page.validate(slide)
    return dict(design=expected,readback="matched",excluded=[i for i in range(1,len(old)+1) if i not in keep],
                external_relationships=externals,
                preserved_slide_ids=[sid for sid,_ in ordered if sid in {k for k,_ in old}])
