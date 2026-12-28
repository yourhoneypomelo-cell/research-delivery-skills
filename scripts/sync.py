"""Compile an edited manuscript against a frozen two-sided inventory."""
import difflib
import re
from collections import defaultdict
from catalog import FIELDS, signals, compare, doi, norm
from paperio import require, encode
from slots import MARK, WATCH, SCAN, line_positions, coordinate, aliases
from styles import inline, entry, prefix, style_of, exported

POLICY=dict(style={},set={},why={},bind={},merge=[],relations=[],fix={},proof=[],order=[],keep=[],
            omit={},notes=[],exports=[],review={},documents={},wrap={})


def string(x):
    return type(x)is str and bool(x.strip())


def plan_of(data):
    require(type(data)is dict,'plan 应为 JSON 对象')
    require(not set(data)-set(POLICY),'未知设置 '+str(set(data)-set(POLICY)))
    for k,v in data.items():
        require(type(v)is type(POLICY[k]),'plan 字段类型不对 '+k)
    p={**POLICY,**data}
    require(all(string(t)for t in p['notes']),'notes 需为非空文本列表')
    require(set(p['exports'])<= {'bib','ris'},'exports 仅支持 bib 和 ris')
    return p


def identities(records,p,pending):
    f={k:r['f'].copy()for k,r in records.items()}
    for k,patch in p['fix'].items():
        require(k in f and type(patch)is dict and patch,'fix 需要已知记录及字段 '+k)
        unknown=set(patch)-set(FIELDS)-{'display','label','names','why'}
        require(not unknown,'未知字段 '+str(unknown))
        require('number'not in patch,'原号不可修改，用 bind 决定转向')
        if set(patch)-{'display','label','names'}:
            require(string(patch.get('why')),k+' 改字段应注明依据 fix.why')
        for field,v in patch.items():
            if field=='why':
                continue
            require(v is None or (string(v)and not re.search(r'[\r\n]',v)),k+' 修正值须为单行文本或 null')
            if v is None:
                f[k].pop(field,None)
            else:
                f[k][field]=v.strip()
        if 'entry'in f[k] and set(patch)-{'display','label','names','why'} and not set(patch)&{'entry','display'}:
            pending.append(k+' 原条目有字段修订，检查展示串是否随之改正')
    root={k:k for k in f}
    merges=[]
    for row in p['merge']:
        require(type(row)is list and len(row)==3 and all(map(string,row)),'merge 用 [别名,主记录,同版理由和来源]')
        a,b,why=row
        require(a!=b and a in f and b in f and root[a]==a and root[b]==b and
                not any(m['to']==a for m in merges),f'拒绝未知键、重复或链式合并 {a} → {b}，各别名直指同一个主记录')
        x,y=signals(f[a]),signals(f[b])
        hits,conflicts=compare(x,y)
        require(not set(conflicts)&{'doi','pmid','version','title'},
                f'{a}/{b} 标识、题名或版本冲突 {conflicts}，先分留。确有同版译名用 title_alt，录入错误先有据修正')
        if not set(hits)&{'doi','pmid','title','entry','title_in_entry','alt'} or conflicts:
            pending.append(f'{a} → {b} 合并须复核，特征不足或差异 {conflicts}')
        lost=[k for k in ('doi','pmid','pages','url','eid','volume','issue','version')if f[a].get(k)and not f[b].get(k)]
        if lost:
            pending.append(f'{a} → {b} 主记录缺 '+','.join(lost)+'，检查能否同版补齐')
        merges.append(dict(alias=a,to=b,why=why,match=hits,diff=conflicts,not_carried=lost))
        root[a]=b
    related={}
    for row in p['relations']:
        require(type(row)is list and len(row)==4 and all(map(string,row)),'relations 用 [A,B,version/distinct/uncertain,理由]')
        a,b,rel,why=row
        require(a in root and b in root and rel in ('version','distinct','uncertain'),'relations 无效 '+str(row))
        pair=tuple(sorted((root[a],root[b])))
        require(pair[0]!=pair[1] and pair not in related,'关系与已合并或已有判断冲突 '+str(pair))
        related[pair]=rel
        if rel=='uncertain':
            pending.append(f'{a}/{b} 身份未定，分留，{why}')
    return f,root,merges,related


