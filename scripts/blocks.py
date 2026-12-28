"""Explicit JSON manuscript fields. Keep all unrelated input out of the result."""
from paperio import load, get, require


def select_blocks(path,pointers):
    data=load(path)
    def walk(node,steps,ptr='',label=None):
        if not steps:
            require(type(node)is str,'正文指针须落到字符串 '+ptr)
            yield ptr,node,label
            return
        step=steps[0]
        if step=='*':
            require(type(node)is list,'* 须展开数组 '+ptr)
            for i,item in enumerate(node):
                yield from walk(item,steps[1:],ptr+'/'+str(i),label)
            return
        if type(node)is dict:
            for k in ('paragraph_id','section_id','id','key'):
                if type(node.get(k))in (str,int):
                    label={k:node[k]}
                    break
        yield from walk(get(node,'/'+step),steps[1:],ptr+'/'+step,label)
    lines=[]
    blocks=[]
    seen=set()
    for p in pointers:
        require(p.startswith('/'),'--at 用以 / 开头的 JSON Pointer')
        for ptr,text,label in walk(data,p[1:].split('/')):
            require(ptr not in seen,'正文指针重复 '+ptr)
            seen.add(ptr)
            t=text.replace('\r\n','\n').replace('\r','\n')
            start=len(lines)+1
            lines.extend(t.split('\n'))
            blocks.append(dict(pointer=ptr,identifier=label,first=start,last=len(lines)))
    require(blocks,'--at 未选中任何字段')
    return '\n'.join(lines),blocks


def reconstruct(doc,body):
    blocks=doc['blocks']
    if len(blocks)==1:
        return [{**blocks[0],'text':body}]
    require(not doc['bounds'] and doc['placement']=='separate','多字段正文用 --refs none、表另供、--placement separate')
    lines=body.split('\n')
    require(len(lines)==blocks[-1]['last'],'多字段回填要求保留原换行和字段顺序')
    return [{**block,'text':'\n'.join(lines[block['first']-1:block['last']])}for block in blocks]
