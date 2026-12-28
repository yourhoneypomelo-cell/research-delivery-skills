#!/usr/bin/env python3
"""Table reads, rendering and SVG mark-to-data checks for draw.py."""
import csv
import hashlib
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

PALETTE = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#333333", "#654EA3"]
NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def dump(x):
    return json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False)


def write_json(path, value):
    path.write_text(dump(value) + "\n", encoding="utf-8")


def number(x, location):
    try:
        f = float(x)
    except (TypeError, ValueError):
        raise ValueError(f"{location} 缺值或非数字 {x!r}") from None
    require(math.isfinite(f), f"{location} 不是有限数")
    return f


def table(cfg, base, audit):
    file = (base / cfg["data"]).resolve()
    raw = file.read_bytes()
    sheet = cfg.get("sheet", "")
    header = cfg.get("header", 1)
    require(isinstance(header, int) and header >= 1, "header 是从 1 开始的表头行号")
    if file.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        if not sheet:
            require(len(book.sheetnames) == 1, f"请指定 sheet，可选 {book.sheetnames}")
            sheet = book.sheetnames[0]
        values = list(book[sheet].values)
        book.close()
        audit["versions"]["openpyxl"] = openpyxl.__version__
    else:
        sep = cfg.get("delimiter", "\t" if file.suffix.lower() in (".tsv", ".tab") else ",")
        values = list(csv.reader(io.StringIO(raw.decode(cfg.get("encoding", "utf-8-sig"))), delimiter=sep))
    require(len(values) > header, f"{file.name} 表头之后没有记录")
    names = [str(x).strip() if x is not None else "" for x in values[header - 1]]
    while names and not names[-1]:
        names.pop()
    require(names and all(names) and len(set(names)) == len(names), f"存在空列名或重复列名 {names}")
    rows = {}
    for row, record in enumerate(values[header:], header + 1):
        if all(x is None or not str(x).strip() for x in record):
            continue
        require(not any(x is not None and str(x).strip() for x in record[len(names):]), f"第 {row} 行超出表头")
        rows[row] = dict(zip(names, ["" if x is None else str(x).strip() for x in record] + [""] * len(names)))
    selected = cfg.get("rows", list(rows))
    require(len(set(selected)) == len(selected) and set(selected) <= set(rows), "rows 中有重复、空白或不存在的行")
    filters = cfg.get("where", {})
    require(set(filters) <= set(names), f"where 缺少列，可用 {names}")
    selected = [i for i in selected if all(rows[i][k] == str(v) for k, v in filters.items())]
    require(selected, f"{file.name} 无匹配记录")
    sid = len(audit["sources"]) + 1
    audit["sources"].append(dict(source=sid, file=str(file), sha256=digest(raw), sheet=sheet,
                                 header=header, columns=names, selected=selected, records=len(rows)))
    return sid, [(i, rows[i]) for i in selected]


