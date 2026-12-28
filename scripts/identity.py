"""Resolve records conservatively, then follow only retained, directed edges."""
from collections import defaultdict, deque
import re
from localio import need
from sources import canon, doi, string

STRONG = ("doi", "pmid", "pmcid")


def identifiers(r, trust=False):
    fields = STRONG + (("id",) if trust else ())
    return {(k, r["v"][k]) for k in fields if k in r["v"] and "invalid_" + k not in r["flags"]
            and "multiple_" + k not in r["flags"]}


def stage(v):
    s = canon(v.get("type", "") + " " + v.get("version", ""))
    if re.search(r"pre ?print|posted content|预印", s):
        return "preprint"
    if re.search(r"corrigendum|erratum|correction|retraction|勘误|撤稿", s):
        return "notice"
    if re.search(r"journal article|version of record|\bpublished\b|正式", s):
        return "published"
    if re.search(r"proceedings|conference|会议", s):
        return "conference"
    return ""


def titlekey(v):
    return canon(v.get("title", ""))


def conflict(rows):
    problem = []
    for field in STRONG + ("version",):
        values = {r["v"].get(field) for r in rows} - {None, ""}
        if len(values) > 1 or any("multiple_" + field in r["flags"] or
                                "invalid_" + field in r["flags"] for r in rows):
            problem.append(field)
    if len({stage(r["v"]) for r in rows} - {""}) > 1:
        problem.append("stage")
    if len({titlekey(r["v"]) for r in rows} - {""}) > 1 or any("multiple_title" in r["flags"] for r in rows):
        problem.append("title")
    return problem


def cluster(records, trust):
    # A bridge with one DOI and one PMID must not fuse incompatible versions.
    owner = {r["rid"]: r["rid"] for r in records}
    blocks = {r["rid"]: [r] for r in records}
    idx = defaultdict(list)
    collisions = []
    for r in records:
        for k in sorted(identifiers(r, trust)):
            idx[k].append(r["rid"])
    for key, rids in sorted(idx.items(), key=lambda t: (t[0][0] == "id", t[0])):
        roots = list(dict.fromkeys(owner[r] for r in rids))
        if len(roots) < 2:
            continue
        pool = [r for root in roots for r in blocks[root]]
        problems = conflict(pool)
        if problems:
            collisions.append(dict(link=list(key), rows=rids, fields=problems))
            for r in pool:
                r["flags"].append("shared_key_conflict")
            continue
        for old in roots[1:]:
            for r in blocks.pop(old):
                owner[r["rid"]] = roots[0]
                blocks[roots[0]].append(r)
    works, titles, ids = {}, defaultdict(set), defaultdict(set)
    for _, group in blocks.items():
        group.sort(key=lambda r: int(r["rid"][1:]))
        w = "w" + group[0]["rid"][1:]
        info = dict(wid=w, rows=[r["rid"] for r in group], flags=[], links=[], variants={})
        for r in group:
            r["wid"] = w
            if titlekey(r["v"]):
                titles[titlekey(r["v"])].add(w)
            if r["v"].get("id"):
                ids[r["v"]["id"]].add(w)
            info["flags"].extend(r["flags"])
            for key, val in r["v"].items():
                info["variants"].setdefault(key, []).append(
                    dict(rid=r["rid"], value=val, loc=r["where"][key]))
        if all(r.get("secondary") for r in group):
            info["flags"].append("reference_only")
        common = defaultdict(list)
        for r in group:
            for key in sorted(identifiers(r, trust)):
                common[key].append(r["rid"])
        info["links"] = [dict(by=k, value=v, rows=rr) for (k, v), rr in common.items() if len(rr) > 1]
        for k in ("year", "authors", "venue", "type", "state"):
            if len({x["value"] for x in info["variants"].get(k, [])}) > 1:
                info["flags"].append("compare_" + k)
        if any(re.search(r"(?i)\bretract(?:ed|ion)?\b|withdrawn|erratum|correction|concern|撤稿|更正",
                         " ".join(str(r["v"].get(k, "")) for k in ("title", "state", "type"))) or
               re.search(r"(?i)retracted=true", r["v"].get("state", "")) for r in group):
            info["flags"].append("check_notice_or_status")
        info["missing"] = [k for k in ("title", "doi", "year", "authors", "venue") if k not in info["variants"]]
        info["flags"] = list(dict.fromkeys(info["flags"]))
        works[w] = info
    for key, table in (("same_title", titles), ("same_local_id", ids)):
        for value, group in table.items():
            if len(group) > 1:
                for w in group:
                    works[w][key] = sorted(group - {w})
                    works[w]["flags"].append(key)
    return works, collisions


