"""Local manuscript indexing. Data is untrusted. No remote calls, macros or embedded commands."""
from pathlib import Path
import json
import csv
import io
import re
import shutil
import stat
import subprocess
import tempfile
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from paperio import regular, source, folder, encode, decode, require, clip, digest, safe_pointer


def inventory(root,only=None):
    files = {}
    skipped = []
    if only:
        # Do not enumerate or hash unrelated materials when a task restricts its source set.
        for name in dict.fromkeys(list(only)+["case.json","task.md"]):
            require(type(name) is str and name and not {".","..",""}.intersection(name.split("/"))
                    and "\\" not in name and ":" not in name,"--only 请给相对文件名")
            p = folder(root)
            if name=="task.md" and not (p/name).exists():
                continue
            for part in name.split("/"):
                p = p/part
                regular(p)
            files[name] = digest(p)
        return files,skipped
    def visit(p):
        try:
            children = sorted(p.iterdir(), key=lambda k: k.name)
        except OSError:
            skipped.append(p.relative_to(root).as_posix()+" 无法列出")
            return
        for child in children:
            rel = child.relative_to(root).as_posix()
            try:
                mode = regular(child).st_mode
                if stat.S_ISDIR(mode):
                    visit(child)
                elif stat.S_ISREG(mode):
                    files[rel] = digest(child)
                else:
                    skipped.append(rel+" 非普通文件")
            except (ValueError, OSError):
                skipped.append(rel+" 链接或不可读")
    visit(folder(root))
    return files, skipped


def raw_lines(text, prefix=""):
    """Small blocks preserve true line numbers and contiguous phrase spans."""
    title = ""
    for i, ln in enumerate(text.split("\n"), 1):
        ln = ln.rstrip("\r")
        if not ln.strip():
            continue
        match = re.match(r"^\s*#{1,6}\s+(.{1,110})\s*$", ln)
        if match:
            title = match.group(1)
        pos = 0
        while pos < len(ln):
            right = min(pos + 1050, len(ln))
            if right < len(ln):
                end = max(ln.rfind(s, pos+510, right) for s in ("。", "！", ". ", "？", "\t", " "))
                if end > 0:
                    right = end+1
            loc = prefix + "L" + str(i)
            if pos or right < len(ln):
                loc += " 字符"+str(pos+1)+"–"+str(right)
            if ln[pos:right].strip():
                yield loc, ln[pos:right], title
            pos = right


def scalar_lines(text):
    """Physical line at the first token of each scalar value, in decoder order."""
    offset = previous = 0
    line = 1
    token = re.compile(r'"|-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|true|false|null')
    while True:
        m = token.search(text, offset)
        if not m:
            break
        if m[0]=='"':
            _, offset = json.decoder.scanstring(text, m.end(), True)
            j = offset
            while j < len(text) and text[j].isspace():
                j += 1
            if j < len(text) and text[j]==":":
                continue
        else:
            offset=m.end()
        line+=text.count("\n",previous,m.start())
        previous=m.start()
        yield line


def structured(data, case=False, path="", label="", positions=None):
    if type(data) is dict:
        extra = [f"{key}={str(data[key])[:85]}" for key in
                 ("document_id","source_document_id","paragraph_id","section","id","page")
                 if key in data and type(data[key]) in (int,str)]
        label = " ".join([label, *extra]).strip()[-210:]
        for key, value in data.items():
            yield from structured(value,case,path+"/"+safe_pointer(key),label,positions)
    elif type(data) is list:
        for i, value in enumerate(data):
            yield from structured(value,case,path+"/"+str(i),label,positions)
    else:
        number=next(positions,None) if positions is not None else None
        if case and path.split("/")[1:2] in (["case_id"],["caseId"],["output_contract"]):
            return
        txt = data if isinstance(data, str) else encode(data)
        base = ("L"+str(number)+" " if number else "") + "JSON "+(path or "<root>")
        for loc,part,heading in raw_lines(txt):
            unit = " 值内"+loc if loc!="L1" or "\n"in txt else ""
            yield base+unit,part,(heading or label)


