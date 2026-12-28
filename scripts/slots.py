"""Separate original labels from record IDs and editable citation occurrences."""
import re
from collections import defaultdict
from bisect import bisect_right
from catalog import ITEM, make_record, signals, norm
from paperio import require

HEAD = re.compile(r'^\s*(?:#{1,6}\s*)?(?:\d+(?:[.．]\d+)*[.、]?\s*)?(?:\*{0,2})(参考文献|引用文献|主要参考文献|references(?: cited)?|bibliography|literature cited)(?:\*{0,2})[：:]?\s*$',re.I)
STOP = re.compile(r'^\s*(?:#{1,6}\s+|(?:appendi[xc]|supplement|acknowledge?ments?|footnotes?|endnotes?|author contributions|附录|附表|补充材料|致谢|利益冲突|作者贡献|注释|脚注|尾注))',re.I)
MARK = re.compile(r'\{\{(c\d+|refs|\+[A-Za-z0-9_-]+:[br]\d+(?:,[br]\d+)*)\}\}')
NUM = r'\d{1,6}(?:[ \t]*[-–—−~～至][ \t]*\d{1,6})?(?:[ \t]*[,，、;；][ \t]*\d{1,6}(?:[ \t]*[-–—−~～至][ \t]*\d{1,6})?)*'
SUPER='⁰¹²³⁴⁵⁶⁷⁸⁹'
SCAN = re.compile(
    r'(?P<tex>\\(?P<cmd>(?:auto|text|par|super|foot|no)?cite[pt]?\*?)(?:\[[^\n\]]*\]){0,2}\{(?P<keys>[^{}\n]+)\})'
    r'|(?P<pandoc>\[[ \t]*-?@[^\[\]\n]+?\])'
    r'|(?P<bridge>[\[［【]\s*(?P<lo>\d{1,6})\s*[\]］】]\s*[-–—−~～至]\s*[\[［【]\s*(?P<hi>\d{1,6})\s*[\]］】])'
    r'|(?P<locator>[\[［【]\s*(?P<locnum>\d{1,6})\s*(?:[,，]\s*(?:pp?\.?|页|第)|[:：])\s*\d+(?:[-–—]\d+)?页?\s*[\]］】])'
    r'|(?P<bracket>[\[［【][ \t]*(?P<num>'+NUM+r')[ \t]*[\]］】])'
    r'|(?P<caret>\^(?P<ca>'+NUM+r')\^)'
    r'|(?P<sup>[¹²³⁴⁵⁶⁷⁸⁹⁰]+(?:[,，⁻–][¹²³⁴⁵⁶⁷⁸⁹⁰]+)*)'
    r'|(?P<ay>[(（][^()\n（）]{0,75}?(?:19|20)\d{2}[a-z]?(?:[,，;；][^()\n（）]{0,80})?[)）])'
    r'|(?P<note>\[\^[^\]\n]{1,60}\])'
    r'|(?P<gap>\[(?:citation needed|cite|ref\??|缺引|需引|待引|待补|需引用|citation|\?+)\])',re.I)
WATCH = re.compile(r'(?:[\[［【]\s*(?:\d|[@^?]|[A-Za-z]+\d)|\\[a-z]*cite\w*|(?:19|20)\d\d[a-z]?\s*[)）]|(?<!\w)@\w+|[⁰¹²³⁴⁵⁶⁷⁸⁹]|\^\[|待(?:补|引)|缺引|需引|citation needed|\(\d{1,3}\)|【.{1,14}】)',re.I)


def line_positions(text):
    return [0]+[m.end()for m in re.finditer('\n',text)]


def coordinate(starts, pos):
    n=bisect_right(starts,pos)
    return n,pos-starts[n-1]+1


def bib_bounds(lines, setting, warnings):
    """Zero based, exclusive end. Keep original heading and any following sections."""
    if setting=='none':
        return None
    if setting!='auto':
        m=re.fullmatch(r'(\d+):(\d+)',setting)
        require(m,'--refs 需为 auto、none 或条目首行:末行（含末行，不含标题）')
        lo,hi=int(m[1])-1,int(m[2])
        require(0<=lo<hi<=len(lines) and lines[lo].strip() and lines[hi-1].strip(),'参考表行号有误或边界空白')
        return lo,hi
    found=[i for i,s in enumerate(lines) if HEAD.fullmatch(s)]
    require(len(found)<=1,'多处参考表标题，请指定 --refs 条目首行:末行 或分章处理')
    if not found:
        return None
    lo=found[0]+1
    while lo<len(lines) and not lines[lo].strip():
        lo+=1
    require(lo<len(lines) and ITEM.match(lines[lo]),'未识别编号表，显式指定 --refs 起:止（无编号每行一条），空表用 none 并检查标题')
    hi=lo
    while hi<len(lines):
        line=lines[hi]
        if not line.strip() or ITEM.match(line):
            hi+=1
        elif STOP.match(line) or line.lstrip().startswith('[^'):
            break
        else:
            raise ValueError(f'L{hi+1} 可能是续行或附文，显式指定 --refs 条目首行:末行')
    while hi>lo and not lines[hi-1].strip():
        hi-=1
    return lo,hi


