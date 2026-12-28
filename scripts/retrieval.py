"""Run explicit per-record queries and produce field-grounded, inspectable candidates."""
from collections import Counter, defaultdict
import math
import re
import unicodedata
from identity import cluster, resolver, attach, traverse, compare_prior
from localio import need, allowed
from sources import TEXT, canon, ingest

WEIGHTS = {"title": 3.0, "abstract": 2.0, "keywords": 1.6, "text": 0.65}
SEP = re.compile(r"<(?:/?[A-Za-z][\w:.-]*)(?:\s+[^<>]{0,320})?/?>|[\s\u00ad_\-‐‑‒–—]+")
NEGATION = re.compile(r"(?i)\b(?:no|not|without|unrelated|failed to|lack of|excluding|except)\b|未见|无关|不包括|不涉及|排除|未能|未发现")


def normalize(s):
    """Track each normalized character back to its unmodified Unicode source span."""
    chars, offsets = [], []
    i = 0
    while i < len(s):
        match = SEP.match(s, i)
        if match:
            if chars and chars[-1] != " ":
                chars.append(" ")
                offsets.append(i)
            i = match.end()
        else:
            piece = unicodedata.normalize("NFKC", s[i]).casefold()
            chars.extend(piece)
            offsets.extend([i] * len(piece))
            i += 1
    offsets.append(len(s))
    return "".join(chars), offsets


def boundary(c):
    return c.isalnum() and not ("\u3400" <= c <= "\u9fff" or "\u3040" <= c <= "\u30ff")


def find(block, norm, pos, term, key):
    # Prefer a non-negated occurrence, while retaining the warning on a sole negative mention.
    first = None
    cursor = 0
    while True:
        i = norm.find(key, cursor)
        if i < 0:
            return first
        j = i + len(key)
        cursor = i + 1
        if (i and boundary(norm[i-1]) and boundary(key[0])) or (
                j < len(norm) and boundary(norm[j]) and boundary(key[-1])):
            continue
        start, end = pos[i], pos[j-1] + 1
        raw = block["raw"]
        nearby = raw[max(0, start-45):min(len(raw), end+30)]
        hit = dict(term=term, field=block["field"], loc=block["loc"], span=[start, end],
                   quote=raw[start:end], context=raw[max(0, start-52):end+70],
                   caution=bool(NEGATION.search(nearby)))
        if "source" in block:
            hit["text_source"] = block["source"]
        if not hit["caution"]:
            return hit
        if first is None:
            first = hit


def strings(a, name, nonempty=False):
    need(isinstance(a, list) and (not nonempty or a) and all(
        type(t) is str and t.strip() for t in a) and len(set(a)) == len(a),
        name + " 需要无空白、无重复的字符串数组")


