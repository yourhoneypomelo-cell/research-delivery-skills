"""Read a named source cell or literal passage once, then reuse its actual string across slides."""
import csv
import re
from paperio import require, safe_pointer

MARK = re.compile(r"\{\{([\w-]+)\.([\w-]+)\}\}")


def line(index, n):
    require(type(n) is int and 1<=n<=len(index["rows"]),"unknown row "+str(n))
    row=index["rows"][n-1]
    require(row["file"]!="task.md" and "OCR" not in row["loc"],"use a primary text row checked against the original")
    return row


def split(row, sep=None):
    text=row["text"].strip()
    if sep is None:
        sep = "," if row["file"].lower().endswith(".csv") else "\t" if "\t" in text else "|" if "|" in text else "spaces"
    if sep=="spaces":
        return re.split(r"\s{2,}",text)
    require(len(sep)==1,"sep is one character or spaces")
    if sep=="|":
        text=text.strip("|")
    return [s.strip() for s in next(csv.reader([text],delimiter=sep,strict=True))]


def named_cell(index, spec):
    if isinstance(spec,list):
        require(len(spec)==4,"cell format [header id, row id, row name, column name]")
        spec=dict(zip(("header","row","key","column"),spec))
    row=line(index,spec["row"])
    result=dict(file=row["file"],row=row["id"],loc=row["loc"])
    if "quote" in spec:
        phrase,v=spec["quote"],spec["value"]
        require(isinstance(phrase,str) and isinstance(v,str) and v.strip() and phrase.strip()
                and row["text"].count(phrase)==1 and phrase.count(v)==1,
                "need one exact quote at the row containing the specified value once")
        if re.search(r"\d",v):
            require(not re.search(r"[\d.,+\-−]"+re.escape(v)+r"|"+re.escape(v)+r"[\d%]|"+re.escape(v)+r"[.,]\d",phrase),
                    "quote appears to truncate the number, sign or percent")
        result.update(value=v,quote=phrase,check="literal in a unique phrase")
        return result
    header=line(index,spec["header"])
    require(header["file"]==row["file"] and header["id"]<row["id"],"header must precede the row in the same file")
    head=split(header,spec.get("sep"))
    cells=split(row,spec.get("sep"))
    require(len(cells)==len(head)>1,f"column mismatch {head} vs {cells}, recheck original layout")
    require(cells[0]==spec["key"],f'row {row["id"]} belongs to {cells[0]!r}, not {spec["key"]!r}')
    col=spec["column"]
    require(head.count(col)==1,f"expected one exact column {col!r} in {head}")
    j=head.index(col)
    require(cells[j] and ("expect" not in spec or cells[j]==str(spec["expect"])),
            f'empty or unexpected value in {cells[0]} / {col}: {cells[j]}')
    result.update(value=cells[j],key=cells[0],column=col,index_1based=j+1,header=header["id"],
                  header_loc=header["loc"],check="named row and column")
    return result


def substitute(obj, ledger, uses, path=""):
    if isinstance(obj,list):
        return [substitute(v,ledger,uses,path+"/"+str(i)) for i,v in enumerate(obj)]
    if isinstance(obj,dict):
        return {k:substitute(v,ledger,uses,path+"/"+safe_pointer(k)) for k,v in obj.items()}
    if not isinstance(obj,str) or "{{" not in obj:
        return obj
    def change(m):
        key,name=m.groups()
        require(key in ledger and name in ledger[key].get("values",{}),
                f"{path}: unknown value {m.group(0)}")
        value=ledger[key]["values"][name]["value"]
        uses.append(dict(path=path,ref=key,name=name,value=value))
        return value
    return MARK.sub(change,obj)
