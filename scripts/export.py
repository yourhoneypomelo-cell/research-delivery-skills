"""Real SVG/PDF/PNG export, disk readback, and visual locality checks."""
import math
import re
import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

from chart import require, NUM
from preserve import nodes


def unit(s):
    if not s:
        return None
    m = re.fullmatch(r"("+NUM+r")\s*(px|pt|in|cm|mm|pc|Q)?",s.strip(),re.I)
    if not m:
        return None
    return float(m[1])*dict(px=25.4/96,pt=25.4/72,pc=25.4/6,mm=1,cm=10,q=.25,**{"in":25.4})[(m[2] or "px").lower()]


def canvas(raw):
    attrs = ET.fromstring(raw).attrib
    w,h = unit(attrs.get("width")),unit(attrs.get("height"))
    vb = [float(x) for x in re.findall(NUM,attrs.get("viewBox",""))]
    if vb:
        require(len(vb)==4 and min(vb[2:])>0,"viewBox 无效")
        if not w and not h:
            w,h = vb[2]*25.4/96,vb[3]*25.4/96
        elif not w:
            w = h*vb[2]/vb[3]
        elif not h:
            h = w*vb[3]/vb[2]
    require(w and h and min(w,h)>0,"源 SVG 需有明确尺寸或 viewBox")
    return (w,h),vb or [0,0,w*96/25.4,h*96/25.4],attrs.get("preserveAspectRatio","xMidYMid meet").strip()


def render(engine, path, img, pdf, dpi, audit):
    """The two exports come from the very same SVG byte stream."""
    raw = path.read_bytes()
    dims,_,_ = canvas(raw)
    pixels = [round(s/25.4*dpi) for s in dims]
    require(min(pixels)>0 and pixels[0]*pixels[1]<=100_000_000,"检查 dpi 或原稿尺寸，单幅 PNG 上限 1 亿像素")
    if engine=="inkscape":
        for dest in (img,pdf):
            if dest is None:
                continue
            p = subprocess.run(["inkscape",str(path),"--export-area-page","--export-dpi="+str(dpi),
                                "--export-filename="+str(dest)],capture_output=True,timeout=75)
            require(p.returncode==0,p.stderr.decode(errors="replace")[-350:])
            if p.stderr:
                audit["warnings"].append(p.stderr.decode(errors="replace")[-350:])
    elif engine=="rsvg-convert":
        for dest in (img,pdf):
            if dest is None:
                continue
            opts = ["-z",str(dpi/96)] if dest==img else ["-f","pdf","-d","96","-p","96"]
            p = subprocess.run([engine,*opts,"-o",str(dest),str(path)],capture_output=True,timeout=65)
            require(p.returncode==0,p.stderr.decode(errors="replace")[-350:])
    elif engine=="cairosvg":
        import cairosvg
        audit["versions"]["cairosvg"] = cairosvg.__version__
        if pdf is not None:
            cairosvg.svg2pdf(bytestring=raw,write_to=str(pdf),dpi=96)
        cairosvg.svg2png(bytestring=raw,write_to=str(img),dpi=96,output_width=pixels[0],output_height=pixels[1])
    elif engine=="fitz":
        import fitz
        from markers import expand
        raw,count = expand(raw)
        if count and pdf is not None:
            audit.setdefault("fitz_markers",{})[path.name] = count
            audit["warnings"].append("备用渲染流已展开首尾标记，核对实图端点、裁切与样式，交付 SVG 仍用原标记")
        with fitz.open(stream=raw,filetype="svg") as doc, fitz.open() as final:
            vector = doc.convert_to_pdf()
            with fitz.open(stream=vector,filetype="pdf") as source:
                ratio = source[0].rect.width/source[0].rect.height
                require(abs(ratio*dims[1]/dims[0]-1)<.015,"PyMuPDF SVG 纵横比异常，尝试其他后端")
                page = final.new_page(width=dims[0]*72/25.4,height=dims[1]*72/25.4)
                page.show_pdf_page(page.rect,source,0,keep_proportion=False)
                if pdf is not None:
                    final.save(str(pdf))
                page.get_pixmap(dpi=dpi,alpha=True).save(str(img))
        if pdf is not None:
            audit["warnings"].append("PyMuPDF 兼容渲染，请重点核对 CSS、标记、字形与裁切")
    else:
        raise ValueError("renderer 仅支持 inkscape、cairosvg、rsvg-convert、fitz")
    from PIL import Image
    with Image.open(img) as im:
        im.load()
        require(all(abs(a-b)<=2 for a,b in zip(im.size,pixels)),
                f"{engine} 像素 {im.size} 与原尺寸对应的 {pixels} 不符")
        copy = im.copy()
    copy.save(img,dpi=(dpi,dpi))
    if pdf is not None:
        require(pdf.is_file() and pdf.read_bytes().startswith(b"%PDF-"),"未得到有效 PDF")


