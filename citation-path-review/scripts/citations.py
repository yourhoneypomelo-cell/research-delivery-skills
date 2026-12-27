#!/usr/bin/env python3
"""Inspect a supplied citation snapshot. No external requests or relevance judgements."""
import argparse
from collections import defaultdict, deque
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
from urllib.parse import unquote, urlsplit


FORMAT = "citation-review/1"
STRONG = ("doi:", "pmid:", "pmcid:")
LOCAL = ("id", "doc_id", "document_id", "node_id", "paper_id", "record_id", "work_id", "uid")
OUT = ("reference", "references", "reference_ids", "reference_dois", "references_doi",
       "referenced_works", "cites", "backward_references")
IN = ("cited_by", "citedBy", "cited_by_ids", "citing_works", "forward_citations")
NODES = ("nodes", "papers", "documents", "records", "works", "items", "articles")
EDGES = ("edges", "links", "citation_edges", "reference_edges", "retained_edges")
WRAPPERS = ("graph", "reference_graph", "retained_graph", "citation_graph", "message",
            "resultList", "result", "crossref", "europepmc", "response", "data", "body")
EVIDENCE = ("source", "source_file", "source_url", "url", "URL", "locator", "evidence",
            "context", "provenance", "query", "retrieved_at", "status", "relation", "direction")


def seq(v):
    return v if isinstance(v, list) else [v]


def loc(p, key):
    return p + "/" + str(key).replace("~", "~0").replace("/", "~1")


def entries(v, p):
    if isinstance(v, list):
        for i, item in enumerate(v):
            yield item, loc(p, i)
    elif v is not None:
        yield v, p


def value(v):
    return str(v).strip() if type(v) in (int, str) else ""


def normalize(v, kind=""):
    s = value(v)
    if kind and re.match(r"(?i)^(doi|pmid|pmcid)\s*:", s) and s.split(":")[0].strip().lower() != kind:
        return ""
    if re.match(r"(?i)^doi\s*:\s*https?://", s):
        s = re.sub(r"(?i)^doi\s*:\s*", "", s)
    if re.match(r"(?i)^https?://(?:dx\.|www\.)?doi\.org/", s):
        s = "doi:" + unquote(urlsplit(s).path[1:])
    pm = re.fullmatch(r"(?i)https?://(?:pubmed\.ncbi\.nlm\.nih\.gov/|"
                      r"(?:www\.)?ncbi\.nlm\.nih\.gov/pubmed/)([0-9]+)/?", s)
    if pm:
        s = "pmid:" + pm[1]
    if kind == "doi" or re.match(r"(?i)^(doi\s*:|10\.\d+/)", s):
        s = re.sub(r"(?i)^doi\s*:\s*", "", s)
        return "doi:" + s.lower() if re.fullmatch(r"10\.[0-9]{4,9}/\S+", s) else ""
    if kind == "pmid" or re.match(r"(?i)^pmid[\s:]", s):
        s = re.sub(r"(?i)^pmid[\s:]+", "", s).lstrip("0")
        return "pmid:" + s if re.fullmatch(r"[0-9]+", s) else ""
    if kind == "pmcid" or re.match(r"(?i)^(pmcid[\s:]|PMC[0-9]+$)", s):
        s = re.sub(r"(?i)^(?:pmcid[\s:]+)?(?:PMC)?", "", s).lstrip("0")
        return "pmcid:PMC" + s if re.fullmatch(r"[0-9]+", s) else ""
    return s


