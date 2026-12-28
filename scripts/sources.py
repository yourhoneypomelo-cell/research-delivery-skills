"""Read declared snapshots. Every normalized field retains its source location."""
import csv
import html
from html.parser import HTMLParser
import re
import shutil
import subprocess
import unicodedata
from urllib.parse import unquote
from localio import allowed, at, clip, decode, dumps, esc, local, need, read, sha


def string(v):
    return str(v).strip() if type(v) in (str, int, float) else ""


def plain(v):
    if isinstance(v, list):
        return "; ".join(filter(None, map(plain, v)))
    if isinstance(v, dict):
        for k in ("display_name", "fullName", "name", "literal", "collectiveName", "label",
                  "title", "descriptorName", "value", "text"):
            if k in v:
                return plain(v[k])
        for k in ("author", "keyword", "meshHeading", "pubType", "term"):
            if k in v:
                return plain(v[k])
        return " ".join(filter(None, (string(v.get("given") or v.get("firstName") or v.get("initials")),
                                        string(v.get("family") or v.get("lastName")), string(v.get("suffix")))))
    return string(v)


def clean(v):
    s = html.unescape(re.sub(r"</?[a-zA-Z][^<>]*>", " ", v))
    return " ".join(unicodedata.normalize("NFKC", s).split())


def canon(v):
    return re.sub(r"[\W_]+", " ", clean(v).casefold()).strip()


def doi(v):
    s = string(v)
    if re.match(r"(?i)^https?://(?:dx\.)?doi\.org/", s):
        s = unquote(re.split(r"[?#]", s, maxsplit=1)[0])
    s = re.sub(r"(?i)^(?:doi\s*:\s*|https?://(?:dx\.)?doi\.org/)", "", s).casefold()
    return s if re.fullmatch(r"10\.\d{4,9}/[^\s<>]+", s) else ""


# Paths are relative to one record. No recursive title search in a paper's bibliography.
FIELDS = {
    "id": "id record_id document_id doc_id paper_id work_id local_id uid key paperId source_id",
    "doi": "DOI doi citation_doi /externalIds/DOI /ids/doi",
    "pmid": "pmid PMID citation_pmid /externalIds/PubMed",
    "pmcid": "pmcid PMCID /externalIds/PubMedCentral",
    "title": "title articleTitle article_title article-title paper_title citation_title display_name",
    "authors": "author authors authorString /authorList/author creator citation_author author_list",
    "venue": "container-title journalTitle journal-title /journalInfo/journal/title /journal/title journal venue journal_name citation_journal_title source_title /primary_location/source/display_name",
    "year": "year pubYear publication_year publicationYear firstPublicationDate publication_date published published-print published-online issued printPublicationDate citation_publication_date citation_date date",
    "type": "type publication_type pubType /pubTypeList/pubType genre document_type",
    "version": "version articleVersion version_type publication_stage",
    "state": "import_state local_status status publication_status isRetracted is_retracted",
    "url": "URL url landing_page citation_public_url",
    "abstract": "abstract abstractText summary description abstract_text citation_abstract",
    "keywords": "keywords subject /keywordList/keyword terms /meshHeadingList/meshHeading topics citation_keywords",
    "text": "full_text fullText body text content passages sections",
    "references": "reference references reference_ids cited_ids referenced_works /referenceList/reference",
    "from": "from citing citing_id citing_doc_id from_id from_doc_id source_id source_doc_id source_document_id citing_doi citing_paper_id source",
    "to": "to cited cited_id cited_doc_id to_id to_doc_id target_id target_doc_id target_document_id cited_doi cited_paper_id target",
    "relation": "relation edge_type kind type",
}
META = ("id", "title", "authors", "venue", "year", "doi", "pmid", "pmcid", "type", "version", "state", "url")
TEXT = ("title", "keywords", "abstract", "text")


def paths(obj, key, mapping):
    if key in mapping:
        k = mapping[key]
        if k is not None:
            ptr = k if k.startswith("/") else "/" + esc(k)
            try:
                value = at(obj, ptr)
            except ValueError:
                return
            if value is not None and value != [] and value != "":
                yield ptr, value
        return
    for k in FIELDS[key].split():
        ptr = k if k.startswith("/") else "/" + esc(k)
        try:
            v = at(obj, ptr)
        except ValueError:
            continue
        if v is not None and v != [] and v != "":
            yield ptr, v


def year(v):
    if isinstance(v, dict):
        v = v.get("date-parts", v.get("year"))
    while isinstance(v, list) and v:
        v = v[0]
    m = re.search(r"(?<!\d)(1[5-9]\d\d|20\d\d|21\d\d)(?!\d)", string(v))
    return int(m[0]) if m else None


