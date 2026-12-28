"""Compile a source-bound plan into editable, independently addressable SVG objects."""
import math
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from chart import choose_font
from paperio import require
from router import (Router, DIR, bounds, center, conflict, contains, cuts, grow, overlap,
                    place_label, port, segments, shifted, xy)

NS = "http://www.w3.org/2000/svg"
INK = "http://www.inkscape.org/namespaces/inkscape"
ET.register_namespace("", NS)
ET.register_namespace("inkscape", INK)
INK_COLOR = "#182F44"
COLORS = [("#E5F0FC","#205891"),("#DDF4ED","#127065"),("#FFF0D6","#8C551B"),
          ("#EFE9FA","#65449A"),("#FCE7DF","#A74434"),("#E9EFF2","#426073")]
# End shape, default stroke, default legend labels. Only explicit, reviewed edge types.
KINDS = {
    "flow": ("arrow","#325879","Flow","流向"),
    "sequence": ("arrow","#64469A","Sequence","先后顺序"),
    "activate": ("arrow","#007863","Activation","促进"),
    "inhibit": ("bar","#A13A32","Inhibition","抑制"),
    "association": ("line","#515F73","Association","关联"),
    "both": ("both","#22649A","Bidirectional","双向"),
}


def color(value):
    require(re.fullmatch("#[0-9a-fA-F]{6}",value), f"色值需为 #RRGGBB {value}")
    return value


def short(obj):
    key = obj.get("id")
    require(isinstance(key,str) and re.fullmatch(r"[\w.:+-]+", key),f"图元 id 无效 {key!r}，原名放 label")
    return key


def distinct(items, role):
    book = {short(o):o for o in items}
    require(len(book)==len(items),role+" 的 id 重复")
    return book


def num(v):
    return f"{v:.4f}".rstrip("0").rstrip(".") if isinstance(v,float) else str(v)


def el(parent,tag,**kwargs):
    return ET.SubElement(parent,"{"+NS+"}"+tag,
                         {k.replace("_","-"):num(v) for k,v in kwargs.items() if v is not None})


def layer(root, name):
    g = el(root,"g",id="layer-"+name)
    g.set("{"+INK+"}groupmode","layer")
    g.set("{"+INK+"}label",name)
    return g


def rect(parent,box,**attrs):
    l,t,r,b = box
    return el(parent,"rect",x=l,y=t,width=r-l,height=b-t,**attrs)


def text(parent,k,word,x,y,fs,ink=INK_COLOR,align="middle"):
    # Each line stays editable. Avoid CSS-only layout, markers and foreignObject.
    t = el(parent,"text",id=k,x=x,y=y,font_size=fs,text_anchor=align,fill=ink)
    t.text = word
    return t


def pts(points):
    return " ".join(num(x)+","+num(y) for x,y in points)


def arrow(parent,key,a,b,kind,ink,width):
    dx,dy = (v-u for u,v in zip(a,b))
    m = math.hypot(dx,dy)
    dx,dy = dx/m,dy/m
    x,y = b
    if kind == "bar":
        el(parent,"line",id=key,x1=x-8*dy,y1=y+8*dx,x2=x+8*dy,y2=y-8*dx,
           stroke=ink,stroke_width=width*1.6)
    elif kind != "line":
        triangle = [b,(x-dx*11-dy*5.5,y-dy*11+dx*5.5),(x-dx*11+dy*5.5,y-dy*11-dx*5.5)]
        el(parent,"polygon",id=key,points=pts(triangle),fill=ink)


def stroke(parent,k,points,style,weight,**attrs):
    g = el(parent,"g",id=k,**attrs)
    cap,ink = style["end"],style["stroke"]
    el(g,"polyline",id=k+"-shaft",points=pts(points),stroke=ink,stroke_width=weight,
       stroke_dasharray="7 5" if style.get("dashed") else None,stroke_linejoin="round",fill="none")
    arrow(g,k+"-end",points[-2],points[-1],cap,ink,weight)
    if cap=="both":
        arrow(g,k+"-start",points[1],points[0],cap,ink,weight)
    return g


