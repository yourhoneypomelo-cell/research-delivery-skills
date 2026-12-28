"""Read local library snapshots. Candidate edges are suggestions, never equivalence."""
import csv
import io
import re
import unicodedata
from difflib import SequenceMatcher
from itertools import combinations
from urllib.parse import unquote
from paperio import decode, encode, require, get, source

FIELDS = {
    'key': 'id key citekey citationkey bibtexkey recordid refid sourceid 文献id 文献编号',
    'number': 'no numberintext oldno oldnumber oldid refno refnum refnumber index 序号 原编号 编号',
    'type': 'type itemtype entrytype publicationtype referencetype 文献类型 类型',
    'author': 'author authors creator creators au 作者 责任者',
    'title': 'title articletitle ti 题名 标题 篇名 论文题名 论文标题',
    'title_alt': 'titlealt alttitle alternativetitle translatedtitle englishtitle titleen titlezh 标题译文 英文题名 中文题名',
    'year': 'year issued date publicationdate publicationyear pubyear py 年份 年 出版年 发表时间',
    'journal': 'journal journaltitle containertitle publicationtitle source booktitle periodical 来源 来源期刊 刊名 期刊 期刊名 文献来源',
    'volume': 'volume vol 卷 卷号', 'issue': 'issue number 期 期号',
    'pages': 'pages page pagerange 页 页码', 'doi': 'doi digitalobjectidentifier',
    'url': 'url link 网址 链接', 'version': 'version status edition 版本',
    'abstract': 'abstract summary 摘要', 'publisher': 'publisher 出版社',
    'entry': 'formattedreference formatted entry reference fullreference rawentry 条目 参考文献',
    'pmid':'pmid pubmedid', 'eid':'elocationid articlenumber eid 文章号',
}
ALIAS = {a:k for k,v in FIELDS.items() for a in v.split()}
DT = re.compile(r'10\.\d{4,9}/[^\s<>"]+', re.I)
ITEM = re.compile(r"^\s{0,3}(?:[-*]\s*)?(?:[\[［【]\s*(\d{1,6})\s*[\]］】]|\((\d{1,6})\)|(\d{1,6})[.、)．](?!\d))\s*(.*)$")
RIS = dict(TY='type',ID='key',AU='author',A1='author',TI='title',T1='title',PY='year',Y1='year',
           JO='journal',JF='journal',T2='journal',JA='journal',VL='volume',IS='issue',DO='doi',
           UR='url',AB='abstract',N2='abstract',PB='publisher',M3='version')
END = {'0':'type','A':'author','T':'title','D':'year','J':'journal','V':'volume','N':'issue',
       'P':'pages','R':'doi','U':'url','X':'abstract','F':'key','I':'publisher'}
CN = dict(RTY='type',A1='author',T1='title',JF='journal',YR='year',VL='volume',IS='issue',
          OP='pages',DO='doi',AB='abstract',UL='url',RT='type',JO='journal',TI='title',AD='address',
          AU='author',SO='journal',YE='year',VO='volume',NO='issue',PA='pages',DI='doi',UR='url')


def norm(x):
    return ''.join(c for c in unicodedata.normalize('NFKC', str(x)).casefold() if c.isalnum())


def doi(x):
    """Conservative equality key. Do not strip arbitrary balanced parentheses."""
    d = re.sub(r'(?i)^(?:doi\s*[:：]\s*|https?://(?:dx\.)?doi\.org/)+', '', x.strip())
    d = unquote(d).strip().rstrip(".,;。，；").casefold()
    while d.endswith(")") and d.count(')') > d.count('('):
        d = d[:-1]
    if DT.fullmatch(d) and not re.search(r'10\.\d{4,9}/',d[3:]):
        return d
    return ''


def value(v):
    if v is None:
        return ''
    if isinstance(v,dict):
        if 'date-parts' in v:
            parts=v['date-parts']
            if type(parts)is list and parts and type(parts[0])is list and parts[0] and parts[0][0]is not None:
                return str(parts[0][0])
            return ''
        if 'literal' in v:
            return str(v['literal'])
        if 'family' in v:
            return ', '.join(str(v[x]) for x in ('family','given') if v.get(x))
        return encode(v)
    if isinstance(v,list):
        return '; '.join(value(a) for a in v if a is not None)
    return str(v).strip()