def xml_load(raw):
    require(len(raw) <= 45_000_000, "XML 过大，请分节读")
    require(not re.search(br"<!ENTITY", raw, re.I), "XML 声明实体，请用可信阅读器")
    return ET.fromstring(raw)


def word(p, warnings):
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    def text(el):
        return "".join((v.text or "") if v.tag == w+"t" else "\t" if v.tag == w+"tab"
                       else "\n" if v.tag in {w+"br",w+"cr"} else "" for v in el.iter())
    with ZipFile(p) as z:
        require("word/document.xml" in z.namelist(), "无 Word 主文档")
        if any(name.startswith("word/media/") for name in z.namelist()):
            warnings.append("含图像，必要时回原图或渲染页核对")
        for part in ("document","footnotes","endnotes","comments"):
            name = "word/"+part+".xml"
            if name not in z.namelist():
                continue
            require(z.getinfo(name).file_size < 45_000_000, "文档过大，需分节读取")
            root = xml_load(z.read(name))
            if any(el.tag in {w+"del",w+"ins",w+"instrText",w+"altChunk"} or "oMath" in el.tag for el in root.iter()):
                warnings.append(part+" 有修订、域或公式，回原件确认最终显示")
            if part != "document":
                for i,para in enumerate(root.iter(w+"p"),1):
                    yield from raw_lines(text(para),f"{part} P{i} ")
                continue
            body = root.find(w+"body")
            require(body is not None, "无正文")
            pi = ti = 0
            title = ""
            for block in body:
                if block.tag == w+"p":
                    pi += 1
                    para = text(block)
                    style = block.find(w+"pPr/"+w+"pStyle")
                    if style is not None and re.search(r"[Hh]eading|标题",style.get(w+"val","")):
                        title = para[:100]
                    for loc, txt, hint in raw_lines(para, f"P{pi} "):
                        yield loc, txt, hint or title
                elif block.tag == w+"tbl":
                    ti += 1
                    if any(v.tag in {w+"gridSpan",w+"vMerge"} for v in block.iter()):
                        warnings.append(f"T{ti} 有合并单元，列序按 XML，请核对表头")
                    for ri,row in enumerate(block.findall(w+"tr"),1):
                        for ci,cell in enumerate(row.findall(w+"tc"),1):
                            for ji,para in enumerate(cell.iter(w+"p"),1):
                                yield from raw_lines(text(para),f"T{ti}R{ri}C{ci} P{ji} ")
                elif block.tag != w+"sectPr":
                    warnings.append("非常规 Word 内容块需回原件")
                    for j,para in enumerate(block.iter(w+"p"),1):
                        yield from raw_lines(text(para),f"附块 {block.tag.split('}')[-1]} P{j} ")


def run_tool(argv, timeout=45, data=None):
    res = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
                         timeout=timeout, input=data, stdin=subprocess.DEVNULL if data is None else None, shell=False)
    require(res.returncode==0, Path(argv[0]).name+" 未正常返回")
    return res.stdout


def pdf_pages(p, warnings):
    if shutil.which("pdftotext"):
        try:
            text = run_tool(["pdftotext","-layout","-enc","UTF-8",str(p.resolve()),"-"]).decode("utf-8")
            pages = text.split("\f")
            if pages and not pages[-1].strip() and len(pages)>1:
                pages.pop()
            return pages,"pdftotext"
        except (ValueError, OSError, subprocess.TimeoutExpired):
            warnings.append("pdftotext 不可用，已尝试 Python 提取")
    try:
        import fitz
        with fitz.open(str(p)) as pdf:
            return [page.get_text("text", sort=True) for page in pdf], "PyMuPDF"
    except Exception:
        from pypdf import PdfReader
        obj = PdfReader(str(p))
        return [page.extract_text() or "" for page in obj.pages], "pypdf"