def metadata(r):
    """Use only fields present on the record. Keep conflicting observations separately."""
    def first(*keys):
        for k in keys:
            for v in seq(r.get(k)):
                if value(v):
                    return value(v)
        return ""

    year = first("year", "pubYear", "publication_year", "firstPublicationDate")[:4]
    for k in ("published", "issued", "published-print", "published-online"):
        date = r.get(k)
        if not year and isinstance(date, dict):
            for parts in seq(date.get("date-parts")):
                if isinstance(parts, list) and parts:
                    year = value(parts[0])
                    break
    authors = []
    for a in seq(r.get("authors") or r.get("author") or r.get("authorString")):
        if isinstance(a, dict):
            a = a.get("name") or " ".join(value(a.get(k)) for k in ("given", "family"))
        if value(a):
            authors.append(value(a))
    m = {"title": first("title", "article-title", "articleTitle"), "year": year,
         "authors": authors, "venue": first("container-title", "journalTitle", "journal-title",
                                             "journal", "venue"), "volume": first("volume"),
         "pages": first("page", "pages", "pageInfo", "first-page"), "issue": first("issue"),
         "type": first("type", "publication_type", "pubType")}
    return {k: v for k, v in m.items() if v}


def evidence(r, p):
    return {"at": p, **{k: r[k] for k in EVIDENCE if k in r and r[k] is not None}}


def keytext(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s).casefold() if c.isalnum())


def namespace_conflict(aliases):
    return any(sum(a.startswith(k) for a in aliases) > 1 for k in STRONG)


def name_key(a):
    return next((i for i, k in enumerate(STRONG) if a.startswith(k)), len(STRONG)), a


