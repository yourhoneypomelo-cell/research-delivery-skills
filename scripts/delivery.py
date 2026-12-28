"""Bind optional source markers, verify a native result and atomically save it. No auto verdicts."""
from pathlib import Path
from decimal import Decimal
import hashlib
import re

from paperio import (require, relative, folder, source, load, encode, decode, save_text,
                     safe_pointer, get, case_id, digest)
from indexer import fetch
from evidence import usable, verify_span
from notebook import make, project

TOKEN = re.compile(r"\[\[(ref|q|loc):([1-9][0-9]*)(?:\|([^\n]*?))?\]\](?!\])")
LEFTOVER = re.compile(r"\[\[(?:ref|q|loc):")


def expand(v, index, refs, path=""):
    """Substitute only author-specified references, never alter other numbers or fields."""
    if type(v) is list:
        return [expand(x,index,refs,path+"/"+str(i))for i,x in enumerate(v)]
    if type(v) is dict:
        return {k:expand(t,index,refs,path+"/"+safe_pointer(k))for k,t in v.items()}
    if type(v) is not str or not LEFTOVER.search(v):
        return v
    def replace(match):
        kind, key, phrase=match.groups()
        n=int(key)
        require(1<=n<=len(index["rows"]),path+" 未找到段 "+key)
        row=index["rows"][n-1]
        require(row["id"]==n,"索引次序异常，重新 start")
        usable(row,index)
        if phrase is not None:
            verify_span(row,phrase,index)
        require(kind!="q" or phrase is not None,path+" q 标记需要逐字短引")
        at=row['file']+" "+row['loc']
        if row["heading"]:
            at+="（"+row['heading']+"）"
        refs.append(dict(pointer=path,source=row["file"],where=row["loc"],row=n,kind=kind,
                         quote_checked=phrase is not None))
        if kind=="q":return phrase
        if kind=="loc" or phrase is None:return at
        return at+"「"+phrase+"」"
    result=TOKEN.sub(replace,v)
    require(not LEFTOVER.search(result),path+" 存在未展开的出处标记")
    return result


def same(a,b):
    return encode(a)==encode(b)


def shape(value, spec, loc, errors):
    """Check explicit common JSON Schema constraints. No external resolution or code evaluation."""
    if not isinstance(spec,dict):
        return
    rules={"object":type(value)is dict,"array":type(value)is list,"string":type(value)is str,
           "integer":type(value)is int or (type(value)is Decimal and value==value.to_integral_value()),
           "number":type(value) in (int,Decimal),"boolean":type(value)is bool,"null":value is None}
    family=spec.get("type")
    types=family if type(family) is list else [family]
    if types and all(type(k)is str and k in rules for k in types)and not any(rules[k]for k in types):
        errors.append(loc+" 需为 "+" 或 ".join(types))
        return
    choices=spec.get("enum")
    if isinstance(choices,list) and not any(same(value,x)for x in choices):
        errors.append(loc+" 的值不在枚举中")
    if "const" in spec and not same(value,spec["const"]):
        errors.append(loc+" 需符合固定值")
    if isinstance(value,dict):
        req=spec.get("required")
        if type(req)is list:
            for k in req:
                if type(k)is str and k not in value:
                    errors.append(loc+" 缺少 "+k)
        props=spec.get("properties",{})
        if type(props)is dict:
            for k,sub in value.items():
                if k in props:
                    shape(sub,props[k],loc+"/"+safe_pointer(k),errors)
                elif spec.get("additionalProperties")is False and "patternProperties"not in spec:
                    errors.append(loc+" 存在未许可字段 "+k)
    if type(value)is list:
        for i,x in enumerate(value):
            shape(x,spec.get("items"),loc+"/"+str(i),errors)
    if type(value) in (list,str):
        size="Items"if type(value)is list else"Length"
        for pre,yes in [("min",lambda v:len(value)>=v),("max",lambda v:len(value)<=v)]:
            b=spec.get(pre+size)
            if type(b)is int and not yes(b):
                errors.append(loc+" 未满足 "+pre+size)
    if type(value)in(int,Decimal):
        for k,ok in [("minimum",lambda b:value>=b),("maximum",lambda b:value<=b)]:
            if type(spec.get(k)) in (int,Decimal)and not ok(spec[k]):
                errors.append(loc+" 未满足 "+k)


