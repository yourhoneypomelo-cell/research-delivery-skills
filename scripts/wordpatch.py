"""Limited native Word text edits. Retain unrelated ZIP members and run styling."""
from copy import deepcopy
from difflib import SequenceMatcher
from itertools import groupby
from zipfile import ZipFile
from paperio import require,source

W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
SPACE='{http://www.w3.org/XML/1998/namespace}space'
MAIN='word/document.xml'


def read_tree(path):
    try:
        from lxml import etree as ET
    except ImportError as exc:
        raise ValueError('DOCX 编辑需要 lxml。可先用 run.py start 提取并回到原件复核')from exc
    with ZipFile(source(path))as z:
        names=z.namelist()
        require(MAIN in names and len(names)==len(set(names)),'DOCX 缺主文档或重复成员')
        require(not any(n.endswith('vbaProject.bin') or n.startswith('_xmlsignatures/')for n in names),'不改带宏或签名的文档')
        require(z.getinfo(MAIN).file_size<=45_000_000 and sum(x.file_size for x in z.infolist())<300_000_000,'文档超出编辑器读取范围')
        data=z.read(MAIN)
    require(b'<!DOCTYPE'not in data,'不读带 DTD 的文档')
    try:
        tree=ET.fromstring(data,ET.XMLParser(resolve_entities=False,load_dtd=False,no_network=True))
    except ET.XMLSyntaxError as exc:
        raise ValueError('Word XML 无法解析') from exc
    body=tree.find(W+'body')
    require(body is not None,'DOCX 缺正文')
    pp=list(body.iter(W+'p'))
    require(not any(p.findall('.//'+W+'p')for p in pp),'存在嵌套文本框，请分区域编辑')
    return ET,tree,body,pp,names


def visible(el):
    return ''.join((x.text or '') if x.tag==W+'t' else '\t' if x.tag==W+'tab' else '\u2028' if x.tag in (W+'br',W+'cr')else '' for x in el.iter())


def supers(pp):
    positions=[]
    for n,p in enumerate(pp,1):
        start=0
        for run in p.iter(W+'r'):
            end=start+len(visible(run))
            a=run.find(W+'rPr/'+W+'vertAlign')
            if end>start and a is not None and a.get(W+'val')=='superscript':
                if positions and positions[-1][0]==n and positions[-1][2]==start:
                    positions[-1][2]=end
                else:
                    positions.append([n,start,end])
            start=end
    return positions


def plain(p,bib=False):
    if any(x.tag not in (W+'r',W+'pPr') for x in p):
        return False
    if p.find('.//'+W+'sectPr')is not None or p.find('.//'+W+'pPrChange')is not None:
        return False
    if bib and p.find('.//'+W+'numPr')is not None:
        return False
    for run in p.findall(W+'r'):
        if any(x.tag not in (W+'rPr',W+'t',W+'tab') for x in run):
            return False
        if run.find('.//'+W+'rPrChange')is not None:
            return False
    return True


def extract(path):
    _,tree,body,pp,names=read_tree(path)
    warnings=[]
    parts=[n for n in names if n.startswith(('word/footnotes','word/endnotes','word/header','word/footer','word/comments'))and n.endswith('.xml')]
    if parts:
        warnings.append('另查脚注、尾注、页眉页脚或批注。此编辑器只改 Word 主文档及其中表格，保留 '+', '.join(parts[:8]))
    if any(el.tag in (W+'instrText',W+'fldSimple',W+'fldChar',W+'sdt',W+'del',W+'ins')for el in tree.iter()):
        warnings.append('有域、控件或修订，请用原生流程核对；脚本不自动刷新域')
    if any(n.startswith('word/media/')for n in names):
        warnings.append('图像内标注需回图查看')
    nonplain=[n for n,p in enumerate(pp,1)if not plain(p)]
    if nonplain:
        warnings.append('复杂段落只读 '+', '.join(map(str,nonplain[:16])))
    text='\n'.join(visible(p)for p in pp)
    require(len(text.split('\n'))==len(pp),'段内含换行字符，需单独编辑')
    return text,dict(paragraphs=len(pp),sup=supers(pp),protected=nonplain),warnings


def assert_word_styles(report,metadata):
    target=report['style']['word_super']
    if target is None:
        return
    for c in report['changes']:
        if not c['ids']:
            continue
        a=c['col']-1
        b=a+len(c['new'])
        ranges=[(i,j)for n,i,j in metadata['sup']if n==c['line']and i<b and j>a]
        require((any(i<=a and j>=b for i,j in ranges) if target else not ranges),'上标核验失败 '+c['slot'])


