#!/usr/bin/env python3
"""Inspect PPTX layouts or apply an evidence-linked talk plan. See references/talk.md."""
import argparse
import collections.abc  # compatibility with older python-pptx on Python 3.10
from copy import deepcopy
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def required(d, key):
    value = d.get(key)
    check(isinstance(value, str) and value.strip(), f"need non-empty {key}")
    return value


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return {"path": str(path), "sha256": h.hexdigest()}


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)


def open_deck(path):
    check(path.is_file(), f"missing file: {path}")
    if path.suffix.lower() == ".pptx":
        return Presentation(str(path))
    check(path.suffix.lower() == ".potx", "expected .pptx or .potx")
    buf = BytesIO()
    # Open a template as a presentation in memory, leaving its design parts untouched.
    with ZipFile(path) as src, ZipFile(buf, "w") as dst:
        for entry in src.infolist():
            raw = src.read(entry)
            if entry.filename == "[Content_Types].xml":
                raw = raw.replace(b"presentationml.template.main+xml", b"presentationml.presentation.main+xml")
            dst.writestr(entry, raw)
    buf.seek(0)
    return Presentation(buf)


def design(deck):
    # The first speaker note can add its own theme. Only compare slide-design parts.
    parts = {}
    for i, master in enumerate(deck.slide_masters):
        parts[f"master/{i}"] = digest(master.part.blob)
        for j, layout in enumerate(master.slide_layouts):
            parts[f"master/{i}/layout/{j}"] = digest(layout.part.blob)
        try:
            parts[f"master/{i}/theme"] = digest(master.part.part_related_by(RT.THEME).blob)
        except KeyError:
            pass
    return {"size_emu": [deck.slide_width, deck.slide_height], "parts": parts}


def pick_layout(deck, pair):
    i, j = pair
    check(all(type(k) is int and k >= 0 for k in (i, j)), "invalid layout")
    return deck.slide_masters[i].slide_layouts[j]


def rebase(deck, template, cfg):
    """Explicitly bind the original slides to a compatible external template."""
    check((deck.slide_width, deck.slide_height) == (template.slide_width, template.slide_height),
          "different page sizes: remap the geometry separately")
    pages = {p["from"]: p for p in cfg["pages"] if "from" in p}
    # Template assets must not overwrite similarly named assets of the starting file.
    pending = [m.part for m in template.slide_masters]
    occupied = {p.partname for p in deck.part.package.iter_parts()}
    seen = set()
    while pending:
        part = pending.pop()
        if part in seen:
            continue
        seen.add(part)
        name = str(part.partname)
        check(name.startswith(("/ppt/slideMasters/", "/ppt/slideLayouts/", "/ppt/media/", "/ppt/theme/")),
              f"complex template dependency {name}; keep the starter design or adapt separately")
        if name.startswith(("/ppt/media/", "/ppt/theme/")):
            folder, fname = name.rsplit("/", 1)
            while name in occupied:
                fname = "tpl-" + fname
                name = folder + "/" + fname
            part.partname = PackURI(name)
            occupied.add(name)
        part._package = deck.part.package
        pending.extend(r.target_part for r in part.rels.values() if not r.is_external)
    for n, slide in enumerate(deck.slides, 1):
        pair = pages[n]["as_layout"] if n in pages else [0, 0]
        dest = pick_layout(template, pair)
        if n in pages:
            roles = {s.placeholder_format.idx: s.placeholder_format.type for s in dest.placeholders}
            for sh in slide.placeholders:
                ph = sh.placeholder_format
                check(roles.get(ph.idx) == ph.type,
                      f"original page {n}: layout {pair} incompatible with placeholder {ph.idx}")
        for r in list(slide.part.rels.values()):
            if r.reltype == RT.SLIDE_LAYOUT:
                slide.part.drop_rel(r.rId)
        slide.part.relate_to(dest.part, RT.SLIDE_LAYOUT)
    ids = deck._element.get_or_add_sldMasterIdLst()
    for old in list(ids):
        ids.remove(old)
        deck.part.drop_rel(old.rId)
    for old, master in zip(template._element.sldMasterIdLst, template.slide_masters):
        link = deepcopy(old)
        link.set(qn("r:id"), deck.part.relate_to(master.part, RT.SLIDE_MASTER))
        ids.append(link)
    buf = BytesIO()
    deck.save(buf)
    buf.seek(0)
    result = Presentation(buf)
    check(design(result) == design(template), "relinked design did not round-trip")
    return result


