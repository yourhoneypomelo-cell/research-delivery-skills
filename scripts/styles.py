"""Small, explicit renderers. Names and disambiguation are supplied by the editor."""
import re
from catalog import doi, norm
from paperio import require
from slots import SUPER

DEFAULTS=dict(inline='numeric',left='[',right=']',sep=',',dash='–',compress=3,sort=True,
              listing='number',format='keep',heading='## 参考文献',gap=1,word_super=None)
PRESETS={'author':dict(left='(',right=')',sep='; ',listing='plain',sort=False),
         'super':dict(left='',right='',dash='⁻'),
         'tex':dict(left=r'\cite{',right='}',listing='plain',sort=False),
         'pandoc':dict(left='[',right=']',sep='; ',listing='plain',sort=False)}


def style_of(overrides):
    require(type(overrides)is dict,'style 需为对象')
    s={**DEFAULTS,**PRESETS.get(overrides.get('inline'),{}),**overrides}
    require(s.keys()==DEFAULTS.keys(),'未知样式参数 '+str(set(s)-set(DEFAULTS)))
    require(s['inline'] in ('numeric','author','super','tex','pandoc'),'未知行内样式')
    require(s['listing'] in ('number','plain','dot'),'未知参考表编号')
    require(s['format'] in ('keep','fields','gb-j','apa-j'),'未知条目模板')
    require(type(s['gap'])is int and s['gap']in (1,2),'gap 为 1 或 2')
    require(type(s['compress'])is int and (s['compress']==0 or s['compress']>=2),'compress 设为 0 禁用或至少 2')
    require(type(s['sort'])is bool,'sort 为布尔值')
    require(s['word_super'] is None or type(s['word_super'])is bool,'word_super 取 true、false 或 null')
    for k in ('left','right','sep','dash','heading'):
        require(type(s[k])is str and '\n' not in s[k] and '\r'not in s[k],'样式参数须为单行文本 '+k)
    require(s['sep'] and (s['dash'] or not s['compress']),'需明确分隔符和压缩连接符')
    return s


def runs(nums,style):
    parts=[]
    size=style['compress']
    i=0
    while i<len(nums):
        j=i+1
        while j<len(nums) and nums[j]==nums[j-1]+1:
            j+=1
        if size and j-i>=size:
            parts.append(str(nums[i])+style['dash']+str(nums[j-1]))
        else:
            parts.extend(map(str,nums[i:j]))
        i=j
    return parts


def inline(ids,fields,numbers,s):
    kind=s['inline']
    out=list(ids)
    if s['sort']:
        out.sort(key=numbers.__getitem__)
    if kind in ('numeric','super'):
        joined=s['sep'].join(runs([numbers[k] for k in out],s))
        if kind=='super':
            joined=joined.translate(str.maketrans('0123456789',SUPER))
    else:
        tokens=[]
        for k in out:
            name='label' if kind=='author' else 'key'
            val=fields[k].get(name)
            require(val and (name=='label' or re.fullmatch(r'[\w.:+-]+',val)),k+' 缺少可用的 '+name)
            tokens.append(('@' if kind=='pandoc'else '')+val)
        joined=s['sep'].join(tokens)
    return s['left']+joined+s['right'],out


def entry(k,f,s,warnings):
    """An explicit display overrides templates. Unsupported types need a supplied entry."""
    d=doi(f.get('doi',''))
    template=s['format']
    e=f.get('display') or (f.get('entry') if template=='keep' else None)
    if e:
        e=e.strip()
        if d and d not in e.casefold():
            warnings.append(k+' 成品条目未见原 DOI，核实样式或字段')
        return e
    if template=='fields':
        item=' | '.join(n+'='+re.sub(r'\s+',' ',f[n]) for n in f if n!='abstract')
        require(item,k+' 无可展示字段')
        return item
    require(template!='keep',k+' 缺成品条目，请指定 display，或为期刊选用模板')
    require(norm(f.get('type','')) in ('article','journalarticle','articlejournal','journal','jour','j','期刊','期刊文章','期刊论文'),
            k+' 未确认期刊类型，按文种提供 display')
    for t in ('author','title','journal','year'):
        require(f.get(t),k+' 缺 '+t+'，查原件或提供保留缺口的 display')
    author=f.get('names',f['author']).rstrip(' .')
    if not f.get('names'):
        warnings.append(k+' 用原作者串，核姓名顺序、缩写、分隔及截断')
    y,t,j=f['year'],f['title'].rstrip(' .'),f['journal']
    require(re.fullmatch(r'\d{4}[a-z]?',y),k+' 先核定出版年 '+y)
    v=f.get('volume','')
    n=f.get('issue','')
    p=f.get('pages',f.get('eid',''))
    if not v or not p:
        warnings.append(k+' 缺卷或页/文章号，核实是否在线优先')
    if f.get('doi') and not d:
        warnings.append(k+' DOI 未解析，未写入模板')
    if template=='gb-j':
        b=j+', '+y+(', '+v if v else '')+('('+n+')' if n else '')
        p=re.sub('(?<=\\d)(?:--|–|—)(?=\\d)','-',p)
        return author+'. '+t+'[J]. '+b+(': '+p if p else '')+'.'+(' DOI: '+d+'.' if d else '')
    p=re.sub('(?<=\\d)(?:--?)(?=\\d)','–',p)
    if p and not f.get('pages'):
        p='Article '+p
    return (author+'. ('+y+'). '+t+(' ' if t.endswith(('?','!')) else '. ')+
            '*'+j+(', '+v if v else '')+'*'+('('+n+')' if n else '')+
            (', '+p if p else '')+'.'+(' https://doi.org/'+d if d else ''))