def decide(marked,doc,p,root):
    slots=doc['slots']
    num,key=aliases(doc['records'])
    require(not set(p['set'])-set(slots),'set 未知位置 '+str(set(p['set'])-set(slots)))
    for name,target in p['bind'].items():
        require(name in num or name in key or any(name in s['old']for s in slots.values()),'bind 无此原号或键 '+name)
        require(target in root and string(p['why'].get('@'+name)),'bind 需已有记录与 why 中 @'+name+' 的理由')
        require(name not in num or name not in key or num[name]==key[name],'数字号与文本键重名，请逐点 set '+name)
    seen=set()
    changes=[]
    unknown=[]
    for m in MARK.finditer(marked):
        token=m[1]
        sid=token.split(':',1)[0]
        require(sid not in seen,'标记重复，用新的 {{+new:r1}} '+sid)
        seen.add(sid)
        if sid=='refs':
            continue
        why=p['why'].get(sid,'')
        if sid.startswith('+'):
            action='add'
            original=None
            chosen=token.split(':')[1].split(',')
            require(string(why),'新增引用需 why.'+sid+'，说明所挂分句和依据')
        else:
            require(sid in slots,'未知位置 '+sid)
            original=slots[sid]
            choice=p['set'].get(sid)
            if sid in p['set']:
                require(choice in ('ignore','hold') or type(choice)is list,sid+' 用记录数组、[]、ignore 或 hold')
                require(string(why),'改动或保留疑点需 why.'+sid)
                chosen=choice if type(choice)is list else []
                action=('replace' if choice else 'delete') if type(choice)is list else choice
            else:
                action='sync'
                chosen=original['default']
                old=original['old']
                if old and any(x in p['bind']for x in old) and original['risk'] in ('','未唯一对应旧条目'):
                    chosen=[p['bind'].get(x) or (opts[0] if len(opts)==1 else None)
                            for x,opts in zip(old,original['options'])]
                    if not all(chosen):
                        chosen=[]
                    if chosen:
                        why='依 bind '+','.join(x for x in old if x in p['bind'])
                if not chosen:
                    unknown.append(sid+' '+original['raw']+' '+original['risk'])
        require(all(string(k) and k in root for k in chosen),sid+' 未知文献 '+str(chosen))
        targets=list(dict.fromkeys(root[t]for t in chosen))
        wrap=p['wrap'].get(sid)
        if sid in p['wrap']:
            require(targets and type(wrap)is list and len(wrap)==2 and
                    all(type(t)is str and '\n'not in t and '\r'not in t for t in wrap),sid+' wrap 需 [左侧文字,右侧文字]，且仍有引文')
        if original and targets and original['kind']=='tex' and p['style'].get('inline')=='tex' and wrap is None:
            wrap=[original['raw'].rsplit('{',1)[0]+'{','}']
        changes.append(dict(slot=sid,start=m.start(),end=m.end(),old=original,action=action,
                            chosen=chosen,ids=targets,collapsed=len(chosen)-len(targets),why=why,wrap=wrap))
    missing=set(slots)-seen
    require(not missing,'缺原标记 '+','.join(sorted(missing)[:20])+'。删除引文也保留标记并 set 为 []')
    require(not unknown,'需在 plan.set 判定 '+str(len(unknown))+' 处\n'+'\n'.join(unknown[:18]))
    extra=set(p['why'])-seen-{'@'+name for name in p['bind']}
    require(not extra,'why 含未知位置 '+str(extra))
    require(set(p['wrap'])<=seen-{'refs'},'wrap 含未知位置')
    rest=MARK.sub('',marked)
    require(not re.search(r'\{\{(?:c\d+|\+|refs)',rest),'损坏的引用标记')
    require(('refs'in seen)==bool(doc['bounds']),'内嵌文末表标记丢失或多出')
    if doc['bounds']:
        require(re.search(r'(?m)^\{\{refs\}\}$',marked),'{{refs}} 独占一行')
    return changes


