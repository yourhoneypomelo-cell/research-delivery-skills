# 表格与作图

选用实际表头和任务指定的单位。先读源表的注释、空值符号、版本与行序，再运行 `chart.py 设置.json --plan`。本页片段均为虚构接口示例，完整可运行样例见 [figure.json](../examples/figure.json)。

## 选行与定位

`data` 指 CSV、TSV、XLSX、XLSM 或含对象数组的 JSON。默认 UTF-8，CSV 可改 `delimiter`、`encoding`。`header` 从 1 起，包括标题行。表头必须唯一、非空。默认取表头之后全部非空记录，文本两端去空格。`rows:[2,5,3]` 按给定顺序取记录，`where:{"stage":"late","site":"A"}` 再按列值精确筛选。可用 `data_sha256` 锁定版本。

| 原件 | 行号与注意事项 |
|---|---|
| CSV / TSV | 含表头的逻辑记录号，从 1 起。带换行的引号字段算一条记录。原文索引另记物理行。 |
| Excel | 指定 `sheet`。按工作表行号，映射含单元格地址。读取底层值和已有公式缓存，保留隐藏行，检查合并表头、百分比、日期和缓存时效。作图列公式无缓存时回到已确认的版本。 |
| JSON | `pointer` 用 JSON Pointer，如 `/study/readings`，根数组省略。`rows` 按数组次序从 1 起，`cell` 给原始零基指针。 |
| PDF、图内表或非矩形表 | 按原页、表题、行键、层级列头和脚注转成工作表。另存转换脚本和原行列对照，抽核极值、相邻行和负号。用 `links` 或 `provenance` 记录原始定位。未经允许不把图像估读当源数。 |

## 分组、误差与缺测

长表示例，`lo` 和 `hi` 已经是同量纲区间的两个端点。

```json
{
  "data":"measure.csv","kind":"bar","x":"time","y":"estimate","group":"arm",
  "order":["D0","D1","D2"],"group_order":["A","B"],
  "bounds":["lo","hi"],"error_type":"95% CI","n":"sample_size",
  "ylabel":"Mass","yunit":"mg","missing":["","NA"],
  "note":"Whiskers show the reported 95% CI."
}
```

- 类别默认按筛选后记录的首次出现顺序建轴。`order`、`group_order` 是覆盖全部原值的字符串数组。只有材料明确列出未观测水平时才把它放进顺序。先定类别中心与每组槽位，后放有效值。同表同分组字段分面时默认共享组序，整组未出现时保留槽位，仅列有数据的图例。需要局部组序可设 `share_groups:false`。对比图建议显式共用顺序、颜色和轴域。
- `no_record` 表示网格组合无对应行，`missing_value` 表示有行且该值等于已声明的 `missing` 符号。两者在 `audit.gaps` 有单独记录，都不参与数值绘制。默认不默许空数值。零值柱保留零高矩形和同色短线。重复类别与系列组合先查缺少的分组条件，不能取第一条、平均或挪给邻组。
- `error:"sd"` 为对称非负长度列，`error:["minus","plus"]` 为两侧非负长度。`bounds:["lo","hi"]` 为绝对端点，须包住中心值。二选一并写 `error_type`。只在确知两侧都缺时允许 `allow_missing_error:true` 搭配 `missing`，只画该中心值。单侧缺失须回原表。`n` 指正整数列，`label` 指已有标记列。图注写清统计量、误差含义、分母与标记对应的比较范围。跨组括号另按原件画，勿把它分配给单根柱。
- 单位字符串只改标签。正比例换算用 `factor`，同时填 `source_unit` 和 `yunit`，热图填 `valueunit`。数值、误差长度与端点一并乘系数。换算后保留 `raw`、系数及原列。其他变换用可复核预处理。

宽表示例，两个系列各读自己的列，保持相同量纲。不得同时指定 `group`。

```json
{
  "data":"runs.tsv","x":"hour","kind":"line","xunit":"h","ylabel":"Potential","yunit":"mV",
  "series":[{"name":"A","y":"a","error":"a_sd"},{"name":"B","y":"b","error":"b_sd"}],
  "missing":[""],"error_type":"SD","note":"Whiskers show SD."
}
```

## 图型与样式

| `kind` | 配置与边界 |
|---|---|
| `bar` | 默认类型。分类轴、固定组位、零基线。正负柱及其误差均须在范围内。 |
| `line` | 数值 x 默认按值递增连接同系列。在本系列明确缺值处断开。确认规则共采样时给 `x_grid:[0,1,2,3]`，或用 `x_grid:"union"` 将选中各组 x 的并集视为共同网格。其他系列单独采样默认不造成断线。分类折线用 `categorical:true`，按类别顺序、遇空断线。若要求按实验路径连接非单调轨迹，应另写路径。 |
| `scatter` | 数值 x 可重复，也可用 `categorical:true`。重合点不自动抖动。按需分面或用授权的透明、描边方案另绘。 |
| `heatmap` | 长表 `x` 和 `y` 为列、行类别，`value` 指强度列。`order`、`y_order` 分别指定次序，首行在上。支持 `cmap`、`vmin`、`vmax`、`valuelabel`、`valueunit`。常数矩阵需给非退化范围。缺格单列颜色 `missing_color`，在图注解释。 |
| `pie` | `x` 为互斥类别，`y` 为非负分量。核对总量、分母和单位，缺值停画。`label_distance` 控制外标距。默认显示占比，合计可能因四舍五入偏离 100%。 |

多面板示例为 `{"data":"data.csv","x":"day","y":"mass","cols":2,"panels":[{"kind":"bar","title":"A"},{"kind":"line","categorical":true,"title":"B"}]}`。顶层作图字段由各面板继承，可按面板覆盖或换数据文件。全图参数放在顶层。

- 整图用 `size_mm:[宽,高]`、`dpi`、`transparent`、`font_size`（pt）、`font` 或 `font_file`、`suptitle`、`note`。默认每列宽 150 mm、每行高 100 mm、300 dpi、10 pt。PNG 上限 1 亿像素。按指定规格覆盖。
- 面板用 `title`、`xlabel`、`ylabel`、`xunit`、`yunit`、`rotation`、`line_width`、`marker_size`、`error_width`、`capsize`。数值轴用 `xscale/yscale` 的 `linear` 或 `log`、`xlim/ylim`、`xticks/yticks`。对数轴及误差下限必须为正。范围不得裁掉数据、误差或零基线。
- `colors:{"A":"#006E91","B":"#C44B21"}` 按名称锁色，`palette` 按顺序。宽表单系列可设 `color`、`marker`、`linestyle`。图例用 `legend`、`legend_loc`、`legend_anchor`（默认面板外右上）、`legend_cols`。检查系列名、点形和图例色块是否逐项一致。
- `show_values:true` 配 `format:".2f"` 只调显示精度。默认按实测文字框避让，位置变化在 `label_moves`。`avoid_labels:false` 关闭自动移动。局部用 `offsets:{"panel-1-s2-r3":[0,-6]}` 指定点数偏移，纵向为负时从下端向下排。长标题按语义用 `\n` 分行，复查字号和留白。使用未识别的扩展键前先看成图，工具不会自动实现任意版式。