def flatten(obj, warnings, loc):
    fields = {}
    for k,v in obj.items():
        name = ALIAS.get(norm(k))
        if not name:
            continue
        txt = value(v)
        if name=='year' and not txt and isinstance(v,dict):
            warnings.append(loc+' 日期字段不全，不能推定年份')
        if name and txt:
            if name in fields and fields[name]!=txt:
                warnings.append(f'{loc} 两个 {name} 字段冲突，核实原记录')
            else:
                fields[name] = txt
    return fields


def make_record(loc, fields, raw, warnings):
    f = {k:value(v) for k,v in fields.items() if value(v)}
    for k in ('entry','title','author'):
        if k in f:
            f[k]=re.sub(r'\s+',' ',f[k])
    entry = f.get('entry','')
    urls = DT.findall(entry)
    if not f.get('doi') and len(urls)==1:
        f['doi'] = doi(urls[0])or urls[0]
    elif f.get('doi') and urls and doi(f['doi']) not in (doi(v) for v in urls):
        warnings.append(loc+' DOI 字段与条目所示不符，须按原文确定归属')
    if not f.get('doi') and re.match(r'(?i)https?://(?:dx\.)?doi\.org/',f.get('url','')):
        f['doi'] = f['url']
    if len(urls)>1:
        warnings.append(loc+' 条目中有多个 DOI 候选，核实归属')
    if f.get('doi') and not doi(f['doi']):
        warnings.append(loc+' DOI 形式异常，不可据此确认身份')
    if not f.get('title') and not entry:
        warnings.append(loc+' 缺题名和成品条目')
    return dict(loc=loc, f=f, raw=raw)


def bibtex(s, warnings):
    """Parse literal BibTeX values, including nested braces and commas. No macro evaluation."""
    pos = 0
    start = re.compile(r'(?im)^[ \t]*@([a-z]+)\s*([({])')
    while True:
        m = start.search(s,pos)
        if not m:
            break
        i = m.end()
        line = 'L'+str(1+s.count('\n',0,m.start()))
        typ = m[1]
        opener = m[2]
        closer = '}' if opener=='{' else ')'
        depth = 0
        quote = False
        raw_parts = []
        j = i
        while i < len(s):
            ch = s[i]
            if ch=='\\':
                i += 2
                continue
            if depth==0 and ch=='"':
                quote = not quote
            elif ch=='{':
                depth += 1
            elif ch=='}' and depth:
                depth -= 1
            elif not quote and not depth and ch in (',', closer):
                raw_parts.append(s[j:i].strip())
                j=i+1
                if ch==closer:
                    break
            i+=1
        require(i<len(s),line+' BibTeX 记录未闭合，检查引号和花括号')
        pos=i+1
        if typ.lower() in ('comment','preamble','string'):
            warnings.append(line+' 不展开 @'+typ)
            continue
        require(raw_parts and raw_parts[0],line+' BibTeX 缺键')
        fields={'type':typ,'key':raw_parts[0]}
        for item in raw_parts[1:]:
            if not item:
                continue
            name,eq,val=item.partition('=')
            require(eq and name.strip(),line+' BibTeX 字段需手查 '+item[:55])
            name=name.strip().lower()
            require(name not in fields,line+' 书目字段重名 '+name)
            val=val.strip()
            if (val.startswith('{') and val.endswith('}')) or (val.startswith('"') and val.endswith('"')):
                val=val[1:-1]
            elif not val.isdigit():
                warnings.append(line+' 未解 BibTeX 常量 '+name)
            if re.search(r'[}"]\s*#|#\s*[{"]',val):
                warnings.append(line+' 未解 BibTeX 拼接 '+name)
            fields[name]=val
        yield line,flatten(fields,warnings,line),s[m.start():pos]


