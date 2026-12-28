"""Render the original vector, inspect real exports and compare independent rasters."""
import io
import re
import shutil
import subprocess
from pathlib import Path
import xml.etree.ElementTree as ET
from fields import NUM, require


def size_px(root):
    def value(s):
        m=re.fullmatch("("+NUM+r")\s*(px|pt|mm|cm|in|pc|q)?",s.strip(),re.I)
        if not m:
            return None
        f={"px":1,"pt":96/72,"mm":96/25.4,"cm":96/2.54,"in":96,"pc":16,"q":96/101.6}
        return float(m[1])*f[(m[2] or "px").lower()]
    size=[value(root.get(k,"")) for k in ("width","height")]
    if all(size):
        return size


def command(args):
    proc=subprocess.run(args,capture_output=True,timeout=70,check=False)
    require(proc.returncode==0,proc.stderr.decode(errors="replace")[-600:] or "导出命令失败")
    return proc


def render(engine,svg,dpi,png,pdf,audit):
    from PIL import Image
    raw=svg.read_bytes()
    if engine=="inkscape":
        tool=shutil.which("inkscape")
        require(tool,"未找到 Inkscape")
        for dest in [png]+([pdf] if pdf else []):
            proc=command([tool,str(svg),"--export-area-page","--export-dpi="+str(dpi),"--export-filename="+str(dest)])
            if proc.stderr:
                audit["warnings"].append(proc.stderr.decode(errors="replace")[-450:])
    elif engine=="cairosvg":
        import cairosvg
        audit["versions"]["cairosvg"]=cairosvg.__version__
        if pdf:
            cairosvg.svg2pdf(bytestring=raw,write_to=str(pdf),dpi=96)
        cairosvg.svg2png(bytestring=raw,write_to=str(png),dpi=96,scale=dpi/96)
    elif engine=="fitz":
        import fitz
        with fitz.open(stream=raw,filetype="svg") as doc:
            box=doc[0].rect
            wh=size_px(ET.fromstring(raw))
            wanted=[v*72/96 for v in wh] if wh else [box.width,box.height]
            with fitz.open(stream=doc.convert_to_pdf(),filetype="pdf") as src, fitz.open() as copy:
                page=copy.new_page(width=wanted[0],height=wanted[1])
                page.show_pdf_page(page.rect,src,0,keep_proportion=False)
                if pdf:
                    pdf.write_bytes(copy.tobytes())
                page.get_pixmap(dpi=dpi,alpha=True).save(str(png))
    else:
        raise ValueError("renderer 仅支持 inkscape、cairosvg、fitz")
    with Image.open(png) as im:
        im.load()
        if engine!="inkscape":
            im.save(png,dpi=(dpi,dpi))
    if pdf:
        require(pdf.read_bytes().startswith(b"%PDF-"),"PDF 导出失败")


def white(im):
    from PIL import Image
    rgba=im.convert("RGBA")
    base=Image.new("RGB",im.size,"white")
    base.paste(rgba,mask=rgba.getchannel("A"))
    return base


def diff_before(before,after,cfg,audit):
    from PIL import Image, ImageChops, ImageDraw
    with Image.open(before) as old, Image.open(after) as new:
        if old.size!=new.size:
            audit["warnings"].append("编辑改变了渲染画幅，无法逐像素对照，请核对授权范围")
            return
        delta=ImageChops.difference(white(old),white(new)).convert("L")
        mask=delta.point(lambda x:255 if x>3 else 0)
        bbox=mask.getbbox()
        audit["visual_change"]=dict(pixels=list(old.size),bbox_px=bbox,changed_pixels=mask.histogram()[255],
                                    threshold_gray=3,white_background=True)
        if not bbox:
            audit["warnings"].append("改前后未检出明显像素变化，请核对被遮挡、CSS 覆盖或仅修改了元数据")
        if cfg.get("regions"):
            draw=ImageDraw.Draw(mask)
            for x1,y1,x2,y2 in cfg["regions"]:
                require(0<=x1<x2<=1 and 0<=y1<y2<=1,"regions 需归一化的左上与右下坐标")
                draw.rectangle((x1*old.width,y1*old.height,x2*old.width,y2*old.height),fill=0)
            extra=mask.histogram()[255]
            audit["visual_change"].update(outside_pixels=extra,outside_bbox_px=mask.getbbox())
            if extra:
                audit["warnings"].append(f"指定修改区外有 {extra} 个差异像素，核查关联对象与继承样式")


