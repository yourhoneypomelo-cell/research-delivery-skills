"""Draw editable SVG, PDF and PNG from one frozen layout."""
import math
import re
import warnings
from pathlib import Path
from xml.sax.saxutils import quoteattr

from fields import digest, title, PALETTE, require


def choose_font(config, chars, base, audit):
    from matplotlib import font_manager as fm
    from matplotlib.ft2font import FT2Font
    if config.get("font_file"):
        path = str((base / config["font_file"]).resolve())
        fm.fontManager.addfont(path)
        requested = fm.FontProperties(fname=path).get_name()
    else:
        requested = config.get("font")
    choices = [requested] if requested else ["DejaVu Sans", "Noto Sans CJK SC", "Source Han Sans SC",
                                              "Microsoft YaHei", "SimHei", "WenQuanYi Zen Hei", "Arial Unicode MS"]
    chars = set("".join(chars) + "0123456789-.,()e+") - set("\n\t ")
    seen = set()
    for family in choices + ([] if requested else [f.name for f in fm.fontManager.ttflist]):
        if family in seen:
            continue
        seen.add(family)
        try:
            path = fm.findfont(fm.FontProperties(family=[family]), fallback_to_default=False)
            ft = FT2Font(path)
            missing = [c for c in chars if not ft.get_char_index(ord(c))]
        except (ValueError, RuntimeError, OSError):
            continue
        if not missing:
            audit["font"] = dict(family=family, file=Path(path).name, sha256=digest(Path(path).read_bytes()))
            return family
    raise ValueError("无覆盖全部标签的字体，请指定已安装的 font 或提供可用 font_file")


def place_labels(fig,models,axs,audit):
    """Move labels in display points, never data coordinates or the source of their error."""
    from matplotlib.transforms import Bbox
    renderer=fig.canvas.get_renderer()
    u=fig.dpi/72
    audit["label_moves"]=[]
    for ax,d in zip(axs,models):
        if d["kind"] not in ("bar","line","scatter"):
            continue
        labels={t.get_gid():t for t in ax.texts if t.get_gid()}
        if not labels:
            continue
        p=d["cfg"]
        obstacles=[]
        lines=[]
        for s in d["series"]:
            for _,part in s["segments"]:
                pts=ax.transData.transform([(m["plot_x"],m["plot_y"]) for m in part])
                lines.extend(zip(pts,pts[1:]))
        for m in d["marks"]:
            x,y=m["plot_x"],m["plot_y"]
            lo,hi=m.get("low",y),m.get("high",y)
            if d["kind"]=="bar":
                w=m["bar_width"]/2
                xx,yy=ax.transData.transform((x-w,min(y,0)))
                x2,y2=ax.transData.transform((x+w,max(y,0)))
                obstacles.append(Bbox.from_extents(xx,yy,x2,y2))
            radius=max(p.get("marker_size",5)/2,p.get("capsize",3) if "error_id" in m else 0)*u
            px,b=ax.transData.transform((x,lo))
            _,t=ax.transData.transform((x,hi))
            obstacles.append(Bbox.from_extents(px-radius,b-radius,px+radius,t+radius))
        if ax.legend_:
            obstacles.append(ax.legend_.get_window_extent(renderer))
        def hits(box):
            if any(box.overlaps(ob) for ob in obstacles):
                return True
            # A line segment intersects the rectangle iff their projections overlap
            # along x, y and the segment normal.
            for (x0,y0),(x1,y1) in lines:
                if max(x0,x1)<box.x0 or min(x0,x1)>box.x1 or max(y0,y1)<box.y0 or min(y0,y1)>box.y1:
                    continue
                z=[(x-x0)*(y1-y0)-(y-y0)*(x1-x0) for x in (box.x0,box.x1) for y in (box.y0,box.y1)]
                if min(z)<=0<=max(z):
                    return True
            return False
        by_id=p.get("offsets",{})
        targets=[m for m in d["marks"] if m.get("label_id") in labels]
        targets.sort(key=lambda m:(m["id"] not in by_id,-m.get("high",m["plot_y"])))
        for m in targets:
            tag=labels[m["label_id"]]
            x,y=m["plot_x"],m["plot_y"]
            sign=-1 if d["kind"]=="bar" and y<0 else 1
            gap=max(5,p.get("marker_size",5)/2+2)
            default=(0,gap*sign)
            options=[default]
            if m["id"] in by_id:
                options=[tuple(by_id[m["id"]])]
            elif p.get("avoid_labels",True):
                if d["kind"]!="bar":
                    options.extend([(0,-gap),(-7,gap),(7,gap),(-7,-gap),(7,-gap)])
                options.append((0,(gap+3)*sign))
            def position(dx,dy):
                tag.xy=x,m.get("low" if dy<0 else "high",y)
                tag.set_position((dx,dy))
                tag.set_verticalalignment("top" if dy<0 else "bottom")
                tag.set_horizontalalignment("right" if dx<0 else "left" if dx>0 else "center")
                return tag.get_window_extent(renderer).padded(.9*u)
            chosen=options[0]
            for candidate in options:
                box=position(*candidate)
                if (ax.bbox.contains(box.x0,box.y0) and ax.bbox.contains(box.x1,box.y1) and not hits(box)):
                    chosen=candidate
                    break
            box=position(*chosen)
            if hits(box):
                audit["warnings"].append(m["id"]+" 标注可能遮住数据、图例或邻项，可按 id 设 offsets")
            obstacles.append(box)
            if chosen!=default:
                audit["label_moves"].append(dict(id=m["id"],offset_pt=chosen,anchor="low" if chosen[1]<0 else "high"))