def tagged(s, kind, warnings):
    if kind=='ris':
        rx, table, first = re.compile(r'^([A-Z0-9]{2})\s*-\s?(.*)$'),RIS,'TY'
    elif kind=='end':
        rx, table, first = re.compile(r'^%(\S)\s+(.*)$'),END,'0'
    else:
        rx, table, first = re.compile(r'^([A-Z0-9]{2,3})\s+(.*)$'),CN,'RT'
    rows = s.splitlines()
    entries=[]
    def finish():
        loc='L'+str(entries[0][0]+1)+'–'+str(entries[-1][3]+1)
        f, authors={},[]
        for _,tag,txt,_ in entries:
            if not txt.strip():
                continue
            if tag in ('SP','EP') and kind=='ris':
                f[tag]=txt
                continue
            name = table.get(tag)
            if name=='author':
                authors.append(txt)
            elif name:
                if name not in f:
                    f[name]=txt
                elif f[name]!=txt:
                    warnings.append(loc+' 重复字段 '+name+'，需核实')
        if authors:
            f['author']='; '.join(authors)
        if 'SP' in f or 'EP' in f:
            if 'SP' not in f:
                warnings.append(loc+' 只有结束页')
            f['pages']='-'.join(f.pop(p) for p in ('SP','EP') if p in f)
        return loc,f,'\n'.join(rows[entries[0][0]:entries[-1][3]+1])
    for i,row in enumerate(rows):
        m=rx.match(row.strip())
        if not m:
            if entries and row.strip():
                entries[-1][2]+=' '+row.strip()
                entries[-1][3]=i
            elif row.strip():
                warnings.append(f'L{i+1} 未识别的前置行')
            continue
        tag,txt=m.groups()
        if tag==first and entries:
            if kind=='ris':
                warnings.append(f'L{i+1} 上条缺 ER')
            yield finish()
            entries=[]
        entries.append([i,tag,txt,i])
        if kind=='ris' and tag=='ER':
            yield finish()
            entries=[]
    if entries:
        if kind=='ris':
            warnings.append('末条缺 ER')
        yield finish()


def table_data(rows, warnings):
    header=None
    last=0
    for row in rows:
        loc='L'+str(last+1)
        last=rows.line_num
        if not row:
            continue
        if header is None:
            header=[h.strip() for h in row]
            require(len(header)==len(set(header)) and len(header)>1,'表头重复或分隔符不对')
            continue
        require(len(header)==len(row),loc+' 列数与表头不符')
        obj=dict(zip(header,row))
        yield loc,flatten(obj,warnings,loc),obj


def load_library(spec, path, warnings):
    _,_,ptr = spec.partition('::')
    s = source(path).read_text(encoding='utf-8-sig')
    require('\x00' not in s, '文献库须为 UTF-8 文本')
    ext=path.suffix.lower()
    if ext=='.json' or ptr:
        obj=get(decode(s),ptr)
        if type(obj)is dict:
            for k in ('items','records','references','library'):
                if type(obj.get(k))is list:
                    obj=obj[k]
                    ptr+='/'+k
                    break
        if type(obj)is dict and any(ALIAS.get(norm(k))in ('title','entry')for k in obj):
            yield ptr or '<root>',flatten(obj,warnings,ptr or '<root>'),obj
            return
        require(type(obj)is list,'需要数组，可指定 library.json::/records')
        data=((ptr+'/'+str(i),r) for i,r in enumerate(obj))
    elif ext in ('.ndjson','.jsonl'):
        data=(('L'+str(i),decode(t))for i,t in enumerate(s.splitlines(),1)if t.strip())
    else:
        data=None
    if data is not None:
        for loc,row in data:
            if type(row)is str and row.strip():
                m=ITEM.match(row)
                f={'number':next(x for x in m.groups()[:3] if x),'entry':m[4]} if m else {'entry':row}
                yield loc,f,row
                continue
            require(type(row)is dict,'记录不是对象 '+loc)
            yield loc, flatten(row,warnings,loc),row
    elif ext in ('.csv','.tsv'):
        yield from table_data(csv.reader(io.StringIO(s),delimiter=',' if ext=='.csv' else '\t',strict=True),warnings)
    elif ext in ('.bib','.bibtex') or re.search(r'(?im)^\s*@[a-z]+\s*[{(]',s):
        yield from bibtex(s,warnings)
    elif ext=='.ris' or re.search(r'(?m)^TY\s*-',s):
        yield from tagged(s,'ris',warnings)
    elif ext in ('.enw','.endnote') or re.search(r'(?m)^%0\s+',s):
        yield from tagged(s,'end',warnings)
    elif re.search(r'(?m)^RT\s+',s):
        yield from tagged(s,'cn',warnings)
    else:
        warnings.append('纯文本库按一行一条读取，核对换行和条数')
        for i,row in enumerate(s.splitlines(),1):
            if row.strip():
                m=ITEM.match(row)
                f={'number':next(x for x in m.groups()[:3]if x),'entry':m[4]} if m else {'entry':row}
                yield 'L'+str(i), f,row