def auto_cells(nodes, edges, vertical, sweep=False):
    """DFS drops back edges only for ranking. The actual edge list remains intact."""
    adj = {k:[] for k in nodes}
    indeg = dict.fromkeys(nodes,0)
    for e in edges.values():
        if e["kind"] not in ("association","both") and not e.get("feedback"):
            adj[e["from"]].append(e["to"])
            indeg[e["to"]]+=1
    state,order,parents = {},[],defaultdict(list)
    def visit(k):
        if k in state:
            return
        state[k] = 1
        for v in adj[k]:
            if state.get(v)!=1:
                visit(v)
                parents[v].append(k)
        state[k] = 2
        order.append(k)
    for k in sorted(nodes,key=lambda k:indeg[k]):
        visit(k)
    rank = {}
    for k in reversed(order):
        rank[k] = max((rank[p]+1 for p in parents[k]),default=0)
    columns = defaultdict(list)
    for i,k in enumerate(nodes):
        col = rank[k] if any(rank.values()) else i%math.ceil(len(nodes)**.5)
        columns[col].append(k)
    if sweep:
        # Rank only for layout. Never reverse a semantic edge to make a DAG.
        pos = {k:(i+.5)/len(keys) for keys in columns.values() for i,k in enumerate(keys)}
        for backward in (False,True,False):
            for c in sorted(columns,reverse=backward):
                keys = columns[c]
                def near(k):
                    neighbors = (adj if backward else parents)[k]
                    return (sum(pos[v] for v in neighbors)/len(neighbors)) if neighbors else pos[k]
                keys.sort(key=lambda k:(nodes[k].get("group",""),near(k)))
                for i,k in enumerate(keys):
                    pos[k] = (i+.5)/len(keys)
    cells = {}
    for c,keys in columns.items():
        for r,k in enumerate(keys):
            cells[k] = [r,c] if vertical else [c,r]
    return cells


