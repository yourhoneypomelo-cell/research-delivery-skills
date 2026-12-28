"""Literal invariants and local evidence attachment. All matches are signals, not entailment."""
import re
from collections import Counter
from bisect import bisect_left
from difflib import SequenceMatcher
from paperio import require

# Keep complete formulae and reference expressions intact when finding sentence ends.
MATH = (r"(?<!\\)\$\$[\s\S]*?(?<!\\)\$\$|(?<![\\$])\$(?!\$)(?:\\.|[^$\\\n])+(?<!\\)\$"
        r"|\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\]"
        r"|\\begin\{(?:equation|align|gather|math|displaymath|verbatim|lstlisting)\*?\}"
        r"[\s\S]*?\\end\{(?:equation|align|gather|math|displaymath|verbatim|lstlisting)\*?\}")
CODE = (r"\x60+[^\n\x60]+\x60+|!?\[[^\]\n]*\]\([^)\n]+\)|"
        r"(?:https?://|10\.\d{4,9}/)[^\s，。；、）]+(?<![.,;:])")
CITE = (r"\\(?:[a-zA-Z]*cite[a-zA-Z]*|[a-zA-Z]*ref|label|url|doi|includegraphics)\*?(?:\[[^\]\n]*\])*\{[^{}\n]*\}"
        r"|\[(?:\s*[A-Za-z]?\d[\dA-Za-z\s,，、.;:–—\-−]*|[^\]\n]*@[^\]\n]+)\]"
        r"|[（(](?=[^()（）\n]{1,110}[）)])(?=[^()（）\n]*(?:19|20)\d\d[a-z]?\b)[^()（）\n]*[）)]"
        r"|[A-Z][a-zA-Z-]+ et al\.\s*(?:[（(](?:19|20)\d\d[a-z]?[）)]|\[\d+\])"
        r"|(?:\b(?:Figs?|Figures?|Tables?|Tabs?|Eqs?|Equations?|Sec(?:tion)?s?|Appendix)\.?|图|表|式|附录)"
        r"[ \t~ ]*(?:[(（][A-Z]?\d+(?:[.\-–]\d+)*[a-zA-Z]?[)）]|"
        r"[A-Z]?\d+(?:[.\-–]\d+)*(?:[a-zA-Z](?![a-zA-Z])|[(（][a-zA-Z][)）])?)")
ATOM = re.compile("(?P<math>"+MATH+")|(?P<code>"+CODE+")|(?P<cite>"+CITE+")", re.I)
NUM = (r"(?:[<>≤≥=≈~±≠∼＋−+\-](?:=)?[ \t ]*)?"
       r"(?:\d{1,3}(?:,\d{3})+|\d+|(?<!\w)(?=\.\d))(?:\.\d+)?"
       r"(?:[eE][+−\-]?\d+|[ \t]*[×x·][ \t]*10(?:\^\{?[+−\-]?\d+\}?|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)?")
UNIT = (r"(?:°[CF]|℃|%|％|‰|‱|[TGMkhdcmunpµμ]?(?:mol|kat|Pa|Hz|Da|W|J|V|A|F|M|g|L|l|m|s|K|N|C|B|b|Ω|S|T|U)"
        r"|kcal|mmHg|rpm|bpm|dB|eV|bp|kb|ppm|ppb|fold|[pfnμµm]?s(?:ec)?|mins?|h(?:rs?)?|d|"
        r"seconds?|minutes?|hours?|days?|weeks?|months?|years?|percentage points?|percent|cycles?|"
        r"个百分点|小时|分钟|毫秒|秒|天|日|周|个月|年|人|例|名|次|倍|组|个|毫克|千克|克|毫升|升|厘米|毫米|米|度)"
        r"(?:[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]+|\^?[−\-]?\d+)?(?![a-zA-Z])")
VALUE = re.compile(r"(?P<num>"+NUM+r")(?P<unit>[ \t   \-]*"+UNIT+
                   r"(?:[ \t   ]*(?:[·⋅/][ \t   ]*|(?=[A-Za-zμµ]+[−\-⁻]))"+UNIT+r")*)?")