def parts(x, where, depth=0):
    if depth > 8:
        return
    if isinstance(x, list):
        for i, v in enumerate(x):
            yield from parts(v, where + "/" + str(i), depth + 1)
    elif isinstance(x, dict):
        for k in ("text", "abstractText", "content", "body", "paragraphs", "label", "value",
                  "name", "display_name", "descriptorName", "keyword", "title", "term"):
            if k in x:
                yield from parts(x[k], where + "/" + k, depth + 1)
    elif type(x) is str and x.strip():
        yield where, x


def segments(field, where, value):
    for loc, s in parts(value, where):
        if field == "text":
            m = re.search(r"(?im)^[ \t]*(?:#+\s*)?(?:references|bibliography|参考文献)\s*[:：]?[ \t]*$", s)
            if m:
                s = s[:m.start()]
        if s.strip():
            yield dict(field=field, loc=loc, raw=s)


def parse(obj, loc, source, spec, rid):
    need(isinstance(obj, dict), "需要单条记录对象")
    mapping = spec.get("map", {})
    values, where, alternatives, flags, chunks = {}, {}, {}, [], []
    for field, key in mapping.items():
        if key is not None and not list(paths(obj, field, mapping)):
            flags.append("mapped_missing_" + field)
    for field in META:
        found = []
        for ptr, v in paths(obj, field, mapping):
            if field in ("title", "venue") and isinstance(v, list):
                if not v:
                    continue
                v, ptr = v[0], ptr + "/0"
            if field == "doi":
                value = doi(v)
                if v and not value:
                    flags += ["invalid_doi", "invalid_doi@" + loc + ptr]
            elif field == "year":
                value = year(v)
            elif field == "state" and type(v) is bool:
                value = ptr + "=" + str(v)
            elif field in ("id", "pmid", "pmcid"):
                value = string(v)
            else:
                value = clean(plain(v))
            if value and value not in [y["value"] for y in found]:
                found.append(dict(value=value, loc=loc + ptr))
        if found:
            values[field], where[field] = found[0]["value"], found[0]["loc"]
        if len(found) > 1:
            alternatives[field] = found
            if field in ("year", "doi", "pmid", "pmcid", "version", "title"):
                flags.append("multiple_" + field)
    if obj.get("source") == "MED" and string(obj.get("id")).isdigit() and "pmid" not in values and "pmid" not in mapping:
        values["pmid"], where["pmid"] = string(obj["id"]), loc + "/id"
    for key in TEXT:
        for ptr, v in paths(obj, key, mapping):
            if key == "title" and isinstance(v, list) and v:
                v, ptr = v[0], ptr + "/0"
            chunks.extend(segments(key, loc + ptr, v))
            if key == "title":
                break
    need(any(k in values for k in ("id", "title", "doi", "pmid", "pmcid")), "未识别题录或标识，核对 at/map")
    for key in ("pmid", "pmcid"):
        if key in values:
            pattern = r"\d+" if key == "pmid" else r"PMC\d+"
            if not re.fullmatch(pattern, values[key], re.I):
                flags.append("invalid_" + key)
            else:
                values[key] = values[key].upper()
    notices = {loc + "/" + esc(k): obj[k] for k in (
        "relation", "update-to", "updated-by", "isRetracted", "is_retracted", "retraction",
        "correction", "version_of", "preprint_of", "is_preprint", "isOpenAccess", "inEPMC",
        "hasPDF", "fullTextUrlList", "license", "license_type", "access_status"
    ) if k in obj and obj[k] is not None and obj[k] not in ([], {}, "")}
    if any(obj.get(k) for k in ("update-to", "updated-by", "retraction", "correction")) or any(
        str(obj.get(k)).casefold() in ("true", "yes", "y", "1") for k in ("isRetracted", "is_retracted")):
        flags.append("check_notice_or_status")
    if any(obj.get(k) for k in ("version_of", "preprint_of", "relation")):
        flags.append("check_relation")
    row = dict(rid=rid, source=source["sid"], db=source["db"], loc=loc, v=values,
               where=where, alternatives=alternatives, flags=flags, segments=chunks)
    if "id" in values:
        row["native_id"] = at(obj, where["id"][len(loc):])
    if notices:
        row["notice_fields"] = notices
    if spec.get("as") == "references":
        row["secondary"] = True
    edges = []
    if spec.get("as", "records") == "records":
        for ptr, items in paths(obj, "references", mapping):
            if not isinstance(items, list):
                flags.append("nonlist_reference@" + loc + ptr)
                continue
            for i, ref in enumerate(items):
                edges.append(dict(origin=rid, target=ref, loc=loc + ptr + "/" + str(i),
                                  relation="reference", source=source["sid"], embedded=True))
    return row, edges


