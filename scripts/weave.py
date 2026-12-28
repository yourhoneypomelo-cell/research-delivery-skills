"""Turn a writer's marked prose into clean text, a reversible claim map and a reading queue."""
from collections import defaultdict
from difflib import unified_diff
import re

from cards import make_board
from paperio import clip, digest, encode, load, require, save_text, source
from manuscript import fetch
from provenance import trace

MARK = re.compile(r"\{\{(?:(gap\+?|synth|own):)?([^{}:\n]+)\}\}")
NUMBER = re.compile(r"(?<![A-Za-z0-9])(?:[+\-−]?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?[ \t]*[%％‰]?)")
STRONG = re.compile(r"首[次创个]|填补|从未|均未|尚无|所有|唯一|彻底|显著|证明|因果|"
                    r"\b(first|never|no (?:prior|previous|existing)|only|all|none|proves?|"
                    r"significant(?:ly)?|causes?|state.of.the.art|outperforms?)\b", re.I)
MANUAL = re.compile(r"\\(?:cite\w*|autocite)\{|(?<!!)\[\d+(?:[\s,–-]+\d+)*\](?!\()")
TRIM = " ，；：。！？、,.!?;:\n\t\r"
STYLES = ["number", "author", "key", "tex", "manual"]


def ordered_numbers(s):
    return [re.sub(r"\s", "", m[0]).replace("％", "%").replace("−", "-") for m in NUMBER.finditer(s)]


def unique(seq):
    return list(dict.fromkeys(seq))


def cite(ids, order, library, style):
    for k in ids:
        if k not in order:
            order.append(k)
    if not ids or style == "manual":
        return ""
    if style == "number":
        return "[" + ", ".join(str(order.index(k)+1) for k in ids) + "]"
    if style == "key":
        return "[" + ", ".join(ids) + "]"
    if style == "tex":
        return r"\cite{" + ",".join(ids) + "}"
    labels = [library[k]["label"] for k in ids]
    require(all(labels), "作者年份标签缺失，查证后指定 label 或改用其他样式")
    return "(" + "; ".join(labels) + ")"


def check_values(claim, rows, warnings):
    """Surface candidate mismatches before any bibliographical numbers are added."""
    sequence = ordered_numbers(claim["text"])
    vals = set(sequence)
    if not vals:
        return
    by_work = defaultdict(set)
    for fact in claim["evidence"]:
        for a in fact["anchors"]:
            numbers = ordered_numbers(a.get("quote", rows[a["row"] - 1]["text"]))
            by_work[fact["work"]].update(numbers)
            common = vals.intersection(numbers)
            if len(common)>=2 and all(sequence.count(v)==numbers.count(v)==1 for v in common):
                expected = [v for v in numbers if v in common]
                found = [v for v in sequence if v in common]
                if expected!=found:
                    warnings.append(f'{claim["id"]} 数值次序有变化，段 {a["row"]} 为 {", ".join(expected)}，'
                                    f'文中为 {", ".join(found)}。核对组别、表头和方向')
    unseen = vals - set().union(*by_work.values())
    if unseen:
        warnings.append(f'{claim["id"]} 定位文本未逐字覆盖数值 {", ".join(sorted(unseen))}。查单位、推算及限定范围')
    if len(by_work) > 1:
        support = {v: sorted(k for k, found in by_work.items() if v in found) for v in sorted(vals)}
        if any(len(hits) != len(by_work) for hits in support.values()):
            warnings.append(f'{claim["id"]} 合引数值的命中来源不同，考虑拆句分引 {encode(support)}')


def only_excluded(value, text):
    """A narrow exception for an alternative explicitly excluded in BOTH texts."""
    negative = re.compile(r"(?:未|没有|不含|不包括|不涵盖|不支持|不涉及|无法|不能)[\u3400-\u9fff]{0,7}$"
                          r"|\b(?:not|without|neither|no)\b[^,;.!?\n]{0,25}$", re.I)
    starts = [m.start() for m in re.finditer(re.escape(value),text)]
    return bool(starts) and all(negative.search(text[max(0,p-35):p]) for p in starts)


