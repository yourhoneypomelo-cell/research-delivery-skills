"""A local manuscript workbench. All defaults can be overridden on the command line."""
from pathlib import Path
import argparse
import sys

sys.dont_write_bytecode=True
from paperio import separated, folder, clip
from manuscript import build, fetch, read_rows
from delivery import deliver
from cards import make_board
from weave import build as write_paper, STYLES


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
    for view in (see,find,pick):
        view.add_argument("--limit",type=int,default=8500,action=Once)
    board=option("board","读取工作目录 cards.txt，按问题、路线和目标条件对照原文")
    board.add_argument("--limit",type=int,default=4400,action=Once)
    write=option("write","读 cards.txt 和 draft.md，生成 view/paper.md、record.json、review.md")
    write.add_argument("--style",choices=STYLES,default="number",action=Once)
    write.add_argument("--language",choices=["zh","en"],default="zh",action=Once,help="出处表语言和默认书目标题，不翻译正文")
    write.add_argument("--refs",default=None,action=Once,help="文末标题，空串仅输出正文")
    write.add_argument("--diff",action="store_true",help="与工作目录 before.md 比较正文行")
    save=option("save","将工作草稿写为正式的 result.json 并读回")
    save.add_argument("draft",nargs="?",type=Path,help="默认工作目录下 draft.json")
    save.add_argument("--replace",action="store_true",help="确认需替换，先在工作目录备份同一案例的旧件")
    save.add_argument("--paper",action=Once,help="随结果导出当前稿件，给出交件目录内的 .md 或 .txt 文件名")
    save.add_argument("--trace",action=Once,help="随结果导出当前出处表，给出交件目录内的 .md 或 .txt 文件名")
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
        separated(inp,args.work,out)
        folder(inp)
        for path in (args.work,work,args.work/"view",out):
            if path.exists()or path.is_symlink():
                folder(path)
        if args.command=="start":
            build(inp,work,args)
        elif args.command in ("find","read","pick"):
            read_rows(fetch(inp,work),args)
        elif args.command=="board":
            index=fetch(inp,work)
            print(clip(make_board(args.work,index["rows"])[-1],max(500,args.limit)))
            print("完整对照见",args.work/"view"/"board.md")
        elif args.command=="write":
            write_paper(args,fetch(inp,work))
        else:
            deliver(args,inp,work,out)
        return 0
    except (OSError,ValueError,TypeError,KeyError,IndexError,RecursionError,OverflowError) as exc:
        print("未完成　"+str(exc),file=sys.stderr)
        return 1


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):stream.reconfigure(encoding="utf-8")
    sys.exit(main())
