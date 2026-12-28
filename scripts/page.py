#!/usr/bin/env python3
"""Locate text and vector strokes in a material page. Render the actual page or a selected detail."""
import argparse
import base64
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from paperio import source,digest,require
from chart import write_json


def render_pdf(p,out,args,report):
    import fitz
    with fitz.open(str(p)) as doc:
        require(1<=args.page<=len(doc),f"需要物理页号 1..{len(doc)}")
        page = doc[args.page-1]
        require(not page.rotation or not args.clip,"旋转页请先查看整页，用原件页坐标复核，暂不自动切片")
        clip = fitz.Rect(args.clip)&page.rect if args.clip else page.rect
        require(not clip.is_empty and clip.width*clip.height*(args.dpi/72)**2<=52_000_000,"选区为空或过大，请调整 clip / dpi")
        page.get_pixmap(clip=clip,dpi=args.dpi,alpha=False).save(str(out(".png")))
        report.update(page=args.page,pages=len(doc),clip_pt=list(clip),rotation=page.rotation,
                      basis="PDF page coordinates, pt, displayed rotation recorded separately",
                      words=[],vectors=[],images=[])
        for x,y,r,b,word,*_ in page.get_text("words",clip=clip if not page.rotation else None):
            report["words"].append(dict(text=word,box=[x,y,r,b]))
        for info in page.get_image_info():
            if page.rotation or fitz.Rect(info["bbox"]).intersects(clip):
                report["images"].append({k:info[k] for k in ("bbox","width","height")})
        if args.vectors:
            for i,obj in enumerate(page.get_drawings()):
                box = obj["rect"]
                if not page.rotation and not (box+(-.05,-.05,.05,.05)).intersects(clip):
                    continue
                data = dict(index=i,bbox=list(box),items=[],**{k:obj.get(k) for k in
                        ("type","color","fill","width","dashes","closePath","layer")})
                for item in obj["items"]:
                    parts = []
                    for v in item:
                        if isinstance(v,fitz.Quad):
                            parts.append([list(x) for x in v])
                        elif isinstance(v,(fitz.Point,fitz.Rect)):
                            parts.append(list(v))
                        else:
                            parts.append(v)
                    data["items"].append(parts)
                report["vectors"].append(data)
        if args.derive:
            require(not args.clip and not page.rotation,"派生 SVG 只支持未旋转整页，以免泄出选区外材料")
            xml = page.get_svg_image(text_as_path=0).encode()
            from preserve import nodes
            nodes(xml)
            out(".svg").write_bytes(xml)
            report["derivative"] = "PDF interpreted as SVG. Text, fonts, clipping and IDs need review."


def render_image(p,out,args,report):
    from PIL import Image
    require(args.page==1 and not args.vectors,"位图只处理首帧，不含可解析的向量线")
    with Image.open(p) as im:
        im.load()
        require(im.width*im.height<=52_000_000,"图像过大，请先按获准范围另存副本")
        clip = args.clip or [0,0,im.width,im.height]
        a,b,c,d = clip
        require(0<=a<c<=im.width and 0<=b<d<=im.height and all(int(x)==x for x in clip),"位图 clip 使用图内整数像素")
        crop = im.crop(tuple(map(int,clip))).convert("RGBA")
        crop.save(out(".png"),dpi=(args.dpi,args.dpi))
        report.update(source_pixels=list(im.size),source_dpi=im.info.get("dpi"),clip_px=clip,
                      basis="original pixels, no EXIF rotation applied")
    if args.derive:
        w,h = crop.size
        raster = base64.b64encode(out(".png").read_bytes()).decode("ascii")
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
               f'width="{w*25.4/args.dpi:.6f}mm" height="{h*25.4/args.dpi:.6f}mm" viewBox="0 0 {w} {h}">'
               f'<g id="original"><image width="{w}" height="{h}" xlink:href="data:image/png;base64,{raster}"/></g>'
               '<g id="overlay"></g></svg>')
        out(".svg").write_text(svg,encoding="utf8")
        report["derivative"] = "Raster retained as pixels. Only future overlay elements will be editable."


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file",type=Path)
    ap.add_argument("prefix",type=Path)
    ap.add_argument("--page",type=int,default=1)
    ap.add_argument("--clip",type=float,nargs=4,metavar=("L","T","R","B"))
    ap.add_argument("--dpi",type=int,default=160)
    ap.add_argument("--vectors",action="store_true")
    ap.add_argument("--derive",action="store_true",help="经授权生成派生 SVG 供工作副本用")
    args = ap.parse_args()
    p,prefix = source(args.file).resolve(),args.prefix.resolve()
    prefix.parent.mkdir(exist_ok=True,parents=True)
    out = lambda ext:prefix.parent/(prefix.name+ext)
    require(0<args.dpi<=2400,"dpi 无效")
    for k in [".png",".json"]+([".svg"] if args.derive else []):
        require(p!=out(k).resolve() and not out(k).is_symlink(),"勿覆盖原件或写入链接")
    report = dict(file=str(p),sha256=digest(p),dpi=args.dpi)
    if p.suffix.lower()==".pdf":
        render_pdf(p,out,args,report)
    else:
        render_image(p,out,args,report)
    require(digest(p)==report["sha256"],"原件运行中变化")
    write_json(out(".json"),report)
    print(json.dumps({k:len(v) if k in ("words","images","vectors") else v for k,v in report.items()},
                     ensure_ascii=False))
    print("请查实际 PNG，核对方向要看端点与箭头形状。路径书写顺序不代表科学指向。")


if __name__=="__main__":
    try:
        main()
    except Exception as e:
        sys.exit(f"page.py {type(e).__name__} {e}")