def make_queries(plan, databases):
    groups = plan.get("groups", {})
    need(isinstance(groups, dict) and all(g.strip() and g != "_exclude" for g in groups), "groups 为概念到词表的映射")
    must = plan.get("must", list(groups))
    strings(must, "must", bool(groups))
    need(set(must) <= set(groups), "must 出现未定义概念")
    for g, terms in groups.items():
        strings(terms, g, True)
    exclude = plan.get("exclude", [])
    strings(exclude, "exclude")
    years = plan.get("years")
    need(years is None or (isinstance(years, list) and len(years) == 2 and
         all(type(y) is int for y in years) and years[0] <= years[1]), "years 用 [起年,止年]")
    fields = plan.get("fields", list(TEXT[:3]))
    rounds = plan.get("rounds")
    if rounds is None:
        rounds = []
        if groups:
            rounds.append(dict(id="literal", why="仅各组首词，检查直接覆盖", terms={k: v[:1] for k, v in groups.items()}))
            if any(len(v) > 1 for v in groups.values()):
                rounds.append(dict(id="expanded", why="纳入显式同义词与缩写，逐项检查新增"))
            if len(must) >= 2:
                rounds.append(dict(id="near", why="少一组也暂留，查漏或识别相邻研究", all=[],
                                   any=must, min_any=len(must)-1))
    need(isinstance(rounds, list) and (rounds or not groups), "有概念时 rounds 不可为空")
    queries = []
    for q in rounds:
        allowed(q, "id why all any min_any none terms fields dbs", "round")
        need(all(isinstance(q.get(k), str) and q[k].strip() for k in ("id", "why")), "每轮需 id 与 why")
        need(q["id"] not in [x["id"] for x in queries], "重复轮号")
        terms = {**groups, **q.get("terms", {})}
        need(set(terms) == set(groups), "round.terms 只能改本轮已定义的词组")
        for k, v in terms.items():
            strings(v, k, True)
        q = dict(q, terms=terms)
        for k, default in (("all", must), ("any", []), ("none", []), ("fields", fields), ("dbs", databases)):
            q.setdefault(k, default)
            strings(q[k], k, k == "fields")
            options = TEXT if k == "fields" else databases if k == "dbs" else groups
            need(set(q[k]) <= set(options), "未知或范围外的 " + k + " " + str(set(q[k]) - set(options)))
        q.setdefault("min_any", int(bool(q["any"])))
        need(type(q["min_any"]) is int and 0 <= q["min_any"] <= len(q["any"]) and
             (q["all"] or q["min_any"]), "至少一个正向条件，核对 all / min_any")
        need(not (set(q["none"]) & (set(q["all"]) | set(q["any"]))), "正负条件重叠")
        queries.append(q)
    return queries, must


def hits_per_row(r, vocabulary, fields):
    hits = {}
    for segment in r["segments"]:
        field = segment["field"]
        if field not in fields:
            continue
        s, pos = normalize(segment["raw"])
        for term, key in vocabulary.items():
            if key not in s:
                continue
            old = hits.get((term, field))
            if old and not old["caution"]:
                continue
            h = find(segment, s, pos, term, key)
            if h and (old is None or not h["caution"]):
                hits[(term, field)] = h
    return hits


def screen(r, must, hits, excludes, years):
    flags = []
    if years:
        opts = [i["value"] for i in r["alternatives"].get("year", [])] or [r["v"].get("year")]
        if opts == [None]:
            flags.append("year_unknown")
        elif not any(years[0] <= y <= years[1] for y in opts):
            flags.append("outside_years")
        elif not all(years[0] <= y <= years[1] for y in opts):
            flags.append("year_scope_conflict")
    if not r["v"].get("title"):
        flags.append("title_missing")
    if not any(t["field"] == "abstract" for t in r["segments"]):
        flags.append("abstract_missing")
    if excludes:
        flags.append("possible_exclusion")
    if any(g in hits and all(x["caution"] for x in hits[g]) for g in must):
        flags.append("check_negation")
    if any(g in hits and all(x["field"] == "text" for x in hits[g]) for g in must):
        flags.append("check_body_context")
    return flags


def query_rows(q, records, matches, must, plan, sources, seen):
    retrieved, tested, counts = {}, {}, {}
    for s in sources:
        if s["role"] in ("records", "references") and s["db"] in q["dbs"]:
            counts[s["sid"]] = dict(status=s["status"], tested=0, hits=0)
    for r in records:
        if r["db"] not in q["dbs"]:
            continue
        sid, rid = r["source"], r["rid"]
        counts[sid]["tested"] += 1
        available = matches[rid]
        hits = {}
        for g, terms in q["terms"].items():
            found = [available[(t, f)] for f in q["fields"] for t in terms if (t, f) in available]
            if found:
                hits[g] = found
        missing = [g for g in q["all"] if g not in hits]
        negative = [g for g in q["none"] if g in hits]
        enough = len(set(q["any"]) & hits.keys()) >= q["min_any"]
        passed = not missing and not negative and enough
        if not passed:
            tested[rid] = dict(missing=missing, none_hit=negative, any_short=not enough, matched=list(hits))
            continue
        counts[sid]["hits"] += 1
        excluded = [available[(t, f)] for f in q["fields"] for t in plan.get("exclude", []) if (t, f) in available]
        retrieved[rid] = dict(wid=r["wid"], hits=hits, excluded=excluded,
                              missing=[g for g in must if g not in hits],
                              flags=screen(r, set(must + q["all"] + q["any"]), hits, excluded, plan.get("years")))
    ids = list(dict.fromkeys(h["wid"] for h in retrieved.values()))
    added = [w for w in ids if w not in seen]
    seen.update(ids)
    return dict(query=q, by_source=counts, retrieval=retrieved, nonhits=tested, works=ids, added=added,
                cumulative=len(seen))


