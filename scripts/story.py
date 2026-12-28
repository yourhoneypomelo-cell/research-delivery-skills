"""Bind exact local anchors; turn words, pauses and fixed intervals into one rehearsal clock."""
import math
import re
import unicodedata
from paperio import require
from manuscript import fetch
from values import named_cell, substitute

HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff]")
WORD = re.compile(r"[^\W_]+(?:[.’'-][^\W_]+)*", re.UNICODE)
NUMBER = re.compile(r"(?<![a-zA-Z])(?<!\d)[+\-−]?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)(?:[eE][+\-−]?\d+)?%?")


def flat(s):
    return unicodedata.normalize("NFKC",str(s)).replace("−","-").replace(" ","").replace("\n","")


def units(s):
    return len(HAN.findall(s))+len(WORD.findall(HAN.sub(" ",s)))


def estimate(s, cfg):
    zh = len(HAN.findall(s))
    words = len(WORD.findall(HAN.sub(" ",s)))
    if cfg.get("pace"):
        return (zh+words)*60/cfg["pace"]
    return zh*60/cfg.get("zh_cpm",230)+words*60/cfg.get("wpm",130)


def req(d,k):
    v = d.get(k)
    require(isinstance(v,str) and v.strip(),"need nonempty "+k)
    return v.strip()


def clock(cfg,pages=None):
    if pages is None:
        pages=cfg["pages"]
    require(isinstance(pages,list) and pages and len(pages)==cfg["count"],"count must match physical pages including backups")
    for k in ("zh_cpm","wpm","pace"):
        if k in cfg:
            require(type(cfg[k]) in (int,float) and cfg[k]>0,"positive rate required: "+k)
    total, reserve = cfg["budget_s"],cfg.get("reserve_s",0)
    require(type(total) is int and type(reserve) is int and total>reserve>=0,"budget_s includes reserve_s")
    mode=cfg.get("time_mode","target")
    require(mode in ("target","ceiling"),"time_mode is target or ceiling")
    left = total-reserve
    times, flexible = [], []
    for i,p in enumerate(pages):
        sec = p.get("seconds")
        back = p.get("backup",False)
        require(sec is None or (type(sec) is int and (sec==0 if back else sec>0)),f"page {i+1}: backup=0, main>0")
        pause = p.get("pause_s",0)
        require(type(pause) is int and pause>=0,"pause_s is nonnegative integer")
        spoken = "\n".join(filter(None,[req(p,"notes"),p.get("bridge","")]))
        est = math.ceil(estimate(spoken,cfg))+pause
        times.append(dict(seconds=sec or 0,estimated_s=est,pause_s=pause,units=units(spoken),backup=back))
        if p.get("short_notes"):
            brief=req(p,"short_notes")
            require(not back,"short_notes is for a speaking page")
            alt=math.ceil(estimate(brief+"\n"+p.get("bridge",""),cfg))+pause
            times[-1].update(short_notes=brief,short_estimated_s=alt,estimated_saving_s=max(0,est-alt))
        if sec is None and not back:
            flexible.append(i)
        left -= sec or 0
    require(left>=len(flexible),f"fixed seconds exceed available time, {left}s left for {len(flexible)} pages")
    if flexible:
        if mode=="ceiling":
            left=min(left,sum(times[i]["estimated_s"] for i in flexible))
        # Reserve all explicit pauses, then apportion the rest by spoken load using largest remainders.
        remaining = left-sum(times[i]["pause_s"]+1 for i in flexible)
        require(remaining>=0,"not enough time even for pauses, trim the talk")
        weights = [max(1,times[i]["estimated_s"]-times[i]["pause_s"]) for i in flexible]
        shares = [remaining*w/sum(weights) for w in weights]
        order = sorted(range(len(shares)), key=lambda j:shares[j]%1,reverse=True)
        bonus = set(order[:remaining-sum(map(int,shares))])
        for j,i in enumerate(flexible):
            times[i]["seconds"] = 1 + times[i]["pause_s"] + int(shares[j]) + int(j in bonus)
    cursor = estimated = 0
    for t in times:
        if t["backup"]:
            t.update(start_s=None,end_s=None)
            continue
        sec = t["seconds"]
        t.update(start_s=cursor,end_s=cursor+sec)
        cursor += sec
        estimated += t["estimated_s"]
        natural = max(1,t["estimated_s"]-t["pause_s"])
        t["capacity_units"] = max(0,math.floor((sec-t["pause_s"])*t["units"]/natural))
        t["delta_s"] = t["estimated_s"]-sec
    require(cursor>0,"no main talk")
    return dict(budget_s=total,reserve_s=reserve,speech_s=cursor,slack_s=total-reserve-cursor,time_mode=mode,
                estimated_saving_s=sum(p.get("estimated_saving_s",0) for p in times),
                estimated_minus_planned_s=estimated-cursor,
                estimated_fill=round(estimated/cursor,3),
                estimated_s=estimated,pace=cfg.get("pace") or dict(zh_cpm=cfg.get("zh_cpm",230),wpm=cfg.get("wpm",130)),
                method="Estimated script + spoken bridges + stated pauses. Excludes Q&A. Not a live rehearsal."),times