class Snapshot:
    def __init__(self, args):
        self.args = args
        self.records, self.raw_edges, self.issues, self.inputs = [], [], [], []
        self.aliases, self.nodes, self.edges = {}, {}, {}
        self.out, self.inc = defaultdict(dict), defaultdict(dict)
        self.blocked = set()
        self.take_edges = True

    def warn(self, reason, at, **data):
        self.issues.append(dict(reason=reason, at=at, **data))

    def record(self, r, p, local="", inline=False):
        if not isinstance(r, dict):
            r = {"id": r}
        aliases = set()

        def add(v, kind=""):
            for raw in seq(v):
                if raw is None or raw == "":
                    continue
                a = normalize(raw, kind)
                if a:
                    aliases.add(a)
                else:
                    self.warn("invalid_identifier", p, field=kind or "id", raw=raw)

        if local:
            add(local)
        source = value(r.get("source")).upper()
        for k in LOCAL:
            if k == "id" and source in ("MED", "PMC") and value(r.get(k)):
                add(r[k], "pmid" if source == "MED" else "pmcid")
            else:
                add(r.get(k))
        add(r.get("aliases"))
        for ids in (r, r.get("ids"), r.get("identifiers")):
            if isinstance(ids, dict):
                for k in ("doi", "DOI", "pmid", "PMID", "pmcid", "PMCID"):
                    add(ids.get(k), k.lower())
        if not aliases:
            self.warn("unresolved_record", p, hint=metadata(r) or value(r.get("unstructured"))[:300])
            return set()
        if namespace_conflict(aliases):
            self.warn("conflicting_row", p, identifiers=sorted(aliases))
            self.blocked.update(a for a in aliases if not a.startswith(STRONG))
            return set()
        m = metadata(r)
        flags = {k: r[k] for k in ("status", "retracted", "isRetracted", "is_retracted", "correction",
                 "update-to", "update-policy", "relation", "version", "pubTypeList", "version_of",
                 "isCorrected", "hasCorrection", "isRetraction", "retraction") if k in r}
        self.records.append((aliases, {"at": p, "identifiers": sorted(aliases, key=name_key),
                                       "metadata": m, "signals": flags,
                                       "origin": evidence(r, p), "inline": inline}))
        if inline or not self.take_edges:
            return aliases
        for k in OUT + IN:
            if k in r:
                self.neighbors(aliases, r[k], loc(p, k), k in IN)
        for k, sub in (("citationList", "citation"), ("referenceList", "reference")):
            if isinstance(r.get(k), dict) and sub in r[k]:
                self.neighbors(aliases, r[k][sub], loc(loc(p, k), sub), k == "citationList")
        if isinstance(r.get("citations"), list) and r["citations"]:
            self.warn("ambiguous_citations_field", loc(p, "citations"))
        return aliases

    def endpoint(self, x, p):
        if isinstance(x, dict):
            return self.record(x, p, inline=True)
        a = normalize(x)
        if not a:
            self.warn("unresolved_endpoint", p, raw=x)
            return set()
        return {a}

    def neighbors(self, node, values, p, reverse):
        if type(values) in (int, float, bool) or (isinstance(values, str) and values.strip().isdigit()):
            self.warn("possible_count_not_list", p, raw=values)
            return
        for x, q in entries(values, p):
            if isinstance(x, dict) and self.excluded(x, q):
                continue
            other = self.endpoint(x, q)
            pair = (other, node) if reverse else (node, other)
            proof = evidence(x if isinstance(x, dict) else {}, q)
            proof["basis"] = "cited_by" if reverse else "references"
            if other:
                self.raw_edges.append((*pair, proof))

    def excluded(self, r, p):
        status = value(r.get("status")).lower()
        if status in ("rejected", "unverified", "removed", "excluded", "inferred", "pending", "error",
                      "not_retained", "unsupported", "ambiguous", "uncertain", "not_verified") or any(
                r.get(k) is False or value(r.get(k)).lower() in ("false", "0", "no", "n")
                for k in ("retained", "accepted", "verified", "supported")):
            self.warn("excluded_edge", p, status=status)
            return True
        return False

    def edge(self, r, p):
        if not self.take_edges:
            return
        if not isinstance(r, dict):
            self.warn("unsupported_edge", p)
            return
        if self.excluded(r, p):
            return
        pairs = []
        for left, right in (("citing", "cited"), ("source", "target"), ("from", "to")):
            pairs = [(left + s, right + s) for s in ("", "_id", "_doc_id", "_paper_id", "_work_id",
                      "_document_id", "_record_id", "_doi", "_pmid", "_pmcid")
                     if left + s in r and right + s in r]
            if pairs:
                break
        if not pairs:
            self.warn("missing_edge_ends", p)
            return
        hints = []
        for k in ("direction", "relation", "relation_type", "type", "edge_type"):
            if not value(r.get(k)):
                continue
            label = re.sub(r"[\s-]+", "_", value(r[k]).lower())
            if label in ("cites", "cite", "citing_to_cited", "source_cites_target", "references",
                         "citing_>cited", "citing→cited"):
                hints.append("citing-to-cited")
            elif label in ("cited_by", "is_cited_by", "cited_to_citing", "target_cites_source",
                           "cited_>citing", "cited→citing"):
                hints.append("cited-to-citing")
            elif label not in ("citation", "reference", "citation_edge", "direct_citation"):
                self.warn("unsupported_relation", p, field=k, label=r[k])
                return
        if left == "citing":
            hints.append("citing-to-cited")
        if len(set(hints)) > 1:
            self.warn("conflicting_direction", p)
            return
        mode = hints[0] if hints else self.args.direction
        if not mode:
            self.warn("direction_unknown", p)
            return
        proof = evidence(r, p)
        proof["basis"] = mode if hints else self.args.direction_evidence
        def end(side):
            keys = [pair[side] for pair in pairs]
            if len(keys) == 1:
                k = keys[0]
                kind = k.rsplit("_", 1)[-1]
                item = {kind: r[k]} if kind in ("doi", "pmid", "pmcid") else r[k]
                return self.endpoint(item, loc(p, k))
            row = {"aliases": []}
            for k in keys:
                suffix = k.rsplit("_", 1)[-1]
                if isinstance(r[k], (list, dict)):
                    self.warn("multiple_endpoint_forms", p, fields=keys)
                    return set()
                if suffix in ("doi", "pmid", "pmcid"):
                    row[suffix] = r[k]
                else:
                    row["aliases"].append(r[k])
            return self.record(row, p, inline=True)

        u, v = end(0), end(1)
        if mode == "cited-to-citing":
            u, v = v, u
        if u and v:
            self.raw_edges.append((u, v, proof))

    def ingest(self, r, p, kind="auto"):
        if isinstance(r, list):
            for item, q in entries(r, p):
                self.ingest(item, q, kind)
            return
        if kind == "edge":
            self.edge(r, p)
            return
        if not isinstance(r, dict):
            if kind == "node":
                self.record(r, p)
            else:
                self.warn("unsupported_item", p)
            return
        code = value(r.get("http_status") or r.get("status_code") or r.get("status"))
        if (re.fullmatch("[45][0-9]{2}", code) or
                code.lower() in ("error", "forbidden", "denied", "failed", "rate_limited") or r.get("error")):
            self.warn("source_error", p, status=code, message=str(r.get("error") or r.get("message") or "")[:300])
            return
        if kind != "node" and any(re.match(r"^(citing|target|to)(_|$)", k) and
                                  k not in ("citing_works",) for k in r):
            self.edge(r, p)
            return
        is_work = any(k in r for k in LOCAL + ("ids", "identifiers", "aliases", "doi", "DOI",
                                               "pmid", "PMID", "PMCID", "pmcid"))
        if is_work or kind == "node":
            self.record(r, p)
        if kind == "node":
            return
        understood = is_work
        for k in NODES + EDGES + WRAPPERS + (("citations", "references") if not is_work else ()):
            if k not in r or not isinstance(r[k], (list, dict)):
                continue
            understood = True
            q = loc(p, k)
            if k in NODES and isinstance(r[k], dict) and not any(t in r[k] for t in LOCAL + ("DOI", "doi", "pmid")):
                for local, node in r[k].items():
                    if isinstance(node, dict):
                        self.record(node, loc(q, local), local)
                    else:
                        self.warn("unsupported_node", loc(q, local))
            else:
                self.ingest(r[k], q, "node" if k in NODES else "edge" if k in EDGES else "auto")
        if not is_work:
            for k, sub in (("citationList", "citation"), ("referenceList", "reference")):
                if isinstance(r.get(k), dict) and sub in r[k]:
                    understood = True
                    self.warn("missing_parent", loc(p, k))
                    self.ingest(r[k][sub], loc(loc(p, k), sub), "node")
        if not understood:
            self.warn("unsupported_object", p, keys=list(r)[:20])

    def align(self):
        """Resolve aliases using the whole snapshot before traversing any edge."""
        claims, mentions = defaultdict(set), defaultdict(list)
        for ids, row in self.records:
            for a in ids:
                claims[a].update(x for x in ids if x.startswith(STRONG))
                mentions[a].append(row["at"])
        for a in sorted(claims):
            if namespace_conflict(claims[a]):
                self.blocked.add(a)
                self.warn("ambiguous_alias", a, claims=sorted(claims[a]), observations=mentions[a])
        graph = defaultdict(set)
        by_alias = defaultdict(list)
        for ids, row in self.records:
            clean = ids - self.blocked
            if clean != ids:
                row["excluded_identifiers"] = sorted(ids - clean)
            if not clean:
                continue
            anchor = min(clean, key=name_key)
            by_alias[anchor].append(row)
            for a in clean:
                graph[a].add(anchor)
                graph[anchor].add(a)
        visited = set()
        for first in sorted(graph, key=name_key):
            if first in visited:
                continue
            group, todo, rows = set(), [first], []
            while todo:
                a = todo.pop()
                if a in group:
                    continue
                group.add(a)
                rows.extend(by_alias[a])
                todo.extend(sorted(graph[a] - group, reverse=True))
            visited.update(group)
            titles = {keytext(r["metadata"]["title"]) for r in rows if r["metadata"].get("title")}
            if namespace_conflict(group) or (len(titles) > 1 and not any(a.startswith(STRONG) for a in group)):
                self.blocked.update(group)
                self.warn("identity_review", first, aliases=sorted(group), records=rows)
                continue
            for a in group:
                self.aliases[a] = first
            self.nodes[first] = self.node(first, group, rows)
        for before, after, proof in self.raw_edges:
            u, v = self.resolve(before), self.resolve(after)
            if not u or not v:
                self.warn("unresolved_edge", proof["at"], citing=sorted(before), cited=sorted(after))
            elif u == v:
                self.warn("self_edge_after_alignment", proof["at"], node=u)
            else:
                self.edges.setdefault((u, v), []).append(proof)
        used = {x for pair in self.edges for x in pair}
        for a in sorted(used - self.nodes.keys()):
            self.nodes[a] = self.node(a, {a}, [])
            self.aliases[a] = a
        for i, (u, v) in enumerate(sorted(self.edges), 1):
            self.out[u][v] = self.inc[v][u] = "e" + str(i)
        same = defaultdict(set)
        for a, node in self.nodes.items():
            for r in node["records"]:
                title = keytext(r["metadata"].get("title", ""))
                if title:
                    same[title].add(a)
        for title, ids in sorted(same.items()):
            if len(ids) > 1:
                self.warn("same_title_check_versions", title, nodes=sorted(ids))

    def node(self, name, group, rows):
        fields = defaultdict(set)
        for r in rows:
            for k, v in r["metadata"].items():
                if k in ("title", "year"):
                    fields[k].add(keytext(v))
        for field, vals in fields.items():
            if len(vals) > 1:
                self.warn("metadata_conflict", name, field=field)
        return {"aliases": sorted(group, key=name_key), "records": rows,
                "endpoint_only": not rows or all(r["inline"] and not r["metadata"] for r in rows),
                "missing": [k for k in ("title", "year", "authors", "venue")
                            if not any(k in r["metadata"] for r in rows)]}

    def resolve(self, ids):
        good = {self.aliases.get(a, a) for a in ids if a not in self.blocked
                and (a in self.aliases or not re.search(r"\s", a))}
        return next(iter(good)) if len(good) == 1 else None

    def walk(self, seed, adj):
        found, visited, queue = [], {seed}, deque([(seed, [seed], [])])
        cut, limited = set(), set()
        while queue:
            cur, path, steps = queue.popleft()
            for nxt, edge in sorted(adj.get(cur, {}).items()):
                if nxt in visited:
                    continue
                if len(steps) >= self.args.depth:
                    cut.add(nxt)
                elif self.args.limit and len(found) >= self.args.limit:
                    limited.add(nxt)
                else:
                    visited.add(nxt)
                    state = (nxt, path + [nxt], steps + [edge])
                    queue.append(state)
                    found.append(dict(node=nxt, depth=len(state[2]), path=state[1], edges=state[2]))
        return {"candidates": found, "stop": "limit" if limited else "depth" if cut else "local_exhausted",
                "beyond_depth": sorted(cut - limited), "over_limit": sorted(limited)}

    def related(self, seed):
        result = {}
        for label, adj, inv in (("co_cited", self.inc, self.out), ("coupled", self.out, self.inc)):
            for via, e in sorted(adj.get(seed, {}).items()):
                for other, f in sorted(inv[via].items()):
                    if other == seed:
                        continue
                    info = result.setdefault(other, {"node": other, "co_cited": [], "coupled": [],
                        "direct": other in self.inc.get(seed, {}) or other in self.out.get(seed, {})})
                    info[label].append({"via": via, "edges": [e, f]})
        return sorted(result.values(), key=lambda r: (r["direct"], -len(r["co_cited"]) - len(r["coupled"]), r["node"]))

    def trace(self, raw):
        a = normalize(raw)
        seed = self.aliases.get(a)
        out = {"input": raw, "resolved": seed}
        if not seed:
            self.warn("seed_ambiguous" if a in self.blocked else "seed_not_found", raw)
            out["status"] = "unresolved"
            return out
        out.update(backward=self.walk(seed, self.out), forward=self.walk(seed, self.inc),
                   related=self.related(seed))
        out["status"] = "traced" if self.out.get(seed) or self.inc.get(seed) else "no_local_edges"
        return out