def prepare(cfg, base, audit):
    sid, rows = table(cfg, base, audit)
    kind = cfg.get("kind", "bar")
    require(kind in ("bar", "line", "scatter", "heatmap", "pie"), f"不支持的 kind={kind}")
    xcol, group = cfg["x"], cfg.get("group")
    cat = cfg.get("categorical", kind in ("bar", "heatmap", "pie"))
    require(cat or kind in ("line", "scatter"), "柱、扇区和热图使用分类 x")
    require(not (group and cfg.get("series")), "长表 group 与宽表 series 二选一")
    require(not (kind in ("heatmap", "pie") and (group or "series" in cfg)), "热图或扇区每面板一组")
    cols = list(rows[0][1])

    def read(row, name):
        i, d = row
        require(name in d, f"找不到列 {name!r}，可用 {cols}")
        require(d[name] != "", f"第 {i} 行 {name} 为空，先核查缺失原因")
        return d[name]

    groups = list(dict.fromkeys(read(r, group) for r in rows)) if group else [None]
    if "group_order" in cfg:
        require(group and Counter(groups)==Counter(cfg["group_order"]),"group_order 需要逐一列出所有真实类别")
        groups = cfg["group_order"]
    specs = cfg.get("series", [{}])
    require(specs, "series 不能为空")
    series = []
    for g in groups:
        for item in specs:
            p = {**cfg, **item}
            ycol = p["y"]
            name = g if group else str(p.get("name", ycol))
            override = cfg.get("styles",{}).get(name,{})
            require(set(override)<={"marker","linestyle","color"}, "styles 仅支持 marker、linestyle 和 color")
            p.update(override)
            err = p.get("error")
            errors = [err, err] if isinstance(err, str) else err
            if err:
                require(kind in ("bar", "line", "scatter") and len(errors) == 2 and p.get("error_type"),
                        "error 是非负误差长度列或 [下侧长度列,上侧长度列]，须注明 error_type")
            marks = []
            for r in rows:
                if group and read(r, group) != g:
                    continue
                i = r[0]
                def val(col):
                    return number(read(r, col), f"第 {i} 行 {col}")
                x = read(r, xcol) if cat else val(xcol)
                y = read(r, ycol) if kind == "heatmap" else val(ycol)
                value = val(p["value"]) if kind == "heatmap" else y
                m = dict(source=sid, row=i, series=name, group_field=group, x_field=xcol, x=x,
                         y_field=ycol, y=y, value_field=p.get("value") if kind == "heatmap" else ycol, value=value)
                if err:
                    lo, hi = [val(k) for k in errors]
                    require(lo >= 0 and hi >= 0, f"第 {i} 行误差长度不能为负")
                    m.update(error_minus_field=errors[0], error_plus_field=errors[1], minus=lo, plus=hi,
                             low=y-lo, high=y+hi, error_type=p["error_type"])
                for key in ("n", "label"):
                    if p.get(key):
                        col = p[key]
                        require(col in r[1], f"缺少列 {col}")
                        m[key+"_field"] = col
                        m[key] = read(r, col) if key == "n" else r[1][col]
                        if key == "n":
                            n = val(col)
                            require(n > 0 and n.is_integer(), f"第 {i} 行样本量应是正整数")
                marks.append(m)
            require(kind not in ("bar", "pie") or len({m["x"] for m in marks}) == len(marks),
                    f"{name} 的分类重复，请核查分组或按已给统计表重排")
            series.append((name, p, marks))
    require(len({s[0] for s in series}) == len(series), "图例名重复，请核对 series.name")
    return kind, cat, series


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
    chars = set("".join(chars) + "0123456789-.,") - set("\n\t ")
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
            audit["font"] = dict(family=family, file=path, sha256=digest(Path(path).read_bytes()))
            return family
    raise ValueError("无覆盖全部标签的字体，请指定已安装的 font 或提供可用 font_file")


def decorate(m, fmt, show):
    return "\n".join(s for s in (format(m["value"], fmt) if show else "", m.get("label"),
                                  "n="+m["n"] if m.get("n") else "") if s)


def axis_title(p, key, fallback):
    label, unit = p.get(key+"label", fallback), p.get(key+"unit", "")
    return label + (f" ({unit})" if unit else "")