def contract(case,doc):
    spec=case.get("output_contract")
    errors=[]
    required=[]
    if type(spec)is dict:
        candidate=next((spec[k]for k in ("json_schema","schema","result_schema")if type(spec.get(k))is dict),None)
        if "properties"in spec or "required"in spec:
            shape(doc,spec,"$",errors)
        if candidate is not None:
            props=candidate.get("properties")
            needed=candidate.get("required")
            if (type(props)is dict or type(needed)is list) and candidate.get("type","object")=="object":
                shape(doc,candidate,"$",errors)
                if type(needed)is list:
                    required+=needed
        explicit=False
        for key in ("required","required_fields","required_keys","required_top_level","required_top_level_keys"):
            if type(spec.get(key)) is list:
                explicit=True
                required+=spec[key]
        if not explicit and type(spec.get("fields")) is list:
            required+=spec["fields"]
        if not explicit and type(spec.get("fields"))is dict:
            required+=[k for k,v in spec["fields"].items() if type(v)is dict and v.get("required")is True]
    elif type(spec)is list:
        required+=spec
    checked=[]
    for item in required:
        if type(item)is dict:
            if item.get("required")is False:
                continue
            k=item.get("name",item.get("key",item.get("field")))
        else:
            k=item
        if type(k)is not str or not k or (k not in doc and not re.fullmatch(r"[\w-]{1,80}",k)):
            continue
        checked.append(k)
        if k not in doc:
            errors.append("$ 缺少 "+k)
        elif isinstance(item,dict):
            shape(doc[k],item,"$/"+k,errors)
    require(not errors,"；".join(list(dict.fromkeys(errors))[:14]))
    if checked:
        print("已核明列顶层键 "+", ".join(dict.fromkeys(checked))[:360])
    else:
        print("没有独立识别完整必填清单。按真实契约逐项回查，不能据此称格式符合。")


def ids(values, field, which):
    require(type(values)is list,which+" 需为数组")
    found=[]
    for i,row in enumerate(values):
        key=row if field=="."else get(row,field if field.startswith("/") else "/"+safe_pointer(field))
        require(type(key)is int or (type(key)is str and key.strip()),f"{which} 第 {i+1} 项缺少有效标识")
        found.append(key)
    return found


def covers(case,doc,task,exact=False):
    for ip,op,ik,ok in task:
        want=ids(get(case,ip),ik,"任务")
        got=ids(get(doc,op),ok,"交件")
        require(len(set(want))==len(want),"任务标识不唯一，不能猜测对应")
        if not want:
            require(not got, "输入列表为空，交付却有对应项")
            print("两个指定列表均为空，未检查其他内容。")
            continue
        present=set(got)
        missing=[v for v in want if v not in present]
        require(not missing,"交件没有落点的检查项 "+encode(missing)[:300])
        if exact:
            require(len(got)==len(present),"覆盖表出现重复标识。只有要求逐项唯一时才用 --exact")
            require(not present-set(want),"覆盖表含未知检查标识")
            print("按键逐项对应",len(want),"项，未核语义")
            continue
        print("检查项标识可寻",len(want),"项。允许一项多处证据，仍须逐项判断内容。")
        if set(got)-set(want):
            print("注意　还有任务清单之外的标识，请核对来源。")


def state(d):
    v=d.get("status",d.get("run_status",d.get("状态","")))
    if type(v)is dict:v=v.get("code",v.get("state",""))
    return str(v).strip().casefold()


def unresolved(obj):
    if type(obj)is dict:return any(unresolved(x)for x in obj.values())
    if type(obj)is list:return any(unresolved(x)for x in obj)
    return type(obj)is str and LEFTOVER.search(obj)


def attachments(root,paths):
    out=[]
    for name in dict.fromkeys(paths):
        require(name.casefold()!="result.json","结果不能充当自身附件")
        p=relative(root,name)
        dest=root/"result.json"
        require(not dest.exists()or not dest.samefile(p),"附件不能是结果文件的别名")
        out.append((name,digest(p)))
    return out


def fingerprint(path):
    return digest(path) if path.exists() else None


def output_file(root,name,suffix):
    require(type(name) is str and name and not {".","..",""}.intersection(name.split("/"))
            and "\\" not in name and ":" not in name and name.lower().endswith(suffix)
            and name.lower()!="result.json","检查成品相对路径 "+str(name))
    p = root
    for part in name.split("/")[:-1]:
        p = p/part
        if p.exists() or p.is_symlink():
            folder(p)
    return root/name


def write_bundle(files,work,replace):
    """Back up changed files before replacing them. Write result.json last."""
    changes = []
    for path,text in files:
        old = None
        if path.exists() or path.is_symlink():
            old = source(path).read_bytes()
            if old==text.encode("utf8"):
                continue
            require(replace,"已有不同版本 "+str(path)+"，核实后用 --replace")
            backup = work/("prior-"+hashlib.sha256(old).hexdigest()[:24]+path.suffix)
            if not backup.exists():
                with backup.open("xb") as f:
                    f.write(old)
            require(source(backup).read_bytes()==old,"旧版备份不一致")
            print("旧版保留在",backup.name)
        changes.append((path,text,old))
    written = []
    try:
        for path,text,old in changes:
            save_text(path,text,replace=old is not None)
            written.append((path,old))
    except Exception:
        for path,old in reversed(written):
            if old is None:
                path.unlink()
            else:
                save_text(path,old.decode("utf8"))
        raise


