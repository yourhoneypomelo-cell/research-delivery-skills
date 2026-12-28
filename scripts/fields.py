"""Source records -> identified marks. No drawing state or display-order joins."""
import csv
import hashlib
import io
import json
import math
from collections import defaultdict
from pathlib import Path

from paperio import require, unique, invalid, get, decode, safe_pointer

VERSION = "2.0"
PALETTE = ["#0072B2", "#D55E00", "#00866B", "#98579B", "#CC8A00", "#489BC4", "#333333", "#5844AF"]
NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?"
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "h"]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def dump(x):
    return json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False)


def load_json(path):
    return Path(path).read_text(encoding="utf-8-sig")


def config(path):
    return json.loads(load_json(path), object_pairs_hook=unique, parse_constant=invalid)


def number(x, location):
    try:
        f = float(x)
    except (TypeError, ValueError):
        raise ValueError(f"{location} 缺值或非数字 {x!r}") from None
    require(not isinstance(x, bool) and math.isfinite(f), f"{location} 需要有限数")
    return f


def cell(x):
    require(not isinstance(x, (dict, list)), "表格单元格应为标量")
    return "" if x is None else str(x).strip()


def table(cfg, audit):
    """Read selected records without renumbering. CSV records and Excel rows are 1-based."""
    file = Path(cfg["data"])
    raw = file.read_bytes()
    sha = digest(raw)
    require(cfg.get("data_sha256", sha) == sha, f"{file.name} 原表版本不符")
    sheet = cfg.get("sheet", "")
    header = cfg.get("header", 1)
    pointer = cfg.get("pointer", "")
    require(type(header) is int and header >= 1, "header 是从 1 开始的表头行号")
    ext = file.suffix.lower()
    workbook_notes={}
    if ext == ".json":
        items = get(decode(raw.decode("utf-8-sig")), pointer)
        require(isinstance(items, list) and items and all(isinstance(d, dict) for d in items),
                "JSON 需用 pointer 指向非空对象数组")
        names = list(dict.fromkeys(k for d in items for k in d))
        require(all(k.strip() == k for k in names), "JSON 字段名前后含空格，请显式整理")
        header = 0
        records = [[d.get(k) for k in names] for d in items]
    else:
        require("pointer" not in cfg, "pointer 仅适用于 JSON")
        if ext in (".xlsx", ".xlsm"):
            import openpyxl
            book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True, keep_links=False)
            try:
                if not sheet:
                    require(len(book.sheetnames) == 1, f"请指定 sheet，可选 {book.sheetnames}")
                    sheet = book.sheetnames[0]
                values = list(book[sheet].values)
            finally:
                book.close()
            formulas=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
            try:
                cache_absent,formula_cells,percent_cells=[],[],[]
                for i,record in enumerate(formulas[sheet].iter_rows(),1):
                    for j,c in enumerate(record,1):
                        if c.data_type=="f":
                            formula_cells.append(c.coordinate)
                            if values[i-1][j-1] is None:
                                cache_absent.append((i,j,c.coordinate))
                        if c.value is not None and "%" in (c.number_format or ""):
                            percent_cells.append(c.coordinate)
                workbook_notes=dict(formula_count=len(formula_cells),formula_sample=formula_cells[:12],
                                    no_cache_count=len(cache_absent),no_cache_sample=[k for i,j,k in cache_absent[:12]],
                                    percent_count=len(percent_cells),percent_sample=percent_cells[:12])
            finally:
                formulas.close()
            if formula_cells:
                audit["warnings"].append(f"{sheet} 有 {len(formula_cells)} 个公式，仅用已有缓存，未重算。缺缓存 {len(cache_absent)} 个。")
            if percent_cells:
                audit["warnings"].append(f"{sheet} 有百分比格式，读取存储数值，请核对是否应换算。")
            audit["versions"]["openpyxl"] = openpyxl.__version__
        else:
            sep = cfg.get("delimiter", "\t" if ext in (".tsv", ".tab") else ",")
            values = list(csv.reader(io.StringIO(raw.decode(cfg.get("encoding", "utf-8-sig")), newline=""),
                                     delimiter=sep, strict=True))
        require(len(values) > header, f"{file.name} 表头之后没有记录")
        names = [cell(x) for x in values[header-1]]
        while names and not names[-1]:
            names.pop()
        records = values[header:]
        if workbook_notes:
            mapped=set()
            for s in [cfg]+cfg.get("series",[]):
                for key in ("x","y","group","value","n","label","error","bounds"):
                    v=s.get(key,[])
                    mapped.update(v if isinstance(v,list) else [v])
            mapped.update(cfg.get("where",{}))
            for e in cfg.get("edits",[]):
                for b in ([e["bind"]] if "bind" in e else e.get("binds",[])):
                    if b.get("ref"):
                        b={**cfg.get("bindings",{}).get(b["ref"],{}),**b}
                    mapped.add(b["column"])
                    mapped.update(b.get("where",{}))
            wanted=set(cfg["rows"]) if "rows" in cfg else None
            missing_formula=[ref for i,j,ref in cache_absent if i>header and (wanted is None or i in wanted)
                             and j<=len(names) and names[j-1] in mapped]
            require(not missing_formula, f"{sheet} 作图字段存在无缓存公式 {missing_formula[:8]}，请核实原件并显式选行，不能按缺测处理")
    require(names and all(names) and len(set(names)) == len(names), f"存在空列名或重复列名 {names}")
    rows = {}
    for row, vals in enumerate(records, header+1):
        vals = [cell(x) for x in vals]
        if not any(vals):
            continue
        require(not any(vals[len(names):]), f"第 {row} 行超出表头")
        rows[row] = dict(zip(names, vals + [""]*len(names)))
    selected = cfg.get("rows", list(rows))
    require(all(type(i) is int for i in selected) and len(set(selected)) == len(selected)
            and set(selected) <= set(rows), "rows 中有重复、空白或不存在的行")
    filters = cfg.get("where", {})
    require(set(filters) <= set(names), f"where 缺少列，可用 {names}")
    selected = [i for i in selected if all(rows[i][k] == str(v) for k, v in filters.items())]
    require(selected, f"{file.name} 无匹配记录")
    sid = len(audit["sources"])+1
    audit["sources"].append(dict(source=sid, file=str(file), sha256=sha, sheet=sheet, header=header,
                                 pointer=pointer, columns=names, selected=selected, records=len(rows),**workbook_notes))
    return sid, [(i, rows[i]) for i in selected]


