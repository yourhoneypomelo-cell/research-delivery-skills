"""Re-read emitted files without the renderer. Reconstruct the graph in both directions."""
from collections import defaultdict
import re
from catalog import load_library,doi
from styles import authors
from paperio import load, require, digest, relative, source, folder
from slots import SUPER, MARK, coordinate, line_positions


def read_body(file):
    if file.suffix.lower()=='.docx':
        from wordpatch import extract
        return extract(file)[0]
    return source(file).read_text(encoding='utf-8-sig')


def decode_mark(text,s,library):
    left,right=s['left'],s['right']
    require(text.startswith(left)and text.endswith(right),'括号与样式不一致 '+text)
    core=text[len(left):len(text)-len(right)]
    parts=core.split(s['sep'])
    out=[]
    if s['inline']in ('numeric','super'):
        for part in parts:
            if s['inline']=='super':
                part=part.translate(str.maketrans(SUPER,'0123456789'))
            values=part.split(s['dash'])if s['compress']else [part]
            require(len(values)in (1,2) and all(v.isdecimal()for v in values),'无法读回数字标记 '+text)
            a,b=int(values[0]),int(values[-1])
            require(1<=a<=b<=len(library),'成稿悬空号 '+text)
            require(len(values)==1 or b-a+1>=s['compress'],'不符合范围压缩设置 '+text)
            out.extend(library[n-1]['id']for n in range(a,b+1))
    else:
        field='label' if s['inline']=='author' else 'key'
        pre='@'if s['inline']=='pandoc'else ''
        lookup={pre+r['fields'].get(field,''):r['id']for r in library}
        for part in parts:
            require(part in lookup,'未找到标注 '+part+'，检查分隔符是否与标签内标点重叠')
            out.append(lookup[part])
    return out


def verify_graph(body,ref_text,r,library):
    s=r['style']
    rows=r['references']
    require(not MARK.search(body),'成稿残留内部标记')
    expect=[row['id']for row in rows]
    require(expect==[row['id']for row in library] and len(set(expect))==len(expect),'清洗库与文末次序不同或主键重复')
    lines=body.split('\n')
    starts=line_positions(body)
    pure=ref_text[:-1]if ref_text.endswith('\n') else ref_text
    bib_lines=pure.split('\n'*s['gap'])if pure else []
    require(len(bib_lines)==len(rows),'文后表条数异常')
    offset=r['bib_offset']
    if offset is not None:
        require(body[offset:offset+len(pure)]==pure,'文末与独立列表不同步')
    else:
        require(not rows or r['placement']=='separate','应有文末表但未定位')
    back=defaultdict(list)
    by_slot={}
    for c in r['changes']:
        sid,line,col=c['slot'],c['line'],c['col']
        require(sid not in by_slot,'引用点重复 '+sid)
        by_slot[sid]=c
        require(1<=line<=len(lines)and coordinate(starts,c['offset'])==(line,col),'行列不匹配 '+sid)
        text=c['new']
        require(lines[line-1][col-1:col-1+len(text)]==text,'成稿引用显示不一致 '+sid)
        if c['ids']:
            require(offset is None or not (offset<=c['offset']<offset+len(pure)),sid+' 错入文末表')
            form=s if c.get('wrap')is None else {**s,'left':c['wrap'][0],'right':c['wrap'][1]}
            found=decode_mark(text,form,library)
            require(found==c['ids'] and len(found)==len(set(found)),sid+' 号到记录反解不一致 '+str(found))
            for k in found:
                back[k].append(sid)
        elif c['action']=='delete':
            require(not text,'删引后有残留 '+sid)
        elif c['action']=='ignore':
            require(text==c['old']['raw'],'非引文对象被改动 '+sid)
        else:
            require(c['action']=='hold'and sid in text,'未隔离悬空标记 '+sid)
    for n,(row,display) in enumerate(zip(rows,bib_lines),1):
        key=row['id']
        require(row['position']==n and row['sites']==back[key],key+' 反向索引不符')
        prefix={'number':'[%d] '%n,'dot':'%d. '%n,'plain':''}[s['listing']]
        require(display==prefix+row['entry']==row['rendered'],key+' 条目或序号不符')
        if offset is not None:
            require(lines[row['line']-1]==display,key+' 文末位置错位')
    for rev in r['reverse']:
        k=rev['canonical']
        require(rev['sites']==back[k] and (rev['position']is None)==(k not in expect),rev['id']+' 原库反向去向不符')
        if rev['position']is not None:
            require(expect[rev['position']-1]==k,'原条目入表次序异常 '+rev['id'])
    for proof in r['proof']:
        a,b,t=proof['claim_line'],proof['claim_col'],proof['claim']
        require(proof['id'] in by_slot[proof['slot']]['ids'] and lines[a-1][b-1:b-1+len(t)]==t,'论断位置或所引文献已变 '+proof['slot'])
    require(r['counts']['edges']==sum(len(t)for t in back.values()),'引用关系数不符')
    return r['counts']


def verify_exports(folder_path,names,library):
    def canon(field,value):
        text=re.sub(r'\s+',' ',value).strip()
        if field=='pages':
            return re.sub('–|--','-',text)
        if field=='author':
            return authors(text)
        if field=='doi':
            return doi(text)
        return text
    for name in ('library.bib','library.ris'):
        if name not in names:
            continue
        loaded=list(load_library(name,relative(folder_path,name),[]))
        require(len(loaded)==len(library),name+' 交换记录数与入表数不一致')
        for (_,out,_),rec in zip(loaded,library):
            f=rec['fields']
            key=f.get('key')or rec['id']
            require(out.get('key')==key,name+' 键错位 '+key)
            fields=['title','author','journal','year','volume','issue','pages','doi','url','publisher','abstract','version']
            if name.endswith('.bib'):
                fields.extend(('eid','pmid','title_alt'))
            for field in fields:
                if f.get(field):
                    require(canon(field,f[field])==canon(field,out.get(field,'')),name+' 回读不符 '+key+' '+field)


def verify(folder_path,check_hash=True):
    folder(folder_path)
    receipt=load(folder_path/'receipt.json')
    r=load(relative(folder_path,'trace.json'))
    body=read_body(relative(folder_path,receipt['manuscript']))
    bib=relative(folder_path,'references.txt').read_text(encoding='utf-8')
    library=load(relative(folder_path,'library.json'))
    if r.get('blocks'):
        groups=load(relative(folder_path,'edited_blocks.json'))
        require([row['pointer']for row in groups]==[b['pointer']for b in r['blocks']]
                and '\n'.join(row['text']for row in groups)==body,'JSON 字段与改稿不同步')
    counts=verify_graph(body,bib,r,library)
    verify_exports(folder_path,receipt['files'],library)
    if check_hash:
        for name,sha in receipt['files'].items():
            require(digest(relative(folder_path,name))==sha,'生成后文件已变，需重新同步 '+name)
    return counts