def export_svg(raw,patched,cfg,out,audit):
    out(".svg").write_bytes(patched)
    dpi=audit["dpi"]
    size=size_px(ET.fromstring(patched))
    if size:
        require(min(size)>0 and size[0]*size[1]*(dpi/96)**2<100000000, "请核查 SVG 尺寸与 DPI")
    failures=[]
    for engine in ([cfg["renderer"]] if cfg.get("renderer") else ["inkscape","cairosvg","fitz"]):
        try:
            render(engine,out(".svg"),dpi,out(".png"),out(".pdf"),audit)
        except Exception as exc:
            failures.append(f"{engine}: {exc}")
            continue
        audit.update(renderer=engine,renderer_failures=failures)
        if engine=="fitz":
            audit["warnings"].append("使用 PyMuPDF 兼容渲染，请核查 CSS、尺寸和字形")
        if raw!=patched:
            out(".before.svg").write_bytes(raw)
            try:
                render(engine,out(".before.svg"),dpi,out(".before.png"),None,audit)
                diff_before(out(".before.png"),out(".png"),cfg,audit)
            except Exception as exc:
                audit["warnings"].append("改前后渲染差异未核实 "+str(exc)[:200])
        return
    raise RuntimeError("渲染不可用 "+" / ".join(failures))


def inspect_pdf(pdf,audit):
    from PIL import Image
    try:
        import fitz
    except ImportError:
        tools=[shutil.which(k) for k in ("pdftoppm","pdfinfo","pdftotext")]
        if not all(tools):
            audit["warnings"].append("PDF 仅核文件头，需另用 PDF 工具渲染、核尺寸与字体")
            return None,""
        info=command([tools[1],str(pdf)]).stdout.decode(errors="replace")
        require(re.search(r"Pages:\s+1\b",info),"PDF 应为一页")
        dims=re.search(r"Page size:\s+([\d.]+) x ([\d.]+)",info)
        txt=command([tools[2],"-enc","UTF-8",str(pdf),"-"]).stdout.decode(errors="replace")
        data=command([tools[0],"-singlefile","-scale-to","900","-png",str(pdf)]).stdout
        im=Image.open(io.BytesIO(data)).convert("RGB")
        audit["pdf"]=dict(rendered=True,reader="poppler",size_mm=[float(x)*25.4/72 for x in dims.groups()] if dims else [])
        if shutil.which("pdffonts"):
            report=command(["pdffonts",str(pdf)]).stdout.decode(errors="replace").splitlines()[2:]
            audit["pdf"]["pdffonts"]=report
            if not report or any(len(x.split())<5 or x.split()[-5]!="yes" for x in report):
                audit["warnings"].append("需核对 PDF 字体嵌入")
        else:
            audit["warnings"].append("缺少 pdffonts，未核嵌字")
        return im,txt
    audit["versions"]["PyMuPDF"]=fitz.VersionBind
    with fitz.open(str(pdf)) as doc:
        require(len(doc)==1,"PDF 应为一页")
        page=doc[0]
        wh=[page.rect.width,page.rect.height]
        fonts=[]
        for item in page.get_fonts():
            try:
                embedded=bool(item[0] and doc.extract_font(item[0])[3])
            except Exception:
                embedded=None
            fonts.append(dict(name=item[3],type=item[2],embedded=embedded))
        scale=900/max(wh)
        pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
        im=Image.frombytes("RGB",(pix.width,pix.height),pix.samples)
        txt=page.get_text()
        # Direct colour operators in the page stream are evidence, not an ICC/prepress check.
        stream=page.read_contents() or b""
        ops={}
        for space,pattern in (("DeviceRGB",rb"(?<!\S)(?:rg|RG)(?!\S)"),
                              ("DeviceGray",rb"(?<!\S)(?:g|G)(?!\S)"),
                              ("DeviceCMYK",rb"(?<!\S)(?:k|K)(?!\S)")):
            ops[space]=len(re.findall(pattern,stream))
        audit["pdf"]=dict(rendered=True,reader="PyMuPDF",size_mm=[v*25.4/72 for v in wh],
                          fonts=fonts,text_chars=len(txt),images=len(page.get_images()),page_color_operators=ops)
        if (audit["svg"]["text"] and not fonts) or any(not f["embedded"] for f in fonts):
            audit["warnings"].append("未确认所有 PDF 字体嵌入")
        return im,txt