def resolver(rows):
    lookup = defaultdict(set)
    for r in rows:
        w = r["wid"]
        lookup["@" + r["rid"]].add(w)
        lookup["@" + w].add(w)
        for key, v in identifiers(r, True):
            lookup[key + ":" + v].add(w)
            if key == "id":
                lookup[v].add(w)

    def resolve(value):
        tokens = []
        if isinstance(value, dict):
            for field in ("doi", "DOI", "pmid", "pmcid", "id", "doc_id", "paper_id", "document_id", "record_id", "work_id"):
                v = string(value.get(field))
                if v:
                    k = field.lower() if field.lower() in STRONG else "id"
                    if k == "doi":
                        v = doi(v) or v
                    tokens.append(k + ":" + v)
        else:
            s = string(value)
            if doi(s):
                tokens.append("doi:" + doi(s))
            elif re.match(r"(?i)^(?:pmid|pmcid):", s):
                k, v = s.split(":", 1)
                tokens.append(k.lower() + ":" + v.strip().upper())
            elif s:
                tokens.append(s)
        sets = [lookup[t] for t in tokens if lookup[t]]
        if not sets:
            return None, "unresolved"
        common = set.intersection(*sets)
        if len(common) != 1:
            return None, "ambiguous" if common else "contradictory_ids"
        if any(t.startswith(STRONG_PREFIX) and not lookup[t] for t in tokens):
            return None, "unverified_identifier"
        return next(iter(common)), "resolved"
    return resolve


STRONG_PREFIX = tuple(k + ":" for k in STRONG)


def attach(bodies, records, resolve):
    for info, key, chunks in bodies:
        w, result = resolve(key)
        candidates = [r for r in records if w and r["wid"] == w]
        if isinstance(key, str) and re.fullmatch(r"@r\d+", key):
            candidates = [r for r in candidates if "@" + r["rid"] == key]
        elif type(key) in (int, str) and not doi(key) and not re.match(r"(?i)^(?:pmid|pmcid):", str(key)):
            original = str(key).removeprefix("id:")
            by_id = [r for r in candidates if r["v"].get("id") == original]
            if by_id:
                candidates = by_id
        if len(candidates) != 1:
            info["issues"].append("正文归属不唯一或未知 " + result + "，用 of=@r序号 对准单条题录")
            info["status"] = "unavailable"
            continue
        hit = candidates[0]
        info["bound_to"] = hit["rid"]
        for chunk in chunks:
            chunk["source"] = info["sid"]
        hit["segments"].extend(chunks)