def check_neighbors(claim, cards, library, board, rows, warnings):
    """Identify literal values from *other* cards. Review cues, not inferences about truth."""
    if claim["role"] not in ("fact","own"):
        return
    sentence = claim["text"]
    work_keys = claim["works"]
    if work_keys and claim["role"]=="fact":
        names={library[k]["author"] for k in work_keys}
        for k,work in library.items():
            label=work["author"]
            if (2<=len(label)<=90 and label in sentence and
                    not any(label in own for own in names)):
                warnings.append(f'{claim["id"]} 出现 @{k} 的署名“{label}”，绑定的却是 {",".join(work_keys)}，核实叙述主体')
    if len(claim["facts"])!=1 or len(claim["questions"])!=1:
        return
    card=cards[claim["facts"][0]]
    q=board[card["question"]]
    for axis,expected in card["conditions"].items():
        if expected in ("?", "-") or expected in sentence:
            continue
        choices=[q["target"].get(axis)]
        choices.extend(cards[i]["conditions"].get(axis) for i in q["comparison"])
        for other in unique(choices):
            if other and len(other)>=2 and other in sentence and other not in expected:
                support = "\n".join(a.get("quote",rows[a["row"]-1]["text"]) for a in card["anchors"])
                if only_excluded(other,sentence) and only_excluded(other,support):
                    continue
                warnings.append(f'{claim["id"]} 文中出现另一条件“{other}”，{card["id"]} 的{axis}为“{expected}”，核实是否错置或在讨论边界')


def check_links(claims, board, warnings):
    """Connect premises and contributions on the writer's question, never on mere proximity."""
    links = []
    for q, data in board.items():
        statements = [c for c in claims if q in c["questions"]]
        gaps = [c for c in statements if c["role"] == "gap"]
        own = [c for c in statements if c["role"] == "own"]
        if not gaps and not own:
            continue
        for g in gaps:
            aligned = data["counterexamples_to_check"]
            if aligned:
                warnings.append(f'{g["id"]} 目标条件同值的在先证据 {",".join(aligned)}。先查反例，再限定问题')
            missing = [k for k in data["nearest"] if k not in g["facts"]]
            if missing:
                warnings.append(f'{g["id"]} 最接近的工作尚未列作前提 {",".join(missing)}，查是否遗漏')
            if not own:
                warnings.append(f'{g["id"]} 在问题 {q} 下未关联本文回应，核对写作范围')
        if own and data["target"]:
            used = [cid for c in own for cid in c["facts"] if cid in data["own"]]
            if not any(data["comparison"][cid]["aligned"] for cid in used):
                warnings.append(f"{q} 本文回应未用单项证据对齐全部目标，核对是否仅部分回答")
        links.append(dict(question=q, focus=data["question"], target=data["target"],
                          gaps=[dict(claim=g["id"], premises=g["facts"]) for g in gaps],
                          responses=[dict(claim=c["id"], evidence=c["facts"]) for c in own],
                          alternatives=data["nearest"]))
    return links