def sample_colors(im,marks,box,kind,audit):
    """Independent pixel evidence, not a proof of a mark's value or uniqueness."""
    from PIL import ImageColor
    if not marks or not box or len(box)!=4:
        return
    sx,sy=im.width/box[2],im.height/box[3]
    data=im.load()
    skips=[]
    misses=[]
    examples=[]
    hits=0
    for m in marks:
        if "svg_x_pt" not in m or "color" not in m:
            skips.append(m.get("id"))
            continue
        if "svg_left_pt" in m:
            a,b=m["svg_left_pt"],m["svg_right_pt"]
            c,d=m["svg_from_pt"],m["svg_to_pt"]
            if (abs(b-a)*sx<1 or (abs(d-c)*sy<1 and "zero_id" not in m)):
                skips.append(m["id"])
                continue
            # Stay inside the glyph, away from error stems and cell-center text.
            positions=[(a+fx*(b-a),c+fy*(d-c)) for fx in (.24,.76,.4,.6) for fy in (.25,.76,.45)]
            radius=1 if "zero_id" in m else 0
        else:
            positions=[(m["svg_x_pt"],m["svg_y_pt"])]
            radius=max(1,min(7,round(min(sx,sy)*2)))
        desired=ImageColor.getrgb(m["color"])
        best=256
        point=None
        for x,y in positions:
            u,v=int((x-box[0])*sx),int((y-box[1])*sy)
            for j in range(max(0,v-radius),min(im.height,v+radius+1)):
                for i in range(max(0,u-radius),min(im.width,u+radius+1)):
                    delta=max(abs(a-b) for a,b in zip(data[i,j],desired))
                    if delta<best:
                        best,point=delta,[i,j]
            if best<=4:
                break
        item=dict(id=m["id"],expected=m["color"],near_px=point,max_channel_delta=best)
        if best>42:
            misses.append(item)
        else:
            hits+=1
            if len(examples)<3:
                examples.append(item)
    audit[kind]["color_samples"]=dict(matched=hits,unconfirmed=len(misses),unconfirmed_sample=misses[:16],
                                      skipped=len(skips),skipped_sample=skips[:16],examples=examples,threshold=42,
                                      raster_pixels=list(im.size))
    if misses or skips:
        audit["warnings"].append(f"{kind.upper()} 局部色样未确认 {len(misses)} 个，另有 {len(skips)} 个未抽样，核查极小值、重叠与颜色")