def rank(works, by_id, queries, must, graph, plan):
    # Score one actual row in one actual query. Multiple providers never add votes.
    freq = defaultdict(set)
    routes = defaultdict(list)
    for i, q in enumerate(queries):
        for rid, h in q["retrieval"].items():
            for group in h["hits"]:
                freq[group].add(h["wid"])
            routes[h["wid"]].append((i, rid, h))
    idf = {k: round(1 + math.log((len(works)+1)/(len(v)+1)), 5) for k, v in freq.items()}
    pool = []
    for w, work in works.items():
        choices = []
        for i, rid, hit in routes[w]:
            pieces = {g: round(max(WEIGHTS[t["field"]] * (0.55 if t["caution"] else 1)
                                   for t in evidence) * idf[g] * (1 if g in must else 0.35), 4)
                      for g, evidence in hit["hits"].items()}
            # Reward distinct necessary concepts appearing together in an abstract.
            # Repeated mentions or multiple source records cannot inflate this bonus.
            support = defaultdict(set)
            for g in must:
                for h in hit["hits"].get(g, []):
                    if h["field"] == "abstract" and not h["caution"]:
                        support[h["loc"]].add(g)
            shared = max(support, key=lambda loc: len(support[loc]), default=None)
            corroboration = (round(1.3 * sum(idf[g] for g in must if g in support[shared]) / len(must), 4)
                             if shared and len(support[shared]) >= 2 else 0.0)
            score = round(sum(pieces.values()) + corroboration, 4)
            blockers = {"outside_years", "possible_exclusion", "check_negation", "title_missing"}
            order = (int(bool(blockers.intersection(hit["flags"]))), len(hit["missing"]),
                     -score, -len(support.get(shared, ())), i, int(rid[1:]))
            hit.update(contributions=pieces, score=score, abstract_bonus=corroboration,
                       abstract_loc=shared if corroboration else None)
            choices.append((order, i, rid, hit))
        work["via"] = list(dict.fromkeys(queries[i]["query"]["id"] for i, _, _ in routes[w]))
        if w in graph["paths"]:
            work["via_graph"] = graph["paths"][w]
        if choices:
            key, i, rid, hit = min(choices, key=lambda v: v[0])
            work["best"] = dict(query=queries[i]["query"]["id"], rid=rid, score=hit["score"],
                                missing=hit["missing"], flags=hit["flags"])
            work["review_flags"] = list(dict.fromkeys(f for _, _, h in routes[w] for f in h["flags"]))
            pool.append((key, w))
        elif "via_graph" in work:
            rid = work["rows"][0]
            work["best"] = dict(query=None, rid=rid, score=None, missing=None, flags=["graph_only"])
            work["review_flags"] = ["graph_only"] + screen(by_id[rid], [], {}, [], plan.get("years"))
            pool.append(((2, 0, 0, 0, 0, int(rid[1:])), w))
    ordered = [w for _, w in sorted(pool)]
    return ordered, dict(weights=WEIGHTS, idf=idf, must=must, optional_factor=0.35,
                         caution_factor=0.55, shared_abstract_factor=1.3, scope_years=plan.get("years"))


