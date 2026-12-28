# 论文原节笔记 · 2.0

**给一篇论文和阅读任务，得到可以拿回原文复核、按字段检索的笔记。** 适合把论文变成章节摘要、研究卡片、术语索引和有出处的比较记录。阅读者判断论文究竟支持什么。工具负责把手写判断接到具体位置，保留原章节次序，生成不同用途的可编辑文本。

Agent 从 [SKILL.md](SKILL.md) 进入。原件处理、数值口径和异常见[阅读方法](references/reading.md)。工作稿、锚点、输出映射和复用见[字段与接口](references/interface.md)。

## 最小调用示例

以下材料全部自拟，仅示范接口。工作目录用一个空的 `demo`，从本包根目录运行命令。文件均保存为 UTF-8。

**`demo/input/case.json`**

```json
{"case_id":"local-reading","output_contract":{"required":["case_id","status","answer","sources","uncertainty","changes","file"]}}
```

**`demo/input/task.md`**

```text
依原文次序整理问题、口径、回收率和边界，列出处与未报告项，另交可检索的 notes.json。
```

**`demo/input/paper.md`**

```text
## 为什么换标牌
同一阅览区换标牌前后，卡片回收率如何变化？
## 统计口径
前后各发出 20 张卡片。回收率为当日归还张数除以当日发出张数。
## 计数
| 指标 | 更换前 | 更换后 |
| --- | --- | --- |
| 回收率 | 60% | 75% |
注：当日归还张数为 12 和 15。
## 解释
更换后回收率较高。同期延长了开放时间，无法分离标牌的影响。
```

```sh
python3 scripts/run.py start --input demo/input --work demo/work --out demo/output
python3 scripts/run.py read 1 11 --input demo/input --work demo/work --out demo/output
```

读原文，确认第 8 段是回收率行。按本次阅读写 **`demo/work/plan.json`**。`R` 使用 `M` 的定义和 `L` 的限制。检索 `R` 时会带出这两处证据。

```json
{
  "title":"更换标牌前后的卡片回收率（示例）",
  "focus":["R"],
  "notes":[
    {"id":"Q","kind":"问题","claim":"同一阅览区换标牌前后，回收率如何变化？","refs":[2]},
    {"id":"M","kind":"方法","claim":"按当日归还数与发出数的比值计算，两期各发出 20 张。","refs":[4],"terms":["回收率"]},
    {"id":"R","kind":"结果","claim":"{{8:*}}。{{8:3-8:2}}。","conditions":"当日归还数依次为 12、15 张。","limits":"同期开放时间也变了。","refs":[9],"uses":["M","L"],"terms":["回收率"]},
    {"id":"L","kind":"边界","claim":"作者指出更换后回收率较高，但无法分离标牌与延长开放时间的影响。","refs":[11]}
  ],
  "gaps":["所给四节和表注未报告两期的具体日期。"],
  "result":{"status":"ok","answer":"[[md]]","sources":"[[evidence]]","uncertainty":"[[gaps]]","changes":["按原文四节提炼，复算回收率绝对差。"],"file":"notes.json"}
}
```

```sh
python3 scripts/run.py save --json notes.json --input demo/input --work demo/work --out demo/output
python3 scripts/run.py check --artifact /file --input demo/input --work demo/work --out demo/output
python3 scripts/run.py query 回收率 --kind 结果 --book demo/output/notes.json
```

**示例输出节选**　`demo/output/result.json` 的 `answer` 中含以下结果。`notes.json` 同时保留两列的原始值、原列名、算式、出处、关联笔记以及待核项。

```text
回收率（更换前 60%，更换后 75%）。回收率的差值为 +15 个百分点（更换后 − 更换前，按表中显示值计算）。
```

读者可用 `paper.md L6` 找表头、`L8` 核原值、`L9` 找归还数、`L4` 查分母、`L11` 查限制。指定任务若只收某些原生字段，按其约定换掉 `result`，不照搬示例。

## 设计与边界

- **原章和字段并存**　按主证据归节，保留可修正的起止段号。不同章节里同名的小节分开。按笔记类型、主词和别名再查一次，可从同一记录读到方法、证据与限制。
- **防止数值错配**　表值按坐标带出行列名。字面核验可发现部分数字截断和明确的两列互换。相同数字在邻格出现会给出回查线索。跨行引用保留两端位置，图读与文本层分开记。
- **避免重复改写**　同一份解释可生成 Markdown、结构化记录、按指定键排列的结果和筛选后的 JSON 行。首次形成有用结果即可保存，改动同案时保留旧件。输入改变后需重建索引。
- **需要阅读者判断**　标题边界、分析集、跨表可比性、因果归属、图像读数和证据是否充分均须结合原件。程序接受一条引文只说明能定位。只有检查过明确范围才能报告“未报告”。

## 环境和维护

本包自带全部脚本与方法说明。复制整个目录即可使用，入口 `scripts/run.py`。Python 3.9 起，常规文本、Markdown、JSON、简单 CSV/TSV 和 DOCX 正文使用标准库，无网络服务、密钥、后台进程或安装步骤。`paperio.py`、`manuscript.py`、`delivery.py` 和命令入口沿用本地旧版论文笔记的离线读写实现并按本版改造。章节、配表、证据与笔记模块随包提供。未打包第三方工具。

可选依赖使用本机已有安装。以下为开发时本地环境的版本或可选路径，正式使用以现场可用工具为准。

| 任务 | 可用工具与降级 |
|---|---|
| PDF 文本与版面 | 首选 Poppler 的 pdftotext，本地 26.11.0。可回退到 PyMuPDF 的 fitz 或 pypdf。后两者的行序可能不同，需要重新核对。 |
| 原页与 OCR | pdftoppm 或 PyMuPDF，本地 PyMuPDF 1.27.2.3。可选 Tesseract 5.4.0 和相应语言包。缺失时保留人工核查入口。 |
| 电子表格 | 如已装 openpyxl，可读取工作表和单元格位置，不重算公式。无此库须直接查看原件或授权导出的表。 |

升级工具或更换解析方式后，在新目录重跑示例和一份真实授权材料。比较锚点、数值、表注和查询输出，复核新行号。笔记与索引可能含受限原文，只分享获准的成果。