BETWEEN_VALUES = re.compile(r"[\s]*(?:/|／|÷|×|:|：|∶|–|—|~|～|至|±|→|↔|<|≤|>|≥|\.\.)[\s]*")
SYNTAX = re.compile(r"\\[A-Za-z@]+\*?|\\.|[{}$]|\*{1,3}|_{1,3}|\||\x60+|\]\(|\[[^\]\n]+\]\[[^\]\n]*\]")
HEAD = re.compile(r"^(?:#{1,6}\s+|>\s*|(?:[-+*]|\d+[.)、])\s+)")
# More specific constructions precede the individual markers they contain.
EN = (r"no (?:statistically )?significant|not (?:necessarily|all|only|significantly)|"
      r"(?:can(?:not|'t)|could not|did not|failed to) (?:exclude|rule out|detect|find|show)|"
      r"at (?:least|most)|up to|less than|more than|as (?:few|many) as|"
      r"may|might|can|cannot|could|would|will|must|should|shall|ought|"
      r"probably|possibly|possible|potential(?:ly)?|unlikely|likely|perhaps|apparently|seems?|appears?|"
      r"definitely|certain(?:ly)?|clearly|conclusive(?:ly)?|undoubtedly|sufficient|necessary|guarantee[sd]?|"
      r"suggest(?:s|ed|ing)?|indicat(?:e[sd]?|ing)|support(?:s|ed)?|consistent with|evidence|"
      r"establish(?:es|ed)?|demonstrat(?:e[sd]?|ing)|confirm(?:s|ed)?|prov(?:e[sd]?|en|ing)|show(?:s|ed|n)?|"
      r"associat(?:e[sd]?|ion[s]?|ing)|correlat(?:e[sd]?|ion[s]?|ing)|relat(?:ed|ionships?)|predict(?:s|ed)?|"
      r"caus(?:e[sd]?|al(?:ly)?|ality|ing)|leads? to|led to|result(?:s|ed)? in|due to|because|attribut\w*|"
      r"significant(?:ly)?|non[- ]?significant|insignificant|statistically|clinical(?:ly)?|"
      r"negativ(?:e|ely)|positiv(?:e|ely)|higher|lower|greater|smaller|more|less|fewer|better|worse|"
      r"increas(?:e[sd]?|ing)|decreas(?:e[sd]?|ing)|reduc(?:e[sd]?|tion)|improv(?:e[sd]?|ement)|"
      r"rose|fell|exceed(?:s|ed)?|superior|inferior|equivalent|similar|different|unchanged|"
      r"approximately|about|nearly|almost|exactly|only|solely|mainly|exclusively|always|never|"
      r"not|no|none|neither|nor|without|except|lack(?:s|ed)?|all|any|each|every|both|either|"
      r"some|most|many|few|partly|partially|generally|often|sometimes|rarely|"
      r"former|latter|preced(?:e[sd]?|ing)|follow(?:s|ed|ing)?|earlier|later|prior to|subsequent(?:ly)?|"
      r"prevent(?:s|ed)?|inhibit(?:s|ed)?|promote[sd]?|eliminat(?:e[sd]?|ion)|"
      r"double[sd]?|triple[sd]?|hal(?:f|ve[sd]?)|twice|once|roughly|marginal(?:ly)?|strong(?:ly)?|weak(?:ly)?|"
      r"if|unless|provided|when|under|before|after|during|until|despite|although|but|whereas|"
      r"compared (?:to|with)|versus|vs|than|between|respectively|from|to|by|per|within|among")
ZH = (r"不能排除|无法排除|未能排除|未见显著|无统计学意义|不显著|不一定|未发现|未观察到|未能|尚未|未必|"
      r"并非所有|并非|不支持|不能|无法|并未|没有|未|无|非|不|"
      r"可能性?|或许|有望|似乎|倾向于?|推测|提示|表明|显示|证明|证实|支持|符合|应当|必须|可(?:能)?|"
      r"必定|确实|一定|肯定|明确|显然|绝对|完全|充分|必要|足以|有助于|推断|预计|大多|大部分|大概率|仅在|限于|"
      r"相关性?|关联|因果|导致|造成|引起|使得?|归因|预测|显著性?|统计学|明显|"
      r"升高|降低|增加|减少|上升|下降|改善|提高|高于|低于|大于|小于|优于|劣于|相当|相似|一致|正向?|负向?|"
      r"至多|至少|最多|超过|不足|大约|约|恰好|仅限于?|仅|只(?:有)?|主要|完全|必然|均|都|全部|所有|"
      r"部分|少数|多数|通常|偶尔|分别|依次|如果|若|除非|条件下|之前|之后|期间|相比于?|对比|而|但|然而|尽管|相较|"
      r"前者|后者|先于|早于|晚于|随后|总体|合计|各自|影响|抑制|促进|避免|排除|翻倍|减半|两倍|一半|略微|轻微|显著增加")