def check_layout(fig, audit):
    from matplotlib.text import Text
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    labels, hidden = [], set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            lo,hi = sorted(axis.get_view_interval())
            for tick in axis.get_major_ticks() + axis.get_minor_ticks():
                if not ax.axison or not axis.get_visible() or not lo <= tick.get_loc() <= hi:
                    hidden.update((tick.label1, tick.label2))
    for t in fig.findobj(Text):
        if t in hidden or not t.get_visible() or not t.get_text().strip():
            continue
        box = t.get_window_extent(renderer)
        if box.width > 0 and box.height > 0:
            labels.append((t.get_text(), box))
    for i, (name, b) in enumerate(labels):
        require(b.x0 >= -1 and b.y0 >= -1 and b.x1 <= fig.bbox.width+1 and b.y1 <= fig.bbox.height+1,
                f"标注 {name!r} 越界，请加大 size_mm、旋转或换行")
        if len(audit["warnings"]) > 25:
            continue
        for other, c in labels[:i]:
            if min(b.x1,c.x1)-max(b.x0,c.x0) > 2 and min(b.y1,c.y1)-max(b.y0,c.y0) > 2:
                audit["warnings"].append(f"文字框可能重叠 {name!r} / {other!r}")
                if len(audit["warnings"]) > 25:
                    break


def colorize(model):
    from matplotlib.colors import to_hex, to_rgba, Normalize
    from matplotlib.cm import ScalarMappable
    p,kind,marks = model["cfg"],model["kind"],model["marks"]
    if kind == "heatmap":
        vals = [m["value"] for m in marks]
        lo,hi = p.get("vmin",min(vals)),p.get("vmax",max(vals))
        require(lo<hi and lo<=min(vals) and max(vals)<=hi, "请提供覆盖所有值且非退化的 vmin/vmax")
        cm = ScalarMappable(norm=Normalize(lo,hi), cmap=p.get("cmap","viridis"))
        model["scale"] = cm
        for m in marks:
            m.update(color=to_hex(cm.to_rgba(m["value"])), vmin=lo, vmax=hi, cmap=cm.cmap.name)
        return
    seen=set()
    def opaque(c):
        col = to_hex(c)
        require(to_rgba(c)[-1]==1, "系列需使用不透明色")
        require(col not in seen, f"系列或扇区颜色 {col} 重复，请配置 colors 或扩充 palette")
        seen.add(col)
        return col
    if kind == "pie":
        pal = p.get("palette",PALETTE)
        for k,m in enumerate(marks):
            m["color"]=opaque(p.get("colors",{}).get(m["x"],pal[k%len(pal)]))
    else:
        for s in model["series"]:
            s["color"] = opaque(s["color"])
            for m in s["marks"]:
                m["color"]=s["color"]
                if kind=="bar" and m["value"]==0:
                    m["zero_id"]=m["id"]+"-zero"
                if kind!="bar":
                    m["marker"]=s["marker"]


