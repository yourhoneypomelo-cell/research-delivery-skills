"""Read native vector marks back using the exported frame and data limits, never ax.transData."""
import math
import re
from xml.etree import ElementTree as ET

from fields import NUM, require, title

EPS = .01


def ink(el,key="fill"):
    prop = re.search(r"(?:^|;)\s*"+key+r"\s*:\s*([^;]+)",el.get("style",""))
    return (prop[1] if prop else el.get(key,"#000000" if key=="fill" else "")).strip().lower()


def texts(group):
    return "\n".join("".join(e.itertext()) for e in group.findall(".//{*}text"))


def path(group):
    obj=group.find("./{*}path")
    require(obj is not None, str(group.get("id"))+" 缺少路径")
    return obj


def pairs(obj):
    nums=list(map(float,re.findall(NUM,obj.get("d",""))))
    require(nums and len(nums)%2==0, "路径坐标异常")
    return list(zip(nums[::2],nums[1::2]))


def near(actual,wanted,gid):
    require(len(actual)==len(wanted),f"{gid} 顶点数应为 {len(wanted)}，实为 {len(actual)}")
    dist=max(abs(x-y) for a,b in zip(actual,wanted) for x,y in zip(a,b))
    require(dist < EPS, f"{gid} 几何偏差 {dist:.5g} pt")
    return dist