def rect(sh):
    return [None if a is None else round(a / 914400, 4)
            for a in (sh.left, sh.top, sh.width, sh.height)]


def info(sh, full=True):
    obj = {"id": sh.shape_id, "name": sh.name, "type": str(sh.shape_type).split()[0], "box": rect(sh)}
    if sh.is_placeholder:
        obj.update(ph=sh.placeholder_format.idx, role=str(sh.placeholder_format.type).split()[0])
    if sh.has_text_frame:
        obj["text"] = sh.text if full else sh.text[:100]
    if sh.has_table:
        rows = [[cell.text for cell in row.cells] for row in sh.table.rows]
        obj["table"] = rows if full else [len(rows), len(rows[0])]
    if hasattr(sh, "shapes"):
        obj["children"] = [info(x, full) for x in sh.shapes]
    if sh._element.tag.endswith("}pic"):
        try:
            obj["image_sha256"] = digest(sh.image.blob)
        except (AttributeError, ValueError, KeyError):
            obj["image_sha256"] = None
    return obj


def layout_index(deck, slide):
    for i, master in enumerate(deck.slide_masters):
        for j, layout in enumerate(master.slide_layouts):
            if layout.part is slide.slide_layout.part:
                return [i, j]
    raise ValueError("slide layout does not belong to a listed master")


def read_slide(deck, slide, n, full=True):
    frame = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
    notes = frame.text if frame is not None else ""
    return {"page": n, "slide_id": slide.slide_id, "layout": layout_index(deck, slide),
            "hidden": slide._element.get("show") in ("0", "false"),
            "shapes": [info(sh, full) for sh in slide.shapes], "notes": notes if full else notes[:100]}


def inspect(deck, full):
    masters = []
    for i, master in enumerate(deck.slide_masters):
        layouts = [{"layout": [i, j], "name": lay.name,
                    "shapes": [info(x, full) for x in lay.shapes if full or x.is_placeholder]}
                   for j, lay in enumerate(master.slide_layouts)]
        masters.append({"master": i, "name": master.name, "layouts": layouts,
                        "master_shapes": [info(x, True) for x in master.shapes] if full else []})
    return {"size_inches": [deck.slide_width.inches, deck.slide_height.inches],
            "masters": masters, "slides": [read_slide(deck, s, n, full)
                                           for n, s in enumerate(deck.slides, 1)]}


def validate(cfg):
    for k in ("audience", "goal"):
        required(cfg, k)
    check(cfg.get("mode") in ("new", "edit"), "mode must be new or edit")
    check((cfg["mode"] == "edit") == bool(cfg.get("starter")), "edit needs starter, new forbids starter")
    pages = cfg["pages"]
    check(isinstance(pages, list) and pages, "pages must be a non-empty list")
    check(len(pages) == cfg.get("count", len(pages)), "count differs from total pages, including backups")
    seconds = cfg["budget_s"]
    reserve = cfg.get("reserve_s", 0)
    check(type(seconds) is int and type(reserve) is int and seconds > reserve >= 0, "bad budget_s / reserve_s")
    if "pace" in cfg:
        check(type(cfg["pace"]) is int and cfg["pace"] > 0, "pace must be positive units/minute")
    spent = 0
    for n, p in enumerate(pages, 1):
        try:
            required(p, "claim")
            check(("from" in p) != ("layout" in p), "use either from or layout")
            check("from" not in p or cfg["mode"] == "edit", "from needs edit mode")
            check(("as_layout" in p) == ("from" in p and bool(cfg.get("rebase"))),
                  "rebase requires as_layout for each retained page only")
            if "from" not in p or "notes" in p:
                required(p, "notes")
            src = p.get("sources")
            check(isinstance(src, list) and src and all(isinstance(s, str) and s.strip() for s in src),
                  "sources must list material and exact location")
            sec = p["seconds"]
            check(type(sec) is int and (sec == 0 if p.get("backup") else sec > 0),
                  "use positive seconds, or 0 for a backup")
            spent += sec
        except (KeyError, ValueError) as e:
            raise ValueError(f"page {n}: {e}") from e
    check(0 < spent <= seconds - reserve, f"speech {spent}s, available {seconds - reserve}s")
    return dict(speech_s=spent, reserve_s=reserve, slack_s=seconds - spent - reserve, budget_s=seconds)


