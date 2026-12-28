# 保留原件的局部编辑

先识别真正的可编辑来源。已有 SVG 时从原文件字节出发。若只给渲染图、PDF 或 Office 文件，见下方原生格式说明。保持原始文件只读，按约定分别命名源图与导出图。

## 找到正确对象

```sh
python3 "$S/draw.py" --inspect /input/original.svg --labels
python3 "$S/draw.py" --inspect /input/original.svg --id label7 --id arrow3 --full
python3 "$S/draw.py" revision.json rev1
```

不设过滤可列全部元素，长输出重定向至工作目录。首段给文件哈希和画幅，后面每行一个图元，含属性、直系文字、零基序号、子树哈希、从根到父的索引、ID 与变换。长属性默认截短，用 `--full` 查实值。引用对象同时查 `defs`、`use`、样式、剪裁与原图。图元的坐标在自己的局部坐标系，授权区域按根 `viewBox` 坐标设置。

以下为自拟配置片段，须先把 ID、方向、旧值、授权区域和依据换成实际材料中的内容。只需导出时移除 `edits`，源图保留原始字节。

```json
{
  "svg":"/input/original.svg","dpi":300,
  "keep_ids":["scale","frame"],
  "regions":[[80,45,180,82],[220,90,410,140]],
  "protect_regions":[[0,150,480,250]],
  "refs":{"r":{"file":"/input/task.md","lines":[3,4]}},
  "edits":[
    {"id":"label7","expect":{"text":"Time"},"text":"Time (s)","src":"r"},
    {"id":"arrow3","expect":{"marker-end":"url(#head)"},"reverse":true,"src":"r"}
  ]
}
```

## 选择改法

- 可用顶层 `sha256` 锁版本，每项用一个 `id`、`index` 或唯一叶文字 `match` 定位。按 `expect` 写旧属性或旧文字，属性值按原字符串。新增属性的预期旧值可用 JSON 的 `null`。同一对象的全部修改合在一项。`reason` 可记录改因，`src` 区分工作单要求和支持内容的原始材料。
- `text` 只修改不带子元素的纯文字，含 `tspan` 就改实际那一段。`"set":{"stroke":"#0072B2","x":"40"}` 改普通属性，`"style":{"fill":"#127065"}` 改内联样式。优先查生效样式。`"shift":[8,-3]` 在原变换前加父坐标系下的平移，不会自动移动别处的引线。
- `reverse:true` 支持直线、折线和单条开放路径，保留原路径形状并反向，含相对坐标、二三次曲线与显式弧参数。只在**确认方向由沿线标记给出**时用，复查 `marker-start/end`、`orient` 和端点切线。独立三角形、横杠、绑定文字和图例须分别修改。无标记、双端同形、闭环或多个子路径不可据路径书写顺序判断方向。
- `append` 可在非自闭合 `g/svg/defs` 内追加自己构造的可信 SVG 片段。应有独立 ID 和正确命名空间。`delete:true` 只用于明确要求删除的对象，单独操作且提供 `expect` 或 `expect_hash`。删除可能影响共享对象。`keep_ids` 对需要保留的完整子树做逐字节哈希核对，祖先中有授权改动时只选真正不动的子树。
- 可直接编辑已有路径的 `d`、折线的 `points` 等属性。不要全图字符串替换、整体重排 XML、把原图截图覆盖或丢弃未要求修改的面板。仅处理已核实的本地 UTF-8 SVG，脚本、外链和重复 ID 会被拒绝。复杂 CSS、滤镜和字体替换要查实际渲染。

## 用原表驱动原有图元

在同一配置增加 `"data":"values.csv"`。用 `bind` 指向真实行列。优先唯一键 `key`，或给 `row` 逻辑记录号，含表头。示例为局部线性轴，0 和 10 分别对应 120 和 520，标签距柱端 10 个局部单位。

```json
[
  {"id":"barA","bind":{"key":{"channel":"A"},"column":"latency_ms","target":"bar_x","domain":[0,10],"range":[120,520]}},
  {"id":"valueA","bind":{"key":{"channel":"A"},"column":"latency_ms","format":".1f","suffix":" ms","position":{"attr":"x","domain":[0,10],"range":[120,520],"offset":10}}}
]
```

把上述数组用作 `edits`。默认目标为 `text`，可设 `prefix,suffix,format`，可用 `position` 联动标签的 `x` 或 `y`。数值目标可为 `bar_x,bar_y,cx,cy,x,y,x1,x2,y1,y2`。柱形仅支持 `rect`，`baseline` 默认 0。竖轴范围可递减，必须用原刻度在对应图元的局部坐标系标定。`target` 为 `fill` 或 `stroke` 时给 `colors` 的类别到 `#RRGGBB` 对应表，内联样式另设 `inline:true`。图例项也需同步绑定。`changes[].request.resolved` 记录真实行列和原值。未经换算的上下界、误差线、路径柱、对数轴、独立端帽等不能靠修改单个柱长自动完成。

## 双重核对修改范围

每个授权区或保护区为 `[左,上,右,下]`。`regions` 是允许变化区域的并集，`protect_regions` 是另行指定的禁改区。`.audit.json` 的 `byte_ranges`、`changes`、`identity` 记录原字节半开区间和 ID 子树差异，包含改动子元素的祖先组也会变。`pixel_diff` 由同一引擎在同一像素尺寸渲染原稿和改稿，逐像素比较 RGBA。`.diff.png` 用绿标出变化、红标越界或受保护区域的变化。`outside_regions` 或 `in_protected` 为 null 表示未设对应区域。若出现越界，优先查继承样式、共用标记与超长文字。没有像素变化时检查是否改错层、被遮盖或仅修改元数据。原稿已有的问题超出授权时保留并说明，不能自动扩展修改范围。

## 其他原件

- 用 `python3 "$S/page.py" report.pdf detail --page 3 --clip 50 110 520 650 --vectors` 提取物理第 3 页局部 PNG 和 JSON。PDF 坐标单位 pt，原点为页面左上，切片限非旋转页。向量序号及路径仅供定位。授权后可对未旋转整页加 `--derive` 另存派生 SVG，可能失去字体、图层、剪裁和原 ID。保留 PDF 并逐项核对。需要原生 PDF 精准修订时直接处理该原生文件。
- 只有位图且允许保留底图加标注时，可用 `python3 "$S/page.py" image.png base --dpi 300 --derive`。派生 SVG 在 `original` 存嵌入像素，`overlay` 可用 `append` 加可编辑标签与图形。位图 `--clip` 按原像素、`--dpi` 指定派生物理尺寸，不增加真实细节。无法恢复被覆盖的原始对象，要求全矢量时须另做真实几何重建并标注局限。
- 要求 Office 等原生源稿时需在副本按原对象 ID 和形状树编辑，保留组、锚点、主题及关系，按实际工具导出预览。此工具不原生写这些格式。无法满足时交已有的有效部分并说明具体缺口。
