# 一个可运行的最小示例

下面是自拟接口示例。作者给出结果段，要求修语法，保留数值、对象、限定与引用，交付正文和每句的理由。练习时把下面代码存为工作目录中的 `try_edit.py`，运行 `python3 try_edit.py /skills/weekly-skill`。本地可把末尾路径替换为解压后的 Skill 根目录。只在当前目录新建 `edit-example`，重复运行改用另一个空目录。

```python
import json, subprocess, sys
from pathlib import Path

S = Path(sys.argv[1]).resolve() / "scripts"
root = Path("edit-example")
root.mkdir()
inp, work, out = root/"input", root/"work", root/"output"
inp.mkdir()
w = work/"edit"

def put(file, data):
    value = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2)
    file.write_text(value, encoding="utf-8")

def run(tool, *args):
    subprocess.run([sys.executable, str(S/tool), *map(str, args)], check=True)

put(inp/"case.json", {"case_id":"local-demo","output_contract":{
    "required":["case_id","status","text","changes","source","uncertainty"]}})
put(inp/"task.md", "润色英文结果段，保留比较、限定及引文。输出全文、逐句原改文及理由。")
put(inp/"paper.txt", "Each sensor were tested for 6 h. The east and west sensors may differ [3].")
run("delivery.py", "brief", "--input", inp)
run("edit.py", "init", inp/"paper.txt", w)

# 真实使用时先读清单，再由编辑按当次编号给出决定。
put(w/"rules.json", {"actors":["east","west"],"chains":{"2":["east","west","may","[3]"]}})
put(w/"plan.json", {
    "1":[["were","was","主谓一致","Each sensor 为单数，过去时被动语态用 was，保留 6 h。"]],
    "2":"保留原句。may 限定东西两侧传感器的潜在差异，[3] 仍附本句。"})
run("edit.py", "build", w)
run("edit.py", "verify", w)
assert json.loads((w/"built/audit.json").read_text(encoding="utf-8"))["state"] == "assembled"

put(work/"draft.json", {"status":"complete","source":"paper.txt L1","uncertainty":[],
    "text":{"$read":"edit/built/revised.txt"},
    "changes":{"$read":"edit/built/changes.json","fields":{
        "id":"/id","start":"/start","end":"/end","before":"/before","after":"/after",
        "kind":"/kind","why":"/why"}}})
paths = ["--input",inp,"--work",work,"--out",out]
run("delivery.py", "save", *paths, "--present","/changes",
    "--copy","edit/built/revised.txt","edited.txt","--copy","edit/built/comparison.md","comparison.md")
run("delivery.py", "check", *paths, "--need","edited.txt","--need","comparison.md")
print((out/"result.json").read_text(encoding="utf-8"))
```

### 示例输出

`output/edited.txt` 的完整示意正文为

> Each sensor was tested for 6 h. The east and west sensors may differ [3].

`output/comparison.md` 提供逐句对照。`output/result.json` 保留 local-demo、完成状态、来源、全文、不确定项和两条变化记录。以下是相同对照的简排示例。

| 位置 | 原文 | 改文 | 类型与理由 |
|---|---|---|---|
| paper.txt 第 1 行第 1 句 | Each sensor were tested for 6 h. | Each sensor was tested for 6 h. | 主谓一致。Each sensor 为单数，过去时被动语态用 was，保留 6 h。 |
| paper.txt 第 1 行第 2 句 | The east and west sensors may differ [3]. | The east and west sensors may differ [3]. | 保留原句。may 限定东西两侧传感器的潜在差异，[3] 仍附本句。 |

若作者另指定表格、双语列、字段名、状态或附件，以其约定重新映射。不要把这个示例的原文、编号、字段或决定用于其他稿件。