def setup_scale(ax,d):
    from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter
    for a in ("x","y"):
        scale=d["cfg"].get(a+"scale","linear")
        require(scale in ("linear","log"),"仅支持 linear 或 log")
        if scale=="log":
            require(d["kind"]!="bar" and not (a=="x" and d["cat"]), "柱形图及分类轴不使用 log")
            require(all((m.get("low",m["y"]) if a=="y" else m["x"]) > 0 for m in d["marks"])
                    and (a!="x" or min(d["xs"])>0),
                    f"{a} 对数轴有非正值或误差下限")
            getattr(ax,"set_"+a+"scale")("log")
            axis = getattr(ax,a+"axis")
            axis.set_major_locator(LogLocator(base=10,subs=(1,2,5)))
            axis.set_major_formatter(FuncFormatter(lambda x,_:format(x,".6g")))
            axis.set_minor_formatter(NullFormatter())
        else:
            # Keep powers and offsets visible on individual ticks.
            getattr(ax,a+"axis").set_major_formatter(FuncFormatter(lambda x,_:format(x,".7g")))


def limits(ax,d,a):
    p=d["cfg"]
    if a+"lim" not in p:
        return
    lo,hi=p[a+"lim"]
    require(lo<hi and not (a=="x" and d["cat"]), "范围须递增，分类轴由 order 控制")
    bounds = ([v for m in d["marks"] for v in (m.get("low",m["y"]), m.get("high",m["y"]))] +
              ([0] if d["kind"]=="bar" else [])) if a=="y" else d["xs"]
    require(lo<=min(bounds) and max(bounds)<=hi, f"{a}lim 截断数据、误差或零基线")
    require(p.get(a+"scale")!="log" or lo>0, "log 轴范围必须为正")
    getattr(ax,"set_"+a+"lim")(lo,hi)


def axes_labels(ax,d):
    p,pid=d["cfg"],d["id"]
    if d["cat"]:
        xs=d["xs"]
        rot=p.get("rotation",30 if max(map(len,xs))*len(xs)>38 else 0)
        labels=ax.set_xticks(range(len(xs)),xs,rotation=rot,ha="right" if rot else "center")
        for i,t in enumerate(ax.get_xticklabels(),1):
            t.set_gid(pid+"-x"+str(i))
        ax.set_xlim(-.5,len(xs)-.5)
    if d["kind"]=="heatmap":
        ax.set_ylim(len(d["ys"])-.5,-.5)
        ax.set_yticks(range(len(d["ys"])),d["ys"])
        for j,t in enumerate(ax.get_yticklabels(),1):
            t.set_gid(pid+"-y"+str(j))
    ax.set_xlabel(d["xlabel"],gid=pid+"-xlabel")
    ax.set_ylabel(d["ylabel"],gid=pid+"-ylabel")