def write_frame(frame, item):
    value = item["text"]
    check(isinstance(value, str), "text must be a string, use newline between paragraphs")
    check("\r" not in value and "\v" not in value, "use LF for newlines")
    if "find" in item:
        old = required(item, "find")
        hits = [r for p in frame.paragraphs for r in p.runs if old in r.text]
        check(len(hits) == 1 and frame.text.count(old) == 1 and "\n" not in value,
              "find needs one unambiguous occurrence in a single run")
        hits[0].text = hits[0].text.replace(old, value)
        return
    # Preserve paragraph and first-run properties when replacing plain text.
    check(not frame._txBody.xpath(".//a:fld|.//a:hlinkClick") and "oMath" not in frame._txBody.xml,
          "rich object: use find or preserve it")
    lines = value.split("\n")
    for i, line in enumerate(lines):
        p = frame.paragraphs[i] if i < len(frame.paragraphs) else frame.add_paragraph()
        run = p.runs[0] if p.runs else p.add_run()
        for elem in p._p.xpath("./a:r|./a:br"):
            if elem is not run._r:
                p._p.remove(elem)
        run.text = line
        if "pt" in item:
            run.font.size = Pt(item["pt"])
        if "font" in item:
            run.font.name = required(item, "font")
    for p in frame.paragraphs[len(lines):]:
        frame._txBody.remove(p._p)
    check(frame.text == value, "text did not round-trip")


def target(slide, item):
    check(sum(k in item for k in ("ph", "id", "box")) == 1, "choose ph, id or box")
    if "box" in item:
        box = item["box"]
        check(len(box) == 4 and min(box[:2]) >= 0 and min(box[2:]) > 0, "box = [x,y,w,h] in inches")
        return None, [Inches(v) for v in box]
    if "ph" in item:
        sh = slide.placeholders[item["ph"]]
    else:
        sh = next((s for s in slide.shapes if s.shape_id == item["id"]), None)
    check(sh is not None, "shape missing, inspect the slide first")
    return sh, [sh.left, sh.top, sh.width, sh.height]


