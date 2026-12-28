# 可溯源的科研示意图生成与编辑

版本 2.0.0。入口为 [SKILL.md](SKILL.md)。适用于离线读取固定科研材料、从证据组织实体与关系、依据源数据制图和保留原件的局部编辑。产出 SVG、PNG、PDF 和便于独立复查的对象记录。实际文件名、输出结构、限制及有效材料按每份工作单确定。

## 最小调用

以下输入、命令和输出名均为**自拟示例**。在本目录执行，无须案例索引或外部服务。`python3` 可换成本机对应的 Python 命令。

```sh
python3 scripts/draw.py examples/plan.json work/bench
python3 scripts/draw.py --inspect work/bench.svg --id edge-lock --id node-cache
python3 scripts/draw.py --verify work/bench.audit.json
```

[示例材料](examples/brief.txt)描述一台记录装置，采集器经缓存写到存储器，开关只在过载时抑制写入缓存。[示例配置](examples/plan.json)列出 4 个实体、1 个包含组、3 条关系和各自行号。示意输出如下。

| 工作文件 | 用法 |
|---|---|
| `work/bench.svg` | 在矢量编辑器中分别选择分区、实体、线条、标签和图例。示例 `edge-lock-end` 是缓存前的横杠。 |
| `work/bench.png`、`work/bench.pdf` | 查看实际渲染。核对开关、条件、终点与组框，按要求检查成品尺寸、字体和色彩。 |
| `work/bench.audit.json` | 从 `bindings` 找到图元依据，通过 `relation_reading` 对照语义，`diagram` 和 `geometry_readback` 记录几何，`warnings` 提醒需复查处。 |
| `work/bench.spec.json` | 便于本机重跑的计划副本。跨机器先按版本重新定位材料。示例本身没有正式案例字段。 |

由 Agent 完成任务时先读工作单与完整来源，再按 [原件、导出和交付](references/guide.md) 建索引、绑定证据和保存契约规定的结果。保留有效的部分成果，运行失败时使用新前缀重试。只有案例交付阶段才需要 `result.json`。

## 方法与资源

| 如何使用 | 随附资源及作用 |
|---|---|
| [原件与证据](references/guide.md) | `run.py` 调用 `manuscript.py`、`paperio.py`、`delivery.py` 建立位置索引、校对原句及回读交付结果。`page.py` 提取指定页、局部实图和坐标。`sources.py` 绑定证据及原始表列。 |
| [新绘关系图](references/relations.md) | `draw.py` 调用 `graph.py`、`router.py`，按关系类型生成图例，将分区与标签纳入避障，由端口和线帽回读连接与方向。 |
| [保留原图修订](references/edit.md) | `preserve.py`、`paths.py` 做字节区间编辑、曲线反向、原表绑定和指定子树复核。`export.py` 用同一引擎生成前后图像，标出改动及越界像素。 |
| [数据图和多面板](references/chart.md) | `chart.py` 用真实数据行控制系列、图例、标记和误差，回读 SVG 几何。`export.py` 核对实际文件。 |

脚本均在 `scripts/`，采用本项目既有的本地原件索引、数据绘制与 SVG 局部修改代码，并针对关系建模、布局、导出和复核扩展。示例材料及配置为自行编写。包内无第三方字体、二进制程序、原论文或正式答案。调用时使用所在环境的本地库与合法可用字体。

## 离线依赖

建议 Python 3.9 及以上。普通文本索引、JSON 保存及 SVG 结构检查可只用标准库。完整功能按需选择下列依赖，脚本不会自行安装。

- SVG 导出需 Pillow 9.2+ 和至少一种后端。可用 Inkscape 1+、CairoSVG 2.7+ 配系统 Cairo、librsvg 的 rsvg-convert 2.52+ 或 PyMuPDF 1.22+。优先使用能准确显示原稿字体与样式的本地后端。PyMuPDF 也用于 PDF 切片和深查。
- 新绘图建议 Matplotlib 3.6+、NumPy 1.23+、Pillow 9.2+。Excel 另需 openpyxl 3+。PDF 原文可用 pdftotext、PyMuPDF 或 pypdf 3+。可选 OCR 需要 Tesseract 5、相应语言包，PDF OCR 还需 pdftoppm。
- 使用环境已有库。若允许安装且本地具备同平台离线 wheel 及其依赖，示意命令为 `python3 -m pip install --no-index --find-links /path/to/wheels "Pillow>=9.2" "matplotlib>=3.6" "numpy>=1.23" "PyMuPDF>=1.22" "CairoSVG>=2.7" "openpyxl>=3"`。外部程序、Cairo 及字体另用已有系统安装包。不要在受限环境尝试在线安装。
- 选择覆盖所需符号的已安装字体，如 DejaVu Sans 或 Noto Sans CJK SC。Linux 可用 `fc-list :lang=zh family` 和 `fc-match` 查询。若允许，可将有许可的字体文件安装到本地用户字体目录，运行 `fc-cache -f` 再启动绘图进程。Windows 使用系统字体安装功能。用 `font` 给真实字体族名。Matplotlib 可用 `font_file` 读取可用字体文件，外部 SVG 后端仍须能发现同一字体。无法获得指定字体须说明替代与差异。

## 适用边界与维护

来源的科学归属、原图中无文字的方向、比例与修订授权由执行者逐项核实。自动布局侧重中小型直角关系图，复杂剖面和特定出版模板应保留原生几何。字面匹配、字节保留和像素差异各自只能证明对应的一层。脚本不恢复不可见的底图对象，也不自动完成统计分析、原生 Office 编辑或专色转换。

版本变更时同步维护命令、示例及图元字段。替换后端或字体后重跑示例，打开三种图稿并回查标签、端点、嵌字和尺寸。可在自有材料的副本上交换行序、调整一个给定数值或移动一项标注，核实对应对象联动，未授权对象保留。不要用示例结果代替实际案例，也不要从这些检查推断正式评分。
