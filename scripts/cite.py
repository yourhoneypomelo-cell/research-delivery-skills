"""Offline reference editor. Scan immutable originals, edit two work files, build, re-read."""
import sys
sys.dont_write_bytecode=True
import argparse
import csv
import os
import re
import tempfile
from pathlib import Path
from zipfile import BadZipFile
from audit import verify, verify_graph
from catalog import load_library, make_record, candidates, norm
from paperio import (source, folder, encode, load, require, save_text, digest, relative)
from slots import bib_bounds, bib_rows, tokenize, inventory_text, aliases
from sync import POLICY, compile_book, notes

VERSION='2.0'


def fresh(p):
    require(not p.exists() and not p.is_symlink(),'保留原件，请给新的目录名 '+str(p))
    folder(p.parent,True)


def atomic_tree(path, writer):
    fresh(path)
    with tempfile.TemporaryDirectory(prefix='.cite-',dir=path.parent)as d:
        stage=Path(d)/'data'
        stage.mkdir()
        result=writer(stage)
        fresh(path)
        stage.rename(path)
    return result


def source_table(args):
    names=[str(args.draft)] if args.command=='scan' else []
    specs=names+args.libraries
    paths=[]
    sources=[]
    for i,s in enumerate(specs):
        name=s if i<len(names) else s.partition('::')[0]
        p=source(Path(name)).resolve()
        paths.append(str(p))
        sources.append(dict(file=p.name,number=i+1,sha256=digest(p),
                            role='draft' if i<len(names)else 'library',
                            pointer='' if i<len(names) else s.partition('::')[2]))
    return paths,sources


def scan(a):
    fresh(a.job)
    paths,sources=source_table(a)
    records={}
    warnings=[]
    hints=[]
    bounds=None
    slots={}
    marked=text=''
    word=None
    blocks=[]
    newline='\n'
    bom=False
    if a.command=='scan':
        path=Path(paths[0])
        if a.at:
            from blocks import select_blocks
            text,blocks=select_blocks(path,a.at)
            if len(blocks)>1:
                a.placement='separate'
                warnings.append('多字段正文按指针顺序回填，文后表另给。需复核每处字段语义，不增删行或跨段换位')
        elif path.suffix.lower()=='.docx':
            from wordpatch import extract
            text,word,issues=extract(path)
            warnings.extend(issues)
        else:
            require(path.suffix.lower() not in ('.json','.jsonl','.pdf','.xml','.doc','.rtf','.xlsx','.zip','.odt'),
                    '不能直接编辑这种原稿。JSON 用 --at 指定正文字段；其余先按原格式读取')
            raw=path.read_bytes()
            require(b'\x00' not in raw,'非 UTF-8 稿件，先转为可读工作副本')
            bom=raw.startswith(b'\xef\xbb\xbf')
            newline='\r\n' if b'\r\n'in raw else '\n'
            text=raw.decode('utf-8-sig').replace('\r\n','\n').replace('\r','\n')
        require(text.strip(),'正文为空')
        lines=text.split('\n')
        bounds=bib_bounds(lines,a.refs,warnings)
        require(not bounds or len(blocks)<=1,'多字段请只选正文，文末条目另作库输入')
        if bounds:
            bib_rows(lines,bounds,records,warnings)
        elif a.refs=='auto' and any(re.match(r'^\s*\[\d+\]\s+\S',line)for line in lines):
            warnings.append('有行首编号但未发现明确文末标题。若是文末表，用 --refs 首行:末行 重扫')
    ix=0
    for i,spec in enumerate(a.libraries,len(paths)-len(a.libraries)):
        start=ix
        local=[]
        try:
            for pos,f,raw in load_library(spec,Path(paths[i]),local):
                ix+=1
                loc=f"F{i+1} {sources[i]['file']} {pos}"
                records['r'+str(ix)]=make_record(loc,f,raw,warnings)
            require(ix>start,'未识别任何条目，检查格式或指针')
        except (ValueError,KeyError,csv.Error,TypeError,IndexError)as e:
            raise ValueError(f"F{i+1} {sources[i]['file']} 无法可靠读取，先检查原件。{e}")from e
        warnings.extend('F'+str(i+1)+' '+w for w in local)
    for table in aliases(records):
        for name,keys in table.items():
            if len(keys)>1:
                warnings.append('重号或重键 '+name+' → '+', '.join(keys))
    if a.command=='scan':
        marked,slots,hints=tokenize(text,bounds,records,warnings,word)
    pairs=candidates(records,warnings)
    if a.command=='scan' and not slots:
        warnings.append('未自动定位引用。若需插引，在 marked.txt 相应分句后添加新标记')
    doc=dict(version=VERSION,sources=sources,mode=a.command,text=text,bounds=bounds,records=records,blocks=blocks,
             word=word,placement='embedded'if bounds else getattr(a,'placement','separate'),
             newline=newline,bom=bom,slots=slots,hints=hints,pairs=pairs,warnings=warnings)
    require(source_table(a)==(paths,sources),'扫描期间输入有变化')
    def output(d):
        save_text(d/'snapshot.json',encode(doc,True)+'\n')
        save_text(d/'lock.json',encode(dict(inputs=paths,snapshot=digest(d/'snapshot.json')),True)+'\n')
        save_text(d/'map.txt',inventory_text(doc))
        save_text(d/'marked.txt',marked)
        style={'format':'fields','listing':'plain'} if a.command=='library'else {}
        save_text(d/'plan.json',encode({**POLICY,'style':style},True)+'\n')
    atomic_tree(a.job,output)
    print('条目',len(records),'候选对',len(pairs),'原引用候选',len(slots),'须判定',sum(not s['default'] for s in slots.values()),
          '扫描警告',len(warnings),'其他线索',len(hints))
    print('读',a.job/'map.txt','并对照原件。只改 marked.txt 和 plan.json，再 build 到新目录。')
    if warnings:
        print(*warnings[:6],sep='\n')