def export(cfg,out,audit):
    failures = []
    svg = out(".svg")
    nodes(svg.read_bytes())
    candidates = [cfg["renderer"]] if cfg.get("renderer") else ["inkscape","cairosvg","rsvg-convert","fitz"]
    for engine in candidates:
        if engine in ("inkscape","rsvg-convert") and not shutil.which(engine):
            failures.append(engine+" unavailable")
            continue
        try:
            render(engine,svg,out(".png"),out(".pdf"),audit["dpi"],audit)
            audit.update(renderer=engine,renderer_failures=failures)
            return
        except Exception as e:
            failures.append(engine+": "+str(e)[:370])
            for ext in (".png",".pdf"):
                out(ext).unlink(missing_ok=True)
    raise RuntimeError("渲染未完成 "+ " / ".join(failures))


def rectangle(region, geom, pixels):
    (mw,mh),(x,y,w,h),mode = geom
    a,b,r,t = region
    require(a<r and b<t, "regions 请用根 viewBox 中 [左,上,右,下]")
    sx,sy = mw/w,mh/h
    dx,dy = 0,0
    if mode!="none":
        scale = (max if "slice" in mode else min)(sx,sy)
        dx = (mw-w*scale)*(0 if "xMin" in mode else 1 if "xMax" in mode else .5)
        dy = (mh-h*scale)*(0 if "YMin" in mode else 1 if "YMax" in mode else .5)
        sx=sy=scale
    f = lambda v: ((v-x)*sx+dx)*pixels[0]/mw
    g = lambda v: ((v-y)*sy+dy)*pixels[1]/mh
    return [math.floor(f(a)),math.floor(g(b)),math.ceil(f(r))-1,math.ceil(g(t))-1]


def delta(raw,cfg,out,audit):
    from PIL import Image,ImageChops,ImageDraw,ImageOps
    src = out(".before.svg")
    src.write_bytes(raw)
    render(audit["renderer"],src,out(".before.png"),out(".before.pdf"),audit["dpi"],audit)
    geom = canvas(raw)
    with Image.open(out(".before.png")) as im, Image.open(out(".png")) as new:
        if geom!=canvas(out(".svg").read_bytes()) or im.size!=new.size:
            audit["warnings"].append("画幅、viewBox 或比例变化，未断言局部像素保真")
            audit["pixel_diff"] = dict(status="incompatible_canvas")
            return False
        old,now = im.convert("RGBA"),new.convert("RGBA")
    dr,dg,db,da = ImageChops.difference(old,now).split()
    d = ImageChops.lighter(ImageChops.lighter(dr,dg),ImageChops.lighter(db,da))
    mask = d.point(lambda v:255 if v>0 else 0)
    def count(diff):
        return diff.histogram()[255]
    vis = ImageOps.grayscale(now.convert("RGB")).point(lambda v:round(200+.21*v)).convert("RGB")
    vis.paste("#007267",mask=mask)
    regions = cfg.get("regions",[])
    protected = cfg.get("protect_regions",[])
    obs = dict(changed_pixels=count(mask),bbox_px=mask.getbbox(),pixels=mask.size,
               outside_regions=None,in_protected=None,regions=regions,protect_regions=protected)
    def raster(window_list):
        allowed = Image.new("L",mask.size,0)
        draw = ImageDraw.Draw(allowed)
        for box in window_list:
            pixels = rectangle(box,geom,mask.size)
            require(pixels[2]>=0 and pixels[3]>=0 and pixels[0]<mask.width and pixels[1]<mask.height,
                    f"区域 {box} 在原图之外")
            draw.rectangle(pixels,fill=255)
        return allowed
    if regions:
        outside = ImageChops.subtract(mask,raster(regions))
        obs.update(outside_regions=count(outside),outside_bbox_px=outside.getbbox())
        vis.paste("#D53519",mask=outside)
    if protected:
        hit = ImageChops.multiply(mask,raster(protected))
        obs.update(in_protected=count(hit),protected_bbox_px=hit.getbbox())
        vis.paste("#D53519",mask=hit)
    if obs["in_protected"] or obs["outside_regions"]:
        audit["warnings"].append("原稿非授权区像素改变，请回查继承、共享引用、变换或长标签")
    if not obs["changed_pixels"]:
        audit["warnings"].append("字节有变化，未检出可见像素变化，请确认是否符合要求")
    audit["pixel_diff"] = obs
    vis.save(out(".diff.png"))
    return True