def prefix(num,s):
    return {'number':f'[{num}] ','plain':'','dot':f'{num}. '}[s['listing']]


def authors(text):
    """Split exchange separators outside braces. Preserve group authors with internal 'and'."""
    chunks=[]
    pos=level=0
    for m in re.finditer(r'\\.|[{}]|;|\s+and\s+',text):
        if m[0]=='{':
            level+=1
        elif m[0]=='}':
            level-=1
            require(level>=0,'作者字段花括号不配对')
        elif not level and not m[0].startswith('\\'):
            chunks.append(text[pos:m.start()].strip())
            pos=m.end()
    require(level==0,'作者字段花括号不配对')
    chunks.append(text[pos:].strip())
    return [x for x in chunks if x]


def exported(order,fields,kind):
    """Field-limited interchange. Always retain the original snapshot for non-exported data."""
    chunks=[]
    keys=set()
    for k in order:
        f=fields[k]
        typ=norm(f.get('type',''))
        require(f.get('title') and typ,k+' 导出前补齐题名与文种')
        code=next(((b,r)for ts,b,r in [
            (('article','journalarticle','articlejournal','journal','jour','j','期刊','期刊论文'),'article','JOUR'),
            (('conference','inproceedings','conferencepaper','conf','cpaper','paperconference','会议论文'),'inproceedings','CPAPER'),
            (('book','专著'),'book','BOOK'),(('misc','gen','preprint','unpublished','预印本'),'misc','GEN'),
            (('report','techreport','rprt','报告'),'techreport','RPRT')] if typ in ts),None)
        require(code,k+' 文种需手工映射后导出')
        key=f.get('key')or k
        require(key not in keys and re.fullmatch(r'[\w.:+-]+',key),k+' 键冲突或不适合交换 '+key)
        keys.add(key)
        people=authors(f.get('author',''))
        data={name:f[name] for name in ('title','author','journal','year','volume','issue','pages','doi','url','publisher','abstract')if f.get(name)}
        if 'doi'in data:
            require(doi(data['doi']),k+' DOI 形式异常，先修字段')
            data['doi']=doi(data['doi'])
        if 'author'in data:
            data['author']=' and '.join(people)
        if f.get('version'):
            data['version']=f['version']
        elif typ in ('preprint','预印本'):
            data['version']=f['type']
        if kind=='bib':
            for name in ('eid','pmid','title_alt'):
                if f.get(name):
                    data[name]=f[name]
            mapping={'issue':'number','journal':'booktitle' if code[0]=='inproceedings' else 'journal'}
            lines=['@'+code[0]+'{'+key+',']
            for name,val in data.items():
                val=re.sub(r'\s+',' ',val)
                depth=0
                for c in val:
                    depth+=(c=='{')-(c=='}')
                    require(depth>=0,k+' 花括号不配对')
                require(depth==0,k+' 花括号不配对')
                lines.append('  '+mapping.get(name,name)+' = {'+val+'},')
            lines.append('}')
        else:
            lines=['TY  - '+code[1],'ID  - '+key]
            lines+=['AU  - '+n for n in people if n]
            for tag,name in [('TI','title'),('JO','journal'),('PY','year'),('VL','volume'),('IS','issue'),
                             ('SP','pages'),('DO','doi'),('UR','url'),('PB','publisher'),('AB','abstract'),('M3','version')]:
                if name in data:
                    v=re.sub(r'\s+',' ',data[name])
                    m=re.fullmatch(r'(\w+)(?:--?|–)(\w+)',v) if tag=='SP' else None
                    if m:
                        lines.extend(['SP  - '+m[1],'EP  - '+m[2]])
                    else:
                        lines.append(tag+'  - '+v)
            lines.append('ER  -')
        chunks.append('\n'.join(lines))
    return '\n\n'.join(chunks)+'\n'