def mm(s):
    return "%02d:%02d"%divmod(s,60)


class Story:
    def __init__(self, cfg, inp, work):
        for k in ("goal","audience","strategy"):
            req(cfg,k)
        self.cfg,self.inp = cfg,inp
        self.zh = cfg.get("lang","zh").lower().startswith("zh")
        self.idx = fetch(inp,work/"evidence")
        self.files = self.idx["files"]
        self.case = self.idx["case_id"]
        if "case_id" in cfg:
            require(cfg["case_id"]==self.case,"wrong case_id")
        self.evidence = {}
        self.numbers = {}
        self.alerts = []
        self.gaps = []
        for code,e in cfg["evidence"].items():
            try:
                self.bind(code,e)
            except Exception as exc:
                raise ValueError(f"evidence {code}: {exc}") from exc
        paths = [[] for _ in cfg["pages"]]
        self.plans = [substitute(p,self.evidence,used) for p,used in zip(cfg["pages"],paths)]
        self.timing,times = clock(cfg,self.plans)
        delta = self.timing["estimated_minus_planned_s"]
        if delta>1:
            self.alerts.append(f"Estimated speech {delta}s longer than plan. Trim secondary detail and recheck.")
        elif self.timing["estimated_fill"]<.8 and self.timing["time_mode"]=="target":
            self.alerts.append(f"Estimated speech {-delta}s shorter than assigned. Explain controls, uncertainty and transitions.")
        self.keys = {str(p.get("key",i)):i for i,p in enumerate(self.plans,1)}
        require(len(self.keys)==len(times),"duplicate page key")
        self.pages = []
        for i,(p,t) in enumerate(zip(self.plans,times),1):
            try:
                page=self.page(i,p,t)
                uses=paths[i-1]
                page["value_bindings"]=uses
                for u in uses:
                    parts=u["path"].strip("/").split("/")
                    if parts[0] in ("qa","items","points"):
                        parent=p[parts[0]]
                        if isinstance(parent,list):
                            parent=parent[int(parts[1])]
                        if not isinstance(parent,dict):
                            parent=p
                        rr=self.refs(parent,page["refs"])
                    elif parts[0]=="visual":
                        rr=self.refs(p["visual"],page["refs"])
                    elif parts[0] in ("notes","bridge","short_notes"):
                        rr=page["note_refs"]
                    else:
                        rr=page["refs"]
                    require(u["ref"] in rr,f'{u["path"]}: include {u["ref"]} in refs for this content')
                    page["all_refs"].append(u["ref"])
                self.pages.append(page)
            except Exception as exc:
                raise ValueError(f"page {i}: {exc}") from exc
        if not any(p["qa"] for p in self.pages):
            self.alerts.append("No Q&A prepared. Check task and audience objections.")
        for p in self.pages:
            for q in p["qa"]:
                target=self.pages[q["return_page"]-1]
                if not set(q["refs"]).intersection(target["refs"]+target["note_refs"]):
                    p["warnings"].append("verify Q&A return page "+str(q["return_page"])+" supports this answer")

    def bind(self,key,e):
        anchors,corpus = [],[]
        require(isinstance(e,dict),"need {at, finding, ...}")
        entries = e.get("at",[])
        if isinstance(entries,(int,dict)):
            entries = [entries]
        if len(entries)==2 and type(entries[0]) is int and isinstance(entries[1],str):
            entries = [entries]
        values = {k:named_cell(self.idx,spec) for k,spec in e.get("values",{}).items()}
        entries=list(entries)
        known=[x[0] if isinstance(x,list) else x for x in entries]
        for cell in values.values():
            for n in (cell.get("header"),cell["row"]):
                if n is not None and n not in known:
                    entries.append(n)
                    known.append(n)
        for entry in entries:
            if isinstance(entry,dict):
                name,loc = req(entry,"file"),req(entry,"loc")
                require(name in self.files and name!="task.md","unknown material "+name)
                seen = req(entry,"seen")
                a = dict(file=name,loc=loc,observed=seen,check="author observation, not text-matched")
                corpus.append(seen)
            else:
                row,quote = entry if isinstance(entry,list) else (entry,None)
                require(type(row) is int and 1<=row<=len(self.idx["rows"]),"invalid passage "+str(row))
                r = self.idx["rows"][row-1]
                require(r["id"]==row and r["file"]!="task.md","invalid scientific source")
                if quote is not None:
                    require(isinstance(quote,str) and quote.strip() and quote in r["text"],
                            f"quote not found verbatim in [{row}] {r['file']} {r['loc']}")
                a = dict(file=r["file"],loc=r["loc"],row=row,check="literal" if quote else "location")
                if quote:
                    a["quote"] = quote
                if "OCR" in r["loc"]:
                    a["ocr_unconfirmed"] = True
                    self.alerts.append(f"{key}: OCR in source. Verify on original image.")
                if r["file"]=="case.json":
                    self.alerts.append(f"{key}: check that the case field contains source material.")
                corpus.append(r["text"])
            anchors.append(a)
        require(anchors,"missing at anchors")
        facts = substitute(req(e,"finding"),{key:dict(values=values)},[])
        short = e.get("short") or " / ".join(dict.fromkeys(a["file"]+" "+a["loc"] for a in anchors))
        self.evidence[key] = dict(finding=facts,short=short,anchors=anchors,values=values,
            strength=e.get("strength",""),limit=e.get("limit",""),derivation=e.get("derivation",""))
        self.numbers[key] = "\n".join(corpus)
        issues = self.unknown(facts,[key])
        if issues:
            self.alerts.append(f"{key}: numbers to reconcile with anchors {issues}")

    def unknown(self,text,refs):
        data = "|".join(unicodedata.normalize("NFKC",self.numbers[r]).replace("−","-") for r in refs)
        digits = set(NUMBER.findall(data))
        s = unicodedata.normalize("NFKC",text).replace("−","-")
        s = re.sub(r"(?i)(?:\bfig(?:ure)?\.?|\btable|\beq\.?|[图表式第])\s*\d+[a-z]?", "", s)
        return sorted({x for x in NUMBER.findall(s) if x not in digits})

    def refs(self, src, default=None):
        val = src.get("refs",default)
        if isinstance(val,str):
            val = [val]
        require(isinstance(val,list) and val,"refs needs at least one evidence key")
        for code in val:
            require(code in self.evidence,"unknown evidence "+str(code))
        return list(dict.fromkeys(val))

    def locs(self,refs):
        return list(dict.fromkeys(a["file"]+" "+a["loc"] for r in refs for a in self.evidence[r]["anchors"]))

    def caption(self, refs):
        return "  ·  ".join(dict.fromkeys(self.evidence[r]["short"] for r in refs))

    def page(self,n,p,t):
        refs = self.refs(p)
        used = list(refs)
        warnings = []
        if not t["backup"]:
            if t["delta_s"]>1:
                warnings.append("over by ~%ds, cut ~%d units or reallocate"%(t["delta_s"],t["units"]-t["capacity_units"]))
            if t["estimated_s"]<t["seconds"]*.60 and self.timing["time_mode"]=="target":
                warnings.append("short spoken script, explain the evidence or mark timed actions")
            if t.get("short_notes") and not t["estimated_saving_s"]:
                warnings.append("short_notes does not save time; check the optional condensed script")
        qs = p.get("qa",[])
        if isinstance(qs,dict):
            qs = [qs]
        qa = []
        for q in qs:
            qrefs = self.refs(q,refs)
            used.extend(qrefs)
            back = self.keys[str(q.get("return",p.get("key",n)))]
            qa.append(dict(question=req(q,"q"),answer=req(q,"a"),return_page=back,
                           refs=qrefs,sources=self.locs(qrefs),limit=q.get("limit","")))
            digits = self.unknown(q["a"],qrefs)
            if digits:
                warnings.append(f"Q&A numbers to review: {digits}")
        claim = req(p,"claim")
        notes = req(p,"notes")
        if flat(claim)==flat(notes):
            warnings.append("notes repeat the claim")
        if n<len(self.cfg["pages"]) and not t["backup"] and not p.get("bridge"):
            warnings.append("check verbal handoff to next slide")
        nr = refs if "note_refs" not in p else self.refs({"refs":p["note_refs"]})
        used.extend(nr)
        for k,txt,rr in (("claim",claim,refs),("notes",notes+p.get("bridge",""),nr),
                        ("short_notes",p.get("short_notes",""),nr)):
            nums = self.unknown(txt,rr)
            if nums:
                warnings.append(f"{k} numbers to review {nums}")
        return dict(page=n,key=str(p.get("key",n)),claim=claim,why=req(p,"why"),
                    strength=req(p,"strength"),uncertainty=req(p,"limit"),notes=notes,
                    bridge=p.get("bridge",""),cue=p.get("cue",""),refs=refs,note_refs=nr,qa=qa,
                    all_refs=list(dict.fromkeys(used)),warnings=warnings,bindings=[],**t)

    def finalize(self, row):
        row["all_refs"] = list(dict.fromkeys(row["all_refs"]))
        row["sources"] = self.locs(row["all_refs"])
        row["evidence"] = {k:self.evidence[k] for k in row["all_refs"]}
        cn = self.zh
        clockline = ("备用" if cn else "Backup") if row["backup"] else (
            f'{mm(row["start_s"])} – {mm(row["end_s"])}  /  {row["seconds"]} s')
        lines = [clockline]
        if row["cue"]:
            lines.append(("操作｜" if cn else "Cue | ")+row["cue"])
        lines.append(row["notes"])
        if row["bridge"]:
            lines.append(("转场｜" if cn else "Next | ")+row["bridge"])
        if row.get("short_notes"):
            cue = ("若超时，用这段替换正文并保留转场，估计节省 " if cn else
                   "If late, replace the main script and keep the transition. Estimated saving ")
            lines.append(cue+str(row["estimated_saving_s"])+" s | "+row["short_notes"])
        lines.append(("边界｜" if cn else "Limit | ")+row["uncertainty"])
        for q in row["qa"]:
            lines.append(("备问｜" if cn else "Q | ")+q["question"])
            lines.append(("答｜" if cn else "A | ")+q["answer"]+" "+q["limit"]+
                         f'  ↩ p.{q["return_page"]} · '+self.caption(q["refs"]))
        for k in row["all_refs"]:
            lines.append(f'[{k}] {self.evidence[k]["short"]} · '+" / ".join(self.locs([k])))
        return "\n".join(lines)

    def handout(self):
        cn = self.zh
        t = self.timing
        h = ["# "+self.cfg["goal"],self.cfg["audience"],self.cfg["strategy"],
             ("讲解 / 预留 / 未分配 / 估读" if cn else "Speaking / reserve / unused / estimate")+"  "+
             " / ".join(mm(t[k]) for k in ("speech_s","reserve_s","slack_s","estimated_s"))]
        for p in self.pages:
            h += [f'## {p["page"]}　{p["claim"]}',p["why"]+" · "+p["strength"],
                  p["speaker_notes"].replace("\n","  \n")]
        return "\n\n".join(h)+"\n"
