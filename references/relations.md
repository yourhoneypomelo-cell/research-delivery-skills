# 关系图与结构图

`python3 "$S/draw.py" plan.json v1` 生成可拆分 SVG、PDF、PNG 和两份 JSON。可直接阅读[可运行示例](../examples/plan.json)及它所用的[四行材料](../examples/brief.txt)。以下均为自拟接口演示。若原工单要求在原图上修改，用[原稿修订](edit.md)。

## 快速起稿

```json
{
  "title":"Bench", "width_mm":150, "dpi":300,
  "refs":{"f":{"file":"spec.txt","lines":[2,3]}},
  "nodes":[
    {"id":"p","label":"Probe","src":"f"},
    {"id":"r","label":"Recorder","src":"f"}
  ],
  "edges":[{"id":"s","from":"p","to":"r","kind":"flow","label":"signal","src":"f"}]
}
```

示意配置假设 `spec.txt` 第 2 至 3 行支持该连接。路径相对配置。节点、组、边的 `id` 分别唯一，推荐英文短名，正式编号和原称保留在 `label` 或 `original`。边不填 ID 时按顺序编为 e1、e2，可能重排的边主动给稳定 ID。`src` 绑定原件，`strict_sources:true` 拒绝缺源或只有自由文本位置的节点、组、边和类别。该设置不会替你验证读图判断。标题或注释承载科学信息时加 `title_src` 或 `note_src`。

## 先确定图形含义

| 原件明确表达的关系 | `kind` | 可见端点 |
|---|---|---|
| 传输、流向 | `flow` | 终点箭头 |
| 时序、步骤 | `sequence` | 紫色终点箭头 |
| 促进 | `activate` | 绿色终点箭头 |
| 抑制 | `inhibit` | 终点前有间隙的红色横杠 |
| 关联，无向 | `association` | 无箭头 |
| 明确双向 | `both` | 两端箭头 |

- `from` 是起点，`to` 是目标，方向与左右摆放无关。需要环路时保留实际方向，标 `feedback:true` 可使该边不参与自动分列。自环默认右出上入。关系不清时不擅自选箭头。`condition` 显示适用条件，`label` 显示边注，二者用短单行。`tentative:true` 加虚线和待证图例，只用于材料本身提出且允许展示的假说。
- 其他语义可增设 `"kinds":{"clock":{"end":"arrow","stroke":"#75508D","label":"Timing","dashed":true}}`，边写 `"kind":"clock"`。端点支持 `arrow/bar/line/both`。覆盖既有类别可更改图例名称和颜色，不能改其端点含义。`lang:"zh"` 仅把默认图例改成中文，不翻译正文。`legend:false` 只在图例确实无需显示或另行制作时用。
- 包含关系用 `"groups":[{"id":"g","label":"Unit","src":"f"}]`，成员节点写 `"group":"g"`。组也可指定父组。边连接真正的节点。组框由成员范围生成，独立于实体层，可单独编辑。分组不等同于功能分类。颜色类别用 `"classes":{"m":{"label":"Meter","fill":"#DDF4ED","stroke":"#127065","src":"f"}}`，节点写 `"class":"m"`。图例由实际使用的线型及配色生成。比对 `diagram.legend[].targets` 和来源。

## 布置和返修

未指定位置时，若首张图有冲突或字号不足，会在小型图上尝试交换横竖方向、压缩间距、按邻居重排列内顺序或调整布线优先级。显式方向、位置、端口与用户给定间距优先。`layout_search` 记录尝试和选择，`"optimize":false` 可关闭重试。没有物理尺寸约束时默认宽不超过 180 mm、高不超过 220 mm。横竖线无法避开时，部分内部交叉会在上层实线下留短间隙，便于区分非连接交叉，仍保留警告。可用 `"bridges":false` 关闭，查 `diagram.clearances`。对于必须共接的分支，按来源显式画连接对象。

1. 无位置时按主链分列，`direction:"TB"` 改为从上到下。已知布局时给全体节点 `"cell":[列,行]`，从 0 起，同行同列自动对齐，空序号不增加间距。`"gap":[116,116]` 为列间、行间净空。`"xy":[左,上]` 为直接坐标。形状可选 `round,rect,ellipse,circle,pill,diamond`。`w,h` 约束宽高。`node_width` 是建议折行宽度，长词会自动撑开。用 `\n` 明确分行。
2. 按实际物理结构，必要时给节点增加可编辑矢量路径，例如 `"glyph_h":30,"paths":[{"d":"M -24 15 L 0 0 L 24 15 L 0 30 Z","stroke":"#205891"}]`。路径原点是节点上边向下 12 个单位处的水平中点。自行核实原件几何和比例，图标不会随容器自动裁切。要求真实剖面、复杂符号、严格比例或空间定位时直接按原件建原生几何，不用流程框替代。为每个对象保留 ID 和依据，再用 `svg` 路径原样导出。
3. 避障优先处理固定端口、短连接，再安排远连接。检查 `geometry_readback` 中的交叉 `cross`、共线 `shared` 和近邻 `close`。先改变同组对象行列顺序和间距。再用 `"ports":"BT"` 表示底出顶入，字母 `L/R/T/B` 或 `*`，如 `"ports":"*L"`。确需手调时给明确两端和 `via` 的有序绝对折点，连接必须正交，首尾各留 18 个单位。参照 `diagram.routes` 的端口坐标。`label_xy` 为边注中心。环路、密集交叉、额外路径和复杂文字可能需人工调整。
4. 默认字号为 18 个绘图单位，`stroke_width` 是关系线宽，默认 2.4。`width_mm` 保持宽高比，`size_mm:[宽,高]` 等比居中补白。按 `min_font_pt` 与 `min_line_pt` 核对缩印可读性，大图先重排再定稿。`title,note` 是单行。四周空白由 `margin` 控制。

## 从关系表直接重建

顶层的 `nodes_table` 可替代 `nodes`，`edges_table` 可替代 `edges`。两者可以分别选择。源表须有唯一列名，使用 CSV 或 TSV，默认 UTF-8。下面是列名和术语映射示例。数据行的标识按字符串保留，包括前导零。

```json
{
  "nodes_table":{"file":"objects.csv","columns":{"id":"Code","label":"Name","col":"X","row":"Y"}},
  "edges_table":{"file":"links.csv","columns":{"id":"Link","from":"Sender","to":"Receiver","kind":"Type"},
    "translate":{"kind":{"send":"flow","observe":"association"}}},
  "place":{"a":{"cell":[0,1]},"link7":{"ports":"RL"}}
}
```

列名一致时只给 `file`。节点还可映射 `shape,group,class,src`，边可映射 `label,condition,ports,src`。`place` 只改布局，键是对象或边 ID。来源记录包含原记录序号、结束行、原列值及文件版本。表是自行整理的中间件时，增设 `src` 列指向 `refs` 中的原件位置，并保留整理与筛选方法。不要以自建表代替原证据。

## 回查顺序

对照 `relation_reading` 逐条读对象、条件和作用，按 `bindings.target` 追到来源，再去 SVG 找 `node-标识`、`group-标识`、`edge-标识` 及 `-shaft/-end/-start`。双向和横杠用独立矢量实现。图层包括 regions、relations、entities、annotations、legend。回读会对照端口、线帽与障碍，仍要确认未把相邻线段看成汇合。单独改 SVG 不会自动联动其他对象，持续更新应在配置或源表改完后重跑。