def text_conflicts(page):
    """Only horizontal, distinct PDF text spans. Significant intersections are candidates."""
    spans = []
    for block in page.get_text("dict",flags=0).get("blocks",[]):
        for line in block.get("lines",[]):
            if abs(line["dir"][1])>.02:
                continue
            spans.extend(s for s in line["spans"] if s["text"].strip())
    seen = set()
    active = []
    for s in sorted(spans,key=lambda x:x["bbox"][1]):
        x,y,r,b = s["bbox"]
        active = [t for t in active if t["bbox"][3] > y]
        for t in active:
            X,Y,R,B = t["bbox"]
            w,h = min(r,R)-max(x,X),min(b,B)-max(y,Y)
            if w>max(.8,min(r-x,R-X)*.09) and h>max(1,min(b-y,B-Y)*.34):
                seen.add((s["text"][:64],t["text"][:64],round(max(x,X),1),round(y,1)))
        active.append(s)
        if len(seen)>=60:
            break
    return seen


def check_files(cfg,out,audit):
    """Report measurements without generalizing to editorial or scientific approval."""
    from PIL import Image,ImageChops
    root = ET.parse(out(".svg")).getroot()
    labels = ["".join(t.itertext()) for t in root.findall(".//{*}text")]
    audit["svg"] = dict(text=len(labels),groups=len(root.findall(".//{*}g")),
                        images=len(root.findall(".//{*}image")),width=root.get("width"),height=root.get("height"),
                        viewBox=root.get("viewBox"),layers=[t.get("{http://www.inkscape.org/namespaces/inkscape}label")
                        for t in root.findall(".//{*}g") if t.get("{http://www.inkscape.org/namespaces/inkscape}groupmode")=="layer"])
    warn = audit["warnings"]
    if not labels:
        warn.append("SVG 无可编辑 text，请查文字是否已转曲")
    mm = canvas(out(".svg").read_bytes())[0]
    audit["svg"]["mm"] = mm
    target = cfg.get("size_mm",audit.get("size_mm",mm))
    if any(abs(a-b)>.08 for a,b in zip(target,mm)):
        warn.append("SVG 与目标物理尺寸不一致，未自动缩放原稿")
    with Image.open(out(".png")) as im:
        im.load()
        require(im.format=="PNG","PNG 解码失败")
        px = list(im.size)
        audit["png"] = dict(pixels=px,mode=im.mode,dpi=im.info.get("dpi"),
                            icc=bool(im.info.get("icc_profile")),has_alpha="A" in im.getbands())
        if not im.info.get("dpi") or any(abs(v-audit["dpi"])>1 for v in im.info["dpi"]):
            warn.append("PNG 分辨率元数据缺失或与目标不符")
        if any(abs(a/25.4*audit["dpi"]-b)>2 for a,b in zip(target,px)):
            warn.append("PNG 尺寸与目标不一致")
        white = Image.new("RGBA",im.size,"white")
        flat = Image.alpha_composite(white,im.convert("RGBA")).convert("RGB")
        bbox = ImageChops.difference(flat,white.convert("RGB")).getbbox()
        audit["png"]["nonwhite_bbox"] = bbox
        if not bbox:
            warn.append("白底预览未发现内容，请检查空白或透明度")
        elif not min(bbox[0],bbox[1],im.width-bbox[2],im.height-bbox[3]):
            warn.append("有色内容触及画幅边缘，检查裁切或满版背景")
        flat.thumbnail((950,950))
        del white
    require(out(".pdf").read_bytes().startswith(b"%PDF-"),"PDF 文件头错误")
    try:
        import fitz
    except ImportError:
        warn.append("未装 PyMuPDF，PDF 只检查了文件头，请另行打开复核")
        return
    audit["versions"]["PyMuPDF"] = fitz.VersionBind
    with fitz.open(str(out(".pdf"))) as pdf:
        require(len(pdf)==1,"要求单页 PDF")
        page = pdf[0]
        pt = [page.rect.width,page.rect.height]
        fonts = [dict(name=item[3],type=item[2],embedded=bool(item[0] and pdf.extract_font(item[0])[3]))
                 for item in page.get_fonts()]
        pix = page.get_pixmap(matrix=fitz.Matrix(flat.width/pt[0],flat.height/pt[1]),alpha=False)
        other = Image.frombytes("RGB",(pix.width,pix.height),pix.samples).resize(flat.size)
        diff = ImageChops.difference(flat,other).convert("L")
        mae = sum(i*w for i,w in enumerate(diff.histogram()))/(diff.width*diff.height)
        if mae>9:
            warn.append("PDF 与 PNG 缩小白底预览差异较大，核对字体、标记及透明度")
        lines = [span for block in page.get_text("dict",flags=0).get("blocks",[])
                 for line in block.get("lines",[]) for span in line["spans"]]
        fontpts = [s["size"] for s in lines if s["text"].strip()]
        compact = lambda s:re.sub(r"\s+","",s)
        extracted = compact("".join(s["text"] for s in lines))
        miss = [s for s in labels if compact(s) and compact(s) not in extracted]
        fig_mm = [v*25.4/72 for v in pt]
        issues = text_conflicts(page)
        before = set()
        if issues and out(".before.pdf").is_file():
            with fitz.open(str(out(".before.pdf"))) as prior:
                before = text_conflicts(prior[0])
        if issues-before:
            warn.append("PDF 文字框可能叠压，请看成品 "+str(sorted(issues-before)[:3]))
        if issues & before:
            warn.append("原稿与改稿均有文字框叠压候选，核对授权范围 "+str(sorted(issues & before)[:3]))
        audit["pdf"] = dict(size_mm=fig_mm,fonts=fonts,rendered=True,
            text_overlaps_pt=sorted(issues),also_in_source_pt=sorted(issues & before),
            min_text_pt=min(fontpts,default=None),text_spans=len(fontpts),
            labels_not_recovered=len(miss),examples=miss[:8],thumbnail_gray_mae=round(mae,3))
        if (labels and not fonts) or not all(f["embedded"] for f in fonts):
            warn.append("未确认所有 PDF 字体嵌入")
        if miss:
            warn.append(f"PDF 提取未逐字复现 {len(miss)} 条 SVG 标签，请查看 PDF 字形和分行")
        if any(abs(a-b)>.08 for a,b in zip(target,fig_mm)):
            warn.append("PDF 与目标物理尺寸不符")
        if any(abs(v*audit["dpi"]/72-p)>2 for v,p in zip(pt,px)):
            warn.append("PDF 与 PNG 物理尺寸不一致")
        if fontpts and min(fontpts)+.05<cfg.get("min_font_pt",0):
            warn.append("PDF 文字小于目标最小字号")
        if cfg.get("pdf_preview"):
            other.save(out(".pdf.png"))