def frozen(job):
    folder(job)
    lock=load(job/'lock.json')
    require(digest(job/'snapshot.json')==lock['snapshot'],'快照变动，重扫原件')
    doc=load(job/'snapshot.json')
    require(doc['version']==VERSION,'版本不一致，重扫原件')
    paths=lock['inputs']
    require(len(paths)==len(doc['sources']),'源文件数变化')
    for path,info in zip(paths,doc['sources']):
        require(digest(Path(path))==info['sha256'],'源文件变动，重扫并重核映射 '+info['file'])
    return doc,paths


def inspect_job(a):
    doc,_=frozen(a.job)
    nodes={**doc['records'],**doc['slots']}
    terms=[norm(t)for t in a.terms]
    hits=[]
    if a.command=='show':
        for k in a.terms:
            require(k in nodes,'无此编号 '+k)
            hits.append((0,k,nodes[k]))
    else:
        require(all(terms),'每个检索词应含文字或数字')
        for k,node in doc['records'].items():
            f=node['f']
            title=norm(f.get('title','')+' '+f.get('title_alt',''))
            whole=norm(' '.join(f.values()))
            score=sum(1+(t in title) for t in terms if t in whole)
            if score:
                hits.append((-score,k,dict(loc=node['loc'],fields=f)))
        hits.sort(key=lambda row:row[0])
    print('命中',len(hits),'项，按字段字面检索，仅作候选。')
    rendered=0
    for _,k,node in hits[a.skip:]:
        text=encode(node)
        chunk=k+' '+text[:a.chars]+('… 详查 snapshot.json'if len(text)>a.chars else '')
        if rendered+len(chunk)>9000:
            break
        rendered+=len(chunk)
        print(chunk)


