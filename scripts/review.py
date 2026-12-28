"""Bind a human/model screening decision to the exact retained record that supports it."""
from localio import allowed, need, clip, dumps
from sources import META, TEXT


def source_of(r):
    return dict(rid=r["rid"], db=r["db"], loc=r["loc"], source=r["source"],
                id=r.get("native_id"), doi=r["v"].get("doi"), reference_only=bool(r.get("secondary")))


def options(r, field):
    if field in r["alternatives"]:
        return r["alternatives"][field]
    if field in r["v"]:
        return [dict(value=r["v"][field], loc=r["where"][field])]
    return []


def verify_evidence(raw, records):
    need(isinstance(raw, list) and len(raw) in (3, 4) and
         all(type(x) is str and x.strip() for x in raw), "evidence 每项为 [rid,字段,原句或元数据值,可选精确位置]")
    rid, field, quote = raw[:3]
    need(rid in records, rid + " 不属于当前文献，不可借用邻项证据")
    row = records[rid]
    loc = raw[3] if len(raw) == 4 else None
    matches = []
    if field in TEXT:
        for seg in row["segments"]:
            if seg["field"] == field and (loc is None or loc == seg["loc"]) and quote in seg["raw"]:
                start = seg["raw"].index(quote)
                end = start + len(quote)
                matches.append(dict(rid=rid, source=seg.get("source", row["source"]), loc=seg["loc"],
                                    field=field, quote=quote, span=[start, end], kind="literal"))
    elif field in META:
        for v in options(row, field):
            if quote == str(v["value"]) and (loc is None or loc == v["loc"]):
                matches.append(dict(rid=rid, source=row["source"], loc=v["loc"], field=field,
                                    value=v["value"], kind="parsed_metadata"))
    need(matches, rid + " 在所指 " + field + " 找不到该原句或值，核对原字符/标点和位置")
    need(len(matches) == 1, rid + " 多处匹配，增加第四项精确 loc 或延长原句")
    return matches[0]


def choose(records, lead, picks):
    """Use one primary record; fill only nonconflicting gaps unless explicitly directed."""
    allowed(picks, " ".join(META), "pick")
    result, origins, undecided = {}, {}, {}
    for k in META:
        if k in ("doi", "pmid", "pmcid") and any("invalid_" + k in r["flags"] for r in records.values()):
            result[k] = None
            undecided[k] = "invalid_identifier"
            need(picks.get(k) is None, "不可直接输出异常标识 " + k)
            continue
        if k in picks and picks[k] is None:
            result[k] = None
            undecided[k] = "withheld"
            continue
        if k in picks:
            value = picks[k]
            need(isinstance(value, str), "pick 用 rid、rid:序号 或 null")
            rid, sep, ix = value.partition(":")
            need(rid in records, "pick 越过当前版本 " + rid)
            choices = options(records[rid], k)
            index = int(ix) - 1 if sep else 0
            need(0 <= index < len(choices), "pick 不存在 " + k + "=" + value)
            winner = choices[index]
        else:
            candidates = {rid: r for rid, r in records.items() if not r.get("secondary")}
            candidates = candidates if candidates and not records[lead].get("secondary") else records
            choices = [(rid, option) for rid, r in candidates.items() for option in options(r, k)]
            if not choices:
                result[k] = None
                continue
            if k in ("year", "doi", "pmid", "pmcid", "version", "state") and len({str(x["value"]) for _, x in choices}) > 1:
                result[k] = None
                undecided[k] = [dict(rid=r, **v) for r, v in choices]
                continue
            if k == "id" and k not in records[lead]["v"]:
                result[k] = None
                continue
            rid, winner = next(((r, v) for r, v in choices if r == lead), choices[0])
        result[k] = winner["value"]
        if k == "id" and winner["loc"] == records[rid]["where"].get(k):
            result[k] = records[rid].get("native_id", winner["value"])
        origins[k] = dict(rid=rid, loc=winner["loc"])
    result.update(provenance=origins, unresolved=undecided)
    return result


def routes(index, wid):
    work = index["works"][wid]
    via = []
    for q in index["rounds"]:
        detail = {}
        for rid in work["rows"]:
            hit = q["retrieval"].get(rid)
            if hit:
                detail[rid] = {k: [dict(term=x["term"], field=x["field"], loc=x["loc"],
                                        span=x["span"], quote=x["quote"], caution=x["caution"]) for x in hits]
                               for k, hits in hit["hits"].items()}
        if detail:
            via.append(dict(query=q["query"]["id"], rows=detail))
    return via