def signals(f):
    years = re.findall(r'(?<!\d)(?:18|19|20)\d\d(?!\d)',f.get('year')or DT.sub('',f.get('entry','')))
    kind=' '.join(f.get(k,'') for k in ('type','version','journal','entry')).casefold()
    roles=set()
    for name,pat in [('preprint',r'pre[ -]?print|arxiv|预印'),('conference',r'conference|proceedings|会议|\[c\]'),
                     ('journal',r'journal|^article\b|期刊|\[j\]|正式版|^jour\b'),
                     ('notice',r'correction to|erratum|retract|withdraw|勘误|撤稿|更正通知')]:
        if re.search(pat,kind):
            roles.add(name)
    if re.search(r'(?i)^(?:correction to|erratum|retraction(?: notice)?|勘误|撤稿|更正通知)',f.get('title','')):
        roles.add('notice')
    if 'preprint' in roles and 'journal' in roles and not f.get('journal') and '正式版'not in kind:
        roles.discard('journal')
    auth=f.get('author','')
    return {'doi':doi(f.get('doi','')),'year':years[0] if years else '',
            'title':norm(f.get('title','')), 'alt':norm(f.get('title_alt','')),
            'entry':norm(f.get('entry','')), 'author':norm(re.split(r'(?i)\s+and\s+|[;；,，]',auth)[0]),
            'roles':sorted(roles),'journal':norm(f.get('journal','')), 'pmid':norm(f.get('pmid',''))}


def close_title(a,b):
    if min(len(a),len(b))<5 or max(len(a),len(b))>500:
        return False
    ratio=SequenceMatcher(None,a,b,autojunk=False)
    return ratio.real_quick_ratio()>=0.84 and ratio.quick_ratio()>=0.84 and ratio.ratio()>=0.84


def compare(a,b):
    hits, conflicts=[],[]
    for k in ('doi','pmid','year','author','journal'):
        if a[k] and b[k]:
            if a[k]==b[k]:
                hits.append(k)
            elif k!='author' or not (a[k].startswith(b[k])or b[k].startswith(a[k])):
                conflicts.append(k)
    if a['roles'] and b['roles'] and set(a['roles'])!=set(b['roles']):
        conflicts.append('version')
    elif ('notice'in a['roles'])!=('notice'in b['roles']):
        conflicts.append('version')
    if a['title'] and b['title']:
        if a['title']==b['title']:
            hits.append('title')
        elif a['title']==b['alt'] or b['title']==a['alt']:
            hits.append('alt')
        elif close_title(a['title'],b['title']):
            hits.append('near_title')
        else:
            conflicts.append('title')
    if a['entry'] and a['entry']==b['entry']:
        hits.append('entry')
    for x,y in ((a,b),(b,a)):
        if x['entry'] and any(len(t)>=4 and t in x['entry'] for t in (y['title'],y['alt'])):
            hits.append('title_in_entry')
            break
    return hits,conflicts


def candidates(records, warnings):
    feats={k:signals(r['f'])for k,r in records.items()}
    if len(feats)<=320:
        pairs=combinations(records,2)
    else:
        warnings.append('大库仅比较同标识、题名、题名前缀或首作者年的候选，另按译名和原条目查漏')
        groups={}
        for k,f in feats.items():
            for key in ('doi','pmid','title','alt','entry','prefix','author_year'):
                v=(f['title'][:10] if key=='prefix' else
                   f['author']+f['year'] if key=='author_year' else f[key])
                if v:
                    groups.setdefault(('title' if key=='alt' else key,v),[]).append(k)
        pairs=set()
        for v in groups.values():
            keys=list(dict.fromkeys(v))
            pairs.update(combinations(keys,2)if len(keys)<90 else zip(keys,keys[1:]))
        pairs=sorted(pairs)
    out=[]
    for i,j in pairs:
        hits,conflicts=compare(feats[i],feats[j])
        strong=set(hits)-{'author','year','journal'}
        if strong or {'author','year'}<=set(hits):
            out.append(dict(a=i,b=j,match=hits,diff=conflicts,weak=not strong))
    return out