def build(a):
    fresh(a.out)
    doc,paths=frozen(a.job)
    if a.index:
        from manuscript import fetch
        index=fetch(a.input,a.index/'evidence')
    else:
        index=None
    marked=source(a.job/'marked.txt').read_text(encoding='utf-8-sig')
    plan=load(a.job/'plan.json')
    report,body,bib,library,exports,diff=compile_book(doc,plan,marked,index)
    require(body.strip(),'生成稿为空，复核删除项')
    verify_graph(body,bib+'\n',report,library)
    def output(d):
        if doc.get('word'):
            from wordpatch import write_doc
            name='manuscript.docx'
            write_doc(Path(paths[0]),d/name,doc,body,report,marked)
        else:
            ext=Path(paths[0]).suffix.lower()
            name='manuscript'+(ext if ext in ('.md','.txt','.tex','.rst') and doc['mode']=='scan'else '.txt')
            text=('\ufeff'if doc['bom']else '')+body.replace('\n',doc['newline'])
            save_text(d/name,text)
        save_text(d/'references.txt',bib+'\n')
        if doc.get('blocks'):
            from blocks import reconstruct
            save_text(d/'edited_blocks.json',encode(reconstruct(doc,body),True)+'\n')
        save_text(d/'library.json',encode(library,True)+'\n')
        save_text(d/'trace.json',encode(report,True)+'\n')
        save_text(d/'audit.txt',notes(report))
        save_text(d/'changes.diff',diff+'\n')
        for target,text in exports.items():
            save_text(d/target,text)
        files={p.name:digest(p)for p in sorted(d.iterdir())}
        save_text(d/'receipt.json',encode(dict(version=VERSION,manuscript=name,files=files),True)+'\n')
        frozen(a.job)
        return verify(d)
    count=atomic_tree(a.out,output)
    print('已生成并回读',a.out,encode(count))
    print('查 audit.txt、trace.json 与实稿。只将任务要求的成品交付。')
    for w in report['pending'][:10]:
        print('待核',w)


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    sub=p.add_subparsers(dest='command',required=True)
    for kind in ('scan','library'):
        cmd=sub.add_parser(kind,help='扫描原稿及库'if kind=='scan'else '只处理库')
        if kind=='scan':
            cmd.add_argument('draft',type=Path)
            cmd.add_argument('--at',action='append',default=[],help='JSON 字符串指针，可重复，数组元素用 * 展开')
            cmd.add_argument('--refs',default='auto',help='auto / none / 条目首行:末行 (1 起，含末行，不含标题)')
            cmd.add_argument('--placement',choices=['append','separate'],default='append',help='无内嵌文末表时的处理')
        cmd.add_argument('libraries',nargs='*' if kind=='scan'else '+',help='库文件，可用 file.json::/items')
        cmd.add_argument('-j','--job',type=Path,default=Path('job'))
    for name in ('show','find'):
        s=sub.add_parser(name,help='按 ID 查看原记录与原位置' if name=='show'else '按题名和字段检索候选')
        s.add_argument('job',type=Path)
        s.add_argument('terms',nargs='+')
        s.add_argument('--skip',type=int,default=0)
        s.add_argument('--chars',type=int,default=900)
    b=sub.add_parser('build',help='将已核定的编辑稿、映射、身份判断与证据联动成稿')
    b.add_argument('job',type=Path)
    b.add_argument('-o','--out',type=Path,required=True)
    b.add_argument('--index',type=Path,help='run.py 的 --work 目录，用于 proof 的数字段号')
    b.add_argument('--input',type=Path,default=Path('/input'))
    v=sub.add_parser('verify',help='重读成品、反解引文、核对双向关系与内容版本')
    v.add_argument('path',type=Path)
    args=p.parse_args()
    if args.command in ('scan','library'):
        scan(args)
    elif args.command=='build':
        build(args)
    elif args.command in ('find','show'):
        require(1<=args.chars<=8000 and args.skip>=0,'--chars 1 到 8000，--skip 不可为负')
        inspect_job(args)
    else:
        print('双向回读与生成记录一致',encode(verify(args.path)),'。语义和完整范围须另核。')


if __name__=='__main__':
    for s in (sys.stdout,sys.stderr):
        if hasattr(s,'reconfigure'):
            s.reconfigure(encoding='utf-8')
    try:
        main()
    except (OSError,ValueError,TypeError,KeyError,IndexError,ImportError,AttributeError,
            BadZipFile,RecursionError,OverflowError,csv.Error) as exc:
        sys.exit('未完成　'+str(exc))
