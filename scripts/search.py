"""Offline literature search, inspection, review and verifiable local delivery."""
import argparse
from pathlib import Path
import sys
sys.dont_write_bytecode = True

from deliver import deliver
from identity import resolver
from localio import case, clip, dumps, inspect, local, need, ordinary, read, sha, stamp, write
from retrieval import execute
from review import screen, view


def arguments():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = p.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    for name, default in (("input", "/input"), ("work", "/app/work"), ("out", "/app/output")):
        common.add_argument("--" + name, type=Path, default=Path(default))

    def cmd(name, help_text):
        return sub.add_parser(name, parents=[common], allow_abbrev=False, help=help_text)

    cmd("inspect", "查看任务与材料结构")
    run = cmd("run", "按 work/plan.json 执行本地检索")
    run.add_argument("--top", type=int, default=16)
    run.add_argument("--skip", type=int, default=0)
    show = cmd("show", "按 w 或 r 编号回查同版原件、冲突和路径")
    show.add_argument("ids", nargs="+")
    show.add_argument("--field", choices=["title", "abstract", "keywords", "text"])
    show.add_argument("--find", help="在原始文字片段中找逐字短语")
    show.add_argument("--full", action="store_true", help="附完整各轮命中与书目字段")
    show.add_argument("--limit", type=int, default=9000)
    cmd("review", "核对 work/decisions.json，生成 bundle.json")
    save = cmd("save", "投影 work/draft.json，回读 out/result.json")
    save.add_argument("--replace", action="store_true")
    check = cmd("check", "重新核对已落盘成品、绑定和附件")
    for command in (save, check):
        command.add_argument("--bind", nargs="+", action="append", default=[],
                             help="绑定数组，例 --bind /papers article_id=id year=year")
        command.add_argument("--need", action="append", default=[], help="out 下应有的非空附件，逐个给出")
    return p.parse_args()


def fresh(args):
    root, work = args.input, args.work
    problem = case(root)
    plan = read(local(work, "plan.json"))
    data = execute(root, plan)
    data["case_id"] = problem["case_id"]
    data["case_sha256"] = sha(local(root, "case.json"))
    if (root / "task.md").exists():
        data["task_sha256"] = sha(local(root, "task.md"))
    data["run_id"] = stamp(data)[:16]
    return data


def verified(args, cached=False):
    disk = read(local(args.work, "index.json"))
    if cached and all("sha256" in s for s in disk["sources"]):
        token = disk.pop("run_id")
        need(stamp(disk)[:16] == token, "索引有变，重新 run")
        disk["run_id"] = token
        need(dumps(disk["plan"]) == dumps(read(local(args.work, "plan.json"))), "检索计划有变，重新 run")
        need(disk["case_sha256"] == sha(local(args.input, "case.json")), "case.json 有变，重新 run")
        task = args.input / "task.md"
        need(disk.get("task_sha256") == (sha(task) if task.exists() else None), "任务有变，重新 run")
        for s in disk["sources"]:
            need(sha(local(args.input, s["file"])) == s["sha256"], "材料有变，重新 run " + s["file"])
        return disk
    data = fresh(args)
    need(dumps(data) == dumps(disk), "输入、检索设置或索引发生变化，重新 run 并核对新编号")
    return data


def decisions(args):
    index = verified(args)
    return screen(index, read(local(args.work, "decisions.json")))


def checked_bundle(args):
    obj = decisions(args)
    saved = read(local(args.work, "bundle.json"))
    need(dumps(saved) == dumps(obj), "筛选稿与已核版本不同，重新 review")
    return obj


def overview(data, args):
    print("run_id", data["run_id"], data["plan"]["question"])
    print("本地实查", clip(dumps(data["summary"]), 680))
    for s in data["sources"]:
        print(s["sid"], s["db"], s["role"], s["status"], s["count"], clip(dumps(s["issues"]), 230))
    for q in data["rounds"]:
        print(q["query"]["id"], "原条", len(q["retrieval"]), "去重", len(q["works"]),
              "新得", len(q["added"]), clip(" ".join(q["added"]), 220), "累计", q["cumulative"])
    print("初排（未决定纳排）  编号  题录  初排依据  题名  风险")
    shown = data["order"] or list(data["works"])
    for w in shown[args.skip:args.skip+args.top]:
        work = data["works"][w]
        best = work.get("best", {})
        rid = best.get("rid", work["rows"][0])
        r = data["records"][rid]
        tag = best.get("query") or ("graph" if "via_graph" in work else "lookup" if "via_lookup" in work else "未命中")
        parts = []
        if best.get("missing"):
            parts.append("缺组=" + ",".join(best["missing"]))
        if w in data["delta"]:
            parts.append(data["delta"][w]["status"])
        print(w, ",".join(work["rows"]), r["v"].get("id", "-"), tag, best.get("score"),
              clip(r["v"].get("title", "[题名缺失]"), 130),
              " ".join(parts + work["flags"] + work.get("review_flags", [])))
    if data["term_clues"]:
        print("候选共现词，须核词义", " ".join(t["samples"][0]["term"] for t in data["term_clues"][:12]))
    print("详表 work/index.json。用 show w编号 回查。decisions.json 的 run_id 取", data["run_id"])