def proposals(records, pool, plan):
    """Co-occurrence clues with real locations only. No automatic synonym assertion."""
    existing = {canon(t) for terms in plan.get("groups", {}).values() for t in terms}
    bucket = defaultdict(dict)
    pool = set(pool)
    for r in records:
        if r["wid"] not in pool:
            continue
        for seg in r["segments"]:
            text = seg["raw"]
            if seg["field"] == "keywords":
                parts = [t.strip() for t in re.split(r"[;；|、\n]", text)]
            elif seg["field"] in ("title", "abstract"):
                parts = re.findall(r"[(（]([A-Z][A-Za-z0-9-]{1,11})[)）]", text)
            else:
                continue
            for part in parts:
                key = canon(part)
                if not key or key in existing or not 1 < len(part) <= 80 or r["wid"] in bucket[key]:
                    continue
                offset = text.find(part)
                bucket[key][r["wid"]] = dict(term=part, rid=r["rid"], loc=seg["loc"],
                                             context=text[max(0, offset-60):offset+len(part)+36])
    return [dict(distinct=len(samples), samples=list(samples.values())[:3])
            for _, samples in sorted(bucket.items(), key=lambda x: (-len(x[1]), x[0]))[:40]]


def execute(root, plan):
    allowed(plan, "question sources groups must years exclude fields rounds seeds depth direction trust_ids lookup", "plan")
    need(isinstance(plan.get("question"), str) and plan["question"].strip(), "question 需写明真实检索目标")
    need(type(plan.get("trust_ids", False)) is bool, "trust_ids 用布尔值")
    sources, records, prior, edges, bodies = ingest(root, plan["sources"])
    by_id = {r["rid"]: r for r in records}
    works, collisions = cluster(records, plan.get("trust_ids", False))
    resolve = resolver(records)
    attach(bodies, records, resolve)
    graph = traverse(edges, plan, resolve, records)
    delta = compare_prior(works, by_id, prior, sources)
    dbs = list(dict.fromkeys(s["db"] for s in sources if s["role"] in ("records", "references")))
    queries, must = make_queries(plan, dbs)
    all_terms = list(dict.fromkeys(t for q in queries for terms in q["terms"].values() for t in terms))
    vocab = {t: normalize(t)[0].strip() for t in all_terms + plan.get("exclude", [])}
    need(all(vocab.values()), "检索词规范化后为空")
    fields = {f for q in queries for f in q["fields"]}
    matches = {r["rid"]: hits_per_row(r, vocab, fields) for r in records}
    seen = set()
    rounds = [query_rows(q, records, matches, must, plan, sources, seen) for q in queries]
    order, rule = rank(works, by_id, rounds, must, graph, plan)
    wanted = plan.get("lookup", [])
    need(type(wanted) is list, "lookup 用明确标识的数组")
    lookups = []
    graph_only = len(order) - len(seen)
    for needle in wanted:
        wid, status = resolve(needle)
        lookups.append(dict(input=needle, status=status, wid=wid))
        if wid:
            work = works[wid]
            work.setdefault("via_lookup", []).append(needle)
            if wid not in order:
                rid = work["rows"][0]
                work["best"] = dict(query=None, rid=rid, score=None, missing=None, flags=["lookup_only"])
                work["review_flags"] = ["lookup_only"] + screen(by_id[rid], [], {}, [], plan.get("years"))
                order.append(wid)
    retrieved = set(order)
    review = {"input_rows": len(records), "clusters": len(works), "lexical": len(seen),
              "graph_only": graph_only, "lookup_only": len(order) - graph_only - len(seen), "candidates": len(order),
              "unresolved_lookup": [e["input"] for e in lookups if not e["wid"]],
              "not_retrieved": [w for w in works if w not in retrieved],
              "sources_with_issues": [s["sid"] for s in sources if s["issues"]],
              "unresolved_seeds": [s["input"] for s in graph["seeds"] if not s["wid"]],
              "edge_counts": dict(Counter(e["status"] for e in graph["edges"]))}
    review["retrieval"] = ("no_records" if not records else "inventory_only" if not queries and not plan.get("seeds") and not wanted
                           else "candidates" if order else "no_hits_in_scope")
    for r in prior:
        r.pop("segments", None)
    return dict(plan=plan, summary=review, sources=sources, records=by_id, works=works, collisions=collisions,
                order=order, rounds=rounds, ranking_rule=rule, graph=graph, lookups=lookups, prior=prior, delta=delta,
                term_clues=proposals(records, order, plan))
