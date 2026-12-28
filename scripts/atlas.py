"""Subtree packing and annotated relation plates. Lines stay in reserved gutters."""
from collections import defaultdict
from functools import lru_cache
from xml.etree import ElementTree as ET
import re

from ink import Type, element, canvas, NS
from exports import cite, wording, statement, single, locator, xml
from paperio import require

W,P,GAP=1440,48,52
BODY=W-2*P
HEIGHT=1030
SPACE=18
BG="#f6f8f9"
NAVY="#112e42"
INK="#183448"
GRAY="#496275"
LINE="#cbd8df"
TEAL="#006d64"
AMBER="#984420"
COLORS=[("#006d64","#e0f3ed"),("#305ba0","#e8effc"),("#884f18","#fbeddc"),
        ("#714693","#f1eafa"),("#a13f58","#fae9ef"),("#346676","#e2f2f6")]


def box(g,x,y,w,h,fill,stroke=None,r=0):
    attrs=dict(x=x,y=y,width=w,height=h,rx=r,fill=fill)
    if stroke:
        attrs.update(stroke=stroke,stroke_width=1.4)
    element(g,"rect",**attrs)


def line(g,x,y,a,b,color,weight=2):
    if (x,y)!=(a,b):
        element(g,"line",x1=x,y1=y,x2=a,y2=b,stroke=color,stroke_width=weight)