def show(args, data):
    need(args.limit >= 100, "--limit 至少 100")
    remaining = args.limit
    resolve = resolver(data["records"].values())
    for key in args.ids:
        if key not in data["records"] and key not in data["works"]:
            value, state = resolve(key)
            need(value, "标识 " + key + " " + state + "，核实原始行或用 w/r 编号")
            key = value
        d = view(data, key, args.field, args.find)
        if not args.full:
            work = d["work"]
            lines = [work["wid"] + " " + dumps({k: v for k, v in work.items() if k not in ("variants",)})]
            for row in d["records"]:
                lines.append(row["rid"] + " " + row["loc"] + " " + dumps(row["v"]))
                if row["alternatives"]:
                    lines.append("同条多值 " + dumps(row["alternatives"]))
                if row.get("notice_fields"):
                    lines.append("关联与状态（回看原件） " + clip(dumps(row["notice_fields"]), 700))
                for part in row["excerpts"]:
                    if part["field"] == "title" and not (args.field or args.find):
                        continue
                    lines.append(part["field"] + " " + part["loc"] + " " + part["text"])
                if "more" in row:
                    lines.append(row["more"])
            if d["edges"]:
                lines.append("相关边 " + clip(dumps(d["edges"]), 980))
            if d["local_comparison"]:
                lines.append("对照已有清单 " + dumps(d["local_comparison"]))
            best = work.get("best", {})
            if best.get("query"):
                hit = d["queries"][best["query"]][best["rid"]]
                lines.append("实际命中 " + dumps({k: [(x["field"], x["quote"]) for x in v]
                                                   for k, v in hit["hits"].items()}))
                if hit["excluded"]:
                    lines.append("排除词 " + dumps(hit["excluded"]))
            s = "\n".join(lines)
        else:
            s = dumps(d, True)
        print(clip(s, remaining))
        remaining -= len(s)
        if remaining < 100:
            print("显示达上限，分批 show 或查 work/index.json")
            break


def main():
    args = arguments()
    ordinary(args.input, True)
    roots = [p.resolve() for p in (args.input, args.work, args.out)]
    need(len(set(roots)) == 3 and not any(p in q.parents for p in roots for q in roots),
         "输入、工作、成品目录应互相独立")
    if args.command == "inspect":
        inspect(args.input)
        return
    args.work.mkdir(parents=True, exist_ok=True)
    ordinary(args.work, True)
    if args.command == "run":
        need(args.top >= 0 and args.skip >= 0, "分页取非负整数")
        index = fresh(args)
        write(args.work / "index.json", index, pretty=False)
        overview(index, args)
    elif args.command == "show":
        show(args, verified(args, cached=True))
    elif args.command == "review":
        obj = decisions(args)
        write(args.work / "bundle.json", obj)
        print("已核筛选", len(obj["screening"]), "入选", len(obj["selected"]),
              "未审", len(obj["coverage"]["unreviewed"]), "待定", len(obj["coverage"]["held"]))
        for row in obj["selected"]:
            print(row["rank"], row["wid"], row["id"], row["doi"], clip(row["title"] or "[无题名]", 110),
                  "缺失", row["missing"], "待裁定", list(row["unresolved"]))
        print("work/bundle.json 供逐项投影。尚未交付，须按原约定写 work/draft.json 并 save。")
    else:
        if args.command == "save":
            args.out.mkdir(parents=True, exist_ok=True)
        ordinary(args.out, True)
        deliver(args, lambda: checked_bundle(args))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (KeyError, TypeError, ValueError, IndexError, OSError, AttributeError, RecursionError, OverflowError) as ex:
        sys.exit("未完成 " + type(ex).__name__ + " " + str(ex))