def bib_rows(lines,bounds,records,warnings):
    lo,hi=bounds
    numbered=bool(ITEM.match(lines[lo]))
    rows=[]
    for p in range(lo,hi):
        raw=lines[p]
        if not raw.strip():
            continue
        m=ITEM.match(raw)
        if m:
            require(numbered,'无编号表混入编号项，请先拆开')
            rows.append([p,p,next(x for x in m.groups()[:3] if x),m[4]])
        elif not numbered:
            rows.append([p,p,'',raw.strip()])
        else:
            rows[-1][1]=p
            rows[-1][-1]+=' '+raw.strip()
            warnings.append(f'L{p+1} 并入上一书目，确认续行边界')
    for j,(a,b,number,entry) in enumerate(rows,1):
        fields={'entry':entry}
        if number:
            fields['number']=str(int(number))
        loc='draft L'+str(a+1)+('–'+str(b+1) if a!=b else '')
        records['b'+str(j)]=make_record(loc,fields,'\n'.join(lines[a:b+1]),warnings)
    if not numbered:
        warnings.append('文末无显式序号，未按行序猜配引用')


def expand_numbers(raw):
    s=raw.translate(str.maketrans(SUPER+'⁻','0123456789-'))
    nums=[]
    for part in re.split(r'[,，、;；]',s):
        v=list(map(int,re.split(r'[-–—−~～至]',part)))
        if not (1<=v[0]<=v[-1] and v[-1]-v[0]<=500):
            return []
        nums.extend(str(n)for n in range(v[0],v[-1]+1))
        if len(nums)>1500:
            return []
    return nums


def aliases(records):
    bynum=defaultdict(list)
    bykey=defaultdict(list)
    embedded=any(k.startswith('b') for k in records)
    for k,r in records.items():
        f=r['f']
        if f.get('number') and (not embedded or k.startswith('b')):
            val=f['number']
            bynum[str(int(val)) if val.isdecimal()else val].append(k)
        if f.get('key'):
            bykey[f['key']].append(k)
    return dict(bynum),dict(bykey)


def author_year(line,m,features):
    """Only narrow the worklist. A year match alone does not resolve a record."""
    pieces=re.split(r'[;；]',m[0][1:-1])
    hints=[]
    for block in pieces:
        yy=re.findall(r'(?:19|20)\d{2}',block)
        if not yy:
            continue
        before=norm(block[:block.find(yy[0])]) or norm(line[max(0,m.start()-30):m.start()])
        author=re.sub(r'(?:etal|等著|等)$','',before)
        hits=[]
        for k,s in features.items():
            if s['year']not in yy:
                continue
            a=s['author']
            if (a and len(a)>=2 and a in author) or (author and
                    (author in a or author in s['entry'])):
                hits.append(k)
        hints.append(hits)
    return hints


def manual_risk(line,m,numbers):
    kind=m.lastgroup
    before=line[:m.start()]
    after=line[m.end():]
    if kind in ('ay','note','gap'):
        return '作者年/注号/占位需确认'
    if kind=='locator':
        return '页码或切片，若为引文须保留定位'
    if kind=='tex' and (m['cmd'].startswith('nocite') or '[' in m[0] or '%' in before):
        return 'TeX 注释、定位参数或隐式引用'
    if kind=='pandoc' and not re.fullmatch(r'\[\s*@[\w:.+-]+(?:\s*;\s*@[\w:.+-]+)*\s*\]',m[0]):
        return 'Pandoc 含前后缀或页码'
    if kind in ('sup','caret','word'):
        return '上标可能是幂或注号'
    if kind in ('bracket','bridge'):
        if not numbers or max(map(int,numbers))>=1800 or re.search(r'\b0\d',m[0]):
            return '年号、异常范围或前导零'
        if (after.startswith(('(',':','](')) or before.endswith(('!','\\','](')) or
            (kind=='bridge' and (before.endswith(('–','—','-'))or re.match(r'\s*[-–—]\s*[\[［【]',after))) or
            re.search(r'(?:区间|数组|置信|索引|范围|矩阵|CI|interval|range|array|eq\.?|式|图|表)\s*$',before,re.I)):
            return '可能为链接、数据或交叉引用'
        if (before.count(chr(96))%2 or before.count('$')%2 or
                dict(zip('[［【',']］】'))[m[0][0]]!=m[0][-1]):
            return '行内代码、公式或括号不配对'
    return ''


