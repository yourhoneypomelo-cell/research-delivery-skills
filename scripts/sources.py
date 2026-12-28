"""Resolve diagram claims against the version that was actually read. No semantic auto-approval."""
import csv
import io
import json
from paperio import digest, source, require, unique, invalid


def config(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique, parse_constant=invalid)


class Sources:
    def __init__(self, cfg, base, audit):
        self.cfg, self.base, self.audit = cfg, base, audit
        self.book = cfg.get("refs", {})
        self.index = None
        self.used = {}
        self.bytes = {}
        audit["bindings"] = []
        audit["source_versions"] = {}

    def raw(self, file):
        path = (self.base / file).resolve()
        if path not in self.bytes:
            raw = source(path).read_bytes()
            self.bytes[path] = raw
            self.audit["source_versions"][str(path)] = digest(path)
        return self.bytes[path]

    def from_index(self, n):
        if self.index is None:
            from manuscript import fetch
            self.index = fetch((self.base/self.cfg.get("input", "/input")).resolve(),
                               (self.base/self.cfg.get("index", "evidence")).resolve())
            require(self.cfg.get("case_id", self.index["case_id"]) == self.index["case_id"],
                    "索引与图稿 case_id 不符")
            self.audit["case_id"] = self.index["case_id"]
        require(type(n) is int and 1 <= n <= len(self.index["rows"]), f"无段号 {n}，核对 start / pick")
        row = self.index["rows"][n-1]
        file = row["file"]
        self.audit["source_versions"][file] = self.index["files"][file]
        return file, row["loc"], row["text"]

    def anchor(self, key):
        """A locator without a literal is allowed, but never called a verified statement."""
        ref = self.book.get(str(key), key) if isinstance(key, (str, int)) else key
        if type(ref) is int:
            ref = {"row": ref}
        elif type(ref) is str:
            require(ref.strip(), "空来源")
            return dict(at=ref, verification="manual_locator")
        require(type(ref) is dict, "src 应为段号、refs 键、位置对象或其列表")
        text = None
        if "row" in ref:
            file, at, text = self.from_index(ref["row"])
            require(ref.get("file", file) == file, f"段号对应 {file}，与指定来源不符")
        else:
            file = ref["file"]
            raw = self.raw(file)
            if "lines" in ref:
                a, b = ref["lines"]
                ln = raw.decode("utf-8-sig").splitlines()
                require(1 <= a <= b <= len(ln), f"{file} 行号越界")
                at, text = f"L{a}–{b}", "\n".join(ln[a-1:b])
            else:
                at = ref["at"]
                require(str(at).strip(), f"{file} 需要页、图、面板或对象定位")
        record = dict(file=file, at=at, verification="located" if text is not None else "file_only")
        if "row" in ref:
            record["row"] = ref["row"]
        if "quote" in ref:
            q = ref["quote"]
            require(isinstance(q, str) and q.strip() and text is not None and q in text,
                    f"{file} {at} 短引不对应，核查段号、换行与版本")
            record.update(quote=q, verification="literal_in_span")
        if "scope" in ref:
            record["scope"] = ref["scope"]
        if "OCR" in str(at):
            self.audit["warnings"].append(f"{file} {at} 需回到原图")
        return record

    def bind(self, target, item, role):
        keys = item.get("src", item.get("source"))
        refs = []
        for key in (keys if type(keys) is list else [keys]):
            if key is None or key == "":
                continue
            if isinstance(key, (str, int)):
                if key not in self.used:
                    self.used[key] = self.anchor(key)
                refs.append(self.used[key])
            else:
                refs.append(self.anchor(key))
        if not refs:
            require(not self.cfg.get("strict_sources"), "缺少图元依据 "+target)
            self.audit["warnings"].append("缺少图元依据 "+target)
        if self.cfg.get("strict_sources"):
            require(not any(r["verification"] == "manual_locator" for r in refs),
                    target+" 需提供可打开文件或已索引段号")
        rec = dict(target=target, role=role, refs=refs)
        for k in ("label", "from", "to", "kind", "class", "group", "condition", "tentative",
                  "reason", "original", "unit", "note"):
            if k in item:
                rec[k] = item[k]
        self.audit["bindings"].append(rec)
        return target

    def rows(self, name, fields):
        """Optional explicit column map. Source IDs remain strings, never strip leading zeros."""
        opts = self.cfg[name+"_table"]
        file = opts["file"]
        text = self.raw(file).decode(opts.get("encoding", "utf-8-sig"))
        delim = opts.get("delimiter", "\t" if file.lower().endswith(".tsv") else ",")
        reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delim, strict=True)
        heads = reader.fieldnames
        require(heads and all(heads) and len(heads) == len(set(heads)), f"{file} 列名缺失或重复")
        cols = opts.get("columns", {k:k for k in fields if k in heads})
        require(set(cols.values()) <= set(heads), f"{file} 缺列，请核对 {heads}")
        result = []
        for ordinal, row in enumerate(reader, 1):
            require(None not in row and None not in row.values(), f"{file} 的数据记录 {ordinal} 列数错误")
            obj = {k:row[v].strip() for k, v in cols.items() if row[v].strip()}
            for k, book in opts.get("translate", {}).items():
                require(obj.get(k) in book, f"{file} 第 {ordinal} 条 {k} 未定义映射")
                obj[k] = book[obj[k]]
            if "col" in obj or "row" in obj:
                obj["cell"] = [int(obj.pop("col")), int(obj.pop("row"))]
            loc = {"file":file, "at":f"record {ordinal}, ending L{reader.line_num}",
                   "scope":{v:row[v] for v in cols.values()}}
            obj["src"] = [loc, obj["src"]] if obj.get("src") else loc
            result.append(obj)
        require(result, file+" 未读到记录")
        self.audit.setdefault("table_mappings", {})[name] = dict(columns=cols, records=len(result), file=file)
        return result

    def graph(self):
        cfg = dict(self.cfg)
        for name, fields in (("nodes", "id label class group shape col row src"),
                             ("edges", "id from to kind label condition ports src")):
            if name+"_table" in cfg:
                require(name not in cfg, name+" 与 "+name+"_table 不能同时填写")
                rows = self.rows(name, fields.split())
                for i, row in enumerate(rows, 1):
                    if name == "edges":
                        row.setdefault("id", f"e{i}")
                    overrides = cfg.get("place", {}).get(row["id"], {})
                    require(set(overrides) <= {"cell","xy","w","h","shape","ports","via","label_xy"},
                            "place 只允许布局字段")
                    row.update(overrides)
                cfg[name] = rows
        return cfg

    def finish(self):
        for item in self.cfg.get("provenance", []):
            if type(item) is dict and "target" in item and "src" in item:
                self.bind(item["target"], item, item.get("role", "annotation"))
        for file in self.bytes:
            require(digest(file) == self.audit["source_versions"][str(file)], f"{file} 运行中变化")
        self.audit["unused_ref_keys"] = [k for k in self.book if k not in set(map(str, self.used))]
