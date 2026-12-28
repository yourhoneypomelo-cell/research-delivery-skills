"""Read work-scoped evidence and compare each study with an explicit question.
Every condition and scientific interpretation is supplied by the writer.
"""
import re
import unicodedata
from collections import defaultdict
from itertools import combinations

from paperio import clip, encode, require, source, save_text


def key(s):
    require(re.fullmatch(r"[\w.+/-][\w.+/-]*", s) and s != ".", "无效键 " + s)
    return s


def rows_of(spec, index):
    ids = []
    for part in spec.split(","):
        m = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", part)
        require(m, "段号格式应为 1,3-5，收到 " + spec)
        lo, hi = int(m[1]), int(m[2] or m[1])
        require(1 <= lo <= hi <= len(index), "段号越界 " + part)
        ids.extend(range(lo, hi + 1))
    result = []
    for n in dict.fromkeys(ids):
        row = index[n - 1]
        require(row["id"] == n and row["file"] != "task.md", f"段 {n} 非来源，请回读原件")
        result.append(row)
    return result


def loc(r):
    item = {"file": r["file"], "where": r["loc"], "row": r["id"]}
    if "JSON /" in r["loc"] and r.get("heading") and "=" in r["heading"]:
        item["context"]=r["heading"]
    return item


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def coords(s):
    result = {}
    if s in ("", "-", "?"):
        return result
    for field in re.split("[;；]", s):
        if not field.strip():
            continue
        name, eq, value = (x.strip() for x in field.partition("="))
        require(eq and name and value and name not in result, "条件须为 维度=值 且维度不重复 " + field)
        result[name] = value
    return result


def metadata(k, spec, cells, src, warnings):
    author, year, title, venue, label, entry = (cells + [""] * 6)[:6]
    custom_entry=bool(entry)
    fields = dict(author=author, year=year, title=title, source=venue)
    anchors = {}
    for name, item in fields.items():
        if item in ("", "-", "?"):
            warnings.append(f"@{k} 缺 {name}，保留可查部分并说明缺口")
            continue
        if name=="year" and re.fullmatch(r"\d{4}",item):
            hits = [r for r in src if re.search(r"(?<!\d)"+item+r"(?!\d)",r["text"])]
        else:
            hits = [r for r in src if norm(item) in norm(r["text"])]
        if not hits:
            warnings.append(f"@{k} 的 {name} 未在所辖单段中按字面找到，回查版本或转写")
        else:
            anchors[name] = loc(hits[0])
    # Keep author-provided style overrides verbatim. Never synthesize an identifier.
    if label or entry:
        years = set(re.findall(r"(?<!\d)(?:18|19|20)\d\d(?!\d)",entry+" "+label))
        if re.fullmatch(r"\d{4}",year) and years and year not in years:
            warnings.append(f"@{k} 自定引文或条目出现的年份与登记年不同，核实版本")
        doi = re.search(r"(?i)\b10\.\d{4,9}/[^\s,，。]+",entry)
        if doi:
            value = doi[0].casefold().rstrip(".;")
            hit = next((r for r in src if value in norm(r["text"]).casefold()),None)
            if hit:
                anchors["doi"]=loc(hit)
            else:
                warnings.append(f"@{k} 条目中的 DOI 未在所辖单段中找到")
    if not entry:
        entry = ". ".join(x.rstrip(".") for x in (author, title, venue, year)
                          if x not in ("", "-", "?"))
        if entry:
            entry += "."
    if not label:
        label = ", ".join(x for x in (author, year) if x not in ("", "-", "?"))
    require(entry, f"@{k} 没有可用的书目数据。材料不详时不要生成虚构条目")
    return dict(id=k, scope=spec, **fields, label=label, entry=entry, custom_entry=custom_entry,
                metadata_locations=anchors, first_location=loc(src[0]))


def check_versions(library, warnings):
    seen = {}
    for k, item in library.items():
        fields = [("题名", norm(item["title"]).casefold())]
        doi = re.search(r"(?i)\b10\.\d{4,9}/[^\s,，。]+", item["entry"])
        if doi:
            fields.append(("DOI", doi[0].casefold().rstrip(".;")))
        for name, value in fields:
            if value in ("", "?", "-"):
                continue
            if (name, value) in seen:
                warnings.append(f"@{seen[name,value]} 与 @{k} 同{name}，核查版本，不可当成独立重复")
            seen[name, value] = k