def page_png(p, page, path):
    require(page >= 1, "PDF 物理页从 1 开始")
    if shutil.which("pdftoppm"):
        run_tool(["pdftoppm","-f",str(page),"-l",str(page),"-singlefile",
                  "-scale-to","2200","-png",str(p.resolve()),str(path.with_suffix(""))])
    else:
        import fitz
        with fitz.open(str(p)) as pdf:
            require(not pdf.needs_pass and page <= len(pdf), "PDF 受限或页码超界")
            sheet = pdf[page-1]
            scale = 2200 / max(sheet.rect.width, sheet.rect.height)
            sheet.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).save(str(path))
    require(source(path).stat().st_size>8, "未得到页图")


def read_page_image(p, page, lang, work):
    require(re.fullmatch(r"[\w+.-]+",lang)and not lang.startswith("-"), "OCR 语言无效")
    with tempfile.TemporaryDirectory(prefix="page-",dir=work) as tmp:
        if page:
            img = Path(tmp)/"sheet.png"
            page_png(p,page,img)
        else:
            img = str(p.resolve())
        # Some local OCR builds cannot open non-ASCII paths. Pass bytes so the original name never matters.
        content = source(Path(img)).read_bytes()
        text = run_tool(["tesseract","stdin","stdout","-l",lang,"--psm","6"],35,content).decode("utf-8")
        return text.replace("\r\n","\n").replace("\r","")


