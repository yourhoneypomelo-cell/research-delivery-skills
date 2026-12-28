"""Project verified values into a native draft. Validate only explicit contract fragments."""
import re
from localio import at, case, dumps, esc, local, need, read, sha, stamp, write


def matches(x, y):
    return type(x) is type(y) and x == y


def shape(x, spec, path, issues):
    if not isinstance(spec, dict):
        return
    types = {"object": dict, "array": list, "string": str, "integer": int,
             "number": (float, int), "boolean": bool, "null": type(None)}
    kind = spec.get("type")
    kinds = kind if isinstance(kind, list) else [kind]
    if kinds and all(type(k) is str and k in types for k in kinds):
        if not any(isinstance(x, types[k]) and not (type(x) is bool and k in ("number", "integer"))
                   for k in kinds):
            issues.append(path + " 需为 " + "/".join(kinds))
            return
    if type(spec.get("enum")) is list and not any(matches(x, v) for v in spec["enum"]):
        issues.append(path + " 不符合枚举")
    if "const" in spec and not matches(x, spec["const"]):
        issues.append(path + " 固定值不同")
    if isinstance(x, dict):
        props = spec.get("properties", {})
        if isinstance(spec.get("required"), list):
            for k in spec["required"]:
                if isinstance(k, str) and k not in x:
                    issues.append(path + " 缺少 " + k)
        if isinstance(props, dict):
            for key, v in x.items():
                if key in props:
                    shape(v, props[key], path + "/" + esc(key), issues)
                elif spec.get("additionalProperties") is False and "patternProperties" not in spec:
                    issues.append(path + " 出现未声明字段 " + key)
    if isinstance(x, list):
        for i, v in enumerate(x):
            shape(v, spec.get("items"), path + "/" + str(i), issues)
    if type(x) in (list, str):
        unit = "Items" if type(x) is list else "Length"
        a, b = spec.get("min" + unit), spec.get("max" + unit)
        if (type(a) is int and len(x) < a) or (type(b) is int and len(x) > b):
            issues.append(path + " 长度不符")
    if type(x) in (int, float):
        a, b = spec.get("minimum"), spec.get("maximum")
        if (type(a) in (int, float) and x < a) or (type(b) in (int, float) and x > b):
            issues.append(path + " 数值越界")


def contract(obj, original):
    need(type(obj) is dict and len(obj) > 1, "需要实际结果对象，不能只有 case_id")
    need(matches(obj.get("case_id"), original["case_id"]), "case_id 或类型与原值不符")
    spec = original.get("output_contract")
    issues = []
    if isinstance(spec, dict):
        shape(obj, spec, "$", issues)
        for name in ("schema", "json_schema", "result_schema"):
            s = spec.get(name)
            if isinstance(s, dict) and any(k in s for k in ("properties", "required")):
                shape(obj, s, "$", issues)
        required = []
        for name in ("required", "required_fields", "required_keys", "required_top_level", "required_top_level_keys"):
            if isinstance(spec.get(name), list):
                required += spec[name]
        if not required and isinstance(spec.get("fields"), list):
            required = spec["fields"]
        if not required and isinstance(spec.get("fields"), dict):
            required = [k for k, v in spec["fields"].items() if isinstance(v, dict) and v.get("required") is True]
    else:
        required = spec if isinstance(spec, list) else []
    for item in required:
        k = item
        if isinstance(item, dict):
            if item.get("required") is False:
                continue
            k = item.get("name", item.get("key", item.get("field")))
        if type(k) is str and re.fullmatch(r"[\w-]{1,100}", k):
            if k not in obj:
                issues.append("$ 缺少 " + k)
            else:
                shape(obj[k], item, "$/" + esc(k), issues)
    need(not issues, "；".join(dict.fromkeys(issues))[:1100])


def takes(x):
    if isinstance(x, dict):
        return set(x) in ({"$take"}, {"$select"}) or any(map(takes, x.values()))
    return isinstance(x, list) and any(map(takes, x))