def status_info(obj, info, loc):
    if not isinstance(obj, dict):
        return
    for k in ("status", "status_code", "http_status", "statusCode", "error", "message-type", "requestQuery",
              "query", "request", "request_url", "retrieved_at", "hitCount", "total-results",
              "nextCursorMark", "next-cursor"):
        v = obj.get(k)
        if v is None or v == "":
            continue
        if k not in ("request", "request_url"):
            info.setdefault("context", {})[loc + "/" + k] = clip(dumps(v), 350)
        else:
            info.setdefault("request_loc", []).append(loc + "/" + k)
        if ((k in ("status", "status_code", "http_status", "statusCode")
             and re.search(r"(?i)^[45]\d\d\b|error|fail|denied|forbidden|limit|unavailable|timeout|too.many.requests|unauthorized", str(v)))
                or (k == "error" and v)):
            info["issues"].append("响应异常 " + loc + "/" + k + " " + clip(dumps(v), 160))
        if k in ("hitCount", "total-results") and string(v).isdigit():
            info["total_reported"] = int(v)


def unpack(obj, loc, info, spec, depth=0):
    need(depth <= 9, "嵌套过深，指定 at")
    if spec.get("keyed"):
        need(isinstance(obj, dict), "keyed 指向的值必须为字典")
        for k, v in obj.items():
            yield loc + "/" + esc(k), v
        return
    if isinstance(obj, list):
        for i, v in enumerate(obj):
            ptr = loc + "/" + str(i)
            if (isinstance(v, dict) and not spec.get("single") and not spec.get("map") and
                spec.get("as", "records") == "records" and
                any(isinstance(v.get(k), (dict, list)) for k in ("message", "resultList", "response", "payload", "metadata", "items"))):
                yield from unpack(v, ptr, info, spec, depth + 1)
            else:
                yield ptr, v
        return
    need(isinstance(obj, dict), "非数组或记录，指定 at")
    if spec.get("single") or (spec.get("as") == "prior" and any(
            k in obj for k in ("id", "doi", "DOI", "pmid", "pmcid", "record_id", "doc_id", "paper_id"))):
        yield loc, obj
        return
    is_record = any(k in obj for k in ("title", "articleTitle", "citation_title", "article_title"))
    if is_record and spec.get("as") != "status" and not response_failure(obj):
        yield loc, obj
        return
    before = len(info["issues"])
    status_info(obj, info, loc)
    if spec.get("as") == "status":
        return
    if obj.get("status") == "failed" or len(info["issues"]) > before:
        return
    if spec.get("as") == "edges":
        keys = ["edges", "links", "references", "data", "items", "records"]
    else:
        keys = ["message", "resultList", "result", "items", "results", "records", "documents",
                "papers", "articles", "works", "responses", "data", "response", "body", "metadata", "payload"]
    for k in keys:
        if isinstance(obj.get(k), (dict, list)) and not (k == "body" and obj.get("id") is not None):
            yield from unpack(obj[k], loc + "/" + k, info, spec, depth + 1)
            return
    yield loc, obj


