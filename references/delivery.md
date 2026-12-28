# 复核与恢复

## 打开成品再反查

对新绘图，`figure.svg` 保留原生路径、文本和按面板命名的图层。对象 ID 形如 `panel-2-s1-r7`，含面板、系列槽位与源记录号。`data-source`、`data-row`、`data-value-field` 等属性可直接检索。`figure.map.csv` 可按 `source + row + value_field` 反查多个面板或系列，同一行可能有多个图元。保源改稿保留原 ID 或索引。CSV 中的原始字符串按文本读取，避免表格软件自动解释公式或改写标识。

以下以默认安装和前缀为例。`--verify` 必须能读取同一版本原件。`--proof` 需新的空工作目录，在可用时生成 `page.png`、`vector.png` 和 `proof.json`。只重放检查可以省略 `--proof`。

```sh
python3 /skills/weekly-skill/scripts/chart.py --verify /app/output/figure --proof /app/work/review1
python3 /skills/weekly-skill/scripts/chart.py --trace /app/output/figure --source 1 --row 3
python3 /skills/weekly-skill/scripts/chart.py --trace /app/output/figure --id panel-1-s2-r3
```

`figure.spec.json` 为绝对路径配置，换机器时先按 `figure.audit.json` 的 `sources` 哈希核同一版本，再改配置副本并用新前缀重绘。审查时将下列内容对照真实文件。

| 要核什么 | 工具记录与人工核对 |
|---|---|
| 原始实体与证据 | `sources` 列出来源、哈希、表名、纳入记录等。`links` 对应元素与条件。复核科学名称的大小写、连字符、上下标、单位和版本。不得把工作单中的主题当作实证。 |
| 空间与顺序 | `panels` 给槽位、分类、刻度和轴域。`gaps` 分清缺行、缺值。对照源表逐组核第一项、尾项和易混项。原图的层次、箭头、未修改区域和图例方向另看实际预览。 |
| 编码与误差 | 在 `map.csv` 对照 `raw`、`factor`、`value`、误差两侧原值、端点与对应 ID。`geometry` 从 SVG 图框和轴域重建位置，核刻度、路径、颜色、端点和帽线，容差 0.01 pt。`recovered_y` 等是回算近似值，原表决定报告精度。热图核单元格和缺格，常规扇区核弧端角度，零角和整圆不作弧端核验。 |
| 图例与标注 | 对照系列、色块、标记、`n` 与图注。看 `label_moves` 和 `warnings`，核文字是否遮住其他组或超框。字号、斜体和数学排版按要求目视检查。 |
| 可编辑性 | 查看 `svg.text/groups/images`，抽查关键对象能否独立选取。保源修改看 `changes`、`protected` 和 `visual_change`。图层存在不保证原始位图可编辑。 |
| 导出 | 复核 `png` 的实际像素、模式、DPI、ICC、透明范围、边缘，以及 `pdf` 的实际物理尺寸、字体、文字差异和渲染状态。PDF 重新栅格化后与 PNG 比较。表格新绘的 `color_samples` 在 SVG 投影位置附近抽样，RGB 任一通道差超过 42 视为未确认。抗锯齿、小图元和遮挡会影响抽样。颜色接近不能独自证明数值正确。 |

`rendered` 只表示工具完成导出且未给警告。`needs_review` 的每个异常都要处理或解释，合理的缺测可保留。`partial` 表示部分交付。以上是工具内部状态，用户结果按工作单提供的状态值填写。顶层 `provenance`、`manual_checks`、`uncertainty` 仅转存使用者提供的真实记录，勿写未执行的检查。

## 保存结构化结果

从 `case.json` 的完整约定逐项写 `/app/work/draft.json`。不要把工具输出当成通用答案结构。`run.py save` 仅在缺少 `case_id` 时补入原值，保存后重新读取。`--figure` 会重建映射、核对原件和实际文件、登记整组附件。`check` 再按本地回执核对文件是否改变。按需要添加以下选项。

- `--need 目录/文件.pdf` 检查相对路径与非空。`--artifact /files/0/path` 检查指定 JSON Pointer 内的实际相对路径。`--present /result/text` 要求指定位置非空。
- `--exact /targets /results id target_id` 在确有这两个列表时逐项核对标识。允许一对多时改用 `--cover`。标量列表以 `.` 作键。
- 已执行 `start` 时，草稿字符串里的 `[[ref:12|逐字短引]]` 可展开为第 12 段位置及核对过的原句，`[[loc:12|逐字短引]]` 只返回位置。仅用于允许此格式的结果字段。`find`、`read`、`pick` 可查段号，`start --ocr 2 --lang chi_sim+eng` 可选尝试两处稀疏页或图片。OCR 和提取文字都要回到原图核实。
- 只检查常见 JSON 约束和明确指定的附件。复杂嵌套、自定义字段描述或非标准输出须按原契约处理。更换同案草稿先核对旧件，加 `save --replace` 会备份旧结果。若要求限制交件数量或指定不同文件名，先在工作区核整套文件，再按约定交付并用 `--need` 或 `--artifact` 逐个检查。

## 出错时保住有用成果

- 缺表、缺列、重复键、空值、量级异常先查版本、分隔符、表头、筛选、单位、对应样本和原图。只有证据充分才设 `missing` 或转换。不能确认时标明受影响的对象，保留其余有效部分。
- 超框、长名、标记遮挡先查 `warnings`。保持指定尺寸时调换行、图例锚点、面板排布和标签偏移，避免擅自缩小字号。缺字时选覆盖全部字符且允许使用的本地字体。收件端仍需同字体复原 SVG。
- 已有 SVG 的导出按 Inkscape、CairoSVG、PyMuPDF 依次尝试。可设 `renderer` 为 `inkscape`、`cairosvg` 或 `fitz`。PyMuPDF 对 CSS、滤镜和字体兼容有限，须检查预览。无可用渲染器时 `chart.py plot.json 新前缀 --svg-only` 可保留原图编辑、配置和记录。不得将它标作已渲染。
- 工具未覆盖的特殊统计图、原生格式、CMYK 印刷、复杂排版或指定 ICC 配置，另用可用且获准的本地工具处理，保留脚本与实测信息。未完成的部分写具体限制。勿重命名伪装格式、覆盖原件或复用上一轮失效的核验记录。
