"""Materialize manuscript fields explicitly chosen by the editor and verify the final JSON."""
import sys
sys.dont_write_bytecode=True
import argparse
from pathlib import Path
from decimal import Decimal
import hashlib
import re
from paperio import (require, relative, folder, source, load, encode, decode, save_text,
                     safe_pointer, get, case_id, digest, separated, clip)
from edit import verify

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
        if "properties"in spec or "type"in spec or "required"in spec:
            shape(doc,spec,"$",errors)
        if candidate is not None:
            props=candidate.get("properties")
            needed=candidate.get("required")
            if (type(props)is dict and "case_id"in props)or(type(needed)is list and "case_id"in needed):
                shape(doc,candidate,"$",errors)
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


def attachments(root,paths):
    out=[]
    for name in dict.fromkeys(paths):
        require(name.casefold()!="result.json","结果不能充当自身附件")
        p=relative(root,name)
        dest=root/"result.json"
        require(not dest.exists()or not dest.samefile(p),"附件不能是结果文件的别名")
        out.append((name,digest(p)))
    return out

def brief(inp,case):
    print("case_id",encode(case_id(case)))
    task=inp/"task.md"
    print(clip(source(task).read_text(encoding="utf-8-sig"),3200) if task.exists() else "核实 task.md 所在位置")
    print("output_contract",clip(encode(case.get("output_contract")),4200))
    print("输入文件",clip("\n".join(str(x.relative_to(inp)) for x in sorted(inp.rglob("*")) if x.is_file()),1900))
    def preview(obj,ptr=""):
        if isinstance(obj,list):
            print(ptr,"共",len(obj),"项，仅展示首项")
            if obj:
                preview(obj[0],ptr+"/0")
        elif isinstance(obj,dict):
            for key,v in list(obj.items())[:35]:
                if ptr or key!="output_contract":
                    preview(v,ptr+"/"+safe_pointer(key))
        else:
            print(ptr,clip(encode(obj),100))
    if len(encode(case))>5000:
        preview(case)
    else:
        print(encode({k:v for k,v in case.items() if k!="output_contract"}))
    print("定位概览可能截断。核对原件、任务全文、版本及所有约定。")


class Binder:
    def __init__(self,work):
        self.work=work
        self.tracked={}
        self.projects={}

    def track(self,rel):
        path=relative(self.work,rel)
        self.tracked[rel]=digest(path)
        if path.parent.name=="built":
            p=path.parent.parent
            if p not in self.projects:
                self.projects[p]=verify(p)
            require(path.name in load(p/"build.json")["output"],"非当次 build 产物 "+rel)
        return path

    def expand(self,obj):
        if type(obj)is list:
            return [self.expand(v) for v in obj]
        if type(obj)is not dict:
            return obj
        if "$read" not in obj:
            return {k:self.expand(v) for k,v in obj.items()}
        require(set(obj)<={"$read","pointer","fields","actions"},"未知 $read 参数")
        path=self.track(obj["$read"])
        if path.suffix.lower()==".json":
            value=load(path)
        else:
            value=path.read_bytes().decode("utf-8-sig")
        if "pointer" in obj:
            value=get(value,obj["pointer"])
        if "actions" in obj:
            require(type(value)is list and type(obj["actions"])is list,"actions 用状态数组过滤 changes.json")
            value=[v for v in value if v["action"] in obj["actions"]]
        if "fields" in obj:
            mapping=obj["fields"]
            require(type(value)is list and type(mapping)is dict and mapping,"fields 需把数组映射成非空对象列表")
            value=[{k:get(row,ptr) for k,ptr in mapping.items()} for row in value]
        # Source text is data. Do not evaluate templates hidden inside it.
        return value


def replace_file(path,txt,replace,work):
    if path.exists() or path.is_symlink():
        original=source(path).read_bytes()
        if original==txt.encode("utf-8"):
            return
        require(replace,"已有不同版本，核对后用 --replace 更新同案交件 "+path.name)
        backup=folder(work/"prior",True)/hashlib.sha256(original).hexdigest()
        if not backup.exists():
            backup.write_bytes(original)
        require(source(backup).read_bytes()==original,"未能核实备份")
    save_text(path,txt,replace=replace)


