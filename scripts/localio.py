"""Bounded local paths, strict UTF-8 JSON, locators and atomic saves."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile


def need(ok, why):
    if not ok:
        raise ValueError(why)


def pairs(items):
    obj = {}
    for key, value in items:
        need(key not in obj, "JSON 重复键 " + key)
        obj[key] = value
    return obj


def number(s):
    value = float(s)
    need(math.isfinite(value), "非有限 JSON 数字")
    return value


def decode(s):
    return json.loads(s, object_pairs_hook=pairs, parse_float=number, parse_constant=number)


def dumps(x, pretty=False):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, indent=2 if pretty else None)


def ordinary(p, directory=False):
    info = p.lstat()
    need(not (getattr(info, "st_file_attributes", 0) & 1024) and
         (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode), f"拒绝链接或非常规路径 {p}")
    return p


def local(base, name):
    need(isinstance(name, str) and not any(i in ("", ".", "..") for i in name.split("/"))
         and not re.search(r"[:\\\x00]", name), f"请用目录内相对路径 {name!r}")
    p = ordinary(base, True)
    for i, token in enumerate(name.split("/")):
        p = ordinary(p / token, i < name.count("/"))
    return p


def read(p):
    return decode(ordinary(p).read_text(encoding="utf-8-sig"))


def sha(p):
    h = hashlib.sha256()
    with ordinary(p).open("rb") as f:
        for block in iter(lambda: f.read(262144), b""):
            h.update(block)
    return h.hexdigest()


def stamp(obj):
    return hashlib.sha256(dumps(obj).encode("utf-8")).hexdigest()


def write(p, obj, pretty=True):
    ordinary(p.parent, True)
    if p.exists() or p.is_symlink():
        ordinary(p)
    data = (dumps(obj, pretty) + "\n").encode("utf-8")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
        need(p.read_bytes() == data, f"落盘回读不一致 {p}")
    finally:
        if tmp and tmp.exists():
            tmp.unlink()


def esc(k):
    return str(k).replace("~", "~0").replace("/", "~1")


def at(x, ptr):
    need(isinstance(ptr, str) and (ptr == "" or ptr.startswith("/")) and
         not re.search("~(?![01])", ptr), f"无效 JSON Pointer {ptr}")
    for part in ptr.split("/")[1:]:
        k = part.replace("~1", "/").replace("~0", "~")
        if isinstance(x, dict) and k in x:
            x = x[k]
        elif isinstance(x, list) and re.fullmatch("0|[1-9][0-9]*", k) and int(k) < len(x):
            x = x[int(k)]
        else:
            raise ValueError("原件缺少路径 " + ptr)
    return x


def allowed(d, keys, name):
    need(isinstance(d, dict), name + " 需为对象")
    unknown = sorted(set(d) - set(keys.split()))
    need(not unknown, name + " 有未知设置 " + ", ".join(unknown))


def clip(s, n):
    return s if len(s) <= n else s[:n] + "…（截取，查原件）"


def case(root):
    obj = read(local(root, "case.json"))
    key = obj.get("case_id")
    need(type(key) is int or (isinstance(key, str) and key.strip()), "case_id 缺失或类型未知，需读原件")
    return obj


def inspect(root):
    """Show actual structural clues, never treat all dictionaries as papers."""
    obj = case(root)
    print("case_id", dumps(obj["case_id"]))
    task = root / "task.md"
    print(clip(ordinary(task).read_text(encoding="utf-8-sig"), 2700) if task.exists()
          else "根目录缺 task.md，核对实际工作单")
    print("output_contract", clip(dumps(obj.get("output_contract")), 3000))
    print("case.json 顶层", clip(dumps(list(obj)), 900))

    def shape(x, ptr="", depth=0):
        if depth > 6:
            return
        if isinstance(x, list):
            ex = next((y for y in x if isinstance(y, dict)), None)
            print(f"  {ptr or '/(根)'} [{len(x)}]", clip(dumps(list(ex)), 200) if ex else "")
            if x and depth < 3:
                shape(x[0], ptr + "/0", depth + 1)
        elif isinstance(x, dict):
            for k, v in x.items():
                if not ptr and k == "output_contract":
                    continue
                shape(v, ptr + "/" + esc(k), depth + 1)

    for f in sorted(root.rglob("*")):
        name = f.relative_to(root).as_posix()
        try:
            if f.is_dir() and not f.is_symlink():
                continue
            local(root, name)
            print(name, f.stat().st_size)
            if f.suffix.lower() == ".json":
                x = obj if f.name == "case.json" and f.parent == root else read(f)
                if isinstance(x, dict) and x is not obj:
                    print("  keys", clip(dumps(list(x)), 240))
                shape(x)
            elif f.suffix.lower() in (".jsonl", ".ndjson", ".tsv", ".csv"):
                with f.open(encoding="utf-8-sig") as src:
                    s = src.readline()
                    print("  首行结构", clip(dumps(list(decode(s))) if f.suffix.lower() in
                          (".jsonl", ".ndjson") else s.strip(), 260))
        except (OSError, TypeError, ValueError) as ex:
            print("  未读", str(ex)[:180])
