# 保源编辑

保留原稿。先列出需要变更和必须不动的内容，核实原始文件、版本与旧值。若工作单要求保留原生表格、幻灯片或其他格式结构，在原格式副本上做最小修改并交原生文件及其真实渲染。以下针对可信、本地、静态 UTF-8 SVG。

## 查看原对象

```sh
python3 /skills/weekly-skill/scripts/chart.py --inspect /input/source.svg --labels
python3 /skills/weekly-skill/scripts/chart.py --inspect /input/source.svg --id bar
```

省略筛选可列出所有对象的 `index`、`tag`、`attrs`、文本、祖先与父级变换。必要时把输出重定向到工作目录。对照原稿渲染，确认同名邻项、复用符号、样式继承、坐标变换、`viewBox` 与刻度。核查单位数量级及修改权限后再定点。

## 仅修标签和样式

示例假定原稿确有这两个 ID 且只需修订这两处。配置路径相对配置文件。

```json
{
  "svg":"/input/source.svg","dpi":300,
  "protect":["data-layer"],
  "edits":[
    {"id":"unit","expect":{"text":"Mass"},"text":"Mass (mg)","reason":"补回已由源表确认的单位"},
    {"id":"key-label","style":{"font-size":"12px"}}
  ]
}
```

- 一项只用 `id`、唯一纯文本 `match` 或零基 `index` 之一。建议写源 `sha256` 和 `expect` 中的旧属性字符串。嵌套文字定位到具体 `tspan`。同一元素的改动合为一项。
- `set` 写普通属性，`style` 改内联样式，`text` 替换纯文本。已核准的非自闭合 `g`、`svg`、`defs` 中可用 `append` 插入安全片段，给新增对象独立 ID。未提供 `edits` 时按原字节导出。脚本拒绝重复 ID、脚本、外部引用与部分动态元素，不能替代对来源的安全判断。
- `protect` 中的 ID 对应整段子树必须与原稿逐字节一致。`regions:[[0.60,0.2,0.9,0.75]]` 可给多个允许变化的矩形，依次为左、上、右、下相对整幅图的比例。工具用同一渲染器对比改前与改后，白底合成后灰度差大于 3 的像素计为变化，见 `visual_change`。区外有差异要回查，尤其是改了父层样式或可复用符号时。微弱变化、透明信息与字节保护仍需分别检查。

## 从同一条记录联动改图

以下为虚构的旧柱和标签示例。假设 y 轴 0 与 10 分别位于局部坐标 185 与 25，旧值 3，要重绑定到原表中唯一符合时间和系列的值。

```json
{
  "svg":"source.svg","data":"readings.csv","dpi":300,
  "bindings":{"reading":{"where":{"time":"T1","arm":"B"},"column":"mass",
                         "unit":"mg","domain":[0,10],"range":[185,25]}},
  "edits":[
    {"id":"bar","expect":{"y":"137","height":"48"},
     "bind":{"ref":"reading","target":"bar_y"}},
    {"id":"number","expect":{"text":"3.0"},
     "binds":[{"ref":"reading","format":".1f"},{"ref":"reading","target":"y","offset":-9}]}
  ]
}
```

如果原表给出 7.0，纵坐标应为 `185+(25-185)×7/10=73`、高度为 `112`、标签纵坐标为 `64`。先用第二个已知刻度或未改图元验证标定。不能直接拿整图像素作带变换父层中的局部坐标。对数轴、断轴、非线性映射不适用这个线性公式。

- 一次绑定用 `bind`，同一元素多处用 `binds`。可直接写 `{"row":3,"column":"mass","target":"text","suffix":" mg"}`。用 `where` 时必须唯一命中，表级筛选先执行。共用 `ref` 时保持选行与标定一致，可在引用处改 `column` 取同一行的另一个端点字段。
- 默认 `text`，支持 `format`、`prefix`、`suffix`。`bar_y/bar_x` 改 `rect` 的起点和长度，`baseline` 默认为 0。`cx/cy` 改圆或椭圆中心，`x1/x2/y1/y2` 改直线端点，`x/y` 改定位属性并可加 `offset`。误差端点必须用真实界值，切勿把 SD 长度直接当上界。逐项联动更新帽线、文字、坐标轴和图例。
- 对单段绝对 `M/L` 路径，例如 `M 225 185 L 285 185 L 285 137 L 225 137 Z`，可用 `{"ref":"reading","target":"vertex_y","vertices":[2,3],"old":137}`。顶点从 0 起，只改指定坐标，支持 `vertex_x`。曲线、复合路径和相对命令请另写针对原格式的变换。
- 保存 `changes` 的旧值、新值、请求和父组，及 `.map.csv` 的原行、字段与绑定目标。保源编辑只为请求的改动生成映射。其他原对象的来源用下述 `links` 交代。实际要求全量核对时逐项补全。

## 元素出处

给坐标轴、图例、关系线、节点及原图保留项追加可核验定位。顶层示意如下。

```json
{
  "links":[
    {"id":"panel-1-ylabel","file":"caption.txt","loc":"L2","line":2,
     "quote":"milligrams","expect_text":"Mass (mg)","claim":"纵轴质量单位为 mg"},
    {"id":"connection","from":"start","to":"end","file":"paper.pdf","loc":"p.4 图注第 2 句",
     "claim":"仅支持给定条件下的先后顺序，未断言因果"}
  ]
}
```

每项用 `id` 或 `ids` 指向 SVG 中存在的对象，`file` 用实际材料路径，`loc` 和 `claim` 说明位置与支持范围。文字证据可配 `line` 和 `quote` 校对 UTF-8 原文的指定物理行。PDF 可配 `page` 和 `quote` 核对从 1 起的指定物理页文本层，仅折叠空白。未提供这两种定位时只登记来源，不做逐字核对。图表、扫描件、栏序混乱的文字需回原页核读并在 `manual_checks` 记下实际检查。

`from/to` 检查端点 ID 存在，方向、抑制或激活、条件、物种和空间位置须看最终渲染与原文逐一判断。

自行绘制机制图时，先为每个节点和关系写来源、条件和不可推断项。用名称明确的 `g id` 分组，在 `text` 中保留原名，用可编辑的路径和端点区分作用方向。把完成的 SVG 留作工作源文件，以无 `edits` 的 `svg` 配置和上述链接生成最终副本、预览及映射，不要用截图替代对象。
