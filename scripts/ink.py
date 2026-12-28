"""Local type metrics and rendering of the actual, self-contained SVG sheets."""
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET
import io
import os
import re
import shutil
import subprocess
import unicodedata
from paperio import require

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)


def fonts(cjk, explicit):
    if explicit:
        require(Path(explicit).is_file(),"字体文件不存在")
        yield str(Path(explicit).resolve()),0,""
        return
    if os.name=="nt":
        folder=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
        for f,family in ([("msyh.ttc","Microsoft YaHei"),("simhei.ttf","SimHei")] if cjk else [("arial.ttf","Arial"),("msyh.ttc","Microsoft YaHei")]):
            if (folder/f).is_file():
                yield str(folder/f),0,family
    if shutil.which("fc-match"):
        try:
            cmd=["fc-match","-s","-f","%{file}\t%{index}\t%{family}\n","sans-serif:lang=zh-cn" if cjk else "sans-serif:lang=en"]
            res=subprocess.run(cmd,capture_output=True,timeout=5,encoding="utf8",errors="replace")
            choices=[]
            for line in res.stdout.splitlines():
                vals=line.split("\t")
                if len(vals)==3 and vals[1].isdigit() and Path(vals[0]).is_file():
                    choices.append((vals[0],int(vals[1]),vals[2].split(",")[0]))
            if cjk:
                order=["Noto Sans CJK SC","Noto Sans SC","Source Han Sans SC","WenQuanYi Micro Hei","WenQuanYi Zen Hei",
                       "Noto Sans CJK TC","Noto Sans CJK JP","Noto Serif CJK SC","Droid Sans Fallback"]
                choices.sort(key=lambda f: order.index(f[2]) if f[2] in order else len(order))
            yield from choices[:24]
        except (OSError,subprocess.TimeoutExpired):
            pass
    for file,index,name in [
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",2,"Noto Sans CJK SC"),
        ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",0,"WenQuanYi Micro Hei"),
        ("/System/Library/Fonts/PingFang.ttc",0,"PingFang SC"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",0,"DejaVu Sans")]:
        if Path(file).is_file():
            yield file,index,name


class Type:
    def __init__(self, text, explicit=None):
        self.errors=[]
        chars=set("".join(text))
        cjk=any(unicodedata.east_asian_width(c) in "WF" for c in chars)
        self.family="Noto Sans CJK SC" if cjk else "DejaVu Sans"
        self.pil=None
        self.path=None
        self.memory=None
        try:
            from PIL import ImageFont
            self.pil=ImageFont
        except ImportError:
            self.errors.append("缺少 Pillow，使用保守估宽，须复查实际字宽")
        best=None
        for path,index,family in fonts(cjk,explicit):
            if not self.pil:
                self.family=family or self.family
                self.path=path
                break
            try:
                f=self.pil.truetype(path,22,index=index)
                # Catch missing CJK fonts even when fontconfig substituted a Latin face.
                sample=bytes(f.getmask("\U0010ffff"))
                if cjk and sample==bytes(f.getmask("研")) and not explicit:
                    continue
                bad=[x for x in sorted(chars) if not x.isspace() and bytes(f.getmask(x))==sample]
                if best is None or len(bad)<len(best[3]):
                    best=(path,index,family or f.getname()[0],bad)
                if not bad or len(bad)<=2:
                    break
            except (OSError,ValueError):
                continue
        if best:
            self.path,self.index,self.family,bad=best
            if bad:
                self.errors.append("可能缺字 "+"".join(bad[:26])+"，复核预览，必要时换 --font")
        elif self.pil:
            try:
                import fitz
                self.memory=fitz.Font("china-s" if cjk else "helv").buffer
                self.index=0
                self.font(20)
                self.errors.append("无适用系统字体。PNG 使用内置替代字形，SVG 端请复核字体")
            except Exception:
                self.memory=None
                self.pil=None
                self.errors.append("未识别适用字体，请指定 --font 并检查预览")
        if not self.path and not self.memory:
            self.errors.append("未验证字体覆盖，检查实际字形和换行")

    @lru_cache(maxsize=45)
    def font(self,size):
        return self.pil.truetype(self.path or io.BytesIO(self.memory),size,index=self.index)

    @lru_cache(maxsize=32000)
    def width(self,s,size):
        if self.pil:
            return self.font(size).getlength(s)
        return sum(size*(1.03 if unicodedata.east_asian_width(c) in "WFA" or c in "WM" else .71) for c in s)

    def wrap(self,txt,width,size):
        limit=width*.934-3
        out=[]
        for line in txt.splitlines():
            atoms=re.findall(r"[a-zA-Z0-9_]+(?:[.,:/+%-][a-zA-Z0-9_]+)*[%‰]?|\s+|.",line)
            buf=""
            first=len(out)
            for atom in atoms:
                atom=" " if atom.isspace() else atom
                if buf and self.width(buf+atom,size)>limit:
                    closing=atom[0] in "，。：；、？！）】》〉」』….,;:!?)%‰]}”"
                    if closing and self.width(buf+atom,size)<width-3:
                        buf+=atom
                        continue
                    if closing and len(buf)>1:
                        tail=re.search(r"[a-zA-Z\d.]+$|.$",buf)
                        if tail and tail.start()>0:
                            atom=tail[0]+atom
                            buf=buf[:tail.start()]
                    if len(buf)>1 and buf[-1] in "（【《“([":
                        atom=buf[-1]+atom
                        buf=buf[:-1]
                    if buf.strip():
                        out.append(buf.strip())
                    buf=""
                if self.width(atom,size)>limit:
                    # Preserve the visual boundaries in long accession codes and paths.
                    for piece in re.split(r"(?<=[_/.-])",atom):
                        if buf and self.width(buf+piece,size)>limit:
                            out.append(buf)
                            buf=""
                        if self.width(piece,size)>limit:
                            for c in piece:
                                if buf and self.width(buf+c,size)>limit:
                                    out.append(buf)
                                    buf=""
                                buf+=c
                        else:
                            buf+=piece
                else:
                    buf=(buf+atom).lstrip()
            if buf.strip():
                out.append(buf.strip())
            # Avoid a one-character last line in Chinese; keep Latin words intact.
            if len(out)-first>=2 and len(out[-1])<=2 and len(out[-2])>=5:
                before,after=out[-2:]
                if re.search(r"[\u3400-\u9fff]{3}$",before):
                    for cut in range(min(6,(len(before)-len(after))//2),0,-1):
                        if re.search(r"[\u3400-\u9fff]$",before[:-cut]) and self.width(before[-cut:]+after,size)<=limit:
                            out[-2:]=[before[:-cut],before[-cut:]+after]
                            break
        return out


def element(group,tag,**kv):
    return ET.SubElement(group,"{"+NS+"}"+tag,{k.replace("_","-"):str(v) for k,v in kv.items()})


def canvas(w,h):
    return ET.Element("{"+NS+"}svg", {"width":str(w),"height":str(h),"viewBox":f"0 0 {w} {h}"})


def raster_pil(root,ty,scale):
    """Fallback for the exact subset emitted by atlas. All positions come from re-read XML."""
    from PIL import Image, ImageDraw
    mul=lambda v:round(float(v)*scale)
    im=Image.new("RGB",(mul(root.get("width")),mul(root.get("height"))),"white")
    pen=ImageDraw.Draw(im)
    for el in root.iter():
        tag=el.tag.split("}")[-1]
        if tag in ("title","desc","svg","g"):
            continue
        g=el.get
        fill=g("fill")
        if tag=="rect":
            x,y=mul(g("x")),mul(g("y"))
            box=(x,y,x+mul(g("width"))-1,y+mul(g("height"))-1)
            pen.rounded_rectangle(box,radius=mul(g("rx",0)),fill=fill,outline=g("stroke"),width=max(1,mul(g("stroke-width",1))))
        elif tag=="line":
            pen.line([mul(g(n)) for n in ("x1","y1","x2","y2")],fill=g("stroke"),width=max(1,mul(g("stroke-width",1))))
        elif tag=="polygon":
            pen.polygon([tuple(map(mul,p.split(",")))for p in g("points").split()],fill=fill)
        elif tag=="text":
            pen.text((mul(g("x")),mul(g("y"))),el.text or "",fill=fill,font=ty.font(mul(g("font-size"))),anchor="ls")
        else:
            raise ValueError("不支持的绘图元素 "+tag)
    return im


def inspect_pixels(page,image,scale,ty,number,info):
    """Check rendered pixels inside cards and relation rows, independently of the layout pass."""
    from PIL import Image, ImageChops, ImageColor
    checked=info.setdefault("pixel_checks",{"cards":0,"text_runs":0,"arrowheads":0,"symmetric_pairs":0})
    alerts=info["warnings"]
    def ink(box,background):
        coords=tuple(round(v*scale)for v in box)
        if coords[2]<=coords[0] or coords[3]<=coords[1]:
            return False
        patch=image.crop(coords)
        blank=Image.new("RGB",patch.size,ImageColor.getrgb(background))
        return any(high>55 for low,high in ImageChops.difference(patch,blank).getextrema())
    for item in page.iter("{"+NS+"}g"):
        node=item.get("data-node")
        link=item.get("data-link")
        if not (node or link):
            continue
        tag=f"P{number} {node or link} "
        rect=item.find("{"+NS+"}rect")
        x,y,w,h=[int(rect.get(key))for key in ("x","y","width","height")]
        bg=rect.get("fill")
        if node:
            checked["cards"]+=1
            if (ink((x+w-12,y+10,x+w-4,y+h-10),bg)
                or ink((x+15,y+h-7,x+w-15,y+h-3),bg)
                or ink((x+15,y+3,x+w-15,y+8),bg)):
                alerts.append(tag+"渲染内容触及内边距，检查字宽、行距或换字体")
        if link and item.get("data-directed")=="true":
            cap=item.find("{"+NS+"}polygon")
            xx,yy=map(int,cap.get("points").split()[0].split(","))
            if not ink((xx-9,yy-4,xx-6,yy-2),bg):
                alerts.append(tag+"箭头区域未检出墨迹")
            checked["arrowheads"]+=1
        elif link:
            for dot in item.findall("{"+NS+"}rect")[1:]:
                xx,yy=int(dot.get("x")),int(dot.get("y"))
                if not ink((xx+2,yy+2,xx+6,yy+6),bg):
                    alerts.append(tag+"对称端点未检出墨迹")
            checked["symmetric_pairs"]+=1
        for t in item.findall("{"+NS+"}text"):
            a,b,size=[int(t.get(field))for field in ("x","y","font-size")]
            width=ty.width(t.text or "",size)
            if width>=5:
                checked["text_runs"]+=1
                if not ink((a-1,b-size,a+width+2,b+size*.3),bg):
                    alerts.append(tag+"文字区域未检出墨迹 "+(t.text or "")[:30])


def render(svg, dest, ty, preview="auto", scale=1.5):
    """Slice the SVG back into same-sized plates, render, inspect, and assemble."""
    original=ET.parse(svg).getroot()
    w,h=int(original.get("width")),int(original.get("height"))
    pages=original.findall("{"+NS+"}g")
    info={"font":ty.family,"sheets":len(pages),"geometry":[w,h],"scale":scale,"warnings":list(ty.errors),"rendered":[]}
    if preview=="none":
        info["warnings"].append("跳过渲染。尚无 PNG 或 PDF")
        return info
    from PIL import Image, ImageChops
    backend=None
    if preview!="pillow" and not ty.memory:
        try:
            import cairosvg
            backend=cairosvg
        except Exception:
            if preview=="cairo":
                raise ValueError("CairoSVG 不可用")
    require(backend or ty.pil, "需要 CairoSVG 或可用的 Pillow 字体")
    info["engine"]="CairoSVG" if backend else "Pillow (SVG subset)"
    # Keep normal maps in one scrollable PNG. Huge graphs get per-sheet PNGs and a PDF.
    single=w*h*scale*scale<=38_000_000 and h*scale<=26000
    if not single:
        info["warnings"].append("大图仅分张导出 PNG，请使用完整 PDF 或按页交付")
    frames=[]
    pdfs=[]
    offset=0
    for k,g in enumerate(pages,1):
        height=int(g.get("data-height"))
        require(g.attrib.pop("transform")=="translate(0 "+str(offset)+")","画板偏移不一致")
        offset+=height
        page=canvas(w,height)
        page.append(g)
        raw=ET.tostring(page,encoding="utf-8")
        if backend:
            try:
                image=Image.open(io.BytesIO(backend.svg2png(bytestring=raw,scale=scale))).convert("RGB")
            except Exception as exc:
                if preview=="cairo" or not ty.pil:
                    raise
                image=raster_pil(page,ty,scale)
                info["engine"]="Pillow fallback"
                info["warnings"].append("CairoSVG 转用 Pillow "+str(exc)[:100])
                backend=None
        else:
            image=raster_pil(page,ty,scale)
        require(abs(image.width-w*scale)<2 and abs(image.height-height*scale)<2,"渲染尺寸异常")
        inspect_pixels(page,image,scale,ty,k,info)
        # Ignore full-bleed background. Detect blank plates and export clipping at both sides.
        mid=image.crop((0,round(12*scale),image.width,image.height-round(12*scale)))
        bg=Image.new("RGB",mid.size,mid.getpixel((0,0)))
        ink=ImageChops.difference(mid,bg).convert("L").point(lambda v: 255 if v>45 else 0).getbbox()
        require(ink and ink[2]-ink[0]>w*scale*.2,"预览为空或主体缺失")
        if ink[0]<scale*6 or ink[2]>image.width-scale*6:
            info["warnings"].append(f"P{k} 靠边，请检查实际裁切")
        del bg,mid
        if single:
            frames.append(image)
        else:
            file=dest/f"map-{k:02d}.png"
            image.save(file)
            info["rendered"].append(file.name)
        vector=None
        if backend:
            try:
                vector=backend.svg2pdf(bytestring=raw)
            except Exception:
                pass
        if vector:
            pdfs.append(vector)
        else:
            buf=io.BytesIO()
            image.save(buf,format="PDF",resolution=96*scale,quality=95,subsampling=0)
            pdfs.append(buf.getvalue())
    require(offset==h, "总画布高度不一致")
    if frames:
        if len(frames)==1:
            merged=frames[0]
        else:
            merged=Image.new("RGB",(frames[0].width,sum(f.height for f in frames)),"white")
            y=0
            for frame in frames:
                merged.paste(frame,(0,y))
                y+=frame.height
        merged.save(dest/"map.png")
        with Image.open(dest/"map.png") as check:
            info["pixels"]=list(check.size)
            check.verify()
        info["rendered"].append("map.png")
    path=dest/"map.pdf"
    if len(pdfs)==1:
        path.write_bytes(pdfs[0])
    else:
        try:
            import fitz
            with fitz.open() as out:
                for data in pdfs:
                    with fitz.open("pdf",data) as part:
                        out.insert_pdf(part)
                require(len(out)==len(pages),"PDF 页数不符")
                out.save(str(path),garbage=3,deflate=True)
        except Exception:
            try:
                from pypdf import PdfWriter, PdfReader
                writer=PdfWriter()
                for data in pdfs:
                    writer.add_page(PdfReader(io.BytesIO(data)).pages[0])
                writer.write(str(path))
                require(len(PdfReader(str(path)).pages)==len(pages),"PDF 页数不符")
            except Exception:
                if not frames:
                    info["warnings"].append("无法合并 PDF，请用分张 PNG")
                    return info
                frames[0].save(path,"PDF",save_all=True,append_images=frames[1:],resolution=96*scale,quality=95,subsampling=0)
    require(path.read_bytes()[:5]==b"%PDF-","PDF 无效")
    info["rendered"].append("map.pdf")
    return info