def draw_data(ax,d,audit):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    p,kind,pid=d["cfg"],d["kind"],d["id"]
    setup_scale(ax,d)
    handles, active=[],[]
    lw,ms=p.get("line_width",1.5),p.get("marker_size",5)
    for s in d["series"]:
        marks,c=s["marks"],s["color"]
        if not marks:
            continue
        active.append(s)
        xx=[m["plot_x"] for m in marks]
        yy=[m["plot_y"] for m in marks]
        if kind=="bar":
            bars=ax.bar(xx,yy,marks[0]["bar_width"],color=c)
            for rect,m in zip(bars,marks):
                rect.set_gid(m["id"])
                if "zero_id" in m:
                    # Zero stays a zero-height rectangle. A hairline distinguishes it from an empty slot.
                    x,w=m["plot_x"],m["bar_width"]/2
                    ax.plot([x-w,x+w],[0,0],c=c,lw=1.35,gid=m["zero_id"],zorder=3,clip_on=False)
            handles.append(Patch(facecolor=c))
        else:
            ls=s["linestyle"] if kind=="line" else "none"
            for path,part in s["segments"]:
                ax.plot([m["plot_x"] for m in part],[m["plot_y"] for m in part],color=c,ls=ls,lw=lw,gid=path)
            for m in marks:
                ax.plot([m["plot_x"]],[m["plot_y"]],color=c,marker=s["marker"],ls="none",
                        ms=ms,zorder=3,gid=m["id"],clip_on=False)
            handles.append(Line2D([],[],color=c,marker=s["marker"],ms=ms,ls=ls,lw=lw))
        for m in marks:
            x,y=m["plot_x"],m["plot_y"]
            if "error_id" in m:
                col="#263546" if kind=="bar" else c
                eid=m["error_id"]
                ax.plot([x,x],[m["low"],m["high"]],color=col,lw=p.get("error_width",1),ls="-",
                        solid_capstyle="butt",zorder=4,gid=eid)
                cap=p.get("capsize",3)
                if cap:
                    ax.plot([x,x],[m["low"],m["high"]],marker="_",ls="none",ms=2*cap,
                            color=col,mew=p.get("error_width",1),gid=eid+"-caps",clip_on=False,zorder=4)
            if m["shown"]:
                negative=kind=="bar" and y<0
                ax.annotate(m["shown"],(x,m.get("low" if negative else "high",y)),
                            (0,-5 if negative else 5), textcoords="offset points",ha="center",
                            va="top" if negative else "bottom",gid=m["label_id"],zorder=5)
    if d["legend"]:
        legend=ax.legend(handles=handles,labels=[s["name"] for s in active],frameon=False,
                         loc=p.get("legend_loc","upper left"),bbox_to_anchor=p.get("legend_anchor",(1.01,1)),
                         ncol=p.get("legend_cols",1))
        legend.set_gid(pid+"-legend")
        keys=legend.legend_handles if hasattr(legend,"legend_handles") else legend.legendHandles
        require(len(keys)==len(active), "图例数量不符，检查名称和版本")
        for s,handle,t in zip(active,keys,legend.get_texts()):
            handle.set_gid(s["sid"]+"-key")
            t.set_gid(s["sid"]+"-name")
    if not d["cat"]:
        if len(d["xs"])>1:
            ax.update_datalim([(x,d["marks"][0]["plot_y"]) for x in (min(d["xs"]),max(d["xs"]))])
    ax.margins(x=.07,y=.24 if any(m["shown"] for m in d["marks"]) else .1)
    ax.set_axisbelow(True)
    ax.grid(axis="y",color="#DDE3EA",lw=.6)
    for side in ("top","right"):
        ax.spines[side].set_visible(False)
    for a in ("x","y"):
        limits(ax,d,a)
        if a+"ticks" in p:
            require(not (a=="x" and d["cat"]),"分类刻度请用 order")
            ticks=p[a+"ticks"]
            lo,hi=getattr(ax,"get_"+a+"lim")()
            require(ticks and sorted(set(ticks))==ticks and lo<=min(ticks) and max(ticks)<=hi,
                    f"{a}ticks 请用范围内的递增数值数组，必要时指定 {a}lim")
            getattr(ax,"set_"+a+"ticks")(ticks)
    if kind=="bar" and ax.get_ylim()[0]<0<ax.get_ylim()[1]:
        ax.axhline(0,lw=.75,color="#59636D",zorder=2,gid=pid+"-zero")