def render_panel(ax, p, data, pid, audit, mapping):
    from matplotlib import colors
    from matplotlib.colors import to_hex
    import numpy as np
    kind, cat, series = data
    marks = [m for _, _, group in series for m in group]
    palette = p.get("palette", PALETTE)
    require(palette, "palette 不能为空")
    xvals = list(dict.fromkeys(m["x"] for m in marks))
    if p.get("order") is not None:
        require(cat and Counter(xvals) == Counter(p["order"]), "order 必须逐一对应所有分类字符串")
        xvals = p["order"]
    xindex = {x: i for i, x in enumerate(xvals)}
    ax.set_gid(pid)
    ax.set_title(p.get("title", ""), loc="left", pad=10)
    fmt = p.get("format", ".4g")
    for j, (name, style, group) in enumerate(series):
        for k, m in enumerate(group):
            m.update(panel=pid, kind=kind, id=f"{pid}-s{j+1}-r{m['row']}", ordinal=k+1,
                     xunit=p.get("xunit", ""), yunit=p.get("yunit", ""), valueunit=p.get("valueunit", ""))
            mapping.append(m)
    if len(series)>1 and kind=="bar":
        for name,style,group in series:
            absent = [x for x in xvals if x not in {m["x"] for m in group}]
            if absent:
                audit["warnings"].append(f"{pid} {name} 缺分类 {absent[:8]}，原位留空未补零")
    if kind == "heatmap":
        yvals = list(dict.fromkeys(m["y"] for m in marks))
        require(len({(m["x"], m["y"]) for m in marks}) == len(marks), "热图同一格有多个值")
        values = [m["value"] for m in marks]
        low, high = p.get("vmin", min(values)), p.get("vmax", max(values))
        require(low < high and low <= min(values) and max(values) <= high, "请提供覆盖所有值的非退化 vmin/vmax")
        from matplotlib.cm import ScalarMappable
        from matplotlib.patches import Rectangle
        scale = ScalarMappable(norm=colors.Normalize(low, high), cmap=p.get("cmap", "viridis"))
        if len(marks) < len(xvals)*len(yvals):
            audit["warnings"].append(pid+" 热图空白为无记录，未补零")
        for m in marks:
            i, j = xindex[m["x"]], yvals.index(m["y"])
            rgba = scale.to_rgba(m["value"])
            m.update(color=to_hex(rgba), plot_x=i, plot_y=j, vmin=low, vmax=high)
            ax.add_patch(Rectangle((i-.5, j-.5), 1, 1, facecolor=rgba, edgecolor="none", gid=m["id"]))
            label = decorate(m, fmt, p.get("show_values", True))
            if label:
                ink = "black" if np.dot(rgba[:3], [.299, .587, .114]) > .55 else "white"
                ax.text(i, j, label, ha="center", va="center", color=ink, gid=m["id"]+"-label")
        ax.set_xlim(-.5, len(xvals)-.5)
        ax.set_ylim(len(yvals)-.5, -.5)
        ax.set_yticks(range(len(yvals)), yvals)
        bar = ax.figure.colorbar(scale, ax=ax, label=axis_title(p, "value", p["value"]))
        if bar.solids is not None:
            bar.solids.set_rasterized(False)
    elif kind == "pie":
        require(all(m["y"] >= 0 for m in marks) and sum(m["y"] for m in marks) > 0, "扇区要求非负且总和大于零")
        require(len(palette) >= len(marks), "请扩充 palette，每个扇区单独用色")
        total = sum(m["y"] for m in marks)
        weights = {m["x"]: m for m in marks}
        marks = [weights[x] for x in xvals]
        labels = [m["x"] + "\n" + format(m["y"]/total, ".1%") + " " +
                  decorate(m, fmt, p.get("show_values", False)) for m in marks]
        wedges, _ = ax.pie([m["y"]/total for m in marks], labels=labels, colors=palette, startangle=90)
        for w, m in zip(wedges, marks):
            w.set_gid(m["id"])
            angle = w.theta2-w.theta1
            require(abs(angle-360*m["y"]/total) < .001, f"{m['id']} 扇区角度误差")
            m.update(angle_deg=float(angle), color=to_hex(w.get_facecolor()))
        ax.set_xlabel(axis_title(p, "y", p["y"]))
        return
    else:
        for a in ("x", "y"):
            scale = p.get(a+"scale", "linear")
            require(scale in ("linear", "log"), "仅支持 linear 或 log")
            if scale == "log":
                require(kind != "bar" and not (a == "x" and cat), "柱形图及分类轴不使用 log")
                require(all((m.get("low", m["y"]) if a == "y" else m["x"]) > 0 for m in marks),
                        f"{a} 对数坐标包含非正值或误差下限")
            getattr(ax, "set_"+a+"scale")(scale)
            if scale == "log":
                from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter
                axis = getattr(ax, a+"axis")
                axis.set_major_locator(LogLocator(base=10, subs=(1,2,5)))
                axis.set_major_formatter(FuncFormatter(lambda v, _: format(v,".6g")))
                axis.set_minor_formatter(NullFormatter())
        handles = []
        seen_colors = set()
        for j, (name, style, group) in enumerate(series):
            color = style.get("color", palette[j % len(palette)])
            require(to_hex(color) not in seen_colors, "系列颜色重复，请提供唯一的 color 或扩充 palette")
            seen_colors.add(to_hex(color))
            width = .78 / len(series)
            dx = width * (j - (len(series)-1)/2) if kind == "bar" else 0
            x = [(xindex[m["x"]] if cat else m["x"])+dx for m in group]
            y = [m["y"] for m in group]
            marker = style.get("marker", ["o", "s", "^", "D", "v", "P", "X", "h"][j % 8])
            sid = f"{pid}-s{j+1}"
            audit.setdefault("encodings",{}).setdefault(pid,{})[name] = dict(
                color=to_hex(color),marker=marker if kind!="bar" else None,
                linestyle=style.get("linestyle","-") if kind=="line" else None,
                marks=[m["id"] for m in group],rows=[m["row"] for m in group])
            if kind == "bar":
                plots = ax.bar(x, y, width*.91, color=color, label=name)
                handles.append(plots)
            else:
                from matplotlib.lines import Line2D
                ls = style.get("linestyle", "-") if kind == "line" else "none"
                if kind == "line":
                    ax.plot(x, y, color=color, ls=ls, lw=p.get("line_width", 1.5), gid=sid+"-line")
                    if x != sorted(x):
                        audit["warnings"].append(sid+" 按原始记录顺序连线，x 未递增，请核对")
                handles.append(Line2D([], [], color=color, marker=marker, ls=ls, label=name))
                plots = [ax.plot([xx], [yy], color=color, marker=marker, ls="none",
                                 ms=p.get("marker_size", 5), zorder=3)[0] for xx, yy in zip(x, y)]
            if "minus" in group[0]:
                e = ax.errorbar(x, y, yerr=[[m[k] for m in group] for k in ("minus", "plus")],
                                color="#253244" if kind == "bar" else color, fmt="none",
                                elinewidth=1, capsize=3, zorder=4)
                e.lines[2][0].set_gid(sid+"-errors")
            for artist, m, xx in zip(plots, group, x):
                artist.set_gid(m["id"])
                m.update(color=to_hex(color), plot_x=xx, plot_y=m["y"])
                if "minus" in m:
                    m["error_id"] = sid+"-errors"
                label = decorate(m, fmt, p.get("show_values", False))
                if label:
                    negative = kind == "bar" and m["y"] < 0
                    ax.annotate(label, (xx, m.get("low" if negative else "high", m["y"])),
                                (0, -5 if negative else 5), textcoords="offset points",
                                ha="center", va="top" if negative else "bottom", gid=m["id"]+"-label")
        if p.get("legend", len(handles) > 1):
            legend = ax.legend(handles=handles, labels=[s[0] for s in series], frameon=False,
                               loc=p.get("legend_loc", "upper left"), bbox_to_anchor=p.get("legend_anchor", (1.01, 1)))
            legend.set_gid(pid+"-legend")
            require([t.get_text() for t in legend.get_texts()] == [s[0] for s in series], "图例不一致")
        ax.margins(y=.22 if any(decorate(m, fmt, p.get("show_values")) for m in marks) else .09)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DDE3EA", lw=.6)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for a in ("x", "y"):
            if a+"lim" in p:
                lo, hi = p[a+"lim"]
                require(lo < hi and not (a == "x" and cat), "范围须递增，分类轴由 order 控制")
                bounds = ([v for m in marks for v in (m.get("low", m["y"]), m.get("high", m["y"]))] +
                          ([0] if kind == "bar" else [])) if a == "y" else [m["x"] for m in marks]
                require(lo <= min(bounds) and max(bounds) <= hi, f"{a}lim 截断数据、误差或零基线")
                getattr(ax, "set_"+a+"lim")(lo, hi)
    if cat:
        rot = p.get("rotation", 30 if max(map(len, xvals)) * len(xvals) > 38 else 0)
        ax.set_xticks(range(len(xvals)), xvals, rotation=rot, ha="right" if rot else "center")
    ax.set_xlabel(axis_title(p, "x", p["x"]))
    ycols = list(dict.fromkeys(m["y_field"] for m in marks))
    require(len(ycols) == 1 or "ylabel" in p, "多 y 字段请指定共同 ylabel 并确认单位")
    ax.set_ylabel(axis_title(p, "y", ycols[0]))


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
        for other, c in labels[:i]:
            if min(b.x1,c.x1)-max(b.x0,c.x0) > 2 and min(b.y1,c.y1)-max(b.y0,c.y0) > 2:
                audit["warnings"].append(f"文字框可能重叠 {name!r} / {other!r}")
                if len(audit["warnings"]) > 25:
                    return