def catalogue_order(doc,p,changes,root,style,pending):
    used=list(dict.fromkeys(k for c in changes for k in c['ids']))
    all_keys=list(dict.fromkeys(root.values()))
    if doc['mode']=='library':
        require(not p['keep'],'纯库模式自动包含全部主记录')
        wanted=[k for k in all_keys if k not in p['omit']]
    else:
        wanted=list(dict.fromkeys(used+p['keep']))
    require(set(wanted)<=set(all_keys),'keep 只能用主记录')
    for k,why in p['omit'].items():
        require(k in all_keys and k not in wanted and string(why),'omit 已引用、别名、未知或未写明理由 '+k)
    if p['order']:
        require(len(p['order'])==len(wanted) and set(p['order'])==set(wanted),'order 需逐一列出应排入的主记录 '+str(wanted))
        order=p['order']
        if style['inline'] in ('numeric','super') and order!=wanted:
            pending.append('显式次序偏离首现顺序，核对目标规范')
    else:
        order=wanted
        if style['inline']=='author':
            pending.append('作者年文后表尚未指定排序，按目标字母序提供 order')
    if doc['mode']=='library':
        require(order,'纯库无可交条目')
    for k in doc['records']:
        if k.startswith('b') and root[k]not in order and root[k]not in p['omit']:
            pending.append(k+' 原表孤项未排入，请确认 omit 或 keep')
    return order,used


def reference_rows(order,fields,style,pending,library):
    labels={}
    rows=[]
    for i,k in enumerate(order,1):
        f=fields[k]
        if style['inline']in ('author','tex','pandoc') and not library:
            key='label'if style['inline']=='author'else 'key'
            label=f.get(key,'')
            require(label and label not in labels,k+' 缺 '+key+' 或与 '+str(labels.get(label))+' 碰撞，先消歧')
            labels[label]=k
        if f.get('doi') and not doi(f['doi']):
            pending.append(k+' DOI 异常，仅留原值')
        text=entry(k,f,style,pending)
        require(text and '\n'not in text and '\r'not in text,k+' 文后条目须单行')
        rows.append(dict(id=k,position=i,entry=text,rendered=prefix(i,style)+text,sites=[]))
    return rows


def render(marked,doc,changes,fields,rows,style,pending):
    numbers={r['id']:r['position']for r in rows}
    bib=('\n'*style['gap']).join(r['rendered']for r in rows)
    sections=[]
    cursor=size=0
    edits=[(c['start'],c['end'],c)for c in changes]
    ref_pos=marked.find('{{refs}}')
    if ref_pos>=0:
        edits.append((ref_pos,ref_pos+8,None))
    bib_at=None
    for i,j,c in sorted(edits):
        piece=marked[cursor:i]
        size+=len(piece)
        sections.append(piece)
        if c is None:
            bib_at=size
            display=bib
            if not bib:
                pending.append('文末已无排入条目，核对原标题和空行')
        else:
            if c['action']=='ignore':
                display=c['old']['raw']
            elif c['action']=='hold':
                display='〔引文待核 '+c['slot']+'〕'
                pending.append(c['slot']+' 缺明确所指，已用待核标记隔离')
            elif c['ids']:
                form=style
                if c['wrap']is not None:
                    form={**style,'left':c['wrap'][0],'right':c['wrap'][1]}
                elif c['old'] and (c['old']['kind']=='locator' or
                                   re.search(r'\bpp?\.\s*\d+|第\s*\d+\s*页|\]\{',c['old']['raw'])):
                    pending.append(c['slot']+' 有页码或命令参数，复核是否需 wrap 保留')
                display,c['ids']=inline(c['ids'],fields,numbers,form)
            else:
                display=''
            c['new']=display
            c['offset']=size
            for k in c['ids']:
                rows[numbers[k]-1]['sites'].append(c['slot'])
        size+=len(display)
        sections.append(display)
        cursor=j
    sections.append(marked[cursor:])
    body=''.join(sections)
    if doc['mode']=='library':
        require(not body,'纯库模式不可添加正文')
        body=bib
        bib_at=0
    elif bib and ref_pos<0 and doc['placement']=='append':
        join='\n\n' if body and not body.endswith('\n')else '\n'
        heading=style['heading']+'\n' if style['heading'] else ''
        if doc.get('word'):
            join='\n'
        body+=join+heading
        bib_at=len(body)
        body+=bib+('' if doc.get('word') else '\n')
    starts=line_positions(body)
    for c in changes:
        line,col=coordinate(starts,c['offset'])
        c['line'],c['col']=line,col
        pos=c['offset']
        c['context']=body[max(starts[line-1],pos-110):min(len(body),pos+len(c['new'])+55)].split('\n')[0]
        if c['ids'] and not body[starts[line-1]:pos].strip():
            pending.append(c['slot']+' 位于行首，复核所挂分句')
    if bib_at is not None:
        line=coordinate(starts,bib_at)[0]
        for n,r in enumerate(rows):
            r['line']=line+n*style['gap']
    return body,bib,bib_at


