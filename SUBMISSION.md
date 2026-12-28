# 可回查的离线学术检索 · 2.0

此 Skill 在已获准的文献材料中做主题检索、已知条目核验、引用追踪与本地清单比对。核心是分清三件事。哪条查询实际命中了哪条原始记录，哪些记录有证据属于同一版本，入选判断究竟用了哪一条原文。先按单条记录检索，再按版本计数，最后由使用者结合语义筛选并核对交付。

## 使用条件

将目录原样放在可读位置，保留 [SKILL.md](SKILL.md)、[检索说明](references/search.md)、[审阅说明](references/review.md) 与 scripts 下全部模块。命令入口为 [scripts/search.py](scripts/search.py)。本版自带全部检索规则和源代码，无需安装、联网、账户、预训练索引或内置文献库。用 Python 3.9 及以上标准库，文件用 UTF-8。可选的 PDF 文本层读取使用本机 pdftotext 或 pypdf。缺工具时单列未读部分。只处理有权读取的材料，工作目录可能含原文，不要整包分享。

默认读取 `/input/case.json`、`/input/task.md` 及明确选择的本地文件。默认工作和成品目录分别为 `/app/work` 和 `/app/output`。各命令都支持追加 `--input 目录 --work 目录 --out 目录`，三个目录互不嵌套。安装位置变化时把脚本路径换成实际位置。每个案例独立使用一组目录。

## 可以复跑的最小示例

以下记录、要求和结果均为自拟接口示例。没有真实论文、远端请求或测评结论。把当前目录设为 Skill 根目录，在可写的本地环境运行下面的 Python 代码。它新建一个练习目录，直接调用相同的命令入口。运行中先读选定条目，再用示例筛选决定演示保存。实际任务须根据当前证据重新作决定。

```python
from pathlib import Path
import json, subprocess, sys, tempfile
base = Path(tempfile.mkdtemp(prefix="search-example-"))
inp, work, out = [base / n for n in ("input", "work", "output")]
inp.mkdir()
work.mkdir()
def put(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
def run(*args):
    subprocess.run([sys.executable, "-B", "scripts/search.py", *args,
                    "--input", str(inp), "--work", str(work), "--out", str(out)], check=True)
def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

put(inp/"case.json", {"case_id":"demo", "output_contract":
    {"required":["case_id","papers","log","screen","status","limits"]}})
(inp/"task.md").write_text("仅在附件查用光束测雾滴的实测条目，给出入选依据。", encoding="utf-8")
put(inp/"library.json", [
    {"id":"X","title":"雾滴的测量","abstract":"用光束测了雾滴直径。","year":2020},
    {"id":"Y","title":"光束仪器校准","abstract":"仅校准仪器，未测样品。"}])
run("inspect")
put(work/"plan.json", {"question":"哪些条目实际用光束测雾滴？", "sources":["library.json"],
    "groups":{"样品":["雾滴"], "手段":["光束"]}})
run("run")
run("show", "X", "Y")
idx = read(work/"index.json")
put(work/"decisions.json", {"run_id":idx["run_id"], "decisions":[
    {"id":"w1","decision":"include","why":"摘要明确给出手段、样品和实测指标。",
     "evidence":[["r1","abstract","用光束测了雾滴直径"]]},
    {"id":"w2","decision":"exclude","why":"仅校准仪器。",
     "evidence":[["r2","abstract","未测样品"]]}],
    "stop":"两条均已核读。","limits":["仅查给定题录，作者、刊名和 DOI 未提供。"]})
run("review")
put(work/"draft.json", {
    "papers":{"$select":{"paper_id":"id","title":"title","year":"year","why":"why",
                         "proof":"evidence","fields":"provenance"}},
    "log":{"$take":"/queries"}, "screen":{"$take":"/screening"},
    "status":"complete", "limits":{"$take":"/limits"}})
run("save", "--bind", "/papers", "paper_id=id", "title=title")
run("check")
result = read(out/"result.json")
assert result["case_id"] == "demo"
assert [r["paper_id"] for r in result["papers"]] == ["X"]
print(result["papers"][0]["proof"], out/"result.json")
```

示例输出节选如下。首轮命中 X，邻近检索另得 Y，审阅后仅留 X。原文区间以解码后字符计，从零起，右端不含。

```json
{"paper_id":"X","title":"雾滴的测量","year":2020,"proof":[{"rid":"r1","source":"s1","loc":"library.json#/0/abstract","field":"abstract","quote":"用光束测了雾滴直径","span":[0,9],"kind":"literal"}]}
```

## 自查与维护

- `inspect` 显示结构和任务摘要。核对原件。检索后在 index.json 查实际来源数、空响应、碰撞和未命中。选择一条入选和一个相邻干扰项，分别用 show 或原路径复核。短引、年份和 DOI 指到不同版本时重新裁定。
- `review` 从原输入复算，`save` 按草稿生成结果，`check` 回读已保存内容。绑定字段、顺序或源文件改变会报错。工作副本不足以证明最终交件的科学正确性。检查原始契约、附件和部分完成原因后再结束。
- [localio.py](scripts/localio.py) 处理读取和落盘，[sources.py](scripts/sources.py) 处理适配与定位，[identity.py](scripts/identity.py) 负责版本、引用和增量，[retrieval.py](scripts/retrieval.py) 负责查询初排，[review.py](scripts/review.py) 归属证据，[deliver.py](scripts/deliver.py) 投影和复核。新格式先用 map 或明确原字段转换。修改规则后复跑示例和易混反例，保留同一材料和查询设置下的变化，不沿用旧 run_id。
- 适用范围是能装入内存的本地快照。未提供的库、缺页、付费内容、未解析的引用以及未定义的同义词都可能导致遗漏。没有独立相关性标注时只报告实际检索与复核数量，不估计全库召回或比较提升。