def apply_item(slide, item, root, warnings):
    unknown = set(item) - {"text", "image", "table", "box", "ph", "id", "source", "font", "pt", "find"}
    check(not unknown, f"unrecognized object fields: {sorted(unknown)}")
    check(sum(k in item for k in ("text", "image", "table")) == 1, "choose text, image or table")
    if "source" in item:
        required(item, "source")
    if "find" in item:
        check("text" in item and not any(k in item for k in ("box", "font", "pt")),
              "find changes only text within an existing run")
    sh, box = target(slide, item)
    before = info(sh) if sh is not None else None
    record = {"before": before}
    if "text" in item:
        if sh is None:
            sh = slide.shapes.add_textbox(*box)
            sh.text_frame.word_wrap = True
            sh.text_frame.auto_size = MSO_AUTO_SIZE.NONE
            item = {"pt": 20, **item}
        check(sh.has_text_frame, "choose a text shape")
        write_frame(sh.text_frame, item)
    elif "table" in item:
        rows = item["table"]
        check(isinstance(rows, list) and rows and all(isinstance(r, list) and r and
              len(r) == len(rows[0]) and all(isinstance(c, str) for c in r) for r in rows),
              "table needs rectangular rows of strings")
        nr, nc = len(rows), len(rows[0])
        if sh is None:
            sh = slide.shapes.add_table(nr, nc, *box)
        elif hasattr(sh, "insert_table"):
            sh = sh.insert_table(nr, nc)
            for row in sh.table.rows:
                row.height = int(box[3] / nr)
        check(sh.has_table and (nr, nc) == (len(sh.table.rows), len(sh.table.columns)),
              "need table placeholder, box or same-size native table")
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                cell = sh.table.cell(i, j)
                check(not (cell.is_merge_origin or cell.is_spanned), "preserve merged table separately")
                write_frame(cell.text_frame, {**item, "text": val})
    else:
        required(item, "source")
        path = (root / required(item, "image")).resolve()
        record.update(image=fingerprint(path), source=item["source"])
        with Image.open(path) as im:
            w, h = im.size
        x, y, width, height = box
        scale = min(width / w, height / h)
        dw, dh = round(w * scale), round(h * scale)
        placed = [x + (width - dw) // 2, y + (height - dh) // 2, dw, dh]
        if sh is None:
            sh = slide.shapes.add_picture(str(path), *placed)
        else:
            check(hasattr(sh, "insert_picture"), "use an empty PICTURE placeholder or a free box")
            sh = sh.insert_picture(str(path))
            sh.crop_top = sh.crop_bottom = sh.crop_left = sh.crop_right = 0.0
            sh.left, sh.top, sh.width, sh.height = placed
        record["ppi"] = round(914400 / scale)
        if record["ppi"] < 120:
            warnings.append(f"image {path.name} only {record['ppi']} ppi, inspect labels")
        check(info(sh)["image_sha256"] == record["image"]["sha256"], "image bytes changed")
    record["id"] = sh.shape_id
    return record


def populate(slide, p, root, warnings):
    items = list(p.get("items", []))
    title = p.get("title", None if "from" in p else p["claim"])
    if title is not None:
        check(slide.shapes.title is not None, "no title placeholder: set title to null and use items")
        items.insert(0, {"id": slide.shapes.title.shape_id, "text": title})
    changes = []
    sources = list(p["sources"])
    for i, item in enumerate(items):
        try:
            change = apply_item(slide, item, root, warnings)
            check(all(c["id"] != change["id"] for c in changes), "duplicate target on one page")
            changes.append(change)
            if item.get("source") and item["source"] not in sources:
                sources.append(item["source"])
        except Exception as e:
            raise ValueError(f"object {i+1}: {e}") from e
    frame = slide.notes_slide.notes_text_frame
    check(frame is not None, "notes master lacks a BODY placeholder")
    old = frame.text
    if "notes" in p:
        cues = [p["notes"]]
        if p.get("qa"):
            cues.append(required(p, "qa"))
        cn = bool(re.search(r"[\u3400-\u9fff]", p["notes"]))
        label, refs = ("讲解", "来源") if cn else ("Notes", "Sources")
        frame.text = "\n".join([f"{label} ({p['seconds']} s)"] + cues + ["", "", refs] + sources)
        for i, para in enumerate(frame.paragraphs):
            heading = i == 0 or para.text == refs
            if heading:
                para.font.bold = True
            if para.text:
                bullet = OxmlElement("a:buNone" if heading else "a:buChar")
                if not heading:
                    bullet.set("char", "•")
                para._p.get_or_add_pPr().insert(0, bullet)
    else:
        check(old.strip(), "supply notes for a slide without notes")
        check(not p.get("qa"), "supply notes when adding qa")
        warnings.append("original notes retained, cross-check timing and sources against audit")
    return {"changes": changes, "notes_before": old, "sources": sources}


def assemble(deck, cfg, root):
    original = list(deck.slides)
    requested = [p["from"] for p in cfg["pages"] if "from" in p]
    if cfg["mode"] == "edit":
        refs = requested + cfg.get("omit", [])
        check(all(type(x) is int for x in refs) and sorted(refs) == list(range(1, len(original)+1)),
              "account for each original slide exactly once using from or omit")
    order, rows, elapsed = [], [], 0
    for n, p in enumerate(cfg["pages"], 1):
        try:
            if "from" in p:
                slide = original[p["from"]-1]
            else:
                slide = deck.slides.add_slide(pick_layout(deck, p["layout"]))
            warnings = []
            row = populate(slide, p, root, warnings)
            if cfg.get("pace") and p.get("notes") and not p.get("backup"):
                units = len(re.findall(r"[\u3400-\u9fff]|[a-zA-Z0-9]+(?:[.'][a-zA-Z0-9]+)*", p["notes"]))
                row["estimate_s"] = math.ceil(60 * units / cfg["pace"])
                if row["estimate_s"] > p["seconds"]:
                    warnings.append("spoken notes may exceed page budget at the supplied pace")
            order.append(slide.slide_id)
            row.update(plan=p, start_s=elapsed, end_s=elapsed+p["seconds"], warnings=warnings,
                       expected=read_slide(deck, slide, n))
            elapsed += p["seconds"]
            rows.append(row)
        except Exception as e:
            raise ValueError(f"page {n}: {e}") from e
    # Add first to avoid part-name collisions. Never mutate the input package on disk.
    ids = deck.slides._sldIdLst
    by_id = {el.id: el for el in ids}
    for el in list(ids):
        ids.remove(el)
        if el.id not in order:
            deck.part.drop_rel(el.rId)
    for ident in order:
        ids.append(by_id[ident])
    return rows, [i for i in range(1, len(original)+1) if i not in requested]


def risks(page, size):
    warnings = []
    if page["hidden"]:
        warnings.append("hidden slide: verify playback and export")
    visible = []
    for obj in page["shapes"]:
        if not (obj.get("text", "").strip() or "table" in obj or "image_sha256" in obj):
            continue
        x, y, w, h = obj["box"]
        if None in (x, y, w, h):
            warnings.append(f"shape {obj['id']} lacks a measurable box")
            continue
        if min(x, y) < -0.005 or min(w, h) <= 0 or x+w > size[0]+.005 or y+h > size[1]+.005:
            warnings.append(f"check slide bounds of shape {obj['id']}")
        for oid, a, b, c, d in visible:
            overlap = max(0, min(x+w, a+c)-max(x, a)) * max(0, min(y+h, b+d)-max(y, b))
            if overlap > .05 * min(w*h, c*d):
                warnings.append(f"check overlapping boxes {oid} and {obj['id']}")
        visible.append((obj["id"], x, y, w, h))
    if not visible:
        warnings.append("no top-level text, table or image; check grouped/chart content")
    return warnings


def verify(path, expected_design, rows):
    with ZipFile(path) as z:
        check(not z.testzip() and len(z.namelist()) == len(set(z.namelist())), "bad ZIP or duplicate part")
        slides = [x for x in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", x)]
        check(len(slides) == len(rows), "extra/missing slide parts; check internal links to omitted slides")
        fonts = set()
        for x in z.namelist():
            if x.startswith(("ppt/slides/", "ppt/theme/", "ppt/slideMasters/", "ppt/slideLayouts/")) and x.endswith(".xml"):
                fonts.update(re.findall('typeface="([^"]+)"', z.read(x).decode("utf-8")))
    deck = Presentation(str(path))
    check(len(deck.slides) == len(rows), "saved page count differs")
    check(design(deck) == expected_design, "master/layout/theme part or page size changed")
    size = (deck.slide_width.inches, deck.slide_height.inches)
    for n, (slide, row) in enumerate(zip(deck.slides, rows), 1):
        actual = read_slide(deck, slide, n)
        check(row["expected"] == actual, f"page {n}: readback mismatch in shapes, layout, IDs or notes")
        row.pop("expected")
        row["readback"] = actual
        row["warnings"].extend(risks(actual, size))
    return sorted(fonts)


def render(path, rows, timeout):
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return {"status": "unavailable", "reason": "LibreOffice not found in PATH",
                "next": "Export the actual PPTX in PowerPoint/Impress or rerun --render with LibreOffice."}
    pdf = path.with_suffix(".pdf")
    output = {"status": "failed", "renderer": exe}
    try:
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            profile = (Path(tmp).resolve() / "profile").as_uri()
            cmd = [exe, "-env:UserInstallation=" + profile, "--headless", "--norestore",
                   "--convert-to", "pdf:impress_pdf_Export", "--outdir", str(path.parent), str(path)]
            run = subprocess.run(cmd, capture_output=True, timeout=timeout)
            output["log"] = (run.stdout + run.stderr).decode("utf-8", "replace")[-800:]
            check(run.returncode == 0 and pdf.is_file() and pdf.stat().st_size, "no usable PDF from LibreOffice")
        output.update(pdf=pdf.name, pdf_sha256=fingerprint(pdf)["sha256"], status="pdf_only")
        try:
            import fitz
        except ImportError:
            check(shutil.which("pdftoppm"), "need PyMuPDF or pdftoppm to rasterize the exported PDF")
            subprocess.run(["pdftoppm", "-r", "110", "-png", str(pdf), str(path.parent/"page")],
                           check=True, timeout=timeout, capture_output=True)
            previews = sorted(x.name for x in path.parent.glob("page-*.png"))
            check(len(previews) == len(rows), "export page count differs from PPTX")
        else:
            previews, pdf_fonts, flags = [], set(), []
            with fitz.open(str(pdf)) as doc:
                output["pdf_pages"] = len(doc)
                check(len(doc) == len(rows), "export page count differs from PPTX")
                for n, page in enumerate(doc, 1):
                    name = f"page-{n:03d}.png"
                    page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False).save(str(path.parent/name))
                    previews.append(name)
                    pdf_fonts.update(font[3] for font in page.get_fonts())
                    text = re.sub(r"\s+", "", page.get_text())
                    for sh in rows[n-1]["readback"]["shapes"]:
                        val = re.sub(r"\s+", "", sh.get("text", ""))
                        if val and val not in text:
                            flags.append({"page": n, "id": sh["id"], "check": "text not found intact in PDF"})
            output.update(pdf_fonts=sorted(pdf_fonts), text_checks=flags)
        output.update(status="rendered", png=previews)
    except Exception as e:
        output["reason"] = f"{type(e).__name__}: {e}"
    return output


def build(args):
    plan = args.plan.resolve()
    cfg = json.loads(plan.read_text(encoding="utf-8-sig"))
    timing = validate(cfg)
    root = plan.parent
    inputs = {k: (root / required(cfg, k)).resolve() for k in ("starter", "template") if k in cfg}
    base = inputs.get("starter", inputs.get("template"))
    deck = open_deck(base) if base else Presentation()
    if cfg.get("rebase"):
        check("starter" in inputs and "template" in inputs, "rebase needs starter and template")
    else:
        check(not any("as_layout" in p for p in cfg["pages"]), "as_layout needs rebase")
    if "starter" in inputs and "template" in inputs:
        template = open_deck(inputs["template"])
        if cfg.get("rebase"):
            deck = rebase(deck, template, cfg)
        else:
            check(design(deck) == design(template),
                  "starter/template design differs: inspect compatibility and specify rebase + as_layout")
    style = design(deck)
    materials = [fingerprint((root / file).resolve()) for file in cfg.get("materials", [])]
    rows, dropped = assemble(deck, cfg, root)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    path = out / "talk.pptx"
    audit = out / "talk.audit.json"
    report = {"status": "building", "plan": fingerprint(plan), "python_pptx": pptx.__version__,
              "brief": {k: v for k, v in cfg.items() if k != "pages"}, "timing": timing,
              "inputs": {k: fingerprint(v) for k, v in inputs.items()}, "design": style, "materials": materials,
              "original_pages_excluded": dropped, "pages": rows, "render": {"status": "not_requested"},
              "limits": "Structural checks only. Verify source support, timing, fonts, layout and playback."}
    try:
        deck.save(str(path))
        report["pptx"] = {"path": path.name, "sha256": fingerprint(path)["sha256"]}
        report["declared_typefaces"] = verify(path, style, rows)
        report.update(readback="matched", status="partial")
        audit.write_text(dump(report), encoding="utf-8")
        if args.render:
            report["render"] = render(path, rows, args.timeout)
            if report["render"]["status"] == "rendered":
                report["status"] = "review_required"
    except Exception as e:
        report.update(status="failed", reason=str(e))
        raise
    finally:
        audit.write_text(dump(report), encoding="utf-8")
    return {"status": report["status"], "deck": str(path), "audit": str(audit), "pages": len(rows),
            "timing": timing, "readback": report["readback"], "render": report["render"]["status"],
            "render_reason": report["render"].get("reason"),
            "review_pages": [n for n, row in enumerate(rows, 1) if row["warnings"]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="cmd")
    look = sub.add_parser("inspect", help="list master/layout indices, placeholders, original pages and IDs")
    look.add_argument("deck", type=Path)
    look.add_argument("--full", action="store_true", help="include static master shapes, full slide text and notes")
    make = sub.add_parser("build", help="create a new version directory from a UTF-8 JSON plan")
    make.add_argument("plan", type=Path)
    make.add_argument("out", type=Path, help="must not already exist")
    make.add_argument("--render", action="store_true", help="try LibreOffice PDF and PNG rendering")
    make.add_argument("--timeout", type=int, default=90, help="limit each external renderer, seconds")
    args = parser.parse_args()
    if args.cmd == "inspect":
        return inspect(open_deck(args.deck), args.full)
    check(args.timeout > 0, "timeout must be positive")
    return build(args)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        import pptx
        from pptx import Presentation
        from pptx.enum.text import MSO_AUTO_SIZE
        from pptx.opc.constants import RELATIONSHIP_TYPE as RT
        from pptx.opc.packuri import PackURI
        from pptx.oxml.ns import qn
        from pptx.oxml.xmlchemy import OxmlElement
        from pptx.util import Inches, Pt
        from PIL import Image
        print(dump(main()))
    except Exception as error:
        print(dump({"status": "failed", "error": type(error).__name__, "reason": str(error)}), file=sys.stderr)
        sys.exit(2)