class Atlas:
    def __init__(self,d,font):
        self.d=d
        self.nodes={n["id"]:n for n in d["nodes"]}
        self.evidence={e["id"]:e for e in d["evidence"]}
        self.down=defaultdict(list)
        for n in d["nodes"]:
            self.down[n["parent"]].append(n["id"])
        self.palette={k:COLORS[i%len(COLORS)] for i,k in enumerate(self.down[d["root"]])}
        self.title=self.nodes[d["root"]]["label"]
        self.ty=Type(self.samples(),font)
        self.pages=[]
        self.sheets=[]
        self.relation_sheets=[]
        self.boxes=[]
        self.text_runs=[]
        self.routed=set()
        self.link_pages={}
        self.seen=defaultdict(list)
        self.preferred={}
        self.overflow=[]
        self.plan()

    def tr(self,a,b):
        return wording(self.d,a,b)

    def samples(self):
        yield self.tr("科研导图主题层级归属编号指向相关关系来源位置推断待核跨页见分支版本阅读对象限制修订","Research map · hierarchy and evidence")
        yield "1234567890 / - + · . [ ]"
        for k in ("reader","purpose","version"):
            yield self.d[k]
        for k in ("issues","changes"):
            yield from self.d[k]
        for n in self.nodes.values():
            yield n["id"]+n["kind_label"]+n["label"]+n["note"]
        for e in self.d["links"]:
            yield e["relation"]+e["level_label"]+e["reason"]+e["id"]
        for e in self.evidence.values():
            yield locator(e)+e["id"]

    def color(self,i):
        path=self.nodes[i]["path"]
        return self.palette[path[1]] if len(path)>1 else (NAVY,NAVY)

    def txt(self,g,x,y,s,size,color,room,anchor="left"):
        if not s:
            return
        w=self.ty.width(s,size)
        if anchor=="center":
            x=round(x+(room-w)/2)
        if anchor=="right":
            x=round(x+room-w)
        if w>room+1 or x<0 or x+w>W:
            self.overflow.append(single(s)[:60])
        families=", ".join(dict.fromkeys([self.ty.family,"Noto Sans CJK SC","Microsoft YaHei","PingFang SC","sans-serif"]))
        element(g,"text",x=x,y=y,font_size=size,font_family=families,fill=color).text=s
        self.text_runs.append([self.k, x,y,round(w,1),size])
        if g is self.page_group:
            self.labels.append(dict(s=s,x=x,y=y,w=round(min(W-24-x,room)),size=size))

    def wrap(self,s,w,size):
        return self.ty.wrap(s,w,size)

    def paragraph(self,g,x,y,lines,size,step,c,w,anchor="left"):
        for s in lines:
            self.txt(g,x,y+size,s,size,c,w,anchor)
            y+=step
        return y

    @staticmethod
    def widths(count):
        return {1:[580],2:[414,728],3:[326,354,560],4:[258,268,300,362]}[count]

    @lru_cache(maxsize=None)
    def card(self,i,width):
        n=self.nodes[i]
        depth=len(n["path"])
        title_size=23 if depth==1 else (21 if depth==2 else 19)
        title=self.wrap(n["label"],width-38,title_size)
        tag=i+"   /   "+n["kind_label"]
        if n["refs"]:
            tag+="    ·    "+"  ".join(n["refs"])
        if n["links"]:
            tag+="    /    "+self.tr("关系 ","Links ")+"  ".join(n["links"])
        meta=self.wrap(tag,width-38,15)
        detail=self.wrap(n["note"],width-38,16)
        height=30+len(meta)*21+len(title)*(title_size+8)+(4+22*len(detail) if detail else 0)
        return (height,meta,title,title_size,detail)

    def tree_data(self,paths,count):
        widths=self.widths(count)
        kids=defaultdict(list)
        for path in paths:
            for a,b in zip(path,path[1:]):
                if not kids[a] or kids[a][-1]!=b:
                    kids[a].append(b)
        height={}
        def measure(i,depth):
            stack=sum(measure(j,depth+1)+SPACE for j in kids[i])-SPACE
            height[i]=max(self.card(i,widths[depth])[0],stack)
            return height[i]
        root=paths[0][0]
        return measure(root,0),root,kids,height,widths

    def tree_page(self,paths,count,section):
        data=self.tree_data(paths,count)
        num=len(self.pages)+1
        for i in dict.fromkeys(v for path in paths for v in path):
            self.seen[i].append(num)
            if data[2][i] or not self.down[i]:
                self.preferred.setdefault(i,num)
        self.pages.append(("tree",data,section))

    def branch(self,top):
        leaves=[]
        more=[]
        def grow(i,prefix):
            p=prefix+[i]
            if len(p)==4 or not self.down[i]:
                leaves.append(p)
                if self.down[i]:
                    more.append(i)
            else:
                for child in self.down[i]:
                    grow(child,p)
        grow(top,[])
        levels=max(map(len,leaves))
        total=self.tree_data(leaves,levels)[0]
        label=self.tr("主题层级","Hierarchy")
        if top!=self.d["root"]:
            label=self.tr("下接分支","Continued branch")+"  "+top
        if total<=HEIGHT:
            self.tree_page(leaves,levels,label)
        else:
            children=self.down[top]
            if 1<len(children)<=9 and levels>2:
                self.tree_page([[top,k] for k in children],2,self.tr("分支总览","Overview"))
            packs=[]
            for path in leaves:
                if not packs or packs[-1][0][1]!=path[1]:
                    packs.append([])
                packs[-1].append(path)
            chunk=[]
            for pack in packs:
                if chunk and self.tree_data(chunk+pack,levels)[0]>HEIGHT:
                    self.tree_page(chunk,levels,label)
                    chunk=[]
                for path in pack:
                    if chunk and self.tree_data(chunk+[path],levels)[0]>HEIGHT:
                        self.tree_page(chunk,levels,label)
                        chunk=[]
                    chunk.append(path)
            if chunk:
                self.tree_page(chunk,levels,label)
        for i in more:
            self.branch(i)

    def plan(self):
        self.branch(self.d["root"])
        self.ntrees=len(self.pages)
        # The reason and its two endpoints are never split over pages.
        rows=[]
        used=0
        for edge in self.d["links"]:
            row=self.relation(edge)
            if used and used+row[0]>HEIGHT:
                self.pages.append(("links",rows,self.tr("关系与依据","Relations and evidence")))
                used=0
                rows=[]
            rows.append(row)
            used+=row[0]+SPACE
            self.link_pages[edge["id"]]=len(self.pages)+1
        if rows:
            self.pages.append(("links",rows,self.tr("关系与依据","Relations and evidence")))

    def relation(self,e):
        ends=[]
        for side in ("from","to"):
            i=e[side]
            node=self.nodes[i]
            tag=i+"   /   "+node["kind_label"]+"   ·   P"+str(self.preferred.get(i,self.seen[i][0])).zfill(2)
            ends.append((i,self.wrap(tag,410,15),self.wrap(node["label"],410,19)))
        middle=self.wrap(e["id"]+"   /   "+e["level_label"],300,15)
        desc=self.wrap(e["reason"],1000,17)
        refs=self.wrap("  ".join(e["refs"]),244,16)
        head=max(32+21*len(middle)+48,max(28+21*len(a)+26*len(b) for _,a,b in ends))
        foot=max(len(desc)*25,len(refs)*23)+25
        return head+foot,head,e,ends,middle,desc,refs

    def header(self,g,section,details):
        box(g,P,31,33,5,TEAL,r=2)
        self.txt(g,P+48,40,section,17,TEAL,1000)
        self.txt(g,W-P-228,40,f"{self.k:02d}   /   {len(self.pages):02d}",17,GRAY,228,"right")
        title_lines=self.wrap(self.title,BODY,30)
        y=self.paragraph(g,P,57,title_lines,30,40,NAVY,BODY)
        y=self.paragraph(g,P,y+6,self.wrap(details,BODY,16),16,24,GRAY,BODY)
        line(g,P,y+17,W-P,y+17,LINE,1.4)
        return y+46

    def keys(self,g,y,refs):
        y+=26
        if refs:
            line(g,P,y,W-P,y,LINE,1.4)
            y+=16
            self.txt(g,P,y+16,self.tr("来源定位","Sources"),16,TEAL,110)
            # Short, ordered source keys on every page. Full excerpts remain in notes/outline.
            x=P+118
            per=(BODY-118)//2
            ordered=list(dict.fromkeys(refs))
            for start in range(0,len(ordered),2):
                next_y=y
                for j,code in enumerate(ordered[start:start+2]):
                    entry=self.evidence[code]
                    text=code+"  ·  "+locator(entry)
                    if entry["quote"] and len(entry["quote"])<=40:
                        text+="  “"+single(entry["quote"])+"”"
                    if entry["method"]=="manual":
                        text+="  /  "+self.tr("人工定位","Manual")
                    lines=self.wrap(text,per-20,15)
                    next_y=max(next_y,self.paragraph(g,x+j*per,y,lines,15,23,GRAY,per-20))
                y=next_y+3
        return y+29

    def card_draw(self,g,i,x,y,width,height,meta,title,size,detail,plate):
        n=self.nodes[i]
        a,pale=self.color(i)
        kind=n["kind"]
        dark=kind=="topic"
        mid=len(n["path"])==2 or kind=="group"
        fill=NAVY if dark else pale if mid else "#ffffff"
        if kind in ("open","proposal","risk"):
            fill="#fff2e4"
            a=AMBER
        item=element(g,"g",id=f"p{self.k}-node-{i}",data_node=i,data_parent=n["parent"] or "")
        notes=[n["label"],n["note"]]+[cite(self.evidence[j],self.d["lang"]=="en")for j in n["refs"]]
        element(item,"title").text="\n".join(filter(None,notes))
        box(item,x,y,width,height,fill,None if dark else LINE,12)
        if not dark:
            box(item,x+1,y+14,5,height-28,a,r=2)
        after=self.paragraph(item,x+19,y+11,meta,15,21,"#a1e4db" if dark else a,width-38)
        after=self.paragraph(item,x+19,after+4,title,size,size+8,"#ffffff" if dark else INK,width-38)
        self.paragraph(item,x+19,after+7,detail,16,22,"#d6ebf0" if dark else GRAY,width-38)
        self.boxes.append((self.k,i,x,y,width,height))
        plate.append(dict(id=i,x=x,y=y,w=width,h=height,fill=fill,color=a,
                          text="\n".join(meta+title+detail),label=n["label"]))

    def tree(self,g,data,section):
        total,root,children,heights,widths=data
        keys=[]
        desc=self.tr("从左到右为主题归属。节点标明编号、类别及对应出处。","Left to right shows membership. Each card gives its ID, role and sources.")
        if self.link_pages:
            desc+=self.tr("关系编号见 "," See relations on ")+f"P{self.ntrees+1:02d}"
            if len(self.pages)>self.ntrees+1:
                desc+="–"+f"P{len(self.pages):02d}"
        if root!=self.d["root"]:
            desc+="   /   "+self.tr("上接 ","From ")+" › ".join(self.nodes[root]["path"][:-1])
        if section==self.tr("分支总览","Overview"):
            desc=self.tr("从左到右为主题归属。后续图页以相同编号展开，各页只重复必要的上级。","Membership runs left to right. The following sheets expand these branches using the same IDs.")
        if self.k==1:
            context="   /   ".join(filter(None,[self.d["reader"],self.d["purpose"],self.d["version"]]))
            if context:
                desc=context+"\n"+desc
        top=self.header(g,section,desc)
        wires=element(g,"g",id=f"p{self.k}-tree")
        cards=element(g,"g",id=f"p{self.k}-cards")
        plate=[]
        routes=[]
        coords={}
        left=(W-sum(widths)-GAP*(len(widths)-1))//2
        def visit(i,depth,x,y):
            w=widths[depth]
            h,meta,title,size,detail=self.card(i,w)
            cy=round(y+heights[i]/2)
            yy=cy-h//2
            self.card_draw(cards,i,x,yy,w,h,meta,title,size,detail,plate)
            coords[i]=(x,yy,x+w,yy+h)
            keys.extend(self.nodes[i]["refs"])
            nexty=y
            mid=x+w+GAP//2
            if children[i]:
                color=self.color(i)[0] if depth else "#7892a2"
                right=x+w
                line(wires,right,cy,mid,cy,color,2.6)
                centers=[]
                for j in children[i]:
                    child=visit(j,depth+1,right+GAP,nexty)
                    arm=element(wires,"g",data_from=i,data_to=j,id=f"p{self.k}-branch-{j}")
                    line(arm,mid,child,right+GAP,child,self.color(j)[0],2.6)
                    self.routed.add((i,j))
                    centers.append(child)
                    routes.append(dict(a=i,b=j,points=[(right,cy),(mid,cy),(mid,child),(right+GAP,child)]))
                    nexty+=heights[j]+SPACE
                line(wires,mid,min([cy]+centers),mid,max([cy]+centers),color,2.6)
            return cy
        visit(root,0,left,top)
        for i,(x,y,r,b) in coords.items():
            for j,(xx,yy,rr,bb) in coords.items():
                if i!=j:
                    require(r<=xx or rr<=x or b<=yy or bb<=y,"节点重叠 "+i+" / "+j)
            for route in routes:
                for (x1,y1),(x2,y2) in zip(route["points"],route["points"][1:]):
                    if x1==x2:
                        cut=x<x1<r and max(y1,y2)>y and min(y1,y2)<b
                    else:
                        cut=y<y1<b and max(x1,x2)>x and min(x1,x2)<r
                    require(not cut, "线穿过 "+i)
        self.sheets.append(dict(page=self.k,section=section,root=root,boxes=plate,routes=routes))
        bottom=top+total
        jumps=[]
        for i in coords:
            targets=[n for n in self.seen[i] if n>self.k]
            if i!=root and self.down[i] and targets and not children[i]:
                nums=f"P{targets[0]:02d}"
                if len(targets)>1:
                    nums+=f"–P{targets[-1]:02d}"
                jumps.append(i+"  "+nums)
        if jumps:
            hint=self.tr("分支详图    ","Branch details    ")+"    /    ".join(jumps)
            bottom=self.paragraph(g,P,bottom+15,self.wrap(hint,BODY,17),17,25,TEAL,BODY)
        return self.keys(g,bottom,keys)

    def links(self,g,rows,section):
        desc=self.tr("箭头从左端指向右端。无箭头的关系两端对等。每行的依据和范围只适用于这两个节点。",
                     "Arrows run left to right. Plain lines are symmetric. Each rationale and its sources apply to that pair only.")
        y=self.header(g,section,desc)
        keys=[]
        sheet=dict(page=self.k,section=section,rows=[])
        self.relation_sheets.append(sheet)
        for height,head,e,ends,middle,desc,refs in rows:
            keys.extend(e["refs"])
            group=element(g,"g",id="link-"+e["id"],data_from=e["from"],data_to=e["to"],
                          data_link=e["id"],data_directed=str(e["directed"]).lower())
            element(group,"title").text=statement(e)+"\n"+e["reason"]+"\n"+"\n".join(cite(self.evidence[v],self.d["lang"]=="en")for v in e["refs"])
            color=AMBER if e["type"] in ("limits","conflict","refutes") else TEAL
            sheet["rows"].append(dict(id=e["id"],y=y,head=head,height=height,color=color,
                                      ends=["\n".join(tag+title) for i,tag,title in ends],
                                      reason="\n".join(desc)+"   ["+", ".join(e["refs"])+"]"))
            box(group,P,y,BODY,height,"#ffffff",LINE,12)
            for x,(i,tag,title) in zip((P+22,W-P-432),ends):
                cy=y+(head-21*len(tag)-26*len(title))//2-3
                after=self.paragraph(group,x,cy,tag,15,21,self.color(i)[0],410)
                self.paragraph(group,x,after+4,title,19,26,NAVY,410)
            top=y+(head-len(middle)*21-52)//2
            bottom=self.paragraph(group,W//2-150,top,middle,15,21,GRAY,300,"center")
            self.txt(group,W//2-150,bottom+22,e["relation"],19,color,300,"center")
            cy=bottom+39
            start,end=W//2-164,W//2+164
            line(group,start,cy,end-8 if e["directed"] else end,cy,color,2.5)
            if e["directed"]:
                element(group,"polygon",points=f"{end},{cy} {end-14},{cy-7} {end-14},{cy+7}",fill=color)
            else:
                for endx in (start,end):
                    box(group,endx-4,cy-4,8,8,color,r=4)
            line(group,P+22,y+head,W-P-22,y+head,LINE,1.3)
            self.paragraph(group,P+22,y+head+10,desc,17,25,GRAY,1000)
            self.paragraph(group,W-P-266,y+head+10,refs,16,23,color,244,"right")
            y+=height+SPACE
        return self.keys(g,y-SPACE,keys)

    def build(self):
        root=canvas(W,1)
        element(root,"title").text=self.title
        offset=0
        for self.k,(kind,data,section) in enumerate(self.pages,1):
            g=element(root,"g",id=f"sheet-{self.k}",transform=f"translate(0 {offset})")
            self.labels=[]
            self.page_group=g
            box(g,0,0,W,1,BG)
            h=self.tree(g,data,section) if kind=="tree" else self.links(g,data,section)
            h+=h%2
            (self.sheets if kind=="tree" else self.relation_sheets)[-1].update(labels=self.labels,height=h)
            g[0].set("height",str(h))
            g.set("data-height",str(h))
            if self.k>1:
                line(g,0,2,W,2,"#dae3e8",4)
            offset+=h
        require(not self.overflow,"字宽越界 "+str(self.overflow[:4]))
        root.set("height",str(offset))
        root.set("viewBox",f"0 0 {W} {offset}")
        result=xml(root)
        check=ET.fromstring(result)
        ids=[e.get("id")for e in check.iter()if e.get("id")]
        require(len(set(ids))==len(ids),"SVG 标识冲突")
        require({e.get("data-node")for e in check.iter() if e.get("data-node")}==set(self.nodes),"SVG 少节点")
        require(self.routed=={(n["parent"],n["id"])for n in self.nodes.values()if n["parent"]},"树边未全画出")
        emitted=[(j.get("data-link"),j.get("data-from"),j.get("data-to"),j.get("data-directed"))
                 for j in check.iter() if j.get("data-link")]
        require(emitted==[(j["id"],j["from"],j["to"],str(j["directed"]).lower())for j in self.d["links"]],"关系或方向不一致")
        layout={"tree_sheets":self.sheets,"relation_sheets":self.relation_sheets,"link_pages":self.link_pages,"text_runs":len(self.text_runs),
                "node_pages":dict(self.seen),"tree_edges":len(self.routed),"sheets":len(self.pages)}
        return result,layout