def publish(args):
    inp=folder(args.input)
    case=load(inp/"case.json")
    if args.cmd=="brief":
        return brief(inp,case)
    work,out=args.work,args.out
    separated(inp,work,out)
    key=case_id(case)
    folder(work,True)
    folder(out,True)
    target=out/"result.json"
    journal=work/"receipt.json"
    b=Binder(work)
    copy={}
    if args.cmd=="save":
        obj=b.expand(load(work/"draft.json"))
        require(type(obj)is dict,"draft.json 须为对象")
        if "case_id" not in obj:
            obj={"case_id":key,**obj}
        if target.exists():
            require(same(load(target).get("case_id"),key),"现有交件属于另一案例")
        for rel,name in args.copy:
            require(bool(name) and "/" not in name and "\\" not in name and ":" not in name and
                    name not in (".","..") and name.lower()!="result.json" and name not in copy,
                    "--copy 目标须为唯一的普通附件名")
            p=b.track(rel)
            copy[name]=p.read_bytes().decode("utf-8")
    else:
        obj=load(target)
        if journal.exists():
            note=load(journal)
            require(digest(target)==note["result"] and digest(inp/"case.json")==note["case"],"案例或结果与保存记录不一致")
            if note.get("task"):
                require(digest(inp/"task.md")==note["task"],"任务文件版本改变")
            for rel,sha in note["bindings"].items():
                require(digest(b.track(rel))==sha,"绑定产物变化 "+rel)
            for rel,sha in note["artifacts"]:
                require(digest(relative(out,rel))==sha,"附件变化 "+rel)
        else:
            print("无本地回执，仅核指定项")
    require(type(obj)is dict and same(obj.get("case_id"),key) and len(obj)>1,"case_id、类型或结果内容有误")
    contract(case,obj)
    covers(case,obj,args.exact,True)
    covers(case,obj,args.cover)
    for ptr in args.present:
        v=get(obj,ptr)
        require(v is not None and (type(v) not in (str,list,dict) or (v.strip() if type(v)is str else v)),
                "指定位置为空 "+ptr)
    names=args.need+list(copy)
    for name in names:
        if name not in copy:
            relative(out,name)
    for root,progress in b.projects.items():
        if progress=="partial":
            report=load(root/"built"/"audit.json")
            print("仍有未审或待确认项，须据实写明",root.name,report["counts"],report["issues"])
            if report["unread"] or report["counts"].get("pending"):
                require(state(obj) not in ("complete","completed","done","ok","success","完成","成功"),
                        "正文尚有未审或未核候选，不能按全稿完成保存")
    if args.cmd=="save":
        text=encode(obj,True)+"\n"
        require(same(decode(text),obj),"序列化差异")
        for name,data in copy.items():
            require(data.strip(),"空附件 "+name)
            replace_file(out/name,data,args.replace,work)
        links=attachments(out,names)
        replace_file(target,text,args.replace,work)
        require(same(obj,load(target)) and links==attachments(out,names),"成品回读差异")
        note=dict(case=digest(inp/"case.json"),result=digest(target),artifacts=links,bindings=b.tracked)
        if (inp/"task.md").exists():
            note["task"]=digest(inp/"task.md")
        save_text(journal,encode(note,True)+"\n")
    else:
        attachments(out,names)
    print("已回读",target,"case_id",encode(key),"状态",state(obj) or "按本案字段复核","。核查语义、未识别的约定和原生附件。")


def main():
    p=argparse.ArgumentParser(description="读取任务或按原始字段保存、回读成品")
    sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("brief","save","check"):
        a=sub.add_parser(name)
        a.add_argument("--input",type=Path,default=Path("/input"))
        if name=="brief":
            continue
        a.add_argument("--work",type=Path,default=Path("/app/work"))
        a.add_argument("--out",type=Path,default=Path("/app/output"))
        a.add_argument("--need",action="append",default=[],help="核对交付目录内的非空附件")
        a.add_argument("--present",action="append",default=[],help="必须非空的结果指针")
        for opt in ("--exact","--cover"):
            a.add_argument(opt,nargs=4,action="append",default=[],metavar=("INPUT","RESULT","ID","OUT_ID"))
        if name=="save":
            a.add_argument("--replace",action="store_true")
            a.add_argument("--copy",action="append",nargs=2,default=[],metavar=("WORK_REL","OUT_NAME"))
    publish(p.parse_args())


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError,KeyError,TypeError,AttributeError,OSError,IndexError,RecursionError) as exc:
        sys.exit("未完成　"+str(exc))