def delta(old, new):
    """Compare complete snapshots. A changed primary key alone is not a new paper."""
    now = new["nodes"]
    lookup = {a: n for n, row in now.items() for a in row["aliases"]}
    links, reverse = {}, defaultdict(set)
    for n, row in old["nodes"].items():
        links[n] = {lookup[a] for a in row["aliases"] if a in lookup}
        for k in links[n]:
            reverse[k].add(n)
    mapping, review, blocked = {}, [], set()
    for n, matches in sorted(links.items()):
        if not matches:
            continue
        k = min(matches)
        if len(matches) != 1 or len(reverse[k]) != 1 or namespace_conflict(
                set(old["nodes"][n]["aliases"]) | set(now[k]["aliases"])):
            review.append({"before": n, "after": sorted(matches)})
            blocked.update(matches)
            continue
        mapping[n] = k

    def facts(node):
        return {json.dumps([r["metadata"], r["signals"]], sort_keys=True) for r in node["records"]}

    before, after, detached = {}, {}, []
    for e in old["edges"]:
        pair = (e["citing"], e["cited"])
        if all(n in mapping for n in pair):
            before[tuple(mapping[n] for n in pair)] = e["evidence"]
        elif any(links[n] and n not in mapping for n in pair):
            review.append({"before_edge": pair})
        else:
            detached.append(pair)
    for e in new["edges"]:
        pair = (e["citing"], e["cited"])
        if blocked.intersection(pair):
            review.append({"after_edge": pair})
        else:
            after[pair] = e["evidence"]
    return {
        "added_nodes": sorted(now.keys() - reverse.keys()),
        "absent_nodes": sorted(n for n in links if not links[n]),
        "alias_changes": [{"before": n, "after": k} for n, k in sorted(mapping.items())
                          if old["nodes"][n]["aliases"] != now[k]["aliases"]],
        "metadata_changes": sorted(k for n, k in mapping.items() if facts(old["nodes"][n]) != facts(now[k])),
        "added_edges": sorted(after.keys() - before.keys()),
        "absent_edges": sorted(detached + list(before.keys() - after.keys())),
        "changed_edge_evidence": sorted(pair for pair in before.keys() & after.keys()
                                        if before[pair] != after[pair]),
        "review": review,
    }