def verify_svg(svg, models, audit):
    root=ET.fromstring(svg)
    lookup={e.get("id"):e for e in root.iter() if e.get("id")}
    require(len(lookup)==sum(1 for e in root.iter() if e.get("id")), "SVG ID 重复")
    require(not root.findall(".//{*}image"), "表格绘图含意外位图")
    observed={key for key in lookup if re.fullmatch(r"panel-\d+-s\d+-r\d+",key)}
    expected={m["id"] for d in models for m in d["marks"]}
    require(observed==expected,"SVG 图元与数据集合不符 "+str(sorted(observed^expected)[:5]))
    results=dict(marks=len(expected),lines=0,errors=0,zeros=0,keys=0,ticks=0,labels=0,empty_cells=0,
                 sectors=0,max_delta_pt=0,tolerance_pt=EPS)
    def eq(gid,want):
        require(gid in lookup and texts(lookup[gid])==want, f"{gid} 导出文字与预期 {want!r} 不符")
        results["labels"]+=1
    cfg=models[0]["cfg"]
    for key,gid in (("suptitle","figure-title"),("note","figure-note")):
        if cfg.get(key):
            eq(gid,cfg[key])
    for d in models:
        pid,kind,p=d["id"],d["kind"],d["cfg"]
        info=audit["panels"][pid]
        xlabel,ylabel=(d["ylabel"],"") if kind=="pie" else (d["xlabel"],d["ylabel"])
        for name,want in [("title",p.get("title","")),("xlabel",xlabel),("ylabel",ylabel)]:
            if want:
                eq(pid+"-"+name,want)
        if kind=="heatmap":
            require(title(p,"value",p["value"]) in texts(lookup[pid+"-colorbar"]), pid+" 色标标题不符")
        if kind!="pie":
            frame=pairs(path(lookup[pid+"-frame"]))
            left,bottom=frame[0]
            right,top=frame[2]
            def proj(v,a):
                lo,hi=info[a+"lim"]
                if info[a+"scale"]=="log":
                    lo,hi,v=map(math.log,(lo,hi,v))
                frac=(v-lo)/(hi-lo)
                return left+(right-left)*frac if a=="x" else bottom+(top-bottom)*frac
            def point(x,y):
                return proj(x,"x"),proj(y,"y")
            def inverse(v,a):
                lo,hi=info[a+"lim"]
                frac=(v-left)/(right-left) if a=="x" else (v-bottom)/(top-bottom)
                if info[a+"scale"]=="log":
                    return math.exp(math.log(lo)+(math.log(hi)-math.log(lo))*frac)
                return lo+(hi-lo)*frac
            for a in ("x","y"):
                cat=d["cat"] if a=="x" else kind=="heatmap"
                if cat:
                    names=d[a+"s"]
                    require([t["text"] for t in info[a+"ticks"]]==names, pid+" 分类刻度错位")
                    for i,name in enumerate(names,1):
                        eq(f"{pid}-{a}{i}",name)
                tick_groups=[e for e in lookup[pid].iter() if e.get("id","").startswith(a+"tick_") and texts(e)]
                ticks=info[a+"ticks"]
                # The SVG writers may include unlabelled minor ticks or boundary ticks within tolerance.
                for item in ticks:
                    want=proj(item["value"],a)
                    def matched(t):
                        if texts(t)!=item["text"]:
                            return False
                        return any(abs(float(e.get(a,"inf"))-want)<EPS for e in t.findall(".//{*}use"))
                    require(any(matched(t) for t in tick_groups), f"{pid} {a} 刻度 {item} 位置或文字错误")
                    results["ticks"]+=1
        if kind=="heatmap" and d["gaps"]:
            from matplotlib.colors import to_hex
            for hole in d["gaps"]:
                obj=path(lookup[hole["gap_id"]])
                x,y=hole["plot_x"],hole["plot_y"]
                require(ink(obj)==to_hex(p.get("missing_color","#ECEFF2")),pid+" 缺格色不符")
                near(pairs(obj),[point(x-.5,y-.5),point(x+.5,y-.5),point(x+.5,y+.5),point(x-.5,y+.5)],hole["gap_id"])
                results["empty_cells"]+=1
        for s in d["series"]:
            sid,c=s["sid"],s["color"]
            if d["legend"] and s["marks"]:
                eq(sid+"-name",s["name"])
                key=lookup[sid+"-key"]
                if kind=="bar":
                    ok=ink(path(key))==c
                else:
                    use=key.find(".//{*}use")
                    ok=use is not None and c in (ink(use),ink(use,"stroke"))
                    ref="{http://www.w3.org/1999/xlink}href"
                    ok=ok and all(lookup[m["id"]].find(".//{*}use").get(ref)==use.get(ref) for m in s["marks"])
                require(ok,sid+" 图例色块或标记与系列不一致")
                results["keys"]+=1
            for name,part in s["segments"]:
                obj=path(lookup[name])
                require(ink(obj,"stroke")==c and obj.get("d").count("M")==1,name+" 折线不符")
                near(pairs(obj),[point(m["plot_x"],m["plot_y"]) for m in part],name)
                results["lines"]+=1
        observed_paths={k for k in lookup if re.fullmatch(pid+r"-s\d+-line\d+",k)}
        require(observed_paths=={k for s in d["series"] for k,_ in s["segments"]}, pid+" 折线段集合不符")
        start_angle=90
        for m in d["marks"]:
            gid=m["id"]
            g=lookup[gid]
            for k in ("source","row","series","x_field","value_field","value"):
                require(g.get("data-"+k.replace("_","-"))==str(m[k]), gid+" 源字段不符 "+k)
            if m["shown"]:
                eq(m["label_id"],m["shown"])
            if kind in ("bar","heatmap","pie"):
                v=path(g)
                require(ink(v)==m["color"],gid+" 填色错误")
                coords=pairs(v)
            if kind=="pie":
                # Matplotlib full-circle wedges may close without a center segment.
                if 0<m["angle_deg"]<359.999 and "L" in v.get("d"):
                    center=coords[-1]
                    def theta(pt):
                        return math.atan2(center[1]-pt[1],pt[0]-center[0])
                    drawn=math.degrees((theta(coords[-2])-theta(coords[0]))%(2*math.pi))
                    require(abs(drawn-m["angle_deg"])<.003,gid+" 扇区角度错误")
                    m["svg_angle_deg"]=round(drawn,6)
                    mid=math.radians(start_angle+m["angle_deg"]/2)
                    radius=math.dist(center,coords[0])
                    m.update(svg_x_pt=round(center[0]+.63*radius*math.cos(mid),6),
                             svg_y_pt=round(center[1]-.63*radius*math.sin(mid),6))
                    results["sectors"]+=1
                start_angle+=m["angle_deg"]
                continue
            x,y=m["plot_x"],m["plot_y"]
            if kind in ("bar","heatmap"):
                w=m["bar_width"]/2 if kind=="bar" else .5
                b,t=(0,y) if kind=="bar" else (y-.5,y+.5)
                delta=near(coords,[point(x-w,b),point(x+w,b),point(x+w,t),point(x-w,t)],gid)
                actual=((coords[0][0]+coords[1][0])/2,coords[2][1] if kind=="bar" else (coords[0][1]+coords[2][1])/2)
                m.update(svg_left_pt=coords[0][0],svg_right_pt=coords[1][0],
                         svg_from_pt=coords[0][1],svg_to_pt=coords[2][1])
                if "zero_id" in m:
                    hair=path(lookup[m["zero_id"]])
                    require(ink(hair,"stroke")==m["color"],gid+" 零值标记色不一致")
                    near(pairs(hair),coords[:2],gid+"-zero")
                    results["zeros"]+=1
            else:
                use=g.find(".//{*}use")
                require(use is not None and m["color"] in (ink(use),ink(use,"stroke")),gid+" 点颜色不符")
                actual=tuple(float(use.get(k)) for k in ("x","y"))
                delta=near([actual],[point(x,y)],gid)
            if m.get("error_id"):
                eid=m["error_id"]
                ends=pairs(path(lookup[eid]))
                expected_ends=[point(x,m["low"]),point(x,m["high"])]
                delta=max(delta,near(ends,expected_ends,eid))
                if p.get("capsize",3):
                    caps=[(float(o.get("x")),float(o.get("y"))) for o in lookup[eid+"-caps"].findall(".//{*}use")]
                    delta=max(delta,near(caps,expected_ends,eid+"-caps"))
                m.update(svg_low_pt=ends[0][1],svg_high_pt=ends[1][1],
                         recovered_low=float(format(inverse(ends[0][1],"y"),".10g")),
                         recovered_high=float(format(inverse(ends[1][1],"y"),".10g")))
                results["errors"]+=1
            if kind!="heatmap":
                m["recovered_y"]=float(format(inverse(actual[1],"y"),".10g"))
                if not d["cat"]:
                    m["recovered_x"]=float(format(inverse(actual[0],"x"),".10g"))
            m.update(svg_x_pt=round(actual[0],6),svg_y_pt=round(actual[1],6),max_delta_pt=round(delta,8))
            results["max_delta_pt"]=max(results["max_delta_pt"],m["max_delta_pt"])
    return results