def inspect_files(out,audit,cfg,marks=None):
    from PIL import Image, ImageChops, ImageStat, __version__ as pillow
    audit["versions"]["Pillow"]=pillow
    root=ET.parse(out(".svg")).getroot()
    wh=size_px(root)
    viewbox=[float(v) for v in re.findall(NUM,root.get("viewBox",""))]
    target=cfg.get("size_mm")
    if wh:
        mm=[v*25.4/96 for v in wh]
        if target and any(abs(a-b)>.02 for a,b in zip(mm,target)):
            audit["warnings"].append("SVG 画幅与 size_mm 不符，编辑模式按原画布导出")
        target=target or mm
    else:
        audit["warnings"].append("SVG 缺绝对物理尺寸，需核对 viewBox 和预期画幅")
    texts=["".join(e.itertext()) for e in root.findall(".//{*}text")]
    audit["svg"]=dict(text=len(texts),groups=len(root.findall(".//{*}g")),images=len(root.findall(".//{*}image")),
                      width=root.get("width"),height=root.get("height"),viewBox=root.get("viewBox"),
                      size_mm=mm if wh else None)
    if not texts:
        audit["warnings"].append("SVG 中无可编辑 text，请核查是否已转曲")
    if audit["svg"]["images"]:
        audit["warnings"].append("SVG 含嵌入图像，请核对是否需要原生可编辑对象")
    with Image.open(out(".png")) as im:
        im.load()
        require(im.format=="PNG","PNG 解码失败")
        pixels=list(im.size)
        dpi=im.info.get("dpi",[])
        alpha=im.getchannel("A").getextrema() if "A" in im.getbands() else [255,255]
        audit["png"]=dict(pixels=pixels,mode=im.mode,dpi=dpi,icc=bool(im.info.get("icc_profile")),alpha_range=alpha)
        if not dpi or any(abs(v-audit["dpi"])>1 for v in dpi):
            audit["warnings"].append("PNG 分辨率元数据缺失或与目标不符")
        if cfg.get("transparent") and alpha[0]!=0:
            audit["warnings"].append("PNG 无全透明像素")
        if target and any(abs(mm_val*audit["dpi"]/25.4-v)>1.51 for mm_val,v in zip(target,pixels)):
            audit["warnings"].append("PNG 实际像素与目标物理尺寸不符")
        rgb=white(im)
        sample_colors(rgb,marks,viewbox,"png",audit)
        preview=rgb.copy() if max(pixels)<=900 else rgb.resize(tuple(max(1,round(v*900/max(pixels))) for v in pixels),Image.Resampling.LANCZOS)
        diff=ImageChops.difference(rgb,Image.new("RGB",rgb.size,rgb.getpixel((0,0)))).convert("L")
        box=diff.point(lambda x:255 if x>10 else 0).getbbox()
        audit["png"]["ink_bbox_px"]=box
        if not box:
            audit["warnings"].append("PNG 近乎空白，请核查")
        elif min(box[0],box[1],im.width-box[2],im.height-box[3])<1:
            audit["warnings"].append("可见内容触及画布边界，核查裁切或满版背景")
        del rgb,diff
    require(out(".pdf").read_bytes().startswith(b"%PDF-"),"PDF 文件头错误")
    other,text=inspect_pdf(out(".pdf"),audit)
    if other is None:
        return
    sample_colors(other,marks,viewbox,"pdf",audit)
    dims=audit["pdf"]["size_mm"]
    if target and (not dims or any(abs(a-b)>.12 for a,b in zip(dims,target))):
        audit["warnings"].append("PDF 物理尺寸与目标不符")
    if any(abs(v*audit["dpi"]/25.4-px)>2 for v,px in zip(dims,pixels)):
        audit["warnings"].append("PDF 与 PNG 尺寸不一致")
    def compact(s):
        return "".join(s.split())
    body=compact(text)
    missing=[s for s in texts if compact(s) not in body]
    audit["pdf"].update(unmatched_text_count=len(missing),unmatched_sample=missing[:10])
    if missing or "\ufffd" in text:
        audit["warnings"].append(f"PDF 文字层有 {len(missing)} 个 SVG 标签未按原序匹配或存在替代符，请检查旋转、上下标和字形")
    delta=ImageChops.difference(other.resize(preview.size,Image.Resampling.LANCZOS),preview)
    mean=sum(ImageStat.Stat(delta).mean)/3
    audit["pdf"]["mean_abs_rgb_delta_255"]=round(mean,3)
    if mean>7:
        audit["warnings"].append("PDF 渲染与 PNG 的整体差异较大，核对字体、遮挡和色值")


def proof_pages(out,cfg,audit,folder):
    """Independently open the finished PDF and SVG into a new working directory."""
    from PIL import Image,ImageChops,ImageStat
    from svg_edit import nodes
    folder.mkdir(parents=True,exist_ok=True)
    require(not any(folder.iterdir()) and not folder.is_symlink(),"请为 --proof 指定新的空工作目录")
    info=dict(previews=[],warnings=[],versions={},svg=audit["svg"])
    if "pdf" in audit:
        im,_=inspect_pdf(out(".pdf"),info)
        if im is not None:
            im.save(folder/"page.png")
            info["previews"].append("page.png")
    nodes(out(".svg").read_bytes())
    failures=[]
    for engine in ([cfg["renderer"]] if "renderer" in cfg else ["inkscape","cairosvg","fitz"]):
        try:
            dpi=min(160,audit["dpi"])
            render(engine,out(".svg"),dpi,folder/"vector.png",None,info)
            with Image.open(folder/"vector.png") as im,Image.open(out(".png")) as png:
                svg=white(im)
                ref=white(png).resize(svg.size,Image.Resampling.LANCZOS)
                delta=ImageChops.difference(svg,ref)
                dist=sum(ImageStat.Stat(delta).mean)/3
                info["svg_png_mean_abs_rgb_delta_255"]=round(dist,3)
                if dist>7:
                    info["warnings"].append("独立 SVG 渲染与 PNG 整体差异较大，请看 vector.png 的字体和样式")
            info["previews"].append("vector.png")
            info.update(svg_renderer=engine,svg_dpi=dpi)
            if engine=="fitz":
                info["warnings"].append("PyMuPDF 对 SVG 的 CSS、字体和滤镜支持有限")
            break
        except Exception as exc:
            failures.append(engine+" "+str(exc)[:200])
    else:
        info["warnings"].append("没有取得独立 SVG 渲染 "+str(failures))
    info["reader_failures"]=failures
    return info