def screen(index, obj):
    allowed(obj, "run_id decisions stop limits", "decisions.json")
    need(obj.get("run_id") == index["run_id"], "run_id 不符，用当前 run 的编号重新核对文献")
    need(isinstance(obj.get("decisions"), list), "decisions 需要按最终顺序给出数组")
    need(isinstance(obj.get("stop"), str) and obj["stop"].strip(), "stop 请说明实际停止原因或当前进度")
    need(isinstance(obj.get("limits", []), list) and all(type(s) is str and s.strip() for s in obj.get("limits", [])),
         "limits 用字符串数组")
    order = index["order"]
    pool = set(order)
    selected, screened, done = [], [], {}
    for dec in obj["decisions"]:
        allowed(dec, "id decision why evidence lead pick of note", "decision")
        wid = dec["id"]
        need(wid in index["works"] and wid not in done, "未知或重复 wid " + str(wid))
        work = index["works"][wid]
        decision, why = dec["decision"], dec["why"]
        need(decision in ("include", "exclude", "hold", "duplicate"), "decision 应为 include/exclude/hold/duplicate")
        need(isinstance(why, str) and why.strip(), wid + " 要说明具体理由")
        records = {rid: index["records"][rid] for rid in work["rows"]}
        primary = work.get("best", {}).get("rid", work["rows"][0])
        if records[primary].get("secondary"):
            primary = next((k for k, v in records.items() if not v.get("secondary")), primary)
        lead = dec.get("lead", primary)
        need(lead in records, "lead 需属于 " + wid)
        evidence = [verify_evidence(a, records) for a in dec.get("evidence", [])]
        note = dec.get("note", "")
        need(isinstance(note, str), "note 应是文字")
        item = dict(wid=wid, decision=decision, why=why, lead=lead, sources=[source_of(r) for r in records.values()],
                    evidence=evidence, note=note, queries=work["via"], paths=work.get("via_graph", []),
                    identifiers_checked=work.get("via_lookup", []),
                    flags=work["flags"] + work.get("review_flags", []))
        if decision == "include":
            need(wid in pool, wid + " 尚无实际查询或引用路径，按原要求补检后再选")
            need(any(e["kind"] == "literal" for e in evidence), wid + " 入选需要同版题名、关键词、摘要或正文的逐字证据")
            if set(item["flags"]) & {"same_title", "same_local_id", "shared_key_conflict", "check_notice_or_status", "reference_only"}:
                need(note.strip(), wid + " 需在 note 写明版本/冲突/状态判断及局限")
            facts = choose(records, lead, dec.get("pick", {}))
            item["rank"] = len(selected) + 1
            selected.append(dict(**item, **facts, local_state=index["delta"].get(wid),
                                 match_basis=routes(index, wid),
                                 missing=[k for k in ("title","doi","year","authors","venue") if facts[k] is None],
                                 merged_by=work["links"]))
        elif decision == "duplicate":
            target = dec.get("of")
            need(target in index["works"] and target != wid, "duplicate 要用 of 指向另一个明确代表项")
            item["of"] = target
            need(evidence, wid + " 重复判断需有本条证据")
        elif decision == "exclude":
            need(evidence, wid + " 排除需原始依据，不确定可设 hold")
        if decision != "include":
            need("pick" not in dec, "仅入选记录使用 pick")
        need(decision == "duplicate" or "of" not in dec, "只有 duplicate 可以用 of")
        screened.append(item)
        done[wid] = decision
    for row in screened:
        if row["decision"] == "duplicate":
            need(done.get(row["of"]) in ("include", "hold", "exclude"), "需同时审查所指代表项，不能链式指认")
    queries = []
    previous = []
    for q in index["rounds"]:
        ids = set(q["works"])
        fresh = {k: [w for w in q["added"] if done.get(w, "unreviewed") == k]
                 for k in ("include", "exclude", "duplicate", "hold", "unreviewed")}
        queries.append(dict(**q["query"], by_source=q["by_source"], records=list(q["retrieval"]),
                            works=q["works"], added=q["added"], cumulative=q["cumulative"],
                            new_decisions=fresh, lost_since_previous=[w for w in previous if w not in ids]))
        previous = q["works"]
    remaining = [w for w in order if w not in done]
    coverage = dict(index["summary"], unreviewed=remaining, selected=len(selected),
                    held=[w for w, label in done.items() if label == "hold"],
                    excluded=[w for w, label in done.items() if label == "exclude"],
                    duplicates=[w for w, label in done.items() if label == "duplicate"])
    return dict(case_id=index["case_id"], run_id=index["run_id"], question=index["plan"]["question"],
                selected=selected, screening=screened, queries=queries, coverage=coverage, stop=obj["stop"],
                limits=obj.get("limits", []), sources=index["sources"], graph=index["graph"], lookups=index["lookups"],
                ranking_rule=index["ranking_rule"], delta=index["delta"], collisions=index["collisions"])


def view(index, key, field=None, find=None):
    if key in index["records"]:
        wid = index["records"][key]["wid"]
    else:
        wid = key
    need(wid in index["works"], "无此 w/r 编号 " + key)
    w = index["works"][wid]
    data = {"work": w, "records": [], "local_comparison": index["delta"].get(wid)}
    for rid in w["rows"]:
        r = index["records"][rid]
        item = {k: v for k, v in r.items() if k != "segments"}
        item["excerpts"] = []
        for seg in r["segments"]:
            if field and seg["field"] != field:
                continue
            if find and find not in seg["raw"]:
                continue
            start = max(0, seg["raw"].index(find)-120) if find else 0
            piece = clip(seg["raw"][start:], 1200 if (field or find) else 270)
            item["excerpts"].append(dict(field=seg["field"], loc=seg["loc"], start=start, text=piece))
            if len(item["excerpts"]) >= (8 if (field or find) else 4):
                item["more"] = "按 loc 打开原件或续读 index.json 的 segments"
                break
        data["records"].append(item)
    data["edges"] = [e for e in index["graph"]["edges"] if wid in (e["citing"], e["cited"])]
    data["queries"] = {q["query"]["id"]: {rid: q["retrieval"].get(rid, q["nonhits"].get(rid, "out_of_scope"))
                                          for rid in w["rows"]} for q in index["rounds"]}
    return data
