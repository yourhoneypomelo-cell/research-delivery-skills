"""Local source crops, real Office export and readback of the exported document."""
from pathlib import Path
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unicodedata
from paperio import require, digest, relative
from package import sha


def run(args,timeout):
    r = subprocess.run(list(map(str,args)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE,timeout=timeout,shell=False)
    require(r.returncode==0, Path(args[0]).name+" failed "+(r.stderr+r.stdout).decode("utf-8","replace")[-500:])
    return r.stdout


def dimensions(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return struct.unpack(">II",data[16:24])
    require(data[:2]==b"\xff\xd8","use PNG or JPEG")
    i = 2
    while i < len(data)-9:
        if data[i]!=255 or data[i+1]==255:
            i += 1
            continue
        marker = data[i+1]
        if marker in (192,193,194,195,197,198,199,201,202,203,205,206,207):
            h,w = struct.unpack(">HH",data[i+5:i+9])
            return w,h
        i += 2+int.from_bytes(data[i+2:i+4],"big")
    raise ValueError("unreadable JPEG header")


def fitz_module():
    try:
        import fitz
        if hasattr(fitz,"open") and hasattr(fitz,"Matrix"):
            return fitz
    except (ImportError,OSError,RuntimeError):
        pass
    return None


def poppler_boxes(path,page=None,timeout=30):
    """Optional Poppler TSV, in PDF points. Word boxes carry no reliable typeface/size data."""
    if not shutil.which("pdftotext"):
        return {}
    try:
        selected=["-f",page,"-l",page] if page is not None else []
        data=run(["pdftotext","-tsv","-enc","UTF-8","-cropbox",*selected,path,"-"],timeout)
        result={}
        for line in data.decode("utf8","replace").splitlines()[1:]:
            fields=line.split("\t",11)
            if len(fields)!=12 or fields[0] not in ("1","5"):
                continue
            size=int(fields[1])
            x,y,w,h=map(float,fields[6:10])
            if fields[0]=="1":
                result[size]=dict(width=w,height=h,spans=[])
            elif size in result:
                result[size]["spans"].append(dict(text=fields[11],bbox=[x,y,x+w,y+h]))
        return result
    except (OSError,ValueError,subprocess.TimeoutExpired):
        return {}


def poppler_hints(data,crop):
    if not data:
        return []
    w,h=data["width"],data["height"]
    if not w or not h:
        return []
    groups=[]
    l,t,r,b=crop
    for word in data["spans"]:
        x0,y0,x1,y1=word["bbox"]
        if x0>=r*w or x1<=l*w or y0>=b*h or y1<=t*h:
            continue
        if groups and abs(groups[-1][1]-y0)<2 and -2<x0-groups[-1][2]<15:
            prev=groups[-1]
            prev[2],prev[3]=x1,max(y1,prev[3])
            prev[4]+=" "+word["text"]
        else:
            groups.append([x0,y0,x1,y1,word["text"]])
    return [[[round(v,4) for v in (x0/w,y0/h,x1/w,y1/h)],txt[:120]] for x0,y0,x1,y1,txt in groups]


def crop_pdf(path,n,crop,dpi=200):
    l,t,r,b = crop
    require(0<=l<r<=1 and 0<=t<b<=1 and type(n) is int and n>=1,
            "crop [left,top,right,bottom] in page fractions, physical page starts at 1")
    require(60<=dpi<=400,"dpi should be 60..400")
    fitz = fitz_module()
    if fitz:
        with fitz.open(str(path)) as doc:
            page = doc[n-1]
            w,h = page.rect.width,page.rect.height
            area = fitz.Rect(w*l,h*t,w*r,h*b)
            require(area.get_area()*(dpi/72)**2 < 45e6,"crop too large, lower dpi")
            data = page.get_pixmap(matrix=fitz.Matrix(dpi/72,dpi/72),clip=area,alpha=False).tobytes("png")
            hints = []
            if page.rotation==0:
                for x0,y0,x1,y1,txt,*rest in page.get_text("blocks"):
                    if txt.strip() and (fitz.Rect(x0,y0,x1,y1) & area).get_area()>0:
                        hints.append([[round(v,4) for v in (x0/w,y0/h,x1/w,y1/h)],txt.strip()[:120]])
            return data,hints
    require(shutil.which("pdftoppm"),"need PyMuPDF or pdftoppm")
    cmd = ["pdftoppm","-singlefile","-f",str(n),"-l",str(n),"-cropbox","-png"]
    data=poppler_boxes(path,n).get(n)
    if crop!=[0,0,1,1]:
        w,h = (data["width"],data["height"]) if data else dimensions(run(cmd+["-r","72",path],35))
        x,y = math.floor(w*l*dpi/72),math.floor(h*t*dpi/72)
        cmd += ["-x",x,"-y",y,"-W",math.ceil(w*r*dpi/72)-x,"-H",math.ceil(h*b*dpi/72)-y]
    return run(cmd+["-r",dpi,path],45),poppler_hints(data,crop)


def art(inp, item):
    name = item.get("image") or item.get("pdf")
    path = relative(inp,name)
    origin = dict(file=name,source_sha256=digest(path))
    if "pdf" in item:
        crop = item.get("crop",[0,0,1,1])
        dpi = item.get("dpi",200)
        data,hints = crop_pdf(path,item["page"],crop,dpi)
        origin.update(physical_page=item["page"],crop=crop,dpi=dpi,
                      near_crop_labels=[txt for _,txt in hints][:24])
    else:
        data = path.read_bytes()
    size = dimensions(data)
    origin.update(pixels=list(size),embedded_sha256=sha(data))
    return data,size,origin


def norm(x):
    return re.sub(r"[\s\u00ad\u200b]+","",unicodedata.normalize("NFKC",x)).replace("−","-").casefold()


def audit_text(row,raw):
    full = norm(raw)
    miss = []
    for s in row["shapes"]:
        tx = s.get("text","").splitlines()+[v for r in s.get("table",[]) for v in r]
        for t in tx:
            if norm(t) and norm(t) not in full:
                miss.append(dict(id=s["id"],check=t[:100]))
    if not full and any(s.get("text") for s in row["shapes"]):
        row["warnings"].append("export has no selectable text")
    if "\ufffd" in raw or "\u25a1" in raw:
        row["warnings"].append("possible missing glyph in PDF")
    if miss:
        row["warnings"].append("PDF text not found intact in objects "+str(sorted({x["id"] for x in miss})))
    return miss


def ink_report(row,spans):
    """Estimate actual ink positions without claiming that extracted text proves rendering quality."""
    chunks=[]
    flattened=""
    for s in spans:
        val=norm(s["text"])
        if val:
            chunks.append((len(flattened),len(flattened)+len(val),s))
            flattened+=val
    found={}
    checked=[]
    for obj in row["shapes"]:
        if not obj.get("box"):
            continue
        x,y,w,h=[v*72 for v in obj["box"]]
        expected=(x,y,x+w,y+h)
        lines=obj.get("text","").splitlines()+[c for tr in obj.get("table",[]) for c in tr]
        pieces=[]
        for val in lines:
            q=norm(val)
            if not q:
                continue
            candidates=[]
            pos=flattened.find(q)
            while pos>=0 and len(candidates)<100:
                tokens=[s for a,b,s in chunks if a<pos+len(q) and b>pos]
                box=(min(s["bbox"][0] for s in tokens),min(s["bbox"][1] for s in tokens),
                     max(s["bbox"][2] for s in tokens),max(s["bbox"][3] for s in tokens))
                dist=sum(max(0,r-l) for r,l in [(x,box[0]),(y,box[1]),(box[2],x+w),(box[3],y+h)])
                candidates.append((dist,tokens))
                pos=flattened.find(q,pos+1)
            if candidates:
                pieces.extend(min(candidates,key=lambda t:t[0])[1])
        if not pieces:
            continue
        rect=(min(s["bbox"][0] for s in pieces),min(s["bbox"][1] for s in pieces),
              max(s["bbox"][2] for s in pieces),max(s["bbox"][3] for s in pieces))
        ident=obj["id"]
        # Font ascent/descent can extend slightly beyond the apparent ink.
        spill=max(0,x-rect[0],y-rect[1],rect[2]-x-w,rect[3]-y-h)
        if spill>7:
            row["warnings"].append(f"shape {ident}: PDF text extends ~{round(spill)} pt past frame, inspect wrapping")
        checked.append(dict(id=ident,ink_pt=[round(v,1) for v in rect],
                            frame_pt=[round(v,1) for v in expected],spill_pt=round(spill,1),
                            min_pt=round(min(s["size"] for s in pieces),1) if "size" in pieces[0] else None,
                            fonts=sorted({s["font"] for s in pieces if "font" in s})))
        found[ident]=pieces
    overlaps=[]
    for i,xs in found.items():
        for j,ys in found.items():
            if i>=j:
                continue
            collision=False
            for s in xs:
                x,y,r,b=s["bbox"]
                for t in ys:
                    if s is t:
                        continue
                    u,v,z,d=t["bbox"]
                    if min(r,z)-max(x,u)>2 and min(b,d)-max(y,v)>.28*min(b-y,d-v):
                        collision=True
                        break
                if collision:
                    break
            if collision:
                overlaps.append([i,j])
                row["warnings"].append(f"possible PDF text collision {i}, {j}")
    return dict(objects=checked,possible_ink_overlap=overlaps)


def fonts(fonts):
    if not shutil.which("fc-match"):
        return {"status":"fc-match unavailable"}
    result = {}
    for font in sorted(set(fonts))[:25]:
        if not font or font.startswith("+"):
            continue
        try:
            result[font] = run(["fc-match","--format=%{family}","--",font],3).decode("utf-8","replace")
        except Exception as ex:
            result[font] = str(ex)
    return {"fontconfig_matches":result}


def raster(pdf,rows,out,prefix,timeout):
    result = dict(pages=[],pdf_fonts=[],png=[])
    fitz = fitz_module()
    if fitz:
        names = set()
        with fitz.open(str(pdf)) as doc:
            require(len(doc)==len(rows),f"export has {len(doc)} pages vs {len(rows)}, inspect hidden slides")
            for i,(page,row) in enumerate(zip(doc,rows),1):
                filename = f"{prefix}-{i:03d}.png"
                path = out/filename
                z = min(2,1620/page.rect.width)
                page.get_pixmap(matrix=fitz.Matrix(z,z),alpha=False).save(str(path))
                names.update(f[3] for f in page.get_fonts())
                missing = audit_text(row,page.get_text())
                spans = [s for block in page.get_text("dict",flags=0)["blocks"] for ln in block.get("lines",[])
                         for s in ln["spans"] if s["text"].strip()]
                risks = []
                for s in spans:
                    a,b,c,d = s["bbox"]
                    if min(a,b)<-1 or c>page.rect.width+1 or d>page.rect.height+1:
                        risks.append(s["text"][:50])
                if risks:
                    row["warnings"].append("ink near page edge, inspect export")
                result["pages"].append(dict(page=i,missing_text=missing,edge=risks,**ink_report(row,spans),
                    min_pt=round(min([s["size"] for s in spans] or [0]),1),
                    sha256=digest(path)))
                result["png"].append(filename)
            result["pdf_fonts"] = sorted(names)
        result["rasterizer"] = "PyMuPDF"
    else:
        require(shutil.which("pdftoppm"),"pdftoppm or PyMuPDF missing")
        with tempfile.TemporaryDirectory(dir=out) as d:
            run(["pdftoppm","-png","-scale-to","1500",pdf,Path(d)/"p"],timeout)
            pngs = sorted(Path(d).glob("p-*.png"),key=lambda x:int(x.stem[2:]))
            require(len(pngs)==len(rows),"PDF page count mismatch, inspect hidden slides")
            texts = []
            if shutil.which("pdftotext"):
                texts = run(["pdftotext","-layout","-enc","UTF-8",pdf,"-"],timeout).decode("utf8","replace").split("\f")
            coords=poppler_boxes(pdf,timeout=timeout)
            for i,(path,row) in enumerate(zip(pngs,rows),1):
                filename = f"{prefix}-{i:03d}.png"
                dest = out/filename
                shutil.copyfile(path,dest)
                missing = audit_text(row,texts[i-1]) if i<=len(texts) else None
                ink=ink_report(row,coords[i]["spans"]) if i in coords else {}
                result["pages"].append(dict(page=i,missing_text=missing,sha256=digest(dest),**ink))
                result["png"].append(filename)
        if shutil.which("pdffonts"):
            result["pdf_fonts"] = run(["pdffonts",pdf],15).decode("utf8","replace").splitlines()[2:]
        result["rasterizer"] = "Poppler"
    try:
        from PIL import Image, ImageDraw
        board = Image.new("RGB",(960,math.ceil(len(rows)/2)*318),"#d8dce0")
        draw = ImageDraw.Draw(board)
        for i,n in enumerate(result["png"]):
            with Image.open(out/n) as im:
                im.thumbnail((460,280))
                x,y = (i%2)*480,(i//2)*318
                board.paste(im,(x+(480-im.width)//2,y+8))
                draw.text((x+16,y+292),str(i+1),fill="#122538")
        board.save(out/(prefix+"-overview.png"))
        result["overview"] = prefix+"-overview.png"
    except (ImportError,OSError,ValueError):
        pass
    return result


def powerpoint(path,pdf):
    """Optional non-interactive, read-only export for trusted local documents on Windows."""
    import win32com.client.dynamic
    app = win32com.client.dynamic.Dispatch("PowerPoint.Application")
    pres = app.Presentations.Open(str(path.resolve()),True,False,False)
    try:
        pres.SaveAs(str(pdf.resolve()),32)
        print("PowerPoint "+str(app.Version))
    finally:
        pres.Close()


def export(path,pdf,rows,prefix,timeout,engine):
    record = dict(status="not_requested",engine=engine)
    if engine=="skip":
        return record
    try:
        record["status"] = "failed"
        if engine=="powerpoint":
            data = run([sys.executable,"-B",Path(__file__).resolve(),path,pdf],timeout)
            record["version"] = data.decode("utf-8","replace").strip()
        else:
            exe = shutil.which("soffice") or shutil.which("libreoffice")
            if not exe:
                record.update(status="unavailable",reason="no soffice or libreoffice in PATH")
                return record
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                profile = (Path(tmp).resolve()/"lo").as_uri()
                common = [exe,"-env:UserInstallation="+profile,"--headless","--norestore","--nofirststartwizard"]
                try:
                    record["version"] = run(common+["--version"],10).decode("utf-8","replace").strip()
                except Exception:
                    record["version"] = "unknown"
                fmt = "pdf:impress_pdf_Export"
                if any(p["hidden"] for p in rows):
                    fmt += ':{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
                run(common+["--convert-to",fmt,"--outdir",tmp,path],timeout)
                built = Path(tmp)/(path.stem+".pdf")
                require(built.is_file() and built.stat().st_size>0,"office exporter returned no PDF")
                shutil.copyfile(built,pdf)
        require(pdf.is_file() and pdf.read_bytes()[:5]==b"%PDF-","not a PDF")
        record.update(status="pdf_only",pdf=pdf.name,sha256=digest(pdf))
        record.update(raster(pdf,rows,path.parent,prefix,timeout))
        record.update(status="rendered")
    except Exception as ex:
        record["reason"] = type(ex).__name__+" "+str(ex)[:600]
    return record


if __name__=="__main__":
    powerpoint(Path(sys.argv[1]),Path(sys.argv[2]))