class Superscript:
    """Expose separately styled Word run text as a candidate, never an automatic match."""
    lastgroup='word'

    def __init__(self,line,start,end):
        self.span=(start,end)
        self.value=line[start:end]

    def start(self):
        return self.span[0]

    def end(self):
        return self.span[1]

    def __getitem__(self,k):
        return self.value


def tokenize(text,bounds,records,warnings,word=None):
    require(not re.search(r'\{\{(?:c\d+|\+|refs\}\})',text),'原稿含保留标记 {{c数字}}、{{+ 或 {{refs}}，先在副本转义')
    lines=text.split('\n')
    num,key=aliases(records)
    slots={}
    body=[]
    hints=[]
    native=defaultdict(list)
    features={k:signals(r['f'])for k,r in records.items()}if any(m.lastgroup=='ay'for m in SCAN.finditer(text))else {}
    for n,i,j in (word or {}).get('sup',[]):
        native[n].append((i,j))
    code=False
    for line_no,line in enumerate(lines,1):
        if bounds and bounds[0]<=line_no-1<bounds[1]:
            if line_no-1==bounds[0]:
                body.append('{{refs}}')
            continue
        if re.match(r'^\s*(?:\x60{3,}|~~~)',line):
            code=not code
        if code:
            body.append(line)
            if WATCH.search(line):
                hints.append(f'L{line_no} 代码块跳过')
            continue
        def replace(m):
            sid='c'+str(len(slots)+1)
            kind=m.lastgroup
            if kind=='tex':
                old=[s.strip() for s in m['keys'].split(',')]
            elif kind=='pandoc':
                old=re.findall(r'@([\w:.+-]+)',m[0])
            elif kind=='bridge':
                old=expand_numbers(m['lo']+'-'+m['hi'])
            elif kind=='locator':
                old=expand_numbers(m['locnum'])
            elif kind in ('bracket','caret','sup','word'):
                old=expand_numbers(m['num'] or m['ca'] or m[0])
            else:
                old=[]
            table=key if kind in ('tex','pandoc') else num
            opts=[table.get(s,[])for s in old]
            if kind=='ay':
                opts=author_year(line,m,features)
            risk=manual_risk(line,m,old)
            unique=bool(opts and all(len(v)==1 for v in opts))
            if not risk and not unique:
                risk='未唯一对应旧条目'
            slots[sid]=dict(line=line_no,col=m.start()+1,raw=m[0],kind=kind,old=old,options=opts,
                             default=[v[0]for v in opts]if unique and not risk else [],risk=risk,
                             context=line[max(0,m.start()-65):m.end()+28])
            return '{{'+sid+'}}'
        matches=list(SCAN.finditer(line))
        for start,end in native[line_no]:
            if (re.fullmatch(NUM,line[start:end]) and
                    not any(m.start()<end and m.end()>start for m in matches)):
                matches.append(Superscript(line,start,end))
        parts=[]
        pos=0
        for m in sorted(matches,key=lambda m:m.start()):
            parts.extend([line[pos:m.start()],replace(m)])
            pos=m.end()
        out=''.join(parts)+line[pos:]
        if WATCH.search(out):
            hints.append(f'L{line_no} 未自动定位 {out[:115]}')
        body.append(out)
    return '\n'.join(body), slots, hints


def inventory_text(doc):
    lines=['手工核定范围、旧号与疑点。? 必须决定，~ 仅候选。L 为原稿行号，Word 为段序。']
    lines.extend('F'+str(x['number'])+' '+x['file']+' '+x['pointer'] for x in doc['sources'])
    lines.extend('L%d–%d %s %s'%(b['first'],b['last'],b['pointer'],b['identifier']or '') for b in doc.get('blocks',[]))
    if doc['bounds']:
        lines.append('文末条目 L%d–%d'%(doc['bounds'][0]+1,doc['bounds'][1]))
    else:
        lines.append('未分离内嵌条目，若有表请重扫 --refs 首行:末行')
    for n,w in enumerate(doc['warnings'],1):
        lines.append('! w'+str(n)+' '+w)
    for w in doc['hints']:
        lines.append('! '+w)
    for k,s in doc['slots'].items():
        target=','.join(s['default']) or '? '+s['risk']+' '+str(s['options'])
        lines.append('%s L%d.%d %s → %s | %s'%(k,s['line'],s['col'],s['raw'],target,s['context']))
    touched={x for s in doc['slots'].values()for x in s['default']}
    for k,r in doc['records'].items():
        f=r['f']
        summary=' | '.join(str(f[t])for t in ('number','key','entry','type','year','author','title','journal','doi','version') if f.get(t))
        lines.append(('* 'if k in touched else '- ')+k+' '+r['loc']+' '+summary[:300])
    for c in doc['pairs']:
        lines.append('~ '+c['a']+' / '+c['b']+' 同或近 '+','.join(c['match'])+' 异 '+(','.join(c['diff'])or '未检出')+(' 弱线索'if c['weak']else ''))
    return '\n'.join(lines)+'\n'