def evidence_of(ref,doc,index):
    """Expand an exact locator without assigning scientific support."""
    if string(ref):
        return dict(loc=ref,checked='manual')
    require(type(ref)is list and len(ref)==2 and string(ref[1]),'出处用位置文本、[记录ID,原文] 或 [索引段号,原文]')
    key,q=ref
    if type(key)is int:
        require(index and 1<=key<=len(index['rows']),'需 --index 及有效段号 '+str(key))
        row=index['rows'][key-1]
        require(row['id']==key and row['file']!='task.md' and q in row['text'],f'索引 {key} 短引不匹配或为任务指令')
        return dict(loc=row['file']+' '+row['loc'],n=key,q=q,checked='index')
    require(type(key)is str and key in doc['records'],'原库缺记录 '+str(key))
    rec=doc['records'][key]
    def contains(v):
        if isinstance(v,str):
            return q in v
        if isinstance(v,list):
            return any(map(contains,v))
        if isinstance(v,dict):
            return any(map(contains,v.values()))
        return False
    require(contains(rec['raw']),key+' 短引不在原记录，不能用修订后的字段作证')
    return dict(loc=rec['loc'],id=key,q=q,checked='record')


def check_proofs(changes,body,doc,p,root,index,pending):
    sites={c['slot']:c for c in changes}
    documents=p['documents']
    for k,files in documents.items():
        require(k in root and root[k]==k and type(files)is list and files and index
                and all(name in index['files'] and name!='task.md'for name in files),
                'documents 需 --index 且列出主记录对应的索引文件名 '+k)
    seen=set()
    results=[]
    for row in p['proof']:
        require(type(row)is list and len(row)==6,'proof 用 [位置,主记录,成稿分句,判定,出处,理由]')
        sid,k,claim,verdict,ref,why=row
        require(all(string(x)for x in (sid,k,claim,verdict,why)),'proof 缺位置、主记录、分句、判定或理由')
        require(sid in sites and k in sites[sid]['ids'],sid+' → '+k+' 与实际成稿不一致，请更新 proof')
        require(verdict in ('support','partial','contradict','unknown','metadata'),'判定须用 support/partial/contradict/unknown/metadata')
        c=sites[sid]
        start=c['offset']
        end=start+len(c['new'])
        lo=body.rfind('\n',0,start)+1
        hi=body.find('\n',end)
        if hi<0:
            hi=len(body)
        left=body.rfind(claim,lo,start)
        right=body.find(claim,end,hi)
        require(left>=0 or right>=0,sid+' 成稿同一行的标记前后没有逐字分句 '+claim[:45])
        where=evidence_of(ref,doc,index)
        if where.get('id'):
            require(root[where['id']]==k,sid+' 引用了另一条记录的文字，按文献重新匹配')
        if where.get('n'):
            filename=index['rows'][where['n']-1]['file']
            if k in documents:
                require(filename in documents[k],sid+' 短引在另一文献的文件中 '+filename)
            else:
                pending.append(f'{sid} → {k} 核对索引文件 {filename} 的版本归属，documents 未登记')
        before=left>=0 and (right<0 or start-left-len(claim)<=right-end)
        pos=left if before else right
        gap=body[pos+len(claim):start] if before else body[end:pos]
        if len(gap)>55 or re.search(r'[。！？;；]|[.!?]\s',gap):
            pending.append(sid+' 证据与分句隔开，确认是否应挪到句内或拆句')
        if verdict!='support':
            pending.append(f'{sid} → {k} {verdict}，{why}')
        if where['checked']=='manual':
            pending.append(f'{sid} → {k} 出处按手工位置记录，未自动比对')
        results.append(dict(slot=sid,id=k,claim=claim,claim_line=c['line'],claim_col=pos-lo+1,
                            verdict=verdict,source=where,reason=why))
        seen.add((sid,k))
    for sid,c in sites.items():
        for k in c['ids']:
            if (sid,k)not in seen:
                pending.append(f'{sid} → {k} 未记录论断与原文关系')
    return results