def traverse(edges, plan, resolve, records):
    seeds = plan.get("seeds", [])
    direction, depth = plan.get("direction", "both"), plan.get("depth", 1)
    need(direction in ("both", "backward", "forward") and type(depth) is int and 0 <= depth <= 8,
         "direction 取 backward/forward/both，depth 为 0–8")
    need(isinstance(seeds, list), "seeds 用数组")
    adj = defaultdict(list)
    reference_rows = defaultdict(set)
    for r in records:
        if r.get("secondary"):
            reference_rows[r["loc"]].add(r["wid"])
    log, starts, paths = [], [], defaultdict(list)
    for i, e in enumerate(edges, 1):
        a, sa = resolve("@" + e["origin"] if e.get("embedded") else e["origin"])
        b, sb = resolve(e["target"])
        cited_rows = reference_rows.get(e["loc"], set())
        if e.get("embedded") and len(cited_rows) == 1 and sb == "unresolved":
            b, sb = next(iter(cited_rows)), "retained_reference_row"
        elif e.get("embedded") and b and cited_rows and b not in cited_rows:
            b, sb = None, "reference_row_conflict"
        kind = canon(string(e["relation"]))
        ok = kind in ("reference", "references", "cites", "citing", "citation", "引用", "参考文献", "cites work", "reference to")
        label = "unconfirmed_relation" if not ok else "self" if a and a == b else (
            "resolved" if a and b else "open")
        entry = dict(eid=f"e{i}", loc=e["loc"], source=e["source"], relation=e["relation"],
                     origin=e["origin"], target=e["target"], citing=a, cited=b,
                     origin_status=sa, target_status=sb, status=label)
        log.append(entry)
        if label == "resolved":
            if direction != "forward":
                adj[a].append((b, entry["eid"], "backward"))
            if direction != "backward":
                adj[b].append((a, entry["eid"], "forward"))
    for seed in seeds:
        root, status = resolve(seed)
        starts.append(dict(input=seed, wid=root, status=status))
        if not root:
            continue
        seen, queue = {root}, deque([(root, [])])
        while queue:
            w, path = queue.popleft()
            if len(path) >= depth:
                continue
            for other, eid, way in adj[w]:
                if other not in seen:
                    seen.add(other)
                    steps = path + [dict(eid=eid, direction=way, to=other)]
                    paths[other].append(dict(seed=seed, root=root, steps=steps))
                    queue.append((other, steps))
    return dict(seeds=starts, direction=direction, depth=depth, edges=log, paths=dict(paths))


def compare_prior(works, by_id, prior, sources):
    states = [s for s in sources if s["role"] == "prior"]
    if not states:
        return {}
    complete = all(s["status"] in ("ok", "empty") for s in states)
    index, titles = defaultdict(set), defaultdict(set)
    for i, p in enumerate(prior):
        for key in identifiers(p, True):
            index[key].add(i)
        if titlekey(p["v"]):
            titles[titlekey(p["v"])].add(i)
    diff = {}
    for w, work in works.items():
        rows = [by_id[r] for r in work["rows"]]
        keys = set().union(*(identifiers(r, True) for r in rows))
        exact = set().union(*(index[k] for k in keys))
        similar = set().union(*(titles[titlekey(r["v"])] for r in rows)) - exact
        matches = []
        for i in sorted(exact | similar):
            p = prior[i]
            common = sorted(keys & identifiers(p, True))
            changes = {}
            additions, missing = {}, []
            for field in ("title", "authors", "venue", "year", "version", "type", "doi", "pmid", "pmcid"):
                values = [t["value"] for t in work["variants"].get(field, [])]
                for r in rows:
                    values.extend(t["value"] for t in r["alternatives"].get(field, []))
                before = p["v"].get(field)
                if before is None and values:
                    additions[field] = list(dict.fromkeys(values))
                elif before is not None and not values:
                    missing.append(field)
                elif before is not None and values and any(x != before for x in values):
                    changes[field] = dict(before=before, observed=list(dict.fromkeys(values)), also_agrees=before in values)
            matches.append(dict(prior=p["rid"], loc=p["loc"], common=common, differences=changes,
                                observed_only=additions, prior_only=missing, state_loc=p["where"].get("state"),
                                conflict=conflict(rows + [p]) if common else [], state=p["v"].get("state")))
        if len(exact) > 1 or any(m["conflict"] for m in matches) or set(work["flags"]) & {
              "shared_key_conflict", "same_local_id", "multiple_doi", "multiple_pmid", "multiple_pmcid"}:
            state = "identity_conflict"
        elif exact:
            state = "metadata_difference" if any(m["common"] and m["differences"] for m in matches) else "matched"
        elif similar:
            state = "title_only_review"
        else:
            current_names = {k for k, _ in keys}
            comparable = all(current_names & {k for k, _ in identifiers(p, True)} for p in prior)
            state = ("absent_in_supplied_list" if complete and keys and comparable
                     and not any(x in work["flags"] for x in ("invalid_pmid", "invalid_pmcid", "invalid_doi")) else "unknown")
        diff[w] = dict(status=state, prior_parse_complete=complete, matches=matches)
    return diff