def replace_text(ET,p,text,spans,n,bib=False):
    old=visible(p)
    if text==old and not spans:
        return
    require(plain(p,bib),f'Word P{n} 有域、链接、锚点、换行等结构，拒绝破坏性改写')
    originals=p.findall(W+'r')
    idx=[i for i,r in enumerate(originals)for _ in visible(r)]
    attrs=[(None,None)]*len(text)
    if bib:
        attrs=[(0 if originals else None,None)]*len(text)
    else:
        for tag,a,b,i,j in SequenceMatcher(None,old,text,autojunk=False).get_opcodes():
            if tag=='equal':
                attrs[i:j]=[(k,None) for k in idx[a:b]]
            elif tag in ('insert','replace'):
                anchor=(idx[a] if a<len(idx) else idx[-1] if idx else None)
                attrs[i:j]=[(anchor,None)]*(j-i)
    for start,end,raise_ in spans:
        for i in range(start,end):
            attrs[i]=attrs[i][0],raise_
    for r in originals:
        p.remove(r)
    for (ix,raise_),chars in groupby(range(len(text)),key=attrs.__getitem__):
        run=ET.SubElement(p,W+'r')
        prop=None if ix is None else originals[ix].find(W+'rPr')
        if prop is not None:
            prop=deepcopy(prop)
            run.append(prop)
        if raise_ is not None:
            if prop is None:
                prop=ET.SubElement(run,W+'rPr')
            v=prop.find(W+'vertAlign')
            if v is None:
                v=ET.SubElement(prop,W+'vertAlign')
            v.set(W+'val','superscript'if raise_ else 'baseline')
        chunk=''.join(text[j]for j in chars)
        for q,s in enumerate(chunk.split('\t')):
            if q:
                ET.SubElement(run,W+'tab')
            if s:
                ET.SubElement(run,W+'t',{SPACE:'preserve'}).text=s
    require(visible(p)==text,'Word 段落回读异常 P'+str(n))


def fresh_para(ET,s,template=None):
    p=ET.Element(W+'p')
    if template is not None:
        pr=template.find(W+'pPr')
        if pr is not None:
            p.append(deepcopy(pr))
        first=template.find(W+'r/'+W+'rPr')
        if first is not None:
            run=ET.SubElement(p,W+'r')
            run.append(deepcopy(first))
    replace_text(ET,p,s,[],0,True)
    return p


def write_doc(path,dest,doc,body,report,marked):
    ET,tree,word,pp,_=read_tree(path)
    require(report['style']['gap']==1,'Word 每条一段，请用段后距调版')
    lines=body.split('\n')
    attr=report['style']['word_super']
    spans={}
    for c in report['changes']:
        if c['ids'] and attr is not None:
            start=c['col']-1
            spans.setdefault(c['line'],[]).append((start,start+len(c['new']),attr))
    char_at=report['bib_offset']
    if char_at is not None:
        first=body.count('\n',0,char_at)
    else:
        first=None
    if doc['bounds']:
        lo,hi=doc['bounds']
        require(first==lo,'Word 暂不支持移动参考表标题或改变表前段数')
        last=first+max(1,len(report['references']))
        require(len(lines)-last==len(pp)-hi,'Word 表后段数发生变化，不能安全回填')
        parents=pp[lo:hi]
        require(all(p.getparent() is word and plain(p,True) for p in parents),'文末有列表域、链接、锚点或复杂段，需用原生方式调整')
        anchor=word.index(pp[lo])
        require(list(word)[anchor:anchor+len(parents)]==parents,'文末非连续纯文本段落，需原生编辑')
        mapped=list(enumerate(pp[:lo]))+list(enumerate(pp[hi:],last))
        if len(parents)==last-first:
            for idx,p in enumerate(parents,first):
                replace_text(ET,p,lines[idx],[],idx+1,True)
        else:
            for p in parents:
                word.remove(p)
            for i,s in enumerate(lines[first:last]):
                word.insert(anchor+i,fresh_para(ET,s,parents[0]))
    else:
        mapped=list(enumerate(pp))
        expected=len(pp)
        if first is not None:
            expected+=len(report['references'])+bool(report['style']['heading'])
        require(len(lines)==expected,'Word 暂只支持原段内编辑和文末列表增删，不得加段或末尾换行')
        if first is not None:
            sect=word.find(W+'sectPr')
            at=word.index(sect) if sect is not None else len(word)
            for i,s in enumerate(lines[len(pp):]):
                word.insert(at+i,fresh_para(ET,s))
    for i,p in mapped:
        if lines[i]!=visible(p) or spans.get(i+1):
            require(p.getparent().tag in (W+'body',W+'tc'),f'Word P{i+1} 位于控件或复杂结构，须原生编辑')
            replace_text(ET,p,lines[i],spans.get(i+1,[]),i+1)
    data=ET.tostring(tree,xml_declaration=True,encoding='UTF-8',standalone=True)
    with ZipFile(path)as src,ZipFile(dest,'x')as out:
        for part in src.infolist():
            out.writestr(part,data if part.filename==MAIN else src.read(part))
    actual,metadata,_=extract(dest)
    require(actual==body,'Word 文本与预期不同')
    assert_word_styles(report,metadata)
