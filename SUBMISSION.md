# 科研数据图表生成与编辑 · 2.0

从 [SKILL.md](SKILL.md) 调用。适合用真实数据新绘科研图、按既有样式修订 SVG、核对图例和标注。重点解决分组不齐、改图后数据与标签脱节、导出件无法回查原值的问题。

## 方法

先从选中记录建立类别和系列槽位，再按面板、系列、行号和字段绑定每个图元。缺一个组合就留一个空位，实测零保留零高矩形与基线短线。源表和图元可双向检索。修改已有图时，在核实旧值后替换目标字节区间，同一条选行规则可联动更新柱、文字和误差端点。指定保护层能逐字节复核，也可检查允许修改区外的像素变化。

生成后从 SVG 回读刻度、路径、误差端点、系列图例和可编辑文本，再打开 PNG、渲染 PDF。可按原表重建映射，并用图元坐标抽查渲染件的色样。语义、单位、原始证据的适用范围及最终可读性仍需审阅。

## 安装与资源

将本目录完整放在本地 Skill 搜索目录下，保持 `scripts`、`references`、`examples` 的相对位置。无需服务或网络。下表按实际功能列依赖。优先使用环境已有版本，缺包时只在允许的离线环境从本地包源安装。

| 功能 | 所用资源 |
|---|---|
| 工作单读取、SVG 定位与局部修改、JSON 回读 | Python 3.9+ 标准库，脚本均随本目录提供 |
| 表格绘图 | Matplotlib 3.6+、NumPy 1.23+、Pillow 9.2+，无图形桌面，用 Agg、SVG 和 PDF 后端 |
| Excel 表格 | openpyxl 3+，不运行宏或重算公式 |
| 已有 SVG 的 PNG 与 PDF | Pillow，并有 Inkscape CLI 1+、CairoSVG 2.7+ 含系统 Cairo、PyMuPDF 1.22+ 之一 |
| PDF 原件、成品核验与预览 | 优先 PyMuPDF 1.22+ 或 Poppler 命令行工具，原件文本还可用 pypdf 3+。可选 OCR 另需 Tesseract 5+、对应语言包及 PDF 转图工具 |
| 字体与模板 | 使用 Matplotlib 自带 DejaVu Sans 或本机已安装、有所需字形的可用字体，也能指定获准的本地字体文件。未打包第三方字库。配色与示例配置为自制通用起点，不代表特定期刊规范 |

例如有匹配平台的本地 wheel 时可用 `python3 -m pip install --no-index --find-links /path/to/wheels matplotlib numpy Pillow openpyxl PyMuPDF`。实测环境为 Python 3.11.2、Matplotlib 3.10.9、NumPy 2.4.6、Pillow 10.4.0、openpyxl 3.1.5、PyMuPDF 1.27.2.3 和 CairoSVG 2.9.1。其他环境可先运行下例确认字体与导出能力。

## 最小调用示例

以下是自拟样例。以本目录为当前目录，在外部可写目录出图。[原表](examples/measurements.csv) 有 5 行测量记录，字段为批次、系列、质量和标准差。[配置](examples/figure.json) 指定每个系列的颜色、质量单位、误差含义、140 × 90 mm 和 300 dpi。

```sh
python3 scripts/chart.py examples/figure.json --plan
python3 scripts/chart.py examples/figure.json /app/work/demo
python3 scripts/chart.py --verify /app/work/demo
python3 scripts/chart.py --trace /app/work/demo --row 3
```

示例输出为 `demo.svg`、`demo.png`、`demo.pdf`、`demo.map.csv`、`demo.spec.json` 和 `demo.audit.json`。应有 5 根柱和 5 组标准差线。批次 II 的 West 无记录，左槽留空，East 保持右槽。状态 `needs_review` 提醒核实这一缺位。记录 3 对应 `panel-1-s2-r3`，质量 4.1 mg，标准差 0.2 mg，端点 3.9 和 4.3 mg。可在配置副本更换系列色后重跑，用同一条记录检查数值和归属是否稳定。

## 应用与边界

- [作图配置](references/tables.md) 涵盖长宽表、分面、线、点、柱、热图、扇区和缺测语义。默认不推断聚合、误差类型、样本量、显著性或缺测成因。
- [保源编辑与出处](references/edit.md) 涵盖文字、样式、局部坐标绑定、保护层、原始文献和实体关系。自制示意图可交给同一导出流程，科学关系需使用者按原件确定。
- [复核与交付](references/delivery.md) 说明逐项回查、附件、异常与部分成果。完整工作单默认从 `/input` 读取。其他目录可给每条 `run.py` 命令加相同的 `--input input --work work --out output`。图表命令独立可用。
- 比较不同流程时固定源版本、过滤、单位、尺寸和导出条件，逐项查错位、缺测、返修保留区、标注与复现步骤。示例只用于说明接口，不能替代对实际任务的验证。