def project(x, bundle, trace, loc=""):
    if isinstance(x, list):
        return [project(v, bundle, trace, loc + "/" + str(i)) for i, v in enumerate(x)]
    if isinstance(x, dict):
        if set(x) == {"$select"}:
            fields = x["$select"]
            need(isinstance(fields, dict) and fields and
                 all(isinstance(k, str) and k and isinstance(v, str) and v for k, v in fields.items()),
                 "$select 需要 {交付字段:入选字段} 映射")
            rows = []
            for i, selected in enumerate(bundle["selected"]):
                row = {}
                for k, v in fields.items():
                    ptr = v if v.startswith("/") else "/" + esc(v)
                    row[k] = at(selected, ptr)
                    trace.append(dict(result=loc + "/" + str(i) + "/" + esc(k),
                                      bundle="/selected/" + str(i) + ptr))
                rows.append(row)
            return rows
        if set(x) == {"$take"}:
            key = x["$take"]
            need(isinstance(key, str) and key.startswith("/"), "用 $take 加 bundle.json 中的 JSON Pointer")
            value = at(bundle, key)
            trace.append(dict(result=loc, bundle=key))
            return value
        return {k: project(v, bundle, trace, loc + "/" + esc(k)) for k, v in x.items()}
    return x


def verify_bindings(obj, bundle, bindings, trace):
    for item in trace:
        need(matches(at(obj, item["result"]), at(bundle, item["bundle"])),
             "字段与所选证据不同 " + item["result"])
    for spec in bindings:
        need(len(spec) >= 2, "--bind /结果数组 原字段=selected字段 [另一个映射 ...]")
        rows = at(obj, spec[0])
        selected = bundle["selected"]
        need(type(rows) is list and len(rows) == len(selected), spec[0] + " 与实际入选数不同")
        for i, (row, fact) in enumerate(zip(rows, selected)):
            for pair in spec[1:]:
                a, op, b = pair.partition("=")
                need(op and a and b, "映射用 交付字段=selected字段")
                x = row if a == "." else at(row, a if a.startswith("/") else "/" + esc(a))
                y = at(fact, b if b.startswith("/") else "/" + esc(b))
                need(matches(x, y), f"{spec[0]}/{i} {pair} 值、类型或排序与入选记录不同")


def artifacts(out, names):
    result = {}
    for name in names:
        need(name.casefold() != "result.json", "结果不能作为自身附件")
        f = local(out, name)
        need(f.stat().st_size > 0, "空附件 " + name)
        result[name] = sha(f)
    return result


def deliver(args, load_bundle):
    root, work, out = args.input, args.work, args.out
    original = case(root)
    dest = out / "result.json"
    note = work / "receipt.json"
    saving = args.command == "save"
    receipt = {}
    if saving:
        draft = read(local(work, "draft.json"))
        need(type(draft) is dict, "draft.json 顶层应为对象")
        draft.setdefault("case_id", original["case_id"])
    elif note.exists():
        receipt = read(local(work, "receipt.json"))
        need(sha(dest) == receipt["sha256"], "成品与 save 记录不符，核定改动后重新保存")
        need(sha(local(root, "case.json")) == receipt["case_sha256"], "case.json 已变")
        need(artifacts(out, receipt["artifacts"]) == receipt["artifacts"], "附件已变")
    trace = receipt.get("trace", [])
    bindings = receipt.get("bindings", []) + args.bind
    linked = bool(bindings or trace or receipt.get("bundle_sha256") or (saving and takes(draft)))
    bundle = load_bundle() if linked else {}
    if linked and receipt:
        need(stamp(bundle) == receipt.get("bundle_sha256", stamp(bundle)), "筛选记录有变，重新核对")
    obj = project(draft, bundle, trace) if saving else read(local(out, "result.json"))
    contract(obj, original)
    verify_bindings(obj, bundle, bindings, trace)
    files = artifacts(out, args.need)
    if saving:
        if dest.exists():
            old = read(local(out, "result.json"))
            if dumps(old) != dumps(obj):
                need(args.replace, "已有不同成品，确认更新同案后加 --replace")
                need(matches(old.get("case_id"), original["case_id"]), "不覆盖其他案例")
                backup = work / ("prior-" + sha(dest)[:16] + ".json")
                if not backup.exists():
                    write(backup, old)
                need(read(backup) == old, "旧版备份不符")
        write(dest, obj)
        need(dumps(read(dest)) == dumps(obj) and files == artifacts(out, args.need), "回读结果或附件不符")
        receipt = dict(case_sha256=sha(local(root, "case.json")), sha256=sha(dest), trace=trace,
                       bindings=bindings, artifacts=files)
        if linked:
            receipt["bundle_sha256"] = stamp(bundle)
        write(note, receipt)
    print("已回读", dest, "case_id", dumps(obj["case_id"]), "字段", list(obj), "SHA256", sha(dest))
    print("取值逐项复核", len(trace), "份，入选顺序映射", len(bindings), "组。" if linked else
          "组。未绑定筛选表，仅核已识别格式和指定附件。")
    print("只核显式常见约束，仍须核对原始契约、科学含义与真实完成状态。")