CUE = re.compile(r"(?<![A-Za-z])(?:"+EN+r")(?![A-Za-z])|[a-z]+n['’]t\b|(?:"+ZH+r")|[↑↓≤≥≠<>±≈]", re.I)
LEX = re.compile(r"[A-Za-z0-9α-ωΑ-Ωµ]+(?:[-_./][A-Za-z0-9α-ωΑ-Ωµ]+)*|[\u3400-\u9fff\u3040-\u30ff]|[^\s]",re.I)
STOP = set("a an the is are was were be been being has have had do does did of that which this these those it there in on as for at and or with".split())
STOP.update("的了着地得是为在于与和及")
DELIM = re.compile(r"[。！？!?，,；;：:、]|(?<!\d)\.(?!\d)")
IDENT = re.compile(r"\b[A-Z][A-Z0-9_−-]*\b|[甲乙丙丁戊己庚辛壬癸]|干预组|对照组|实验组|试验组|处理组|病例组|基线|安慰剂|治疗组|暴露组|\b(?:controls?|baseline|placebo|treated|untreated|treatment|intervention)\b",re.ASCII)


def hits(text):
    """Do not count a citation's year or a formula variable as a measurement."""
    pos = 0
    for item in ATOM.finditer(text):
        for value in VALUE.finditer(text, pos, item.start()):
            yield "value", value
        yield item.lastgroup, item
        pos = item.end()
    for value in VALUE.finditer(text, pos):
        yield "value", value


def literals(text, words):
    # Match Latin names as whole tokens, including at Chinese/English boundaries.
    for word in words:
        left = r"(?<![a-zA-Z0-9_])" if re.match("[a-zA-Z0-9_]",word) else ""
        right = r"(?![a-zA-Z0-9_])" if re.search("[a-zA-Z0-9_]$",word) else ""
        for m in re.finditer(left+re.escape(word)+right, text):
            yield m.start(),m.end(),word


SEPARATE=re.compile(r"[;；。！？!?]|，(?:而|但|其中)|,\s*(?:whereas|while|but|and)\b",re.I)


def binding(text,surface,pinned,cues,words):
    """Only return positional hypotheses. No nearest-noun guesses for a shared finding."""
    raw=sorted(literals(text,words),key=lambda m:(m[0],-m[1]))
    given=bool(raw)
    if not given:
        raw=[(m.start(),m.end(),m[0]) for m in IDENT.finditer(surface)
             if m[0] not in ("CI","OR","SD","SE","P","I","HR","RR")]
    names=[]
    for start,end,label in raw:
        if not names or start>=names[-1][1]:
            names.append((start,end,label))
    if len(names)<2 or len({n for _,_,n in names})!=len(names):
        return None
    measures=[(m.start(),m[0]) for k,m in pinned if k=="value"]
    tail=[v for i,v in measures if i>=names[-1][1]]
    if (any(w in ("respectively","分别","依次") for _,w in cues) and len(tail)==len(names)
            and not any(names[0][0]<=i<names[-1][1] for i,_ in measures)
            and not SEPARATE.search(surface[names[-1][1]:].rstrip(" \t.。！？!?;；"))):
        return dict(method="respectively",declared=given,
                    pairs=[[n,v] for (_,_,n),v in zip(names,tail)])
    # Only one subject label and at least one marker in every participating clause.
    ends=[m.end() for m in SEPARATE.finditer(surface)]+[len(text)]
    facts=[(m.start(),m[0]) for k,m in pinned if k in ("cite","value","math")]
    pairs=[]
    start=0
    for end in ends:
        local=[n for i,_,n in names if start<=i<end]
        if len(local)>1:
            return None
        if local:
            values=[v for i,v in facts if start<=i<end]
            force=[v for i,v in cues if start<=i<end]
            if not values and not force:
                return None
            pairs.append([local[0],values,force])
        start=end
    return dict(method="same_clause",declared=given,pairs=pairs) if len(pairs)==len(names) else None


