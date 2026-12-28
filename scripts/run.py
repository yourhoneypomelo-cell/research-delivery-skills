"""A local manuscript workbench. All defaults can be overridden on the command line."""
from pathlib import Path
import argparse
import sys
import subprocess

sys.dont_write_bytecode=True
from paperio import separated, folder, relative, load, clip
from manuscript import page_png
from indexer import build, fetch
from structure import read_rows, write_map, skim
from notebook import make, query
from delivery import deliver


class Once(argparse.Action):
    def __call__(self, parser, ns, value, option_string=None):
        used=getattr(ns,"_assigned",set())
        if self.dest in used:
            parser.error(option_string+" 重复")
        used.add(self.dest)
        ns._assigned=used
        setattr(ns,self.dest,value)


def parser():
    p=argparse.ArgumentParser(description="定位原文、检查证据并保存按实际任务完成的使用成果。",allow_abbrev=False)
    sub=p.add_subparsers(dest="command",required=True)
    common=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    common.add_argument("--input",type=Path,default=Path("/input"),action=Once)
    common.add_argument("--work",type=Path,default=Path("/app/work"),action=Once)
    common.add_argument("--out",type=Path,default=Path("/app/output"),action=Once)
    def option(n,txt):
        return sub.add_parser(n,parents=[common],help=txt,allow_abbrev=False)
    start=option("start","先读任务、字段和材料，建立可从原文回查的段号")
    start.add_argument("--only",action="append",default=[],help="只索引指定相对路径及任务文件，可按目标顺序重复")
    start.add_argument("--columns",metavar=("PDF","FIRST","LAST"),nargs=3,action="append",default=[],
                       help="按相对路径和物理页范围尝试分左右栏，先核对版面")
    start.add_argument("--ocr",type=int,choices=range(0,13),default=0,action=Once,
                       help="可选，尝试的空白或稀疏页与单图数量上限，默认不 OCR")
    start.add_argument("--lang",default="eng",action=Once)
    see=option("read","读取闭区间内的段落")
    see.add_argument("start",type=int)
    see.add_argument("end",type=int,nargs="?")
    pick=option("pick","按给定顺序读多处编号，例如 pick 3 80 250")
    pick.add_argument("ids",nargs="+",type=int)
    find=option("find","按关键词查找，并显示同一文件中的邻段")
    find.add_argument("terms",nargs="+")
    find.add_argument("--file",action=Once)
    find.add_argument("--all",action="store_true",help="要求同一段包含所有关键词")
    find.add_argument("--start",type=int,default=1,action=Once)
    find.add_argument("--context",type=int,default=1,choices=range(7),action=Once)
    table=option("table","按表头或数据段号看规则表和附近的题注")
    table.add_argument("id",type=int)
    mapping=option("map","依据 layout.json 更新章节和表格，不改段号")
    route=option("skim","按章读首尾、对象、定义和限定语线索")
    route.add_argument("--file")
    route.add_argument("--start",type=int,default=1)
    for view in (see,find,pick,table,mapping,route):
        view.add_argument("--limit",type=int,default=8500,action=Once)
    page=option("page","渲染指定 PDF 的单页，供核对")
    page.add_argument("file")
    page.add_argument("number",type=int)
    option("make","由工作区 plan.json 构建并回读 view 下的笔记与待核提示")
    search=option("query","查复用笔记与关联条件，可单独指定已导出的 notes.json")
    search.add_argument("terms",nargs="*")
    search.add_argument("--kind")
    search.add_argument("--at",type=int)
    search.add_argument("--book",type=Path,action="append",help="可重复，多篇并列查看")
    search.add_argument("--jsonl",action="store_true",help="每条命中输出一行 JSON，含条件、出处与缺口")
    search.add_argument("--limit",type=int,default=7000)
    save=option("save","将工作草稿写为正式的 result.json 并读回")
    save.add_argument("draft",nargs="?",type=Path,help="另选原生结果草稿。默认用工作区 plan.json，若不存在则读 draft.json")
    save.add_argument("--md",action=Once,help="同时交付 Markdown，相对文件名")
    save.add_argument("--json",action=Once,help="同时交付笔记 JSON，相对文件名")
    save.add_argument("--replace",action="store_true",help="确认需替换，先在工作目录备份同一案例的旧件")
    check=option("check","核对已经落盘的交件")
    for cmd in (save,check):
        cmd.add_argument("--need",action="append",default=[],help="交件目录的非空附件，可重复")
        cmd.add_argument("--artifact",action="append",default=[],help="保存着附件相对路径的 JSON Pointer")
        cmd.add_argument("--present",action="append",default=[],help="手动指定一处必须非空的 JSON Pointer")
        cmd.add_argument("--cover",nargs=4,metavar=("INPUT","RESULT","SOURCE_ID","RESULT_ID"),
                         action="append",default=[],help="检查指定任务列表中的标识是否均在交件列表中出现，标量列表用 .")
        cmd.add_argument("--exact",nargs=4,metavar=("INPUT","RESULT","SOURCE_ID","RESULT_ID"),
                         action="append",default=[],help="同 --cover，但要求标识一一对应，不允许遗漏、重复或多余标识")
    return p


def main():
    args=parser().parse_args()
    inp,work,out=args.input,args.work/"evidence",args.out
    try:
        if args.command=="query":
            for path in args.book or [args.work/"view"/"notes.json"]:
                query(load(path),args)
            return 0
        separated(inp,args.work,out)
        folder(inp)
        for path in (args.work,work,args.work/"view",out):
            if path.exists() or path.is_symlink():
                folder(path)
        if args.command=="start":
            build(inp,work,args)
        elif args.command=="page":
            import tempfile
            folder(work,True)
            path=relative(inp,args.file)
            if path.suffix.lower()!=".pdf":
                raise ValueError("page 用于 PDF")
            target=work/(path.stem+"-p"+str(args.number)+".png")
            with tempfile.TemporaryDirectory(dir=work) as d:
                tmp=Path(d)/"sheet.png"
                page_png(path,args.number,tmp)
                tmp.replace(target)
            print("核对物理页、页内编号与图表位置",target)
        elif args.command in ("find","read","pick","table"):
            read_rows(fetch(inp,work),args)
        elif args.command=="map":
            print(clip(write_map(fetch(inp,work),work),args.limit))
        elif args.command=="skim":
            skim(fetch(inp,work),args)
        elif args.command=="make":
            make(args.work,fetch(inp,work))
        else:
            deliver(args,inp,work,out)
        return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,RecursionError,
            OverflowError,RuntimeError,ImportError,TimeoutError,subprocess.SubprocessError) as exc:
        print("本步未完成　"+str(exc),file=sys.stderr)
        return 1


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