def column_lines(text, page, enabled, warnings):
    """Detect a possible gutter. Split only on explicit request, never through words."""
    lines = text.splitlines()
    width = max((len(x.rstrip()) for x in lines), default=0)
    hits = {}
    for line in lines:
        for gap in re.finditer(r"\S( {3,})(?=\S)", line):
            if min(len(line[:gap.start(1)].strip()),len(line[gap.end(1):].strip())) < 12:
                continue
            for col in range(max(width//3,gap.start(1)+1),min(2*width//3,gap.end(1))):
                hits[col] = hits.get(col,0)+1
    cut = max(hits, key=lambda c:(hits[c],-abs(width/2-c)), default=0)
    if hits.get(cut,0) >= 4:
        warnings.append(f"p{page} 可能有并栏或宽表，核图" + ("，已按空隙分栏" if enabled else "，正文可选 --columns"))
    elif enabled:
        warnings.append(f"p{page} 栏缝不稳定，保留原行")
        enabled = False
    if not enabled:
        yield from raw_lines(text,f"p{page} 提取")
        return
    left, right = [], []
    for line_no, line in enumerate(lines,1):
        pos = f"p{page} 提取L{line_no}"
        if line[cut-1:cut+1].strip() and len(line)>cut:
            yield from left
            yield from right
            left, right = [], []
            yield pos, line, ""
        else:
            for bucket, label, part in ((left,"左",line[:cut]),(right,"右",line[cut:])):
                if part.strip():
                    bucket.append((pos+label,part.strip(),""))
    yield from left
    yield from right


def tabular(text, ext, warnings):
    """Keep literal physical lines. Attach record spans without assuming a header or a key column."""
    spans={}
    rdr=csv.reader(io.StringIO(text,newline=""),delimiter="\t"if ext==".tsv"else",",strict=True)
    widths=set()
    last=0
    try:
        for ordinal,record in enumerate(rdr,1):
            start=last+1
            last=rdr.line_num
            if not record:
                continue
            widths.add(len(record))
            annotation=" 记录"+str(ordinal)
            if start!=last:
                annotation+=f"（L{start}–L{last}）"
            for j in range(start,last+1):
                spans[j]=annotation
        if len(widths)>1:
            warnings.append("表格记录列数不齐，需查分隔符或表头")
        if widths=={1}:
            warnings.append("仅识别一列，注意分隔符")
    except csv.Error:
        warnings.append("未能可靠解析表格结构，仅据物理行定位")
        spans={}
    for loc,txt,title in raw_lines(text):
        j=int(re.match(r"L(\d+)",loc)[1])
        yield loc+spans.get(j,""),txt,title


def extract(p, rel, warnings, options):
    ext = p.suffix.lower()
    if ext == ".pdf":
        pages, tool = pdf_pages(p,warnings)
        warnings.append(f"共 {len(pages)} 页，{tool} 文本层未核对多栏、图表、公式及脚注")
        if tool!="pdftotext" and any(name==rel for name,_,_ in options.columns):
            warnings.append("当前提取器没有版面空隙信息，未执行指定分栏，须核图")
        for idx, text in enumerate(pages,1):
            tiny = len(re.sub(r"\s","",text))<22
            if tiny:
                warnings.append(f"p{idx} 文本层稀少或空白")
            dual = tool=="pdftotext" and any(name==rel and lo<=idx<=hi for name,lo,hi in options.columns)
            yield from column_lines(text,idx,dual,warnings)
            if tiny and options.ocr>0:
                options.ocr -= 1
                try:
                    alt = read_page_image(p, idx, options.lang, options.work)
                    if alt.strip():
                        yield from raw_lines(alt,f"p{idx} OCR待核 ")
                    else:
                        warnings.append(f"p{idx} OCR 无字")
                except (ValueError,OSError,ImportError,subprocess.TimeoutExpired):
                    warnings.append(f"p{idx} OCR 未完成，请查看原图")
    elif ext==".docx":
        yield from word(p,warnings)
    elif ext in (".png",".jpg",".jpeg",".tif",".tiff",".bmp"):
        if options.ocr>0:
            options.ocr -= 1
            warnings.append("图像 OCR 转录需回图复核")
            yield from raw_lines(read_page_image(p, None, options.lang, options.work),"OCR待核 ")
        else:
            warnings.append("图像需查看原件或按需 OCR")
    elif ext in (".xlsx",".xlsm"):
        import openpyxl
        book=openpyxl.load_workbook(p,read_only=True,data_only=False,keep_links=False)
        try:
            for sheet in book:
                for row in sheet.iter_rows():
                    for c in row:
                        if c.value is not None:
                            yield from raw_lines(str(c.value),str(sheet.title)+"!"+c.coordinate+" ")
            warnings.append("未执行公式或核验缓存值及图表")
        finally:
            book.close()
    elif ext in (".txt",".md",".rst",".tsv",".csv",".tex",".json",".jsonl",".xml",".nxml",".html",".htm",
                 ".bib",".ris",".yaml",".yml",".log",".toml",".mdx",".dat",""):
        raw = p.read_bytes()
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16")
        else:
            text = raw.decode("utf-8-sig")
        require("\x00" not in text, "非普通文本")
        if ext == ".json":
            try:
                parsed = decode(text)
            except ValueError:
                warnings.append("JSON 非标准，按原始物理行定位")
            else:
                yield from structured(parsed,rel=="case.json",positions=scalar_lines(text))
                return
        if ext in (".csv",".tsv"):
            yield from tabular(text.replace("\r\n","\n").replace("\r","\n"),ext,warnings)
            return
        if ext in {".xml",".html",".htm",".nxml",".tex"}:
            warnings.append("按源文件行定位，标签、跨行和公式须回原文")
        yield from raw_lines(text.replace("\r\n","\n").replace("\r","\n"))
    else:
        warnings.append("格式未自动读出，请按原格式打开")


def task_summary(case):
    def small(node, depth=0):
        if type(node) is str:
            return clip(node, 850 if depth<3 else 360)
        if type(node) is list:
            if len(node)>16:
                return [small(v,depth+1)for v in node[:2]]+["…共 %d 项，完整数组见原件"%len(node)]
            return [small(v,depth+1) for v in node]
        if type(node) is dict:
            return {k:small(v,depth+1)for k,v in node.items()}
        return node
    return encode(small({k:v for k,v in case.items()if k!="output_contract"}),True)