def profile(text, rules):
    pinned = list(hits(text))
    fixed = [(k,m[0]) for k,m in pinned]
    for j,((left,x),(right,y)) in enumerate(zip(pinned,pinned[1:])):
        bridge=text[x.end():y.start()]
        if left==right=="value" and BETWEEN_VALUES.fullmatch(bridge):
            fixed.append(("relation",str(j)+"/"+bridge.strip()))
    # Mask verbatim expressions; keys in \cite{May} do not express uncertainty.
    chars = list(text)
    events = []
    for i, (kind, m) in enumerate(pinned):
        events.append((m.start(), "@"+str(i), m[0]))
        chars[m.start():m.end()] = " "*(m.end()-m.start())
    surface = "".join(chars)
    cues = [(m.start(), m[0].casefold()) for m in CUE.finditer(surface)]
    events.extend((i,"?"+v,v) for i,v in cues)
    actors = [(m.start(),m[0]) for m in IDENT.finditer(surface)]
    actors += [(i,v) for i,_,v in literals(text,rules.get("actors",[]))]
    actors = sorted(set(actors))
    events.extend((i,"!"+v,v) for i,v in actors)
    lex = []
    for m in LEX.finditer(surface):
        t = m[0]
        if not t.isalnum() and not re.search(r"[A-Za-z0-9]",t):
            continue
        if t in STOP or (len(t)>1 and t.lower() in STOP):
            continue
        lex.append((m.start(),t))
    syntax = [m[0] for m in SYNTAX.finditer(surface)]
    head = HEAD.match(text)
    if head:
        syntax.insert(0,head[0])
    fixed += [("syntax",v) for v in syntax]
    locks = [(m.start(),v) for v in rules.get("protect",[]) for m in re.finditer(re.escape(v),text)]
    fixed += [("lock",v) for _,v in sorted(locks)]
    events.sort()
    return dict(fixed=fixed, cues=[s for _,s in cues], actors=[s for _,s in actors],
                binding=binding(text,surface,pinned,cues,rules.get("actors",[])),
                events=events, lex=lex, cuts=[m.start() for m in DELIM.finditer(surface)])


def crossing(left,right):
    """Find a pair whose occurrence order reversed, including before 'respectively'."""
    def sequence(p):
        rows = [(i,1,"w"+(v.casefold() if len(v)>1 else v),v) for i,v in p["lex"]]
        rows += [(i,0,k,v) for i,k,v in p["events"]]
        counts = Counter()
        out = {}
        for _,_,key,label in sorted(rows):
            counts[key] += 1
            out[(key,counts[key])] = (len(out),label)
        return counts,out
    ca,a = sequence(left)
    cb,b = sequence(right)
    prev = None
    for k,(_,word) in a.items():
        if ca[k[0]]!=cb[k[0]] or k not in b:
            continue
        if prev and b[k][0]<b[prev][0]:
            return [a[prev][1],word]
        prev = k