def location(source, i, col):
    if source["header"] == 0:
        return source["pointer"]+"/"+str(i-1)+"/"+safe_pointer(col)
    if source["sheet"]:
        from openpyxl.utils import get_column_letter
        return source["sheet"]+"!"+get_column_letter(source["columns"].index(col)+1)+str(i)
    return f"record {i} [{col}]"


def domain(observed, given, label):
    seen = list(dict.fromkeys(observed))
    if given is None:
        return seen
    require(isinstance(given, list) and all(isinstance(x, str) and x for x in given)
            and len(set(given)) == len(given) and set(seen) <= set(given),
            f"{label} 须无重复并完整包含 {seen[:30]}，分类值写成字符串")
    return given


def label(m, p):
    parts = []
    if p.get("show_values", m["kind"] == "heatmap"):
        parts.append(format(m["value"], p.get("format", ".4g")))
    if m.get("label"):
        parts.append(m["label"])
    if m.get("n"):
        parts.append("n="+m["n"])
    return "\n".join(parts)


def title(p, key, default):
    unit = p.get(key+"unit", "")
    return p.get(key+"label", default) + (f" ({unit})" if unit else "")


def uncertainty(m, style, row, missing, audit):
    err, bounds = style.get("error"), style.get("bounds")
    if not (err or bounds):
        return
    require(m["kind"] in ("bar", "line", "scatter") and not (err and bounds) and style.get("error_type"),
            "仅柱、线、点可用 error 或 bounds，二者选一并注明 error_type")
    cols = [err, err] if isinstance(err, str) else (err or bounds)
    require(isinstance(cols, list) and len(cols) == 2 and all(k in row for k in cols),
            "error 是长度列或两列，bounds 是上下界两列，请核对列名")
    vals = [row[k] for k in cols]
    m.update(error_field_1=cols[0], error_field_2=cols[1], error_raw_1=vals[0], error_raw_2=vals[1],
             error_mode="bounds" if bounds else "length", error_type=style["error_type"])
    if all(v in missing for v in vals) and style.get("allow_missing_error"):
        m["error_status"] = "missing"
        audit["warnings"].append(m["id"]+" 明示误差缺测，仅绘中心值")
        return
    require(not set(vals).intersection(missing), m["id"]+" 误差缺失或仅给出一端")
    a,b = [number(v, f"{m['id']} {k}")*m["factor"] for k,v in zip(cols,vals)]
    require(bounds or min(a,b)>=0, m["id"]+" 误差长度为负")
    y = m["value"]
    low, high = (a,b) if bounds else (y-a,y+b)
    require(math.isfinite(low) and math.isfinite(high) and low <= y <= high, m["id"]+" 误差范围不含中心值或长度为负")
    m.update(low=low, high=high, minus=y-low, plus=high-y, error_id=m["id"]+"-error", error_status="shown")