def draw_panel(ax,d,audit):
    from matplotlib.patches import Rectangle
    pid,kind,marks,p=d["id"],d["kind"],d["marks"],d["cfg"]
    ax.set_gid(pid)
    ax.patch.set_gid(pid+"-frame")
    ax.set_title(p.get("title",""),loc="left",pad=9,gid=pid+"-title")
    if kind=="pie":
        wedges,labels=ax.pie([m["value"]/m["total"] for m in marks],labels=[m["shown"] for m in marks],
                             colors=[m["color"] for m in marks],startangle=90,labeldistance=p.get("label_distance",1.18))
        for w,t,m in zip(wedges,labels,marks):
            w.set_gid(m["id"])
            t.set_gid(m["label_id"])
        ax.set_xlabel(d["ylabel"],gid=pid+"-xlabel")
        return
    if kind=="heatmap":
        for m in marks:
            x,y=m["plot_x"],m["plot_y"]
            ax.add_patch(Rectangle((x-.5,y-.5),1,1,facecolor=m["color"],edgecolor="none",gid=m["id"]))
            if m["shown"]:
                rgb=d["scale"].to_rgba(m["value"])
                linear=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in rgb[:3]]
                lum=sum(c*w for c,w in zip(linear,[.2126,.7152,.0722]))
                ink="black" if (lum+.05)**2 >= 1.05*.05 else "white"
                ax.text(x,y,m["shown"],ha="center",va="center",color=ink,gid=m["label_id"])
        bar=ax.figure.colorbar(d["scale"],ax=ax,label=title(p,"value",p["value"]))
        bar.ax.set_gid(pid+"-colorbar")
        if bar.solids is not None:
            bar.solids.set_rasterized(False)
        if d["gaps"]:
            # Draw explicit non-data cells so a transparent canvas does not erase their key.
            from matplotlib.colors import to_hex
            color=to_hex(p.get("missing_color","#ECEFF2"))
            require(color not in {m["color"] for m in marks},"缺格色与实测色相同，请选 missing_color")
            for hole in d["gaps"]:
                x,y=hole["plot_x"],hole["plot_y"]
                ax.add_patch(Rectangle((x-.5,y-.5),1,1,facecolor=color,edgecolor="none",
                                       gid=hole["gap_id"],zorder=0))
            audit.setdefault("missing_colors",{})[pid]=color
    else:
        draw_data(ax,d,audit)
    axes_labels(ax,d)


def capture(ax,d,audit):
    def ticks(axis):
        lo,hi=sorted(axis.get_view_interval())
        return [dict(value=float(t.get_loc()),text=t.label1.get_text()) for t in axis.get_major_ticks()
                if lo<=t.get_loc()<=hi and t.label1.get_visible() and t.label1.get_text()]
    props=dict(title=ax.get_title(loc="left"),xlabel=ax.get_xlabel(),ylabel=ax.get_ylabel(),
               xlim=list(map(float,ax.get_xlim())),ylim=list(map(float,ax.get_ylim())),
               xscale=ax.get_xscale(),yscale=ax.get_yscale(),
               legend=[t.get_text() for t in ax.legend_.get_texts()] if ax.legend_ else [],
               slots=[s["name"] for s in d["series"]],source=d["source"],kind=d["kind"],
               x_order=d["xs"] if d["cat"] else None, y_order=d["ys"])
    if d["kind"]!="pie":
        for a in ("x","y"):
            ts=ticks(getattr(ax,a+"axis"))
            if len({t["text"] for t in ts})!=len(ts) or not ts:
                audit["warnings"].append(d["id"]+" "+a+" 刻度重复或为空，请核查量级与范围")
            props[a+"ticks"]=ts
    audit["panels"][d["id"]]=props