def svg_check(svg, axes, mapping):
    import numpy as np
    def fill(element):
        style = element.get("style", "").lower()
        color = re.search(r"(?:^|;)\s*fill\s*:\s*([^;]+)", style)
        return color[1].strip() if color else element.get("fill","#000000")
    root = ET.fromstring(svg)
    require(not any(r"\mathdefault" in "".join(e.itertext()) for e in root.findall(".//{*}text")),
            "刻度包含未渲染的数学标记，请检查对应坐标轴")
    lookup = {e.get("id"): e for e in root.iter() if e.get("id")}
    paths = {}
    for m in mapping:
        gid = m["id"]
        node = lookup[gid]
        if m["kind"] == "pie":
            require(fill(node.find(".//{*}path")) == m["color"], f"{gid} 扇区颜色不符")
            continue
        ax = axes[m["panel"]]
        def point(x, y):
            a, b = ax.transData.transform((x, y))
            return np.array([a, ax.figure.bbox.height-b]) * 72 / ax.figure.dpi
        def xy(path):
            return np.array([float(s) for s in re.findall(NUM, path.get("d"))]).reshape(-1, 2)
        x, y = m["plot_x"], m["plot_y"]
        if m["kind"] in ("bar", "heatmap"):
            path = node.find(".//{*}path")
            coords = xy(path)
            require(m["color"] == fill(path), f"{gid} 填充色不符")
            if m["kind"] == "bar":
                require(abs(coords[0,1] - point(x, 0)[1]) < .01, f"{gid} 基线不符")
                actual = np.array([coords[:2,0].mean(), coords[2,1]])
            else:
                actual = coords[:4].mean(axis=0)
        else:
            use = node.find(".//{*}use")
            actual = np.array([float(use.get(k)) for k in ("x","y")])
            require(m["color"] == fill(use) or m["color"] in use.get("style","").lower(), f"{gid} 标记色不符")
        delta = float(np.max(np.abs(actual - point(x, y))))
        if m.get("error_id"):
            eid = m["error_id"]
            if eid not in paths:
                paths[eid] = lookup[eid].findall(".//{*}path")
            ends = xy(paths[eid][m["ordinal"]-1])
            delta = max(delta, float(np.max(np.abs(ends - [point(x, m["low"]), point(x, m["high"])]))))
        require(delta < .01, f"{gid} 导出的几何位置不符，偏差 {delta:.4g} pt")
        m.update(svg_x_pt=float(actual[0]), svg_y_pt=float(actual[1]), max_delta_pt=delta)