class PublisherTags(HTMLParser):
    """Read only retained bibliographic meta tags. Never load links or scripts."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.obj = {}
        self.lines = {}

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        fields = dict(attrs)
        name = (fields.get("name") or "").lower()
        value = fields.get("content")
        if name not in {"citation_title", "citation_doi", "citation_author", "citation_journal_title",
                        "citation_date", "citation_publication_date", "citation_pmid", "citation_keywords",
                        "citation_abstract", "citation_public_url"} or not value:
            return
        line, col = self.getpos()
        self.obj.setdefault(name, []).append(value)
        self.lines.setdefault(name, []).append([line, col + 1])

    def data(self, info):
        info["meta_positions"] = self.lines
        for key in self.obj:
            if key not in ("citation_author", "citation_keywords", "citation_abstract"):
                if len(set(self.obj[key])) > 1:
                    info["issues"].append("出版方元字段有多值 " + key + "，需读原件")
                self.obj[key] = self.obj[key][0]
        need(self.obj, "未识别出版方 citation_* 元标签")
        return self.obj


def response_failure(obj):
    if not isinstance(obj, dict):
        return False
    if any(re.match(r"^[45]\d\d\b", string(obj.get(k))) for k in
           ("status", "status_code", "http_status", "statusCode")):
        return True
    state = string(obj.get("status")).lower()
    return bool(obj.get("error")) or state in {
        "too_many_requests", "rate_limited", "permission_denied", "forbidden", "unauthorized", "timeout", "failed", "error"
    }


def rows(path, spec, info):
    ext = path.suffix.lower()
    base = spec["file"] + "#"
    ptr = spec.get("at", "")
    if ext in (".htm", ".html"):
        need(not ptr and spec.get("as", "records") == "records", "出版方页面仅取单篇 citation_* 元字段")
        parser = PublisherTags()
        parser.feed(path.read_text(encoding="utf-8-sig"))
        parser.close()
        yield base + "meta", parser.data(info)
        return
    if ext in (".csv", ".tsv"):
        need(not ptr, "表格不使用 at")
        with path.open(encoding="utf-8-sig", newline="") as f:
            table = csv.reader(f, delimiter="\t" if ext == ".tsv" else ",", strict=True)
            keys = next(table, [])
            need(keys and all(keys) and len(set(keys)) == len(keys), "表头空白或重复")
            start = table.line_num + 1
            for fields in table:
                where = base + f"L{start}-{table.line_num}"
                start = table.line_num + 1
                if not fields:
                    continue
                if len(fields) != len(keys):
                    info["issues"].append(where + " 列数不符")
                    continue
                yield where, dict(zip(keys, fields))
        return
    if ext in (".jsonl", ".ndjson"):
        with path.open(encoding="utf-8-sig") as f:
            for i, s in enumerate(f, 1):
                if s.strip():
                    try:
                        x = at(decode(s), ptr)
                        yield from unpack(x, base + f"L{i}" + ptr, info, spec)
                    except (TypeError, ValueError) as exc:
                        info["issues"].append(f"L{i} " + str(exc))
        return
    x = read(path)
    if ptr and spec["file"] != "case.json":
        status_info(x, info, base)
    data = at(x, ptr)
    yield from unpack(data, base + ptr, info, spec)


def textfile(path, spec, info):
    base = spec["file"] + "#"
    ptr = spec.get("at", "")
    field = spec.get("field", "text")
    need(field in TEXT, "field 取 title/keywords/abstract/text")
    if path.suffix.lower() == ".json":
        yield from segments(field, base + ptr, at(read(path), ptr))
        return
    need(not ptr, "文本或 PDF 无 at")
    if path.suffix.lower() == ".pdf":
        tool = shutil.which("pdftotext")
        pages = None
        if tool:
            try:
                proc = subprocess.run([tool, "-layout", "-enc", "UTF-8", str(path.resolve()), "-"],
                                      capture_output=True, timeout=30, check=True, stdin=subprocess.DEVNULL)
                pages = proc.stdout.decode("utf-8").split("\f")
                if pages and not pages[-1].strip():
                    pages.pop()
                info["extraction"] = "pdftotext -layout"
            except (subprocess.SubprocessError, OSError, UnicodeError) as ex:
                info["fallback"] = "pdftotext " + type(ex).__name__
        if pages is None:
            from pypdf import PdfReader
            pages = [page.extract_text() or "" for page in PdfReader(str(path)).pages]
            info["extraction"] = "pypdf"
    else:
        pages = [path.read_text(encoding="utf-8-sig")]
        need("\x00" not in pages[0], "二进制文件不能按文本读取")
        info["extraction"] = "utf-8"
    info["pages"] = len(pages)
    for i, page in enumerate(pages, 1):
        if not page.strip():
            info["issues"].append(f"p{i} 文本层空白")
        yield from segments(field, base + f"p{i}", page)
        if field == "text" and re.search(r"(?im)^[ \t]*(?:#+\s*)?(?:references|bibliography|参考文献)\s*[:：]?[ \t]*$", page):
            info["cut_at_reference_heading"] = i
            break


def from_key(obj, loc, spec, info, rid):
    """Interpret a keyed object only when its key namespace was declared explicitly."""
    key = spec["key_as"]
    label = loc.rsplit("/", 1)[1].replace("~1", "/").replace("~0", "~")
    scalar = not isinstance(obj, dict)
    if scalar:
        need(spec.get("as") == "prior" and type(obj) in (str, int), "仅旧清单支持键到状态值")
        obj = {"import_state": obj}
    mapping = spec.get("map", {})
    need(key not in mapping, "map 与 key_as 不可同时指定 " + key)
    existing = list(paths(obj, key, mapping))
    if existing:
        norm = doi if key == "doi" else string
        need(all(norm(value) == norm(label) for _, value in existing), "字典键与条内标识不一致，核对 " + key)
    row, edges = parse({**obj, key: label}, loc, info, spec, rid)
    if key in row["v"]:
        row["where"][key] = loc + " [key]"
    if scalar and "state" in row["where"]:
        row["where"]["state"] = loc
    return row, edges


def ingest(root, specs):
    need(isinstance(specs, list) and specs, "sources 需要显式声明本地文件")
    manifest, records, prior, graph, bodies = [], [], [], [], []
    for i, setting in enumerate(specs, 1):
        spec = {"file": setting} if isinstance(setting, str) else setting
        allowed(spec, "file db as at map keyed key_as single of field", "source")
        role = spec.get("as", "records")
        need(role in ("records", "references", "prior", "edges", "text", "status"), "as 类型无效")
        name = spec["file"]
        need(name != "task.md" and (name != "case.json" or spec.get("at")), "工作单不能当题录，case.json 要给出材料 at")
        need(not (name == "case.json" and spec.get("at", "").split("/")[:2] == ["", "output_contract"]),
             "交付约定不能作为文献")
        need(not (spec.get("keyed") and spec.get("single")), "keyed/single 二选一")
        if "key_as" in spec:
            need(spec.get("keyed") is True and spec["key_as"] in ("id", "doi", "pmid", "pmcid")
                 and role in ("records", "references", "prior"), "key_as 需配合 keyed 的题录或旧清单")
        mapping = spec.get("map", {})
        allowed(mapping, " ".join(FIELDS), "map")
        need(all(v is None or (type(v) is str and v) for v in mapping.values()), "map 用键名、指针或 null")
        sid = f"s{i}"
        info = dict(sid=sid, db=spec.get("db", name), file=name, at=spec.get("at", ""),
                    role=role, count=0, issues=[])
        manifest.append(info)
        try:
            p = local(root, name)
            info["sha256"] = sha(p)
            if role == "text":
                need(spec.get("of") is not None and spec["of"] != "", "文本需要 of 指向明确记录")
                chunks = list(textfile(p, spec, info))
                bodies.append((info, spec["of"], chunks))
                info["count"] = len(chunks)
                if not chunks:
                    info["issues"].append("没有可用文本，需复核文档和提取权限")
            else:
                for loc, obj in rows(p, spec, info):
                    try:
                        if role == "status":
                            status_info(obj, info, loc)
                            continue
                        if role == "records" and response_failure(obj):
                            status_info(obj, info, loc)
                            info["issues"].append(loc + " 异常响应已隔离")
                            continue
                        if role == "edges":
                            need(isinstance(obj, dict), "边需为对象")
                            edge = {k: next(paths(obj, k, mapping), (None, None))[1]
                                    for k in ("from", "to", "relation")}
                            need(edge["from"] is not None and edge["to"] is not None, "边需有明确起点与终点")
                            graph.append(dict(origin=edge["from"], target=edge["to"], loc=loc,
                                              relation=edge["relation"] or "reference", source=sid))
                        else:
                            prefix, target = ("p", prior) if role == "prior" else ("r", records)
                            if spec.get("key_as"):
                                row, edges = from_key(obj, loc, spec, info, prefix + str(len(target) + 1))
                            elif role == "prior" and type(obj) in (int, str):
                                need(not spec.get("keyed"), "标识到状态的字典需显式设置 key_as，未把状态当 ID")
                                obj = {"doi" if doi(obj) else "id": obj}
                                row, edges = parse(obj, loc, info, spec, prefix + str(len(target) + 1))
                                row["where"] = {k: loc for k in row["where"]}
                            else:
                                row, edges = parse(obj, loc, info, spec, prefix + str(len(target) + 1))
                            target.append(row)
                            graph.extend(edges)
                        info["count"] += 1
                    except (KeyError, TypeError, ValueError) as exc:
                        info["issues"].append(loc + " " + str(exc))
            if info.get("total_reported", 0) > info["count"]:
                info["issues"].append("响应报告总量大于可用条数，不能外推未留存部分")
        except FileNotFoundError:
            info["issues"].append("材料缺失")
        except PermissionError:
            info["issues"].append("无读取权限")
        except Exception as exc:
            info["issues"].append("读取未完成 " + type(exc).__name__ + " " + clip(str(exc), 180))
        info["status"] = ("partial" if info["count"] else "unavailable") if info["issues"] else (
            "observed" if role == "status" else "ok" if info["count"] else "empty")
    return manifest, records, prior, graph, bodies