def prepare(p, pid, audit, source=None):
    """Construct axes before partitioning. A gap is a keyed absence, never a number."""
    sid, rows = source or table(p, audit)
    src = audit["sources"][sid-1]
    kind = p.get("kind", "bar")
    require(kind in ("bar","line","scatter","heatmap","pie"), f"不支持 kind={kind}")
    cat = p.get("categorical", kind in ("bar","heatmap","pie"))
    require(type(cat) is bool and (cat or kind in ("line","scatter")), "categorical 为布尔值；柱、扇区和热图需要分类 x")
    group, xcol = p.get("group"), p["x"]
    require(not (group and "series" in p), "长表 group 与宽表 series 二选一")
    require(not (kind in ("heatmap","pie") and (group or "series" in p)), "热图或扇区每面板一组")
    require(group or "group_order" not in p, "group_order 用于长表，宽表按 series 顺序")
    missing = p.get("missing", [])
    require(isinstance(missing,list) and all(isinstance(v,str) for v in missing), "missing 要列出原表缺失符号字符串")
    require(not any(is_zero(v) for v in missing), "不要把零作为缺失符号")

    def read(i, r, col):
        require(col in r, f"找不到列 {col!r}，可用 {src['columns']}")
        require(r[col] != "" and r[col] not in missing, f"第 {i} 行 {col} 缺值，请核查")
        return r[col]

    xs = {i:read(i,r,xcol) if cat else number(read(i,r,xcol), f"第 {i} 行 {xcol}") for i,r in rows}
    require(cat or "order" not in p, "数值轴指定采样网格用 x_grid")
    xvals = domain(xs.values(),p.get("order"),"order") if cat else sorted(set(xs.values()))
    if "x_grid" in p:
        grid = xvals if p["x_grid"]=="union" else [number(v,"x_grid") for v in p["x_grid"]]
        require(not cat and kind == "line" and sorted(set(grid)) == grid and set(xvals) <= set(grid),
                "x_grid 仅用于数值折线，须递增且覆盖全部 x")
        xvals = grid
    xidx = {v:i for i,v in enumerate(xvals)}
    yvals = domain((read(i,r,p["y"]) for i,r in rows),p.get("y_order"),"y_order") if kind=="heatmap" else []
    yidx = {v:i for i,v in enumerate(yvals)}
    partitions = defaultdict(list)
    for i,r in rows:
        partitions[read(i,r,group) if group else None].append((i,r))
    groups = domain(partitions, p.get("group_order"), "group_order") if group else [None]
    styles = []
    for g in groups:
        for item in p.get("series", [{}]):
            s = {**p, **item}
            name = g if group else str(s.get("name", s["y"]))
            styles.append((name, s, partitions[g]))
    require(styles and len({t[0] for t in styles}) == len(styles), "图例名重复或 series 为空")
    regular = kind == "bar" or (kind=="line" and (cat or "x_grid" in p))
    palette, colors = p.get("palette", PALETTE), p.get("colors", {})
    require(palette, "palette 不能为空")
    series, gaps, allmarks = [], [], []
    width = .8/len(styles)
    for j,(name,s,block) in enumerate(styles):
        ycol = s["y"]
        valcol = s["value"] if kind == "heatmap" else ycol
        require(valcol in src["columns"], f"缺少列 {valcol}，可用 {src['columns']}")
        factor = number(s.get("factor",1), "factor")
        require(factor>0 and (factor==1 or (s.get("source_unit") and p.get("valueunit" if kind=="heatmap" else "yunit"))),
                "factor 必须为正，换算须同时明确 source_unit 和目标单位")
        ser = f"{pid}-s{j+1}"
        color = colors.get(name, s.get("color",palette[j % len(palette)]))
        marker = s.get("marker", MARKERS[j%len(MARKERS)])
        dx = width*(j-(len(styles)-1)/2) if kind=="bar" else 0
        seen, byx, marks = {}, {}, []
        for i,r in block:
            x = xs[i]
            ykey = read(i,r,ycol) if kind=="heatmap" else None
            key = (x,ykey)
            if kind != "scatter":
                require(key not in seen, f"{pid} {name} {key} 重复，记录 {seen.get(key)} 与 {i}，请核定分组")
            seen[key] = i
            if r[valcol] in missing:
                require(kind!="pie", "扇区有缺值，分母不明")
                gaps.append(dict(panel=pid,source=sid,series=name,x=x,y=ykey,reason="missing_value",
                                 row=i,field=valcol,raw=r[valcol]))
                continue
            raw = read(i,r,valcol)
            value = number(number(raw, f"第 {i} 行 {valcol}")*factor,"换算结果")
            m = dict(id=f"{ser}-r{i}", panel=pid, kind=kind, source=sid, row=i,
                     cell=location(src,i,valcol), series=name, series_id=ser, slot=j+1,
                     group_field=group or "", x_field=xcol, x_raw=r[xcol], x=x, y_field=ycol,
                     y=ykey if ykey is not None else value, value_field=valcol, raw=raw, value=value,
                     factor=factor, source_unit=s.get("source_unit",""), xunit=p.get("xunit",""),
                     yunit=p.get("yunit",""), valueunit=p.get("valueunit",""))
            if kind != "pie":
                m.update(plot_x=(xidx[x] if cat else x)+dx, plot_y=yidx[ykey] if ykey is not None else value)
                if cat:
                    m["tick_id"] = pid+"-x"+str(xidx[x]+1)
                if kind=="heatmap":
                    m["ytick_id"] = pid+"-y"+str(yidx[ykey]+1)
                if kind=="bar":
                    m["bar_width"] = width*.9
            for k in ("n","label"):
                col=s.get(k)
                if col:
                    require(col in r, f"缺少列 {col}")
                    m[k+"_field"],m[k]=col,r[col]
                    if k=="n":
                        n=number(read(i,r,col),f"第 {i} 行 {col}")
                        require(n>0 and n.is_integer(),f"第 {i} 行样本量应是正整数")
            uncertainty(m,s,r,set(missing),audit)
            m["shown"] = label(m,s)
            if m["shown"]:
                m["label_id"] = m["id"]+"-label"
            marks.append(m)
            byx[x] = m
        segments=[]
        if regular or kind=="heatmap":
            require(len(xvals)*max(len(yvals),1) <= 200000, "网格过大，请先核查分类或分面")
            for x in xvals:
                for y in yvals or [None]:
                    if (x,y) not in seen:
                        gaps.append(dict(panel=pid, source=sid, series=name, x=x, y=y, field=valcol, reason="no_record"))
        if kind=="line":
            # For irregular numeric series a sample in another series is not an expected visit.
            sequence = xvals if regular else sorted(x for x,_ in seen)
            part=[]
            for x in [*sequence, None]:
                if x in byx:
                    part.append(byx[x])
                else:
                    if len(part)>1:
                        path = ser+"-line"+str(len(segments)+1)
                        for k,m in enumerate(part):
                            m.update(line_id=path, vertex=k+1)
                        segments.append((path,part))
                    part=[]
            marks.sort(key=lambda m:m["plot_x"])
        series.append(dict(name=name, sid=ser, marks=marks, segments=segments, color=color,
                           marker=marker, linestyle=s.get("linestyle","-")))
        allmarks.extend(marks)
    require(allmarks, pid+" 无有效数据，不能绘制")
    legend = p.get("legend",len(series)>1) and kind not in ("heatmap","pie")
    if legend:
        for m in allmarks:
            m["legend_id"]=m["series_id"]+"-key"
    ycols = list(dict.fromkeys(m["y_field"] for m in allmarks))
    require(len(ycols)==1 or "ylabel" in p, "多 y 字段请指定共同 ylabel 并核查单位")
    if kind=="pie":
        require(set(xvals)=={m["x"] for m in allmarks}, "不能为扇区添加无来源类别")
        total=sum(m["value"] for m in allmarks)
        require(all(m["value"]>=0 for m in allmarks) and 0<total<math.inf, "扇区必须非负且总和为有限正数")
        allmarks.sort(key=lambda m:xidx[m["x"]])
        for m in allmarks:
            m.update(total=total,angle_deg=m["value"]/total*360,label_id=m["id"]+"-label",
                     shown=m["x"]+"\n"+format(m["value"]/total,".1%")+(" "+m["shown"] if m["shown"] else ""))
    if kind=="heatmap":
        for k,hole in enumerate(gaps,1):
            hole.update(gap_id=f"{pid}-gap{k}",plot_x=xidx[hole["x"]],plot_y=yidx[hole["y"]])
    audit["gaps"].extend(gaps)
    if gaps:
        action="保留空位，未补零" if kind!="line" else "未补零，缺测处断线"
        audit["warnings"].append(f"{pid} {len(gaps)} 个缺位，见 gaps。{action}，核对采样方案。")
    return dict(id=pid, kind=kind, cat=cat, xs=xvals, ys=yvals, series=series, marks=allmarks,
                legend=bool(legend), xlabel=title(p,"x",xcol), ylabel=title(p,"y",ycols[0]),
                source=sid, cfg=p, gaps=gaps)


def is_zero(s):
    try:
        return float(s) == 0
    except ValueError:
        return False


def panels(cfg, audit):
    parts = cfg.get("panels",[{}])
    require(parts, "panels 不能为空")
    configs=[{**cfg,**p} for p in parts]
    tables=[table(p,audit) for p in configs]
    # A filter may remove the first arm from a whole panel. Retain shared slots and
    # palette indices for other arms, without creating observations or a phantom key.
    shared=defaultdict(list)
    for i,p in enumerate(configs):
        if p.get("group") and "group_order" not in p and p.get("share_groups",True):
            shared[(p["data"],p.get("sheet"),p.get("pointer"),p.get("header",1),p["group"])].append(i)
    for group_set in shared.values():
        if len(group_set)>1:
            names=list(dict.fromkeys(r[configs[i]["group"]] for i in group_set for _,r in tables[i][1]))
            for i in group_set:
                configs[i]["group_order"]=names
    return [prepare(p,f"panel-{i}",audit,t) for i,(p,t) in enumerate(zip(configs,tables),1)]