def reverse_index(doc,fields,order,root,changes,p,rows,used,related,pending):
    inverse={r['id']:r for r in rows}
    reverse=[]
    original=defaultdict(list)
    for c in changes:
        if c['old'] and c['action']!='ignore':
            for k in dict.fromkeys(k for opts in c['old']['options'] for k in opts):
                original[k].append(c['slot'])
    used=set(used)
    for k,r in doc['records'].items():
        master=root[k]
        included=inverse.get(master)
        status=('merged' if k!=master else 'cited' if master in used else 'listed' if included else
                'omitted' if master in p['omit'] else 'not_cited')
        reverse.append(dict(id=k,loc=r['loc'],old_number=r['f'].get('number'),key=r['f'].get('key'),
                            canonical=master,status=status,position=included['position']if included else None,
                            sites=included['sites']if included else [],omit=p['omit'].get(master),
                            original_candidates=original[k]))
    for edge in doc['pairs']:
        a,b=edge['a'],edge['b']
        pair=tuple(sorted([root[a],root[b]]))
        if pair[0]!=pair[1] and pair not in related and not edge['weak']:
            pending.append(a+'/'+b+' 相似记录未判定是否同版')
    seen={}
    for k in order:
        d=doi(fields[k].get('doi',''))
        if d and d in seen:
            pending.append(seen[d]+'/'+k+' 成表仍有同 DOI，核对版本或误填')
        if d:
            seen[d]=k
    return reverse


def compile_book(doc,data,marked,index=None):
    p=plan_of(data)
    style=style_of(p['style'])
    if not doc.get('word'):
        require(style['word_super']is None,'原生上标只适用于 Word，在纯文本中用 inline=super')
    elif 'heading'not in p['style']:
        style['heading']='参考文献'
    pending=[]
    fields,root,merges,related=identities(doc['records'],p,pending)
    changes=decide(marked,doc,p,root)
    order,used=catalogue_order(doc,p,changes,root,style,pending)
    rows=reference_rows(order,fields,style,pending,doc['mode']=='library')
    for k in order:
        if 'ris'in p['exports']:
            left=[n for n in ('eid','pmid','title_alt')if fields[k].get(n)]
            if left:
                pending.append(k+' RIS 未含 '+','.join(left)+'，从 library.json 按目标软件补入')
        if p['exports'] and norm(fields[k].get('type',''))in ('preprint','预印本'):
            pending.append(k+' 交换库用通用文种加版本信息，导入后核对预印本类型')
    body,bib,bib_at=render(marked,doc,changes,fields,rows,style,pending)
    proofs=check_proofs(changes,body,doc,p,root,index,pending)
    reverse=reverse_index(doc,fields,order,root,changes,p,rows,used,related,pending)
    for n,line in enumerate(MARK.sub(' ',marked).split('\n'),1):
        if WATCH.search(line) or SCAN.search(line):
            pending.append(f'标记稿 L{n} 另有疑似引用，核实 '+line[:80])
    for i,text in enumerate(doc['warnings'],1):
        if 'w'+str(i)not in p['review']:
            pending.append('w'+str(i)+' '+text)
    for k,v in p['review'].items():
        require(k in ['w'+str(n+1) for n in range(len(doc['warnings']))]and string(v),'review 仅用于逐条说明原扫描警告 w1 等 '+k)
    diff='\n'.join(difflib.unified_diff(doc['text'].splitlines(),body.splitlines(),
                                      fromfile='original',tofile='edited',lineterm='',n=2))
    truth=list(dict.fromkeys(pending))
    report=dict(inputs=doc['sources'],mode=doc['mode'],style=style,placement=doc['placement'],blocks=doc.get('blocks',[]),
                changes=changes,references=rows,bib_offset=bib_at,reverse=reverse,merge=merges,
                relations=p['relations'],bind=p['bind'],why=p['why'],fix=p['fix'],proof=proofs,documents=p['documents'],
                candidates=doc['pairs'],warnings=doc['warnings'],review=p['review'],notes=p['notes'],
                original_fields={k:{name:r['f'].get(name)for name in p['fix'][k]if name!='why'}
                                 for k,r in doc['records'].items()if k in p['fix']},
                pending=truth,
                counts=dict(original_slots=len(doc['slots']),output_slots=sum(bool(c['ids'])for c in changes),
                            edges=sum(len(c['ids']) for c in changes),listed=len(rows),cited=len(used),
                            input_records=len(fields),matched_edges=len({(e['slot'],e['id'])for e in proofs}),
                            pending=len(truth)))
    if index:
        report['evidence_inputs']=index['files']
    # Keep the raw library in the private job. Publications should carry only allowed fields.
    library=[dict(id=k,source=doc['records'][k]['loc'],fields=fields[k])for k in order]
    exports={'library.'+t:exported(order,fields,t) for t in p['exports']}
    return report,body,bib,library,exports,diff