def anchor_list(spec, owner, index, scopes, warnings, cid):
    span, sep, phrase = spec.partition("~")
    phrase = phrase.strip()
    rows = rows_of(span, index)
    if owner in scopes:
        outside = [r["id"] for r in rows if r["id"] not in scopes[owner]]
        require(not outside, f"{cid} 的段 {outside} 不属于 @{owner}，查文献归属或修正范围")
    else:
        require(owner == ".", "缺文献 @" + owner)
        warnings.append("未划定 @. 本文范围，须回查本文与他作是否混用")
    if sep:
        hits = [r["id"] for r in rows if phrase and phrase in r["text"]]
        require(len(hits) == 1, f"{cid} 短引匹配 {len(hits)} 段，需在所选段中唯一逐字命中")
    if len(rows) > 6:
        warnings.append(f"{cid} 引用 {len(rows)} 段，尽量收窄到相邻证据")
    if all(r["file"].lower().endswith((".bib",".ris")) for r in rows):
        warnings.append(f"{cid} 只定位到书目文件，核实是否有可作证据的摘要或正文")
    found = []
    for r in rows:
        hit = loc(r)
        if sep and r["id"] == hits[0]:
            hit["quote"] = phrase
        if "OCR" in r["loc"]:
            warnings.append(f"{cid} 含 OCR 转录，须回查原图")
        found.append(hit)
    return found


def parse(path, index):
    library, scopes, questions, cards = {}, {}, {}, {}
    warnings, facts = [], []
    lines = source(path).read_text(encoding="utf-8-sig").splitlines()
    for i, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        tag, *args = [v.strip() for v in line.split("|")]
        try:
            if tag.startswith("@"):
                k = tag[1:]
                require(args and k not in scopes, "缺段号或文献键重复 " + tag)
                src = rows_of(args[0], index)
                if k == ".":
                    require(len(args) == 1, "本文只写 @.|范围")
                else:
                    require(re.fullmatch(r"[\w.+/-][\w.:+/-]*",k), "无效文献键 "+k)
                    require(5 <= len(args) <= 7, "用 @键|范围|作者|年|题名|来源，可加 |文中标签|完整条目")
                    library[k] = metadata(k, args[0], args[1:], src, warnings)
                scopes[k] = {r["id"] for r in src}
            elif tag.startswith("?"):
                q = key(tag[1:])
                require(q not in questions and 1 <= len(args) <= 2 and args[0], "用 ?键|问题|目标条件，勿重名")
                questions[q] = dict(id=q, question=args[0], target=coords(args[1] if len(args)>1 else ""))
            else:
                facts.append((i, key(tag), args))
        except ValueError as e:
            raise ValueError(f"{path.name} L{i} {e}") from e
    check_versions(library, warnings)
    for i, cid, args in facts:
        try:
            require(cid not in cards, "重复事实键 " + cid)
            require(len(args) in (1, 2, 6), "用 键|来源:段号，可附 |问题键 或 |问题键|路线|条件|发现|边界")
            binding, tilde, phrase = args[0].partition("~")
            owner, sep, spec = binding.rpartition(":")
            spec += tilde + phrase
            owner = owner.strip()
            require(sep and owner, "用 文献键:段号 或 .:段号")
            proof = anchor_list(spec, owner, index, scopes, warnings, cid)
            q, route, context, finding, limit = (args[1:] + [""]*5)[:5]
            require(not q or q in questions, "缺问题 ?" + q)
            if len(args) == 6:
                require(q and route and finding and limit, "长卡请写明问题键、路线、发现、边界。不详写 ?")
            cards[cid] = dict(id=cid, work=owner, question=q, route=route, conditions=coords(context),
                              finding=finding, boundary=limit, anchors=proof)
            for a in proof:
                others = [k for k, ns in scopes.items() if k != owner and a["row"] in ns]
                if others:
                    warnings.append(f'{cid} 的段 {a["row"]} 同属 {owner}、{",".join(others)}，核对归属')
        except ValueError as e:
            raise ValueError(f"{path.name} L{i} {e}") from e
    return library, questions, cards, list(dict.fromkeys(warnings))


def distance(target, observed):
    """Categorical comparisons only. No assumption that 'different' implies disjoint."""
    same, differs, unknown = [], {}, []
    for k, v in target.items():
        x = observed.get(k)
        if v in ("?", "-") or x in (None, "?", "-"):
            unknown.append(k)
        elif v == x:
            same.append(k)
        else:
            differs[k] = x
    return dict(same=same, differs=differs, unknown=unknown,
                aligned=bool(target) and not (differs or unknown))