def plot(cfg, base, out, audit):
    import matplotlib as mpl
    mpl.use("Agg")
    import matplotlib.pyplot as plt
    import warnings
    audit["versions"]["matplotlib"] = mpl.__version__
    panels = [{**cfg, **p} for p in cfg.get("panels", [{}])]
    prepared = [prepare(p, base, audit) for p in panels]
    # First-seen global category mapping avoids a change of meaning when a sheet is permuted.
    common = {}
    for p,(kind,cat,series) in zip(panels,prepared):
        if kind in ("heatmap","pie") or not p.get("share_styles",True):
            continue
        palette = p.get("palette",PALETTE)
        require(palette,"palette 不能为空")
        for name,style,group in series:
            if name not in common:
                idx = len(common)
                common[name] = (style.get("color",palette[idx%len(palette)]),
                                style.get("marker",["o","s","^","D","v","P","X","h"][idx%8]))
            ink,marker = common[name]
            require(style.get("color",ink)==ink and style.get("marker",marker)==marker,
                    f"同名系列 {name} 跨面板编码冲突，若确属不同对象请设 share_styles=false")
            style["color"],style["marker"] = ink,marker
        if "group_order" not in p and p.get("group"):
            series.sort(key=lambda item:list(common).index(item[0]))
    for key in cfg.get("styles",{}):
        if not any(key==name for _,_,s in prepared for name,_,_ in s):
            audit["warnings"].append("styles 没有对应系列 "+key)
    chars = [cfg.get("suptitle", ""), cfg.get("note", "")]
    for p, (_, _, series) in zip(panels, prepared):
        chars.extend(str(p.get(k, "")) for k in ("title", "x", "y", "value", "xlabel", "ylabel", "valuelabel",
                                                 "xunit", "yunit", "valueunit"))
        chars.extend(str(m.get(k, "")) for _, _, group in series for m in group for k in ("x","y","series","label","n"))
    family = choose_font(cfg, chars, base, audit)
    mpl.rcParams.update({"font.family": [family], "font.size": cfg.get("font_size", 10), "axes.unicode_minus": False,
                         "text.parse_math": False, "svg.fonttype": "none", "pdf.fonttype": 42, "svg.hashsalt": "data-chart",
                         "axes.linewidth": .8, "axes.edgecolor": "#344050", "text.color": "#192633", "path.simplify": False})
    cols = cfg.get("cols", min(2, len(panels)))
    require(1 <= cols <= len(panels), "请检查 panels 与 cols")
    rows = math.ceil(len(panels)/cols)
    w, h = cfg.get("size_mm", [160*cols, 105*rows])
    require(w > 0 and h > 0 and w*h*(audit["dpi"]/25.4)**2 < 100000000, "请检查尺寸，单幅 PNG 限 1 亿像素")
    audit["size_mm"] = [w,h]
    fig, axs = plt.subplots(rows, cols, figsize=(w/25.4, h/25.4), layout="constrained", squeeze=False)
    mapping, axes = [], {}
    for i, (p, data, ax) in enumerate(zip(panels, prepared, axs.flat), 1):
        pid = "panel-"+str(i)
        axes[pid] = ax
        render_panel(ax, p, data, pid, audit, mapping)
    for ax in list(axs.flat)[len(panels):]:
        fig.delaxes(ax)
    if cfg.get("suptitle"):
        fig.suptitle(cfg["suptitle"])
    if cfg.get("note"):
        fig.supxlabel(cfg["note"], fontsize=cfg.get("font_size",10)*.9)
    elif any(m.get("error_type") or m.get("label") for m in mapping):
        audit["warnings"].append("请在图注或 note 中解释误差线或标记，核对来源")
    with warnings.catch_warnings(record=True) as reports:
        warnings.simplefilter("always", UserWarning)
        check_layout(fig, audit)
        fig.set_layout_engine("none")
        audit["panels"] = {
            pid: dict(title=ax.get_title(loc="left"), xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
                      xlim=list(map(float, ax.get_xlim())), ylim=list(map(float, ax.get_ylim())),
                      xscale=ax.get_xscale(), yscale=ax.get_yscale(),
                      legend=[t.get_text() for t in ax.legend_.get_texts()] if ax.legend_ else [])
            for pid, ax in axes.items()}
        for ext in (".svg", ".pdf", ".png"):
            fig.savefig(out(ext), dpi=audit["dpi"], transparent=cfg.get("transparent", False),
                        **({"metadata":{"Date":None}} if ext==".svg" else {}))
        for msg in dict.fromkeys(str(r.message) for r in reports if issubclass(r.category, UserWarning)):
            require("Glyph " not in msg and "constrained_layout not applied" not in msg, msg)
            audit["warnings"].append(msg)
    svg = out(".svg").read_bytes()
    svg_check(svg, axes, mapping)
    for pid in axes:
        g = f'<g id="{pid}"'.encode()
        svg = svg.replace(g, g + f' xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" inkscape:groupmode="layer" inkscape:label="{pid}"'.encode(), 1)
    out(".svg").write_bytes(svg)
    plt.close(fig)
    audit.update(renderer="Matplotlib", mapped_marks=len(mapping),
                 max_delta_pt=max((m["max_delta_pt"] for m in mapping if "max_delta_pt" in m), default=None))
    with out(".map.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for m in mapping for k in m)))
        writer.writeheader()
        writer.writerows(mapping)
