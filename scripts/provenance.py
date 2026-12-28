"""Compact, reader-facing Markdown, built solely from the final claim map."""
from cards import fields


def clean(value):
    return str(value).replace("|",r"\|").replace("\r"," ").replace("\n"," ").strip()


def table(cols,rows):
    def row(values):
        return "| "+" | ".join(clean(v) or "—" for v in values)+" |"
    return [row(cols),row(["---"]*len(cols)),*(row(v) for v in rows)]


def location(anchor):
    label=anchor.get("context","")
    return anchor["file"]+" "+anchor["where"]+(" ("+label+")" if label else "")


def trace(doc,lang):
    def t(zh,en):
        return en if lang=="en" else zh
    roles=dict(fact=t("事实","Observation"), synth=t("作者综合","Synthesis"),
               gap=t("研究问题","Open question"),own=t("本文","This study"))
    def origin(k):
        return roles["own"] if k=="." else "@"+k
    def places(anchors):
        return " / ".join(location(a) for a in anchors)
    def link(e):
        return e["fact"]+" · "+origin(e["work"])+" · "+places(e["anchors"])
    out=["# "+t("论断与出处","Claims and sources"),"",
         t("段落与分句按正文顺序编号。综合与研究问题是作者基于所列前提的判断。位置指向输入原件。",
           "Passages follow the manuscript order. Synthesis and open questions are the writer’s inferences. Locations refer to the input files."),""]
    if doc["claims"]:
        rows=[[c["id"],roles[c["role"]],c["text"]+c["citation"]," / ".join(map(link,c["evidence"]))]
              for c in doc["claims"]]
        out+=table(t(["段句","作用","成稿分句","事实键、归属与位置"],
                     ["Passage","Role","Text","Evidence key, work and location"]),rows)
    else:
        out.append(t("本稿未绑定分句来源。","No passages have been linked to sources."))
    used={k for c in doc["claims"] for k in c["facts"]}
    for key,q in doc["questions"].items():
        active=[c for cid,c in doc["facts"].items() if c["question"]==key and cid in used]
        if not active:
            continue
        out+=["","## "+q["question"],""]
        if q["target"]:
            out+=[t("目标条件　","Target conditions — ")+fields(q["target"]),""]
        rows=[[c["id"],origin(c["work"]),c["route"],fields(c["conditions"]),c["finding"],c["boundary"]]
              for c in active if c["route"]]
        if rows:
            out+=table(t(["事实键","归属","路线","条件","发现或动作","边界"],
                         ["Key","Work","Approach","Conditions","Finding or action","Scope"]),rows)+[""]
        for group in doc["links"]:
            if group["question"]!=key:
                continue
            for item in group["gaps"]:
                out.append("- "+t("问题与前提　","Question and premises — ")+item["claim"]+
                           " ← "+", ".join(item["premises"]))
            for item in group["responses"]:
                out.append("- "+t("回应与证据　","Response and evidence — ")+item["claim"]+
                           " ← "+", ".join(item["evidence"]))
    if doc["references"]:
        out+=["","## "+t("按文献反查","Index by work"),""]
        names=dict(author=t("作者","author"),year=t("年","year"),title=t("题名","title"),
                   source=t("来源","source"),doi="DOI")
        rows=[]
        for r in doc["references"]:
            by_place={}
            for name,a in r["metadata_locations"].items():
                by_place.setdefault(location(a),[]).append(names.get(name,name))
            places_by_field=" / ".join(", ".join(names_)+" · "+place for place,names_ in by_place.items())
            rows.append([origin(r["id"]),r["entry"],", ".join(r["uses"]),places_by_field])
        out+=table(t(["键","书目","关联分句","书目字段位置"],["Key","Reference","Passages","Metadata locations"]),rows)
    return "\n".join(out).rstrip()