class Drawing:
    def __init__(self,cfg,base,audit,refs):
        self.c,self.audit,self.refs = cfg,audit,refs
        self.warn = audit["warnings"]
        self.nodes = distinct(cfg["nodes"],"节点")
        require(self.nodes, "nodes 不能为空")
        self.groups = distinct(cfg.get("groups",[]),"分区")
        self.edges = distinct([{"id":"e"+str(i),**e} for i,e in enumerate(cfg.get("edges",[]),1)],"边")
        self.classes = cfg.get("classes",{})
        self.fs = cfg.get("font_size",18)
        self.sw = cfg.get("stroke_width",2.4)
        require(10<=self.fs<=38 and .5<=self.sw<=5,"字号或线宽超出图元布局范围")
        self.small = round(.87*self.fs,2)
        self.styles, self.tones, self.key = {},{},[]
        self.prepare()
        strings = [cfg.get("title",""),cfg.get("note","")]
        strings += [v.get("label","") for v in list(self.nodes.values())+list(self.groups.values())]
        strings += [self.edge_label(e) for e in self.edges.values()]+[item[-1] for item in self.key]
        require(all(isinstance(s,str) for s in strings),"所有标签应为字符串")
        self.font = cfg.get("font","sans-serif")
        try:
            from PIL import ImageFont
            self.font = choose_font(cfg,strings,base,audit)
            ref = ImageFont.truetype(audit["font"]["file"],size=100)
            self.width = lambda s,fs: math.ceil(ref.getlength(s)*fs*.01055+1)
        except (ImportError, OSError, ValueError) as ex:
            require(not cfg.get("font_file") and not cfg.get("font"), str(ex))
            self.warn.append("未验证字形，使用估算宽度，请确认字体、实图与字距 "+str(ex))
            self.width = lambda s,fs: math.ceil(sum(1.06 if unicodedata.east_asian_width(c) in "WF" else .68 for c in s)*fs)
        self.compose()

    def compose(self):
        """Keep explicit coordinates. Retry only when legibility or topology calls for it."""
        initial,base = self.c,self.audit
        anchored = any("cell" in n or "xy" in n for n in self.nodes.values())
        fixed = any(set(e).intersection({"ports","via","label_xy"}) for e in self.edges.values())
        swap = not (anchored or fixed or "direction" in initial)
        free = not (anchored or fixed)
        direction = initial.get("direction","LR")
        require(direction in ("LR","TB"),"direction 支持 LR 或 TB")
        candidates = [(direction,False,False,())]
        trials,best,first_error = [],None,None
        floor = initial.get("min_font_pt",6.5)
        budget = 8 if len(self.nodes)<=22 and len(self.edges)<=34 else 1
        if not initial.get("optimize",True):
            budget = 1
        tried = set()
        while candidates and len(trials)<budget:
            current = candidates.pop(0)
            if current in tried:
                continue
            tried.add(current)
            axis,compact,sweep,early = current
            self.c = dict(initial,direction=axis)
            self.compact,self.sweep,self.early = compact,sweep,early
            self.warn = list(base["warnings"])
            self.audit = dict(base,warnings=self.warn)
            trial = dict(direction=axis,compact=compact,sweep=sweep,early=early)
            trials.append(trial)
            try:
                self.layout()
                self.route()
                self.canvas()
                self.xml()
            except ValueError as exc:
                first_error = first_error or exc
                trial["error"] = str(exc)
                if swap and len(trials)==1:
                    candidates.append(("TB",False,True,()))
                if free and not sweep:
                    candidates.append((axis,False,True,()))
                continue
            issues = self.audit["geometry_readback"]["conflicts"]
            deficit = max(0,floor-self.audit["min_font_pt"])
            bends = sum(len(v["points"])-2 for v in self.routes.values())
            label_conflicts = sum("边注与线" in v for v in self.warn)
            crossings = sum(6 if "shared" in v else .4 if "close" in v else 1 for v in issues)
            score = (crossings+label_conflicts*2)*120+deficit*50+bends*.6+int(compact)*2
            score += max(0,self.mm[1]-self.mm[0]*1.45)*.25
            trial.update(min_font_pt=self.audit["min_font_pt"],bends=bends,conflicts=len(issues),
                         label_conflicts=label_conflicts,score=round(score,2))
            if best is None or score<best[0]:
                best = score,len(trials),dict(self.__dict__)
            if not issues and not label_conflicts and deficit<=0:
                break
            if len(trials)==1 and swap:
                candidates.append(("TB",False,False,()))
            if free and deficit>0 and not compact and "gap" not in initial:
                candidates.append((axis,True,sweep,()))
                if swap and axis=="LR":
                    candidates.append(("TB",True,sweep,()))
            if free and not sweep and (issues or label_conflicts):
                # A crossing-free order can still be illegible after reduction.
                candidates.append((axis,compact or (deficit>0 and "gap" not in initial),True,()))
            if issues and not early:
                # Re-route troublesome links before easy unconstrained ones.
                keys = tuple(dict.fromkeys(k for s in issues for k in s.split()[:3] if k in self.edges))
                if keys:
                    late = tuple(dict.fromkeys(s.split()[2] for s in issues if len(s.split())>=3 and s.split()[2] in self.edges))
                    candidates.append((axis,compact,sweep,late or keys))
            if not issues and deficit>0 and free and not compact and "gap" not in initial:
                candidates.insert(0,(axis,True,sweep,early))
        if best is None:
            raise first_error
        self.__dict__.update(best[2])
        base.update(self.audit)
        self.audit = base
        self.audit["layout_search"] = dict(selected=best[1],trials=trials)

    def prepare(self):
        ch = self.c.get("lang")=="zh"
        if self.c.get("title_src"):
            self.refs.bind("heading",dict(src=self.c["title_src"],label=self.c.get("title","")),"title")
        if self.c.get("note_src"):
            self.refs.bind("footnote",dict(src=self.c["note_src"],label=self.c.get("note","")),"note")
        for role,book in (("node",self.nodes),("group",self.groups)):
            for k,n in book.items():
                require(n.get("label","").strip(),f"{role}-{k} 缺 label")
                require("group" not in n or n["group"] in self.groups,f"{k} 引用不存在的 group")
                self.refs.bind(role+"-"+k,n,role)
        self.tones[None] = ("#F1F6FB","#416B90")
        used = {n["class"] for n in self.nodes.values() if "class" in n}
        require(used<=self.classes.keys(),f"classes 缺 {used-self.classes.keys()}")
        for i,(k,p) in enumerate(self.classes.items()):
            if k not in used:
                self.warn.append("类别未使用，未入图例 "+k)
                continue
            require(re.fullmatch(r"[\w.:+-]+",k),"class 键用稳定短名")
            bg,fg = COLORS[i%len(COLORS)]
            pair = color(p.get("fill",bg)),color(p.get("stroke",fg))
            require(pair not in self.tones.values(),"类别配色重复 "+k)
            self.tones[k] = pair
            self.key.append(("class",k,p["label"]))
            if self.c.get("legend",True):
                self.refs.bind("class-"+k,p,"class")
            else:
                for j,n in self.nodes.items():
                    if n.get("class")==k:
                        self.refs.bind("node-"+j,p,"class")
        custom = self.c.get("kinds",{})
        modes,seen,pairs = {},set(),defaultdict(list)
        for k,e in self.edges.items():
            require(e.get("from") in self.nodes and e.get("to") in self.nodes,f"{k} from/to 必须是存在的节点 id")
            kind = e.get("kind")
            require(kind in KINDS or kind in custom,f"{k} 需明确 kind，包含请用 group，自定义请给 kinds")
            end,fg,en,zh = KINDS.get(kind,(None,"#325879",None,None))
            style = dict(end=end,stroke=fg,label=zh if ch else en)
            style.update(custom.get(kind,{}))
            require(style["end"] in ("line","arrow","both","bar") and style["label"],kind+" 需要 end 与 label")
            require(not end or end==style["end"],kind+" 不能覆盖既定端点")
            require("end" not in e and "dashed" not in e and "stroke" not in e,"请用 kinds 统一设置端点、颜色和虚线")
            color(style["stroke"])
            tentative = e.get("tentative",False)
            require(type(tentative) is bool, "tentative 需要 true 或 false")
            if tentative:
                style["dashed"] = True
                style["label"] += "（待证）" if ch else " (proposed)"
            token = (style["end"],style["stroke"].lower(),bool(style.get("dashed")))
            require(modes.setdefault(token,style["label"])==style["label"],"不同含义使用相同线型，请区分颜色或端点")
            self.styles[k] = style
            if token not in seen:
                self.key.append(("edge",k,style["label"]))
                seen.add(token)
            self.refs.bind("edge-"+k,e,"edge")
            pairs[(e["from"],e["to"],e.get("condition",""))].append((k,kind))
        for pair,items in pairs.items():
            kinds = [kind for _,kind in items]
            if len(kinds)!=len(set(kinds)) or {"activate","inhibit"}<=set(kinds):
                self.warn.append(f"{pair} 关系重复或作用相反，请区分条件、主体和版本 {items}")
        self.audit["relation_reading"] = [dict(id=k,source=self.nodes[e["from"]]["label"],
            relation=self.styles[k]["label"],target=self.nodes[e["to"]]["label"],
            condition=e.get("condition",""),label=e.get("label","")) for k,e in self.edges.items()]
        if not self.c.get("legend",True):
            self.key = []

    def edge_label(self,e):
        return " · ".join(v for v in (e.get("label"),e.get("condition")) if v)

    def wrap(self,s,width):
        lines = []
        for block in s.split("\n"):
            line = ""
            for tok in re.findall(r"[\u3400-\u9fff]|[^\s\u3400-\u9fff]+|\s+",block):
                if line and self.width(line+tok,self.fs)>width:
                    lines.append(line.rstrip())
                    line = ""
                line += tok if line else tok.lstrip()
            if line.strip():
                lines.append(line.rstrip())
        return lines

    def layout(self):
        c = self.c
        auto = auto_cells(self.nodes,self.edges,c.get("direction")=="TB",self.sweep)
        sizes,cols,rows,cells = {},{},{},{}
        self.lines,self.shapes = {},{}
        for k,n in self.nodes.items():
            shape = n.get("shape","round")
            require(shape in ("round","rect","ellipse","circle","pill","diamond"),k+" 未知 shape")
            self.shapes[k] = shape
            tw = n.get("w",c.get("node_width",188))
            xfac,yfac = {"diamond":(1.95,2.1),"ellipse":(1.36,1.5),"circle":(1.34,1.45)}.get(shape,(1,1))
            lines = self.wrap(n["label"],tw/xfac-24)
            self.lines[k] = lines
            fw = math.ceil(max(self.width(s,self.fs) for s in lines)*xfac+32)
            fh = math.ceil((len(lines)*self.fs*1.28+n.get("glyph_h",0))*yfac+26)
            w,h = n.get("w",max(104 if self.compact else 130,fw)),n.get("h",max(60 if self.compact else 68,fh))
            require(w>=fw-6 and h>=fh-4,f"{k} 尺寸不足，至少约 {fw} × {fh}，可删除 w/h 自动计算")
            if shape=="circle":
                w=h=max(w,h)
            require(shape!="pill" or w>=h,k+" pill 宽度须大于高度")
            sizes[k] = w,h
            if "xy" not in n:
                col,row = xy(n.get("cell",auto[k]))
                cells[k] = col,row
                cols[col],rows[row] = max(cols.get(col,0),w),max(rows.get(row,0),h)
        def mid(sizes,gap):
            pos = {}
            x = 0
            for i in sorted(sizes):
                pos[i] = x+sizes[i]/2
                x += sizes[i]+gap
            return pos
        short = [78,78] if any(self.edge_label(e) for e in self.edges.values()) else [64,64]
        gapx,gapy = c.get("gap",short if self.compact and not self.groups else [116,116])
        X,Y = mid(cols,gapx),mid(rows,gapy)
        self.box = {}
        for k,n in self.nodes.items():
            w,h = sizes[k]
            if k in cells:
                i,j = cells[k]
                x,y = X[i]-w/2,Y[j]-h/2
            else:
                x,y = xy(n["xy"])
            b = (x,y,x+w,y+h)
            for a,other in self.box.items():
                require(not overlap(b,other,5),f"节点 {k} 与 {a} 重叠，改 cell 或 xy")
            self.box[k] = b
        self.frames,self.tabs,self.anc = {},{},{}
        for name,items in (("node",self.nodes),("group",self.groups)):
            for k,item in items.items():
                parents = []
                p = item.get("group")
                while p:
                    require(p not in parents,"分区包含循环 "+p)
                    parents.append(p)
                    p = self.groups[p].get("group")
                self.anc[name,k] = parents
        for k in sorted(self.groups,key=lambda x:-len(self.anc["group",x])):
            g = self.groups[k]
            kids = [b for j,b in self.box.items() if self.nodes[j].get("group")==k]
            kids += [b for j,b in self.frames.items() if self.groups[j].get("group")==k]
            require(kids,"空分区 "+k)
            pad = g.get("pad",26)
            l,t,r,b = grow(bounds(kids),pad)
            t -= self.fs+13
            r = max(r,l+self.width(g["label"],self.fs)+30)
            self.frames[k] = (l,t,r,b)
            self.tabs[k] = (l+6,t+4,l+self.width(g["label"],self.fs)+21,t+self.fs+14)
        for k,b in self.frames.items():
            for j,v in self.box.items():
                if k in self.anc["node",j]:
                    require(contains(b,v), k+" 未包住 "+j)
                else:
                    require(not overlap(b,v,6),f"分区 {k} 误包 {j}，将同组对象放在相邻格")
            for j,v in self.frames.items():
                if k!=j and j not in self.anc["group",k] and k not in self.anc["group",j]:
                    require(not overlap(b,v,5),f"同级分区 {k} / {j} 相交，调大 gap")

    def route(self):
        r = Router(self.box,self.shapes,self.tabs,self.frames)
        self.routes,self.labels = {},{}
        def priority(item):
            k,e = item
            d = math.dist(center(self.box[e["from"]]),center(self.box[e["to"]]))
            return (0 if e.get("via") else 1 if "ports" in e else 2 if k in self.early else 3,d)
        for k,e in sorted(self.edges.items(),key=priority):
            try:
                route = r.route(e)
            except ValueError as exc:
                raise ValueError(k+" "+str(exc)) from exc
            p = route["points"].copy()
            if self.styles[k]["end"]=="bar":
                p[-1] = shifted(p[-1],route["ports"][1],7)
            route.update(visible=p, style=self.styles[k], **{"from":e["from"],"to":e["to"]})
            self.routes[k] = route
        exclude = list(self.box.values())+list(self.tabs.values())+r.caps
        for l,t,x,b in self.frames.values():
            exclude.extend([(l-1,t,l+1,b),(x-1,t,x+1,b),(l,t-1,x,t+1),(l,b-1,x,b+1)])
        def length(k):
            return self.width(self.edge_label(self.edges[k]),self.small)
        for k in sorted(self.edges,key=lambda k:-length(k)):
            e = self.edges[k]
            label = self.edge_label(e)
            if not label:
                continue
            require("\n" not in label,k+" 边注用单行")
            box = place_label(self.routes[k]["visible"],(length(k)+6,self.small*1.3),
                              exclude,r.runs,e.get("label_xy"))
            if any(overlap(box,v,1) for v in exclude) or any(cuts(a,b,grow(box,1)) for a,b in r.runs):
                self.warn.append(k+" 边注与线或图元过近，请调整 label_xy / gap")
            self.labels[k] = box
            exclude.append(box)

    def canvas(self):
        c = self.c
        extent = list(self.box.values())+list(self.frames.values())+list(self.labels.values())
        for path in self.routes.values():
            extent.extend(grow((x,y,x,y),10) for x,y in path["points"])
        l,t,r,b = bounds(extent)
        title,note = c.get("title",""),c.get("note","")
        self.title_fs = self.fs*1.34
        sizes = [self.width(s,self.small)+56 for _,_,s in self.key]
        usable = max([r-l, self.width(title,self.title_fs), self.width(note,self.small)]+sizes)
        if self.key and usable < 410:
            usable = max(usable,min(410,sum(sizes)+22*(len(sizes)-1)))
        l -= (usable-(r-l))/2
        r = l+usable
        self.head = (l,t-26)
        if title:
            t -= self.title_fs+31
        self.legend = []
        if self.key:
            x,y = l,b+35
            for item,size in zip(self.key,sizes):
                if x+size > r+1:
                    y += self.small+15
                    x = l
                self.legend.append((x,y,*item))
                x += size+22
            b = y+self.small*.75
        self.foot = l,b+34
        if note:
            b += 40
        l,t,r,b = grow((l,t,r,b),c.get("margin",26))
        w,h = r-l,b-t
        mm = c.get("width_mm",min(180,220*w/h,round(w/self.fs*9.5*25.4/72,2)))
        mw,mh = c.get("size_mm",[mm,mm*h/w])
        require(0<mw<=2000 and 0<mh<=2000,"物理尺寸无效")
        scale = min(mw/w,mh/h)
        dx,dy = mw/scale-w,mh/scale-h
        self.view = l-dx/2,t-dy/2,w+dx,h+dy
        self.mm = mw,mh
        pt = scale*72/25.4
        small = self.small if self.labels or self.key or note else self.fs
        self.audit.update(size_mm=self.mm, min_font_pt=round(small*pt,3),
                          relation_width_pt=round(self.sw*pt,3),viewBox=self.view)
        if small*pt < c.get("min_font_pt",6.5):
            self.warn.append(f"最小文字约 {small*pt:.2f} pt，优先收短边注、折行或重排")
        if self.edges and self.sw*pt < c.get("min_line_pt",.45):
            self.warn.append("关系线偏细，请按目标线宽调整 stroke_width")

    def node(self,parent,k,n):
        box = self.box[k]
        l,t,r,b = box
        w,h = r-l,b-t
        x,y = center(box)
        shape = self.shapes[k]
        g = el(parent,"g",id="node-"+k,data_group=n.get("group"),data_class=n.get("class"))
        bg,fg = self.tones[n.get("class")]
        a = dict(id="shape-"+k,fill=bg,stroke=fg,stroke_width=1.9)
        if shape in ("ellipse","circle"):
            el(g,"ellipse",cx=x,cy=y,rx=w/2,ry=h/2,**a)
        elif shape=="diamond":
            el(g,"polygon",points=pts([(x,t),(r,y),(x,b),(l,y)]),**a)
        else:
            rect(g,box,rx={"round":10,"rect":0,"pill":h/2}[shape],**a)
        gh = n.get("glyph_h",0)
        if n.get("paths"):
            require(gh>0,k+" 自绘轮廓需给 glyph_h 和 paths")
            # Absolute path coordinates relative to the top-centre of the icon area.
            icon = el(g,"g",id="glyph-"+k,transform=f"translate({num(x)} {num(t+12)})")
            for i,p in enumerate(n["paths"]):
                require(re.fullmatch(r"[MmLlZzHhVvCcSsQqTtAa0-9.,eE+ \t\n-]+",p["d"]),"path 请给 d")
                el(icon,"path",id="part-"+k+"-"+str(i+1),d=p["d"],stroke=color(p.get("stroke",fg)),
                   fill=color(p["fill"]) if "fill" in p else "none",stroke_width=p.get("width",2))
        for i,line in enumerate(self.lines[k]):
            baseline = y+gh/2+self.fs*(.34+1.28*(i-(len(self.lines[k])-1)/2))
            text(g,"label-"+k+"-"+str(i+1),line,x,baseline,self.fs)

    def xml(self):
        root = ET.Element("{"+NS+"}svg",dict(width=num(self.mm[0])+"mm",height=num(self.mm[1])+"mm",
                          viewBox=" ".join(map(num,self.view)),version="1.1"))
        root.set("font-family",self.font)
        if self.c.get("title"):
            el(root,"title").text = self.c["title"]
        bg = layer(root,"regions")
        l,t,w,h = self.view
        if not self.c.get("transparent"):
            rect(bg,(l,t,l+w,t+h),id="paper",fill="#FFFFFF")
        for k,b in reversed(list(self.frames.items())):
            g = el(bg,"g",id="group-"+k,data_group=self.groups[k].get("group"))
            rect(g,b,id="boundary-"+k,fill=color(self.groups[k].get("fill","#F8FAFC")),
                 stroke="#96AABC",stroke_width=1.6,rx=12)
            text(g,"caption-"+k,self.groups[k]["label"],b[0]+14,b[1]+self.fs+7,self.fs,"#324E68","start")
        rels = layer(root,"relations")
        runs,bridges = [],[]
        for k,v in self.routes.items():
            g = stroke(rels,"edge-"+k,v["visible"],v["style"],self.sw,data_from=v["from"],data_to=v["to"],
                       data_kind=self.edges[k]["kind"],data_ports=v["ports"])
            # At interior crossings insert a short, editable clearance behind the upper shaft.
            # Do not cover endcaps, bends, dashed segments or transparent backgrounds.
            if self.c.get("bridges",True) and not self.c.get("transparent") and not v["style"].get("dashed"):
                for a,b in segments(v["visible"]):
                    for j,u,z in runs:
                        if conflict(a,b,u,z)!="cross":
                            continue
                        horizontal = a[1]==b[1]
                        x,y = (u[0],a[1]) if horizontal else (a[0],u[1])
                        if min(math.dist((x,y),q) for q in (a,b,u,z))<16:
                            continue
                        paper = "#FFFFFF"
                        for frame,bb in self.frames.items():
                            if contains(bb,(x,y,x,y)):
                                paper = self.groups[frame].get("fill","#F8FAFC")
                                break
                        dx,dy = (5,0) if horizontal else (0,5)
                        key = "clearance-"+str(len(bridges)+1)
                        bar = el(g,"line",id=key,x1=x-dx,y1=y-dy,x2=x+dx,y2=y+dy,
                                 stroke=paper,stroke_width=self.sw+6)
                        g.remove(bar)
                        g.insert(0,bar)
                        bridges.append(dict(id=key,over=k,under=j,point=[x,y]))
            runs.extend((k,a,b) for a,b in segments(v["visible"]))
        nodes = layer(root,"entities")
        for k,n in self.nodes.items():
            self.node(nodes,k,n)
        anno = layer(root,"annotations")
        for k,b in self.labels.items():
            x,y = center(b)
            text(anno,"edge-label-"+k,self.edge_label(self.edges[k]),x,y+.34*self.small,self.small,self.styles[k]["stroke"])
        if self.c.get("title"):
            text(anno,"heading",self.c["title"],*self.head,self.title_fs,align="start")
        if self.c.get("note"):
            text(anno,"footnote",self.c["note"],*self.foot,self.small,align="start")
        key = layer(root,"legend")
        legend = []
        for i,(x,y,role,k,word) in enumerate(self.legend):
            kid = "class-"+k if role=="class" else "key-"+str(i+1)
            g = el(key,"g",id=kid)
            if role=="edge":
                stroke(g,kid+"-sample",[(x,y),(x+38,y)],self.styles[k],self.sw)
                targets = ["edge-"+j for j in self.edges if self.styles[j]==self.styles[k]]
            else:
                bg,fg = self.tones[k]
                rect(g,(x,y-8,x+36,y+8),fill=bg,stroke=fg,rx=3,stroke_width=1.9)
                targets = ["node-"+j for j,n in self.nodes.items() if n.get("class")==k]
            text(g,kid+"-text",word,x+48,y+.34*self.small,self.small,align="start")
            legend.append(dict(id=kid, label=word, targets=targets))
        raw = ET.tostring(root,encoding="utf-8",xml_declaration=True)
        self.audit["diagram"] = dict(nodes=self.box,groups=self.frames,routes=self.routes,
                                     labels=self.labels,legend=legend,classes=self.c.get("classes",{}),
                                     clearances=bridges)
        self.readback(raw)
        return raw

    def readback(self,raw):
        root = ET.fromstring(raw)
        ids = [e.attrib["id"] for e in root.iter() if "id" in e.attrib]
        require(len(set(ids))==len(ids),"SVG id 发生冲突，请更换短标识")
        get = {e.get("id"):e for e in root.iter() if e.get("id")}.__getitem__
        def points(obj):
            return [xy([float(n) for n in v.split(",")]) for v in obj.get("points").split()]
        def cap(k,tip,prev,end):
            obj = get(k)
            if end=="bar":
                u,v = [(float(obj.get("x"+i)),float(obj.get("y"+i))) for i in ("1","2")]
                require(math.dist(tip,center((*u,*v)))<.01 and
                        abs(sum((a-b)*(c-d) for a,b,c,d in zip(u,v,tip,prev)))<.01,k+" 横杠未垂直")
            else:
                p,u,v = points(obj)
                q = center((*u,*v))
                require(math.dist(p,tip)<.01 and math.dist(q,prev)<math.dist(tip,prev)
                        and abs(math.dist(q,p)-11)<.02,k+" 箭头方向或位置错误")
        seen,alerts = [],set()
        for k,e in self.edges.items():
            key = "edge-"+k
            route,style = self.routes[k],self.styles[k]
            p = points(get(key+"-shaft"))
            for j,f in ((0,"from"),(-1,"to")):
                n = e[f]
                require(get(key).get("data-"+f)==n,k+" 端点不符")
                side = route["ports"][j]
                tip = port(self.box[n],self.shapes[n],side,route["offsets"][j])
                if j and style["end"]=="bar":
                    tip = shifted(tip,side,7)
                require(math.dist(p[j],tip)<.01,k+" 端口错位")
            if style["end"]!="line":
                cap(key+"-end",p[-1],p[-2],style["end"])
            if style["end"]=="both":
                cap(key+"-start",p[0],p[1],"arrow")
            for i,(a,b) in enumerate(segments(p)):
                for j,box in self.box.items():
                    if (not i and j==e["from"]) or (i==len(p)-2 and j==e["to"]):
                        continue
                    require(not cuts(a,b,grow(box,2)),k+" 线穿过 "+j+"，请改 ports、gap 或 via")
                for j,tab in self.tabs.items():
                    require(not cuts(a,b,tab),k+" 穿过分区名 "+j)
                for j,box in self.frames.items():
                    if j not in self.anc["node",e["from"]]+self.anc["node",e["to"]] and cuts(a,b,box):
                        alerts.add(f"{k} 穿过无关分区 {j}，建议改 ports 或 cell")
                for other,c,d in seen:
                    issue = conflict(a,b,c,d)
                    if issue:
                        alerts.add(f"{other} / {k} {issue}，请查误连，可改 ports / cell / gap")
            seen.extend((k,a,b) for a,b in segments(p))
        self.warn.extend(sorted(alerts))
        self.audit["geometry_readback"] = dict(endpoints=2*len(self.edges),checks="ports, caps, shafts vs rectangles",
                                              conflicts=sorted(alerts))