def contrasts(prior, cards):
    """Offer a partner for each study. Prefer shared conditions, then cross-route pairs.
    Comparisons use explicit categorical fields only. They never rank performance.
    """
    pool = [c for c in prior if cards[c]["conditions"]]
    best = {}
    for left,right in combinations(pool,2):
        a,b = cards[left], cards[right]
        if a["work"] == b["work"]:
            continue
        x,y = a["conditions"],b["conditions"]
        same, different, unknown = {}, {}, []
        for name in dict.fromkeys([*x,*y]):
            if any(v in (None,"?","-") for v in (x.get(name),y.get(name))):
                unknown.append(name)
            elif x[name]==y[name]:
                same[name]=x[name]
            else:
                different[name]=[x[name],y[name]]
        if not (same or different):
            continue
        evidence=dict(pair=[left,right], same=same, differs=different, unknown=unknown)
        score=(len(same),a["route"]!=b["route"],-len(unknown),-len(different))
        for c in (left,right):
            if c not in best or score>best[c][0]:
                best[c]=(score,evidence)
    return list({tuple(v["pair"]): v for _,v in best.values()}.values())


def compare(questions, cards):
    # One row per actual observation. Do not union conditions across experiments or sources.
    out = {}
    for k, q in questions.items():
        routes = defaultdict(list)
        matches, prior, own = {}, [], []
        for cid, card in cards.items():
            if card["question"] != k:
                continue
            (own if card["work"] == "." else prior).append(cid)
            routes[card["route"] or "未分组"].append(cid)
            matches[cid] = distance(q["target"], card["conditions"])
        # Nearest claims by shared stated conditions. Unknowns are not evidence for a gap.
        best = max([len(matches[c]["same"]) for c in prior] or [0])
        close = [c for c in prior if best and len(matches[c]["same"]) == best]
        aligned = [c for c in prior if matches[c]["aligned"]]
        out[k] = dict(**q, routes=dict(routes), comparison=matches, prior=prior, own=own,
                      pairs=contrasts(prior,cards), nearest=close, counterexamples_to_check=aligned)
    return out


def fields(d):
    return " · ".join(f"{k}={v}" for k, v in d.items()) or "—"


def board_text(board, library, cards, index, warnings):
    parts = ["# 对照阅读", "", "条件按作者录入的值逐项比对。异值可有重叠，未知不能推出未做。"]
    for k, q in board.items():
        parts.extend(["", f"## {k}　{q['question']}", "目标　"+fields(q["target"])])
        for route, cids in q["routes"].items():
            parts.extend(["", "### " + route])
            for c in cids:
                d, a = cards[c], q["comparison"][c]
                work = d["work"] if d["work"] != "." else "本文"
                if not d["route"]:
                    parts.append(f"- {c} @{work}　定位段 "+",".join(str(a["row"]) for a in d["anchors"]))
                    continue
                parts.append(f"- {c} @{work}　{fields(d['conditions'])}　{d['finding']}　边界 {d['boundary'] or '待查'}")
                if q["target"]:
                    parts.append("  同值 "+(",".join(a["same"]) or "—")+"　异值 "+fields(a["differs"])+
                                 "　未知 "+(",".join(a["unknown"]) or "—"))
        if q["pairs"]:
            parts += ["", "### 并读候选"]
            for p in q["pairs"]:
                diff = fields({n:" / ".join(v) for n,v in p["differs"].items()})
                parts.append("- "+" ↔ ".join(p["pair"])+"　共同 "+fields(p["same"])+"　需区分 "+diff+
                             "　待查 "+(",".join(p["unknown"]) or "—"))
        if q["counterexamples_to_check"]:
            parts.append("\n**优先重读** "+", ".join(q["counterexamples_to_check"])+" 已与全部目标条件同值，核实是否需改写空白。")
        elif q["nearest"]:
            parts.append("\n最接近目标　"+", ".join(q["nearest"])+"。核实差异如何影响结论。")
        if q["target"] and q["own"] and not any(q["comparison"][c]["aligned"] for c in q["own"]):
            parts.append("\n本文没有单卡对齐全部目标条件，核查回应范围。")
    parts.extend(["", "## 拿原文复读", "以下是定位片段。长行与表格需读上下文。"])
    for cid, card in cards.items():
        for a in card["anchors"]:
            snippet = a.get("quote", clip(index[a["row"]-1]["text"], 165))
            parts.append(f'- {cid} @{card["work"]} [{a["row"]}] {a["file"]} {a["where"]}　{snippet}')
    missing = [k for k in library if not any(c["work"] == k for c in cards.values())]
    if missing:
        parts.append("\n尚无事实卡　"+", ".join(missing))
    if warnings:
        parts += ["", "## 复核线索"] + ["- " + w for w in warnings]
    return "\n".join(parts) + "\n"


def make_board(work, index):
    library, questions, cards, warnings = parse(work/"cards.txt", index)
    board = compare(questions, cards)
    content = board_text(board, library, cards, index, warnings)
    save_text(work/"view"/"board.md", content)
    save_text(work/"view"/"board.json", encode(dict(questions=board, facts=cards,
                                                    library=library, review=warnings), True)+"\n")
    return board, library, cards, warnings, content