def embed(path, models):
    svg=path.read_text(encoding="utf-8")
    attrs={}
    for d in models:
        pid=d["id"]
        attrs[pid]=' xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" inkscape:groupmode="layer" inkscape:label="'+pid+'"'
        for m in d["marks"]:
            attrs[m["id"]]="".join(" data-"+key.replace("_","-")+"="+quoteattr(str(m[key]))
                                     for key in ("source","row","series","x_field","value_field","value"))
    svg=re.sub(r'<g id="([^"]+)"',lambda m:m[0]+attrs.get(m[1],""),svg)
    path.write_bytes(svg.encode("utf-8"))


def plot(cfg,models,out,audit):
    import matplotlib as mpl
    mpl.use("Agg")
    import matplotlib.pyplot as plt
    audit["versions"]["matplotlib"]=mpl.__version__
    chars=[cfg.get("suptitle",""),cfg.get("note","")]
    for d in models:
        colorize(d)
        p=d["cfg"]
        chars.extend([d["xlabel"],d["ylabel"],p.get("title","")])
        if d["kind"]=="heatmap":
            chars.append(title(p,"value",p["value"]))
        if d["cat"]:
            chars.extend(d["xs"]+d["ys"])
        chars.extend(m["shown"] for m in d["marks"])
        if d["legend"]:
            chars.extend(s["name"] for s in d["series"] if s["marks"])
    font=choose_font(cfg,chars,Path.cwd(),audit)
    fs=cfg.get("font_size",10)
    mpl.rcParams.update({"font.family":[font],"font.size":fs,"axes.unicode_minus":False,"text.parse_math":False,
                        "svg.fonttype":"none","pdf.fonttype":42,"svg.hashsalt":"source-table-chart",
                        "axes.linewidth":.8,"axes.edgecolor":"#344050","text.color":"#192633",
                        "path.simplify":False,"savefig.bbox":None,"text.usetex":False})
    cols=cfg.get("cols",min(2,len(models)))
    require(type(cols) is int and 1<=cols<=len(models),"请检查 panels 与 cols")
    rows=math.ceil(len(models)/cols)
    w,h=cfg.get("size_mm",[150*cols,100*rows])
    require(w>0 and h>0 and w*h*(max(144,audit["dpi"])/25.4)**2<100000000,
            "请检查尺寸，PNG 上限 1 亿像素")
    audit["size_mm"]=[w,h]
    fig,axs=plt.subplots(rows,cols,figsize=(w/25.4,h/25.4),dpi=144,layout="constrained",squeeze=False)
    marks=[]
    for ax,d in zip(axs.flat,models):
        draw_panel(ax,d,audit)
        marks.extend(d["marks"])
    for ax in list(axs.flat)[len(models):]:
        fig.delaxes(ax)
    if cfg.get("suptitle"):
        fig.suptitle(cfg["suptitle"],gid="figure-title")
    if cfg.get("note"):
        fig.supxlabel(cfg["note"],fontsize=fs*.9,gid="figure-note")
    elif any(m.get("error_type") or m.get("label") for m in marks):
        audit["warnings"].append("请在图注或 note 中解释误差和标记含义并核对出处")
    with warnings.catch_warnings(record=True) as reports:
        warnings.simplefilter("always",UserWarning)
        fig.canvas.draw()
        fig.set_layout_engine("none")
        place_labels(fig,models,list(axs.flat),audit)
        check_layout(fig,audit)
        audit["panels"]={}
        for ax,d in zip(axs.flat,models):
            capture(ax,d,audit)
        for ext in (".svg",".pdf",".png"):
            fig.savefig(out(ext),dpi=audit["dpi"],transparent=cfg.get("transparent",False))
        for msg in dict.fromkeys(str(w.message) for w in reports if issubclass(w.category,UserWarning)):
            require("Glyph " not in msg and "constrained_layout not applied" not in msg,msg)
            audit["warnings"].append(msg)
    plt.close(fig)
    embed(out(".svg"),models)
    audit["renderer"]="Matplotlib"
    return marks