def read_file(path):
    data = path.read_bytes()
    return data.decode("utf-8-sig"), {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}


def dump(report, out):
    if not out:
        json.dump(report, sys.stdout, indent=2)
        print()
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False, dir=out.parent) as f:
            tmp = Path(f.name)
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, out)
    finally:
        if tmp and tmp.exists():
            tmp.unlink()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path, nargs="+", help="Supplied JSON / JSONL records and graphs")
    p.add_argument("--seed", action="append", required=True, help="Seed local ID, DOI, PMID:123 or PMC123. Repeatable.")
    p.add_argument("--depth", type=int, default=2, help="Maximum hops in each direction (default 2)")
    p.add_argument("--limit", type=int, default=0, help="Node limit per seed and direction (0 = unlimited)")
    p.add_argument("--direction", choices=("citing-to-cited", "cited-to-citing"),
                   help="Fallback for generic source/target or from/to edges only")
    p.add_argument("--direction-evidence", help="Source locator supporting the fallback direction")
    p.add_argument("--edges-from", action="append", default=[], type=Path,
                   help="Only accept edges from this positional input. Repeatable. Others supply metadata.")
    p.add_argument("--previous", type=Path, help="Previous complete citation-review/1 report")
    p.add_argument("-o", "--out", "--output", type=Path, help="Save review JSON (default stdout)")
    args = p.parse_intermixed_args()
    if args.depth < 1 or args.limit < 0:
        p.error("Require --depth >= 1 and --limit >= 0")
    if bool(args.direction) != bool((args.direction_evidence or "").strip()):
        p.error("Supply --direction together with --direction-evidence")
    files = [*args.inputs] + ([args.previous] if args.previous else [])
    edge_sources = {f.resolve() for f in args.edges_from}
    if not edge_sources.issubset(f.resolve() for f in args.inputs):
        p.error("Each --edges-from file must also be a positional input")
    if args.out and any(args.out.resolve() == f.resolve() for f in files):
        p.error("Output must differ from all inputs and previous report")
    graph = Snapshot(args)
    good, seen = 0, set()
    for path in args.inputs:
        try:
            if path.resolve() in seen:
                graph.warn("duplicate_input", str(path))
                continue
            seen.add(path.resolve())
            graph.take_edges = not edge_sources or path.resolve() in edge_sources
            text, info = read_file(path)
            info["edges_enabled"] = graph.take_edges
            graph.inputs.append(info)
            if path.suffix.lower() in (".jsonl", ".ndjson"):
                for i, line in enumerate(text.splitlines(), 1):
                    if line.strip():
                        try:
                            graph.ingest(json.loads(line), f"{path}:L{i}#")
                            good += 1
                        except ValueError as e:
                            graph.warn("invalid_line", f"{path}:L{i}", error=str(e))
            else:
                graph.ingest(json.loads(text), f"{path}#")
                good += 1
        except (OSError, ValueError, RecursionError) as e:
            graph.warn("input_error", str(path), error=str(e))
    graph.align()
    seeds = [graph.trace(x) for x in args.seed]
    edges = [{"id": graph.out[u][v], "citing": u, "cited": v, "evidence": graph.edges[(u, v)]}
             for u, v in sorted(graph.edges)]
    report = {"format": FORMAT, "scope": "supplied_snapshot_only", "inputs": graph.inputs,
              "options": {"depth": args.depth, "limit": args.limit, "direction": args.direction,
                          "direction_evidence": args.direction_evidence,
                          "edges_from": [str(f) for f in args.edges_from]},
              "seeds": seeds, "nodes": graph.nodes, "edges": edges, "issues": graph.issues}
    if args.previous:
        try:
            text, info = read_file(args.previous)
            previous = json.loads(text)
            if not isinstance(previous, dict) or previous.get("format") != FORMAT or previous.get("status") == "failed":
                raise ValueError("Expected a previous citation-review/1 snapshot")
            report["delta"] = {"previous": info, **delta(previous, report)}
            if report["delta"]["review"]:
                graph.warn("delta_identity_review", str(args.previous))
        except (ValueError, OSError, KeyError, AttributeError, TypeError, RecursionError) as e:
            graph.warn("previous_error", str(args.previous), error=str(e))
    traced = sum(s["status"] == "traced" for s in seeds)
    if not good:
        status = "failed"
    elif not traced:
        status = "empty" if all(s["resolved"] for s in seeds) else "unresolved"
    elif graph.issues or traced < len(seeds):
        status = "review"
    else:
        status = "traced"
    report["status"] = status
    report["summary"] = {"node_count": len(graph.nodes), "edge_count": len(edges), "traced_seeds": traced,
                         "endpoint_only": sum(n["endpoint_only"] for n in graph.nodes.values()),
                         "issues": len(graph.issues)}
    try:
        dump(report, args.out)
    except (OSError, ValueError) as e:
        p.error(str(e))
    if args.out:
        print(json.dumps(dict(status=status, out=str(args.out), **report["summary"])))
    return int(status == "failed")


if __name__ == "__main__":
    sys.exit(main())