def notes(report):
    """A reader-facing audit. Rendered as plain text to preserve punctuation and labels."""
    r=report
    n=r['counts']
    lines=['引文核对记录',
           f"原定位 {n['original_slots']} 处，成稿引用 {n['output_slots']} 处，引用与文献对应 {n['edges']} 组，文后 {n['listed']} 条。",
           f"已记分句判断 {n['matched_edges']} 组。待核 {n['pending']} 项。字面定位与编辑判断分列，未联网核验。",
           '行号指成稿行或 Word 主文档段序。完整位置、字段变更、文件摘要见 trace.json。','','一　正文 → 文后']
    lookup={row['id']:row for row in r['references']}
    claims=defaultdict(list)
    for e in r['proof']:
        claims[e['slot']].append(e)
    for c in r['changes']:
        old=('原L'+str(c['old']['line'])+' '+c['old']['raw'])if c['old']else '新增'
        new=c['new'] if c['new'] else '删除'
        ids='，'.join(k+'（表序 '+str(lookup[k]['position'])+'）' for k in c['ids'])
        lines.append(f"{c['slot']} {old} → L{c['line']}.{c['col']} {new}  {ids}  {c['why']}".rstrip())
        lines.append('  '+c['context'])
        for e in claims[c['slot']]:
            loc=e['source']
            q='「'+loc['q']+'」'if loc.get('q')else ''
            lines.append(f"  {e['id']}「{e['claim']}」 {e['verdict']}  {loc['loc']} {q}  {e['reason']}")
    lines+=['','二　文后 → 引用点']
    for e in r['references']:
        lines.append(e['id']+' '+e['rendered']+'  ← '+('、'.join(e['sites'])or '无正文引用'))
    lines+=['','三　原库去向与版本']
    for e in r['reverse']:
        lines.append(e['id']+' '+e['loc']+' → '+e['canonical']+' '+e['status']+' '+str(e['omit']or ''))
    for m in r['merge']:
        lines.append(m['alias']+' 并入 '+m['to']+'　'+m['why'])
    for rel in r['relations']:
        lines.append('　'.join(rel))
    for k,patch in r['fix'].items():
        lines.append(k+' 字段修正或排版 '+encode(patch))
    for k,to in r['bind'].items():
        lines.append(k+' → '+to+'　'+r['why']['@'+k])
    lines+=['','四　复核说明与缺口',*r['review'].values(),*r['notes']]
    lines+=['待核　'+t for t in r['pending']]
    return '\n'.join(lines)+'\n'
