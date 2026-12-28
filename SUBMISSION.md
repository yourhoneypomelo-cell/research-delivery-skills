# 科研思维导图 · 2.0

适用于组会前把多份记录整理成可继续编辑、可逐条回查的讨论图。入口是 [SKILL.md](SKILL.md)。图谱由作者根据原件确定，脚本负责来源绑定、层级布局、跨支关系页、图源与预览、结果装配。工作目录可以保留原段、核对记录和前版。对外交付时只选择任务允许的文件。

- [组织与判读](references/method.md) 说明分支粒度、证据归属、关系方向和纠错方法。
- [接口和维护](references/usage.md) 列出依赖、字段、产物、复用、限制和失败处置。

## 最小离线调用示例

以下均为自拟演示，包含示意输入与示意输出。把本目录作为当前目录。使用 Python 3.9 以上版本。图形预览建议预装 Pillow 9.2+、CairoSVG 2.7+ 和可显示中文的字体，也可单用 Pillow 与本地字体。脚本不安装软件。其他工具均按需使用。

在一个新的本地目录 `demo/input` 下准备三个 UTF-8 文件，另外创建 `demo/work`。约定的文件名、字段和值只用于本例。

**`case.json`**

```json
{"case_id":"demo","output_contract":{"required":["case_id","outline","sources","files","status","changes","uncertainty"]}}
```

**`task.md`**

```text
给观测组制作可修改的晨间照度导图。标清缺测和复测前提。交大纲、来源、树文件及图形预览。
```

**`record.txt`**

```text
晨间照度记录只涉及主柜和侧柜。
主柜为 80 lx，侧柜未测。
设备组校准照度计后，观测组方可复测侧柜。
```

先建索引并读原文。以下命令使用 POSIX shell，在其他环境把 `python3` 换成本机解释器即可。

```sh
python3 scripts/run.py start --input demo/input --work demo/work --out demo/output
python3 scripts/run.py read 1 3 --input demo/input --work demo/work --out demo/output
```

核实段号后将下列源稿写入 `demo/work/map.json`。两柜记录来自同一句，分别截取包含对象的原文。两项工作共享原记录，先后条件另挂在关系上。

```json
{
  "reader":"观测组",
  "purpose":"确定复测前提",
  "version":"v1",
  "refs":{
    "A":[2,"主柜为 80 lx"],
    "B":[2,"侧柜未测"],
    "C":[3,"设备组校准照度计"],
    "D":[3,"观测组方可复测侧柜"]
  },
  "nodes":[
    ["R",null,"topic","晨间照度与复测",1],
    ["F","R","group","现场记录"],
    ["M","F","fact","主柜 80 lx","A"],
    ["S","F","open","侧柜未测","B","复测后补录，不能填零"],
    ["P","R","group","复测安排"],
    ["T1","P","action","设备组校准照度计","C"],
    ["T2","P","action","观测组复测侧柜","D"]
  ],
  "links":[["L","T1","prereq","T2","侧柜复测以照度计校准完成为前提。",3,"explicit"]],
  "issues":["侧柜目前没有观测值。"],
  "changes":["初次整理，区分实测值与复测安排。"]
}
```

```sh
python3 scripts/run.py map --input demo/input --work demo/work --out demo/output
```

检查 `demo/work/build/review.txt`、实际 `map.png` 和 `map.mm`。确认图源和预览均已生成，再将下列草稿写入 `demo/work/draft.json`。状态由执行者按实际完成情况填写。未能生成预览时调整文件清单与状态并说明影响。

```json
{
  "outline":{"$map":"md"},
  "sources":{"$map":"/evidence"},
  "files":["morning.mm","map.svg","map.png"],
  "status":"complete",
  "changes":{"$map":"/changes"},
  "uncertainty":{"$map":"/issues"}
}
```

```sh
python3 scripts/run.py save --files mm=morning.mm svg png --artifact /files/0 --input demo/input --work demo/work --out demo/output
python3 scripts/run.py check --input demo/input --work demo/work --out demo/output
```

**示意输出节选**　`demo/output/result.json` 保留 `case_id` 为 `"demo"`。`outline` 是带关系与来源索引的大纲文本，`sources` 中的 `A` 回指 `record.txt L2` 的“主柜为 80 lx”，`used_by` 为 `["M"]`。实际输出另含三个附件。`morning.mm` 中有 7 个节点，`T1` 指向 `T2`。SVG 与 PNG 在层级图下方给出关系、理由和所用记录。演示中的角色、数字和交付字段请勿带入其他任务。