def render(raw, cards, library, board, rows, initial, style, ref_title):
    warnings = list(initial)
    claims, paragraphs, order, uncovered = [], [], [], []
    used_cards, used_refs = set(), set()
    last_cited = {}
    heading = ""
    sections = []
    new_section = True
    parts = []
    counter = 0
    position = 0
    for lineno, line in enumerate(raw.strip().splitlines(), 1):
        if not line.strip():
            parts.append("")
            position += 1
            continue
        if re.match(r"^#{1,6}\s+", line) and "{{" not in line:
            heading = re.sub(r"^#{1,6}\s+", "", line)
            new_section = True
            last_cited = {}
            parts.append(line)
            position += len(line)+1
            continue
        counter += 1
        pid = f"P{counter}"
        if new_section:
            sections.append(dict(heading=heading,start=position,paragraphs=[]))
            new_section=False
        sections[-1]["paragraphs"].append(pid)
        if style != "manual" and MANUAL.search(line):
            warnings.append(f"{pid} 检出手写编号或引文命令，注意双重编号或改用 manual")
        cursor = seq = 0
        clean = ""
        for match in MARK.finditer(line):
            prefix = line[cursor:match.start()]
            require("{{" not in prefix and "}}" not in prefix, f"L{lineno} 未解析的标记")
            raw_role, tag = match.groups()
            role = raw_role or "fact"
            ids = [k.strip() for k in tag.replace("，", ",").split(",")]
            require(len(set(ids)) == len(ids), f"L{lineno} 事实键重复")
            missing = [k for k in ids if k not in cards]
            require(not missing, f"L{lineno} 未定义事实 {missing}，标记填事实键")
            # Preserve leading decimal points while excluding the previous sentence's punctuation.
            text = re.sub(r"^(?:[\s，；：。！？、,!?;:]|\.(?!\d))+", "",prefix)
            require(text.strip(TRIM), f"L{lineno} 标记前无论断。合引写在同一对括号内")
            start = position + len(clean) + len(prefix) - len(text)
            seq += 1
            cid = f"{pid}.{seq}"
            refs = unique(cards[k]["work"] for k in ids if cards[k]["work"] != ".")
            self_ids = [k for k in ids if cards[k]["work"] == "."]
            axes = unique(cards[k]["question"] for k in ids if cards[k]["question"])
            if role == "own":
                require(not refs, cid+" 本文贡献不能只凭他作或混用他作，请拆分")
            if role in ("gap", "gap+"):
                require(not self_ids, cid+" 研究空白请用在先工作作前提，本文另写")
                if len(refs) < 2:
                    warnings.append(cid+" 仅单项在先工作，限定到原研究或补充独立前提")
            if role in ("gap", "gap+", "own") and len(axes) != 1:
                warnings.append(cid+" 问题键缺失或跨多个问题，单独核实推导关系")
            if role == "fact" and refs and self_ids:
                warnings.append(cid+" 他作与本文混在同一论断，考虑分句归属")
            if role == "fact" and len(refs) > 1:
                warnings.append(cid+" 合引需逐篇支持整个共同谓语，差异与限定分句另引")
            if STRONG.search(text):
                warnings.append(cid+" 复核强断言的检索范围、对照或统计依据")
            if re.search(r"[。！？]\S|[.?!]\s+\w", text.rstrip(TRIM)):
                warnings.append(cid+" 同标记前可能有多句，逐句核实定语和引文落点")
            silent = role in ("synth", "gap")
            marker = "" if silent else cite(refs, order, library, style)
            if not silent:
                for k in ids:
                    last_cited[k] = counter
            else:
                distant = [k for k in ids if cards[k]["work"] != "." and
                           counter - last_cited.get(k, -10) > 1]
                if distant:
                    warnings.append(cid+" 静默前提未在本行或上一正文行绑定引文 "+",".join(distant)+"，补近引或用 gap+")
            claim = dict(id=cid, paragraph=pid, role=role.rstrip("+"), text=text,
                         start=start, end=start+len(text), citation=marker, works=refs, facts=ids,
                         questions=axes, evidence=[dict(fact=k,work=cards[k]["work"],
                                                       anchors=cards[k]["anchors"]) for k in ids])
            check_values(claim, rows, warnings)
            check_neighbors(claim,cards,library,board,rows,warnings)
            claims.append(claim)
            used_cards.update(ids)
            used_refs.update(refs)
            clean += prefix + marker
            cursor = match.end()
        tail = line[cursor:]
        require("{{" not in tail and "}}" not in tail, f"L{lineno} 未解析的标记")
        if re.search(r"[\w\u3400-\u9fff]", tail):
            uncovered.append(dict(paragraph=pid, text=tail.strip()))
        clean += tail
        sections[-1]["end"]=position+len(clean)
        paragraphs.append(dict(id=pid, heading=heading, start=position, end=position+len(clean), text=clean))
        parts.append(clean)
        position += len(clean)+1
    body = "\n".join(parts)
    require(paragraphs and body.strip(), "无正文")
    for section in sections:
        section["text"]=body[section["start"]:section["end"]]
    for c in claims:
        require(body[c["start"]:c["end"]] == c["text"] and body.startswith(c["citation"], c["end"]),
                c["id"]+" 反向定位失败")
    links = check_links(claims, board, warnings)
    records, entries, labels = [], [], {}
    if style=="author":
        order.sort(key=lambda k:tuple(library[k][f].casefold() for f in ("author","year","title")))
    for n, k in enumerate(order, 1):
        rec = dict(library[k])
        if style == "author":
            if not rec["custom_entry"] and all(rec[x] not in ("","?","-") for x in ("author","year","title","source")):
                rec["entry"]=f'{rec["author"]} ({rec["year"]}). {rec["title"].rstrip(".")}. {rec["source"].rstrip(".")}.'
            label = rec["label"]
            if label in labels:
                warnings.append(f"@{k} 与 @{labels[label]} 文中标签相同，核实同年消歧")
            labels[label] = k
        prefix = {"number": f"[{n}] ", "key": f"[{k}] "}.get(style, "")
        entries.append(prefix + rec["entry"])
        records.append(dict(**rec, order=n, uses=[c["id"] for c in claims if k in c["works"]]))
    if style == "manual":
        warnings.append("manual 保留手写引文，顺序、文中标注与条目须人工核实")
    for k in sorted(used_refs-set(order)):
        warnings.append(f"@{k} 仅作静默前提，未加入文末条目")
    if uncovered:
        warnings.append("有未绑定文字，区分过渡、设问与遗漏的事实")
    if not claims:
        warnings.append("全文无事实标记。不能据此确认引用或贡献")
    bib = "\n\n".join(entries)
    paper = body
    if ref_title and bib:
        paper += "\n\n## " + ref_title + "\n\n" + bib
    counts = dict(body_chars=len(body), nonspace=len(re.sub(r"\s", "", body)),
                  han=len(re.findall(r"[\u3400-\u9fff]",body)), whitespace_tokens=len(body.split()),
                  prose_lines=counter, claims=len(claims), cited=len(order))
    return dict(body=body, bibliography=bib, paper=paper, style=style, counts=counts,
                paragraphs=paragraphs, sections=sections, references=records, claims=claims, links=links, questions=board,
                facts=cards, unused_facts=[k for k in cards if k not in used_cards],
                uncited=[k for k in library if k not in order], unbound=uncovered,
                review=unique(warnings))


