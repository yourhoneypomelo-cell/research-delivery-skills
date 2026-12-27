"""Fill only explicitly requested result fields from existing, operator-reviewed values."""
from copy import deepcopy
from hashlib import sha256
import re
from paperio import require, folder, relative, get, encode, decode, digest


def field(doc, pointer):
    require(type(pointer) is str and pointer.startswith("/") and not re.search(r"~(?![01])", pointer),
            "目标须为 JSON Pointer，如 /summary/total")
    path, _, key = pointer.rpartition("/")
    require(pointer.split("/")[1] != "case_id", "不能回填案例标识")
    parent = get(doc, path)
    key = key.replace("~1", "/").replace("~0", "~")
    if type(parent) is list:
        require(re.fullmatch("0|[1-9][0-9]*", key) and int(key) < len(parent),
                "请先在草稿中提供数组位置 " + pointer)
        key = int(key)
    else:
        require(type(parent) is dict, "请先提供目标的上级对象 " + pointer)
    return parent, key


def fill(doc, pairs, work, out, *, verify=None):
    """Apply explicit pairs in order. Never interpret source values as paths or commands."""
    roots = {"work": work, "out": out}
    files, parsed, rules = {}, {}, []
    written = set()

    def read(spec):
        if spec.startswith("/"):
            return get(doc, spec)
        name, sep, pointer = spec.partition("#")
        area = "out" if name.startswith("out:") else "work"
        if area == "out":
            name = name[4:]
            require(name.casefold() != "result.json", "不能从旧的结果文件回填")
        token = area + ":" + name
        is_json = name.lower().endswith(".json")
        require(is_json or (name.lower().endswith((".txt", ".md")) and not sep),
                "请选 UTF-8 文本或 JSON 文件，字段写 文件.json#/路径")
        if token not in parsed:
            p = relative(folder(roots[area]), name)
            result = out / "result.json"
            require(not result.exists() or not result.samefile(p), "不能把旧结果作为来源")
            raw = p.read_bytes()
            text = raw.decode("utf-8-sig")
            require("\x00" not in text, "请使用 UTF-8 文本")
            data = decode(text) if is_json else text
            if type(data) is dict and data.get("case_id") is not None:
                require(encode(data["case_id"]) == encode(doc["case_id"]), "来源不属于本案例 " + name)
            parsed[token] = data
            files[token] = sha256(raw).hexdigest()
        return get(parsed[token], pointer) if sep else parsed[token]

    for target, spec in pairs:
        require(type(spec) is str and spec, "请选择已核实的来源")
        parent, key = field(doc, target)
        require(target not in written, "重复回填 " + target)
        written.add(target)
        count = spec.startswith("count:")
        src = spec[6:] if count else spec
        if src.startswith("/"):
            require(not (target == src or target.startswith(src + "/") or src.startswith(target + "/")),
                    "回填不能同时覆盖来源 " + target)
        value = read(src)
        if count:
            require(type(value) is list, "count: 只计数组长度，请确认筛选口径")
            value = len(value)
        exists = type(parent) is list or key in parent
        if verify is not None or (exists and parent[key] is not None):
            require(exists and encode(parent[key]) == encode(value),
                    target + " 与定稿来源冲突，请核实后删去草稿中重复值或改用正确来源")
        else:
            parent[key] = deepcopy(value)
        rules.append([target, spec])

    # Later edits must not invalidate an earlier binding or its array count.
    for target, spec in rules:
        counting = spec.startswith("count:")
        value = read(spec[6:] if counting else spec)
        require(not counting or type(value) is list, "明细类型已变化")
        require(encode(get(doc, target)) == encode(len(value) if counting else value),
                target + " 在回填期间变化，请先定稿明细再回填")
    if verify is not None:
        require(files == verify, "来源文件已更改，请核对定稿后重新保存")
    for token, expected in files.items():
        area, name = token.split(":", 1)
        require(digest(relative(roots[area], name)) == expected, "回填时来源变化 " + name)
    return {"pairs": rules, "files": files}
