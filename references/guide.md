# 原件、导出和交付

本页以工作目录为当前目录，`S` 指向 Skill 的 `scripts`。环境与依赖见 [SUBMISSION.md](../SUBMISSION.md)。工作顺序见 [SKILL.md](../SKILL.md)。示例里的段号、值、字段、文件名均需按真实输入替换。

## 材料定位

```sh
python3 "$S/run.py" start
python3 "$S/run.py" read 1 8
python3 "$S/run.py" find calibration --file report.pdf --context 3
python3 "$S/run.py" pick 3 19
```

- `start` 建 `evidence/index.json`、`brief.txt`、`outline.txt`、`passages.txt`。`read` 按闭区间，`find` 默认任一词，`--all` 要求同段齐备。输出过长用 `--limit` 和 `--start`（find）或翻工作文件。修改材料或 OCR 设置后重建并重核段号。每次读取索引会检查输入版本，特别大的目录可直接查原件。
- 文本按行，JSON 标路径与位置，CSV/TSV 记录逻辑记录和物理行，DOCX 记录段落与表格顺序，XLSX 记录工作表和单元格。SVG 只索引部分可读标签和连接信息。PDF 页码按文件物理页，提取行与原版面可能不同。`start --ocr 2 --lang chi_sim+eng` 最多对两个稀疏页或图片尝试 OCR。多栏、下标、图注、表头和扫描内容须对照原页。缺少这些读取工具时直接打开可读原件，分别说明读取失败与内容不确定。
- 脚本默认 `/input`、`/app/work`、`/app/output`，一般使用给每次 `run.py` 命令追加 `--input 输入目录 --work 工作目录 --out 成品目录`。`draw.py` 始终按计划文件所在目录解析路径。非默认环境用 `"input":"../input","index":"evidence"` 指定段号来源。输入只读，新材料、临时文件和输出分开。

### 图元来源

`src` 可写段号、来源对象、命名的 `refs` 键，或它们的数组。以下写法分别适用于已建索引、普通文本、原图。

```json
{
  "refs":{
    "fact":{"row":18,"quote":"short literal","scope":"specified condition"},
    "rule":{"file":"notes.txt","lines":[3,5]},
    "position":{"file":"source.svg","at":"panel A, #unit, right port"}
  }
}
```

`row` 是 `start` 返回的段号。`lines` 是从 1 起的闭区间。`quote` 可省，提供时要求逐字包含在该段或行范围内。`at` 用于视觉定位，仅检查原文件存在与版本，不会自动理解图像。自由文本定位为 `manual_locator`。自行抽取的事实表须指回原件。`provenance` 可追加 `[{"target":"panel-1","role":"unit","src":"rule","note":"…"}]`。`manual_checks` 只记录实际完成的人工核验，`uncertainty` 供列未解决事项。工单仅能证明修改要求，科学含义须指到允许的科学材料。

### 导出及失败恢复

1. 以相同前缀从同次运行选件。`.spec.json` 保存本地重跑配置，含原料绝对路径，跨目录先按哈希重新定位，检查敏感信息后再按需分享。`.audit.json` 记录配置及来源版本、图元与布局、改动、成品哈希、导出参数和警告。`draw.py --verify v1.audit.json` 只复核同目录列出的成品字节。`--inspect` 负责 SVG。
2. 新关系图和原 SVG 默认按 Inkscape、CairoSVG、rsvg-convert、PyMuPDF 顺序尝试，`renderer` 可指定 `inkscape`、`cairosvg`、`rsvg-convert` 或 `fitz`。数据图由 Matplotlib 渲染。SVG 的 `px` 按 96/in 解释，`dpi` 默认 300。保源模式不因 `size_mm` 自动改动画幅。PNG 记录实际像素、模式、透明、DPI 和 ICC 标记。PDF 如有 PyMuPDF 则回读页数、物理尺寸、嵌字、文本和缩小预览差异。`"pdf_preview":true` 保留一张缩小的 `.pdf.png` 供查，另开完整 PDF 看印刷细节。`page.py` 可放大原页。
3. PDF 水平文字框交叠只是候选，`also_in_source_pt` 表示同样文字在原稿同一坐标也出现。符号、连字、旋转、剪裁、复杂 CSS、蒙版和字体替代均可能造成漏检或误报。备用的 PyMuPDF 对部分 SVG 支持有限，`markers.py` 仅在其渲染副本中把常见直线、折线和开放贝塞尔曲线的首尾标记变成独立几何。不能可靠展开中间标记、样式表标记或圆弧端点时请换后端。逐个比对箭头、符号实例和字形。缺字时核对真实字体安装与导出进程，重新指定 `font`、换后端、再打开原尺寸实图。SVG 文字用已安装字体，不随图打包字体文件。多语言字体缺失不能用近似拉丁字符替换科学符号。
4. 无合适后端时检查 `.failed.json`，若已生成有效 SVG，可取 `.partial.svg` 单独核对再换后端。改配置使用新前缀。失败前缀下可能留有旧文件，不能当本次结果。未具备某种格式时如实报告。ICC、CMYK、EPS、TIFF、指定原生格式等按实际工具和工单另制另验，不从 RGB 文件或扩展名推断合规。

## 交付草稿和附件

按本案契约自行组织结果。`run.py save` 默认读 `draft.json`，只在缺失时补原始 `case_id`，核对可识别的必填项、常见类型、枚举和指定约束。复杂契约需要另核。只有草稿普通文字会展开 `[[ref:12|逐字短引]]`，`[[loc:12]]` 只给位置，`[[q:12|逐字短引]]` 只给原句。图稿及独立附件不自动展开这些标记。转述不写成引文。材料敏感时只用安全位置。

```sh
python3 "$S/run.py" save --need actual.svg --need actual.png --need actual.pdf
python3 "$S/run.py" check
```

`--need` 接交付目录下非空附件的相对路径，可重复。`--artifact /files/0/path` 从交件字段取路径。`--present /results` 查非空值。若真实契约有逐项数组，可用 `--exact /items /results id item_id` 按输入路径、结果路径、两边标识字段核对唯一覆盖。允许一对多则用 `--cover`，标量列表的标识字段填点号。`check` 按工作回执再次核对已保存的附件哈希。修改草稿后用 `save --replace` 备份并更换同一案结果。若工具不识别真实格式，按工作单直接写出和校验最终文件。