def review_text(doc):
    def at(a):
        text = a["file"]+" "+a["where"]
        if "quote" in a:
            text += "「"+a["quote"]+"」"
        return text
    items = ["# 回读清单", "", "仅核对字面、声明范围和连接。请从原文复核含义、方向、元数据与版本。",
             encode(doc["counts"]), "未进文末条目的文献　"+", ".join(doc["uncited"]),
             "未用事实　"+", ".join(doc["unused_facts"])]
    items.extend("- "+w for w in doc["review"])
    items.extend("- "+r["paragraph"]+" 未绑定　"+clip(r["text"],120) for r in doc["unbound"])
    items += ["", "## 前提与回应"]
    for axis in doc["links"]:
        items.append("- "+axis["focus"])
        for row in axis["gaps"]+axis["responses"]:
            items.append("  - "+row["claim"]+" ← "+", ".join(row.get("premises",row.get("evidence"))))
    items += ["", "## 按成稿顺序回到原件"]
    for c in doc["claims"]:
        items.append(f'\n{c["id"]}　{c["role"]}　{c["text"]}{c["citation"]}')
        for f in c["evidence"]:
            items.append(f'- {f["fact"]} @{f["work"]}　'+" / ".join(at(a) for a in f["anchors"]))
    items += ["", "## 从书目反查"]
    for r in doc["references"]:
        items.append(f'- @{r["id"]}　{r["entry"]} → '+", ".join(r["uses"]))
        items.append("  - "+" / ".join(k+" "+at(a) for k,a in r["metadata_locations"].items()))
    return "\n".join(items)+"\n"


def fingerprints(work, before):
    paths = [work/"evidence"/"index.json", work/"cards.txt", work/"draft.md"]
    if before:
        paths.append(work/"before.md")
    return {p.name: digest(p) for p in paths}


def build(args, index):
    work = args.work
    marks = fingerprints(work, args.diff)
    board, library, cards, flags, _ = make_board(work, index["rows"])
    raw = source(work/"draft.md").read_text(encoding="utf-8-sig")
    title = args.refs if args.refs is not None else ("References" if args.language=="en" else "参考文献")
    doc = render(raw, cards, library, board, index["rows"], flags, args.style, title)
    doc["case_id"] = index["case_id"]
    doc["trace"]=trace(doc,args.language)
    if args.diff:
        before = source(work/"before.md").read_text(encoding="utf-8-sig")
        doc["diff"] = "\n".join(unified_diff(before.splitlines(),doc["body"].splitlines(),
                                              "before.md","body",lineterm=""))
    dest = work/"view"
    summary = review_text(doc)
    save_text(dest/"paper.md",doc["paper"]+"\n")
    save_text(dest/"trace.md",doc["trace"]+"\n")
    save_text(dest/"review.md",summary)
    save_text(dest/"record.json",encode(doc,True)+"\n")
    require(fingerprints(work,args.diff)==marks and load(dest/"record.json")==doc,
            "成稿或材料在生成时发生变化，请复查")
    save_text(dest/"version.json",encode(dict(inputs=marks, record=digest(dest/"record.json"))))
    print(clip(summary, 3100))
    print(f"\n已生成 {dest}/paper.md、trace.md、review.md、record.json。核正文和回读清单后再按实际字段 save。")


def compiled(inp, work):
    index = fetch(inp,work/"evidence")
    dest = work/"view"
    version = load(dest/"version.json")
    require(fingerprints(work,"before.md" in version["inputs"])==version["inputs"] and
            digest(dest/"record.json")==version["record"], "卡片、正文、索引或记录变化，请重新 write")
    record = load(dest/"record.json")
    require(record["case_id"]==index["case_id"], "记录归属不符")
    for part in ("paper","trace"):
        require(source(dest/(part+".md")).read_text(encoding="utf-8")==record[part]+"\n",
                part+".md 与记录不一致。请在 draft.md 中改稿并重新 write")
    return record, version, index