def deliver(args,inp,work,out):
    saving = args.command=="save"
    result = out/"result.json"
    case = load(inp/"case.json")
    original = case_id(case)
    journal = work/"receipt.json"
    index,plan = None,None
    generated,refs = {},[]
    if saving:
        folder(work,True)
        if args.draft is None and (args.work/"plan.json").exists():
            index = fetch(inp,work)
            plan,book,md = make(args.work,index)
            require(type(plan.get("result")) is dict,"请按 output_contract 填 plan.json 的 result，或显式指定原生草稿文件")
            obj = project(plan["result"],book,md)
            if args.md:
                generated[args.md] = (output_file(out,args.md,".md"),md)
            if args.json:
                generated[args.json] = (output_file(out,args.json,".json"),encode(book,True)+"\n")
            require(not unresolved(obj),"plan 的 result 请用 [[编号.cite]] 或 [[evidence]]，直接引文标记只适用于原生草稿")
        else:
            require(not args.md and not args.json,"自动导出附件需要 plan.json")
            path = args.draft or args.work/"draft.json"
            require(path.resolve()!=result.resolve(),"请把草稿放在工作区")
            obj = load(path)
            if unresolved(obj):
                index = fetch(inp,work)
                obj = expand(obj,index,refs)
        require(type(obj) is dict,"结果顶层需为 JSON 对象")
        if "case_id" not in obj:
            obj = {"case_id":original,**obj}
    else:
        obj = load(result)
    require(type(obj) is dict and same(obj.get("case_id"),original),"case_id 或类型与原件不符")
    require(not unresolved(obj),"尚有未展开的索引标记")
    require(len(obj)>1,"交件只有 case_id，需实际结果或说明缺口")
    contract(case,obj)
    covers(case,obj,args.cover)
    covers(case,obj,args.exact,True)
    names = list(args.need)+list(generated)
    for ptr in args.artifact:
        value = get(obj,ptr)
        require(type(value) is str,"附件位置不是相对路径 "+ptr)
        names.append(value)
    for ptr in args.present:
        v = get(obj,ptr)
        require(v is not None and (type(v) not in (str,list,dict) or (v.strip() if type(v) is str else v)),
                "指定位置为空 "+ptr)
    before = attachments(out,[name for name in names if name not in generated])
    if saving:
        folder(out,True)
        text = encode(obj,True)+"\n"
        require(same(decode(text),obj),"序列化后内容发生变化")
        if result.exists() or result.is_symlink():
            prior = load(result)
            require(type(prior) is dict and same(prior.get("case_id"),original),"旧结果属于其他案例，请分开交付")
        write_bundle(list(generated.values())+[(result,text)],work,args.replace)
        require(same(load(result),obj),"重新读取的结果与草稿不一致")
        require(before==attachments(out,[name for name in names if name not in generated]),"保存期间附件发生变化")
    records = attachments(out,names)
    current = digest(result)
    if saving:
        receipt = dict(case_id=original,case_sha256=digest(inp/"case.json"),sha256=current,bindings=refs,artifacts=records)
        if index:
            receipt.update(sources=index["files"],index=index["stamp"],layout=fingerprint(args.work/"layout.json"))
        if plan:
            receipt.update(plan=digest(args.work/"plan.json"),notes=[n["id"] for n in book["notes"]])
        save_text(journal,encode(receipt,True)+"\n")
    elif journal.is_file():
        note = load(journal)
        require(note.get("sha256")==current,"结果与最后一次 save 不同")
        require(note.get("case_sha256")==digest(inp/"case.json"),"案例已变，旧回执失效")
        if "sources" in note:
            index = fetch(inp,work)
            require(index["files"]==note["sources"] and index["stamp"]==note["index"],"证据来源或段号版本变化")
            require(note["layout"]==fingerprint(args.work/"layout.json"),"layout.json 变化，请重核")
        if "plan" in note:
            require(note["plan"]==digest(args.work/"plan.json"),"plan.json 与交件不同，请检查是否忘了 save")
        for name,old_sha in note.get("artifacts",[]):
            require(attachments(out,[name])==[(name,old_sha)],"成品附件已变 "+name)
        print("与保存记录一致，已查附件",len(note.get("artifacts",[])))
    else:
        print("没有本地保存记录，未验证来源绑定")
    print("已回读",result,"状态",state(obj) or "按原约定复核","SHA256",current)
    print("仅核已识别格式、指定位置和记录一致性，核对实际覆盖、语义和限制后再结束。")