def compare(before, after, rules):
    a = profile(before,rules)
    b = profile(after,rules)
    stop, warn = {}, {}
    if a["fixed"]!=b["fixed"]:
        stop["literal"] = [a["fixed"],b["fixed"]]
    x,y=a["binding"],b["binding"]
    if x!=y:
        target=warn
        if x and y and x["declared"] and y["declared"] and x["method"]==y["method"]:
            # The same named objects now have different literal measurements/references.
            aa={p[0]:p[1] for p in x["pairs"]}
            bb={p[0]:p[1] for p in y["pairs"]}
            if aa.keys()==bb.keys() and aa!=bb:
                target=stop
        target["binding"]=[x,y]
    for key in ("actors","cues"):
        if a[key]!=b[key]:
            warn[key] = [a[key],b[key]]
    pair = crossing(a,b)
    if pair:
        warn["order"] = pair
    # A clause may change its subject even if its ordered numbers & modal words stay identical.
    aa = Counter(w for _,w in a["lex"])
    bb = Counter(w for _,w in b["lex"])
    if a["events"] or b["events"]:
        if aa!=bb:
            warn["wording"]=[list((aa-bb).elements())[:12],list((bb-aa).elements())[:12]]
        def sides(p):
            return [bisect_left(p["cuts"],pos) for pos,_,_ in p["events"]]
        if sides(a)!=sides(b):
            warn["clause"] = [sides(a),sides(b)]
    elif aa!=bb:
        # No overt numbers, names or modal cues: still surface a new opening noun or a lost clause.
        x=[w.casefold() for _,w in a["lex"]]
        y=[w.casefold() for _,w in b["lex"]]
        shared=sum((Counter(x)&Counter(y)).values())
        if max(len(x),len(y))>=3 and shared*3<max(len(x),len(y)):
            warn["rewrite"]=[len(x),len(y),shared]
        elif min(len(x),len(y))>=2 and x[0] not in y and y[0] not in x and x[-1]==y[-1]:
            warn["opening"]=[x[0],y[0]]
    return stop,warn


def optional_note(before,after,warn,rules):
    """Separate low-context fluency changes from identity permutations. Still surface the note."""
    if set(warn) not in ({"order"},{"clause"}):
        return False
    a,b=profile(before,rules),profile(after,rules)
    if a["actors"] or b["actors"] or a["cues"] or b["cues"]:
        return False
    if set(warn)=={"order"} and not a["fixed"] and not b["fixed"]:
        # Do not waive the classic inversion "plants inhibit fungi" → "fungi inhibit plants".
        x=Counter(t.casefold() for _,t in a["lex"])
        y=Counter(t.casefold() for _,t in b["lex"])
        return x!=y and (not (x-y) or not (y-x))
    return (set(warn)=={"clause"} and len(a["fixed"])==1 and a["fixed"][0][0]=="value"
            and abs(len(a["cuts"])-len(b["cuts"]))==1)


def contrast_words(warn):
    """Expose the first distinct operator on each side; the editor must speak to the change."""
    if "cues" not in warn:
        return []
    context={"to","by","from","per","when","within","under","among","but","whereas","between",
             "而","但","然而","正","负","使"}
    left,right=([w for w in seq if w not in context] for seq in warn["cues"])
    if left==right:
        return []
    keys=[]
    for x,y in ((left,right),(right,left)):
        unique=Counter(x)-Counter(y)
        if unique:
            keys.append(next(w for w in x if w in unique))
    if not keys:
        for a,b in zip(left,right):
            if a!=b:
                keys=[a,b]
                break
    return list(dict.fromkeys(keys))


def chain(before,after,items):
    """An author-specified ordered set of literal anchors, with optional bilingual pairs."""
    require(type(items)is list and len(items)>=2, "chain 至少需要两个依次出现的片段")
    old,new=[],[]
    for item in items:
        if type(item)is str:
            item=[item,item]
        require(type(item)is list and len(item)==2 and all(type(s)is str and s.strip() for s in item),
                "chain 元素用逐字片段或 [原片段,改后片段]")
        old.append(item[0])
        new.append(item[1])
    def locate(s,path):
        locations=[]
        end=0
        for word in path:
            i=s.find(word,end)
            if i<0:
                return locations,word
            locations.append(i)
            end=i+len(word)
        return locations,None
    i,err=locate(before,old)
    require(err is None,"原稿 chain 无法顺次定位 "+str(err))
    j,err=locate(after,new)
    if err is not None:
        return {"missing_or_moved":err}
    for x,y in zip(old,new):
        if before.count(x)!=after.count(y):
            return {"multiplicity":[x,y]}
    return {}


def differences(before,after):
    """Minimal token spans for full rewrites; do not pretend these infer reasons."""
    def pieces(s):
        return re.findall(r"[A-Za-z]+(?:['’][a-z]+)?|\d+(?:\.\d+)?|\s+|.",s,re.S)
    a,b=pieces(before),pieces(after)
    out=[]
    matcher=SequenceMatcher(None,a,b,autojunk=max(len(a),len(b))>900)
    for op,i,j,k,l in matcher.get_opcodes():
        if op!="equal":
            out.append(["".join(a[i:j]),"".join(b[k:l])])
    return out
