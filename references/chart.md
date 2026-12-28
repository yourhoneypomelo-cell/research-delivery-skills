# 由实际数据绘图

已有可编辑原稿且要求保留时，先用[局部修订和绑定](edit.md)。这里只讲重绘。按原表、单位、坐标、图注和输入版本制作。脚本不做统计推断、不换算单位、不重算电子表格公式。

## 最短用法

下面的工作目录内自拟 `readings.csv` 只为说明接口。

```csv
sample,mean,sd
A,2.1,0.3
B,3.2,0.2
```

将下列内容保存为 `chart.json`，运行 `python3 "$S/draw.py" chart.json figure`。路径相对配置。示例输出包括 `figure.svg`、`figure.pdf`、`figure.png`、`figure.map.csv`、`figure.spec.json`、`figure.audit.json`。

```json
{"data":"readings.csv","kind":"bar","x":"sample","y":"mean","ylabel":"Mass","yunit":"mg","error":"sd","error_type":"SD","note":"Error bars show SD","size_mm":[140,95],"dpi":300}
```

## 让映射能重跑

- **读取。** CSV、TSV、XLSX 和 XLSM 支持 `sheet`、`header`（从 1 起）、`delimiter`、`encoding`。有多张表时指定表名。`rows:[2,4,5]` 按序选行，CSV 按含表头的逻辑记录号。`"where":{"condition":"A"}` 精确筛选。单元格只用已存在的缓存值，核查原表公式、合并表头、隐藏行、百分比、日期和删失标记。自行整理时保留原行列、版本、换算公式和整理脚本。
- **数据和类别。** 长表用 `"x":"time","y":"offset","group":"probe"`，宽表用 `"x":"time","ylabel":"Offset","series":[{"y":"a","name":"A","error":"a_sd"},{"y":"b","name":"B","error":"b_sd"}],"error_type":"SD"`。两种分组方式择一。`bar` 默认分类横轴，`line` 和 `scatter` 默认数值横轴，必要时设 `"categorical":true`。分类用 `order` 明列全部字符串。按输入顺序连线，折线遇到缺测点须按材料分段，不能擅自跨缺口连线。点的顺序和横坐标都要核查。
- **系列编码。** 用 `"styles":{"A":{"color":"#0072B2","marker":"o"},"B":{"color":"#D55E00","marker":"s","linestyle":"--"}}` 锁定各系列。多面板默认复用同名系列的颜色、标记和首次出现次序。用 `group_order` 指定长表分组顺序。若各图中同名确为不同含义，在对应面板设 `"share_styles":false`。自定义 `palette` 是色值数组。不要仅凭颜色区分类别，利用标记、文字和图例。设 `legend`、`legend_loc`、`legend_anchor` 调整图例。
- **误差和单位。** `error` 是给定的对称误差长度列，或两列非负长度如 `["minus","plus"]`。需给实际 `error_type`。上下界须按原定义先转换为长度并保留公式。`n` 和 `label` 可指向已给样本数与标记列。用 `note` 或另行图注解释来源与含义。`xunit,yunit,valueunit` 只用于标注，不会更改原值。`xscale,yscale` 可为 `log`，核查误差端点也为正。`xlim,ylim` 用覆盖全部点、误差的递增范围，柱图保留零基线。
- **其他图型。** `"kind":"heatmap","x":"day","y":"station","value":"signal","valueunit":"mV","cmap":"viridis"` 为长表热图，缺格留空。跨图统一 `vmin,vmax`。`"kind":"pie","x":"part","y":"count"` 只在原值非负、部分互斥且总量有意义时使用。扇区按总和显示百分比，核实分母、排序和小项标签。其他图型可按原表另写可复跑代码，保留图元和行列的对应。
- **版面。** 顶层设 `size_mm`、`dpi`、`transparent`、`font_size`（pt）、`font`、`suptitle`、`note`。多面板设置 `"cols":2,"panels":[{"kind":"bar","title":"A"},{"kind":"line","title":"B"}]`，子项覆盖共用参数。面板可设 `title,xlabel,ylabel,rotation,show_values,format,line_width,marker_size`。`format` 如 `.2f`。保留要求的面板字母。

## 反查

核对 `.map.csv` 的每个面板、系列、源记录、字段、单位、色值、误差端点及图元 ID。`.audit.json` 的 `sources` 给出文件版本、工作表与选行，`panels` 和 `encodings` 给出轴与系列关系。脚本从 SVG 回读点、柱端、热图格中心和误差端点，对照转换坐标，容差 0.01 pt。扇区检查绘图角度与 SVG 填色。数值格式和轴名的科学含义、类别互斥性及不当连线仍需读原表确认。

至少独立复算一个极端值和一个易混组，检查图例、缺值、单位和轴向。需要验证可重绘性时只在临时副本上调换行序或改一个给定单元格，另前缀重跑确认目标图元和图例同步变化。最终成品恢复原始版本并回读。
