# 编排接口与完整小例

联动流程只需要索引、作者的写作计划和交付草稿。按正文需要选用字段，严格的结果结构以工作单为准。若只改一句，直接使用下文的简写路径。

## 示例输入

以下为自拟的问卷分析示例，展示一次改稿。新建一个空的练习目录，在其中放置下列 UTF-8 文件。用同一工作目录执行各命令。R 是已安装的脚本绝对路径，本地练习时换成实际路径。未指定三个目录时默认使用 `/input`、`/app/work`、`/app/output`。

**input/case.json**

```json
{"case_id":0,"output_contract":{"required":["case_id","status","text","sources","uncertainty","changes","file"]}}
```

**input/task.md**

```text
修订 M-02 的分析方法，保留原编号，附配对人数、依据和需确认项。正文简洁，整稿另存为配对分析.md。条件未闭合时 status 填 partial。
```

**input/a.csv**

```csv
wave,arm,paired
W02,A,48
W02,B,52
```

**input/b.md**

```text
M-02 第 W02 波仅纳入两次均完成问卷的受访者，paired 以人为单位。按组汇总每人后测减前测的差值，取中位数。
初稿称两组各有 48 人。记录未说明单个题目漏答时如何计分。
```

```sh
R=/skills/weekly-skill/scripts/run.py
python3 "$R" start --input input --work work --out output
python3 "$R" read 1 5 --input input --work work --out output
```

这份材料中第 2、3 段分别是 A、B 两行。第三列的两个值不可互换。第 4 段支持纳入标准、单位与汇总方向。真实工作先看本次索引，不能沿用示例编号。

**work/plan.json**

```json
{
  "title":"配对问卷分析",
  "pins":{"A":{"wave":"W02","arm":"A"},"B":{"wave":"W02","arm":"B"}},
  "facts":{
    "a":{"name":"完整配对人数","scope":"A","v":"@2.3","unit":"人","basis":"W02 A 组清单","src":[[4,"以人为单位"]]},
    "b":{"name":"完整配对人数","scope":"B","v":"@3.3","unit":"人","basis":"W02 B 组清单","src":[[4,"以人为单位"]]}
  },
  "parts":[{
    "id":"M-02","scope":["A","B"],"src":[4],
    "text":"M-02　W02 波仅纳入两次均完成问卷的受访者，A 组 {{a}} 人，B 组 {{b}} 人。对每人计算后测得分减前测得分的差值，再分别取各组差值的中位数。",
    "flow":["W02 波两次问卷","按人配对，以后测减前测","各组差值的中位数","两次均完成问卷"]
  }],
  "issues":[{"kind":"未记录","parts":["M-02"],"src":[5],"problem":"单题漏答的计分规则未说明。","impact":"同一份问卷的总分及配对差值可能改变。","ask":"请提供漏答处理规则及适用的量表版本。"}],
  "changes":[{"parts":["M-02"],"src":[5,"@2.3","@3.3"],"text":"依据配对表将初稿中 B 组的 48 人改为 {{b}} 人，A 组不变。"}]
}
```

```sh
python3 "$R" build --input input --work work --out output
```

查看 `work/view/bundle.md` 和 `audit.txt`。第 4 段是共用方法说明，单看它不能区分组别。逐组计数应查表格数据行。按实际契约组装下列草稿。

**work/draft.json**

```json
{
  "status":"partial",
  "text":{"$view":"/chapter"},
  "sources":{"$view":"/sources"},
  "uncertainty":{"$view":"/issues"},
  "changes":{"$view":"/changes"},
  "file":"配对分析.md"
}
```

```sh
python3 "$R" save --input input --work work --out output --emit bundle.md 配对分析.md --artifact /file
python3 "$R" check --input input --work work --out output --present /text --artifact /file
```

**示意输出**　`output/result.json` 中 case_id 是整数 0，状态为 partial。可编辑的 `output/配对分析.md` 含下列正文和对应的步骤、材料、问题与修改表。B 组人数可回到 a.csv 的 L3 第 3 列，方向和统计口径可回到 b.md 的 L1。

> M-02　W02 波仅纳入两次均完成问卷的受访者，A 组 48 人，B 组 52 人。对每人计算后测得分减前测得分的差值，再分别取各组差值的中位数。

## 编排时按需取用

| 计划项 | 用法 |
|---|---|
| `revision` | 可选的索引版本，填 start 打印的 12 位字符串。改过原件或 OCR、重建了不同索引且工作区已有旧编排时，回查全部定位后填写新值。 |
| `src` | 来源列表。元素可以是整段编号 `4`、同段短引 `[4,"原文"]`、候选 `"@2.3"`。CSV 和 TSV 按实际列号保留空位，其余按段内候选序号。用 pick 核实字段和行列，成品给出材料和原位置。 |
| `facts` | 用字母、汉字、数字、下划线或短横线命名。每项有 name、scope、v、basis，按需另给 unit、src。v 只能是候选或连续原值短引。单位要在该值、字段或另引表头中出现。计数、版本、算法名和命令均可作为事实。原值已含单位时别再拼单位。 |
| `pins` | 按 scope 指定原件字段和精确字符串。脚本比较 CSV 同记录、JSON 同对象或简单 Word 与 Excel 表格同行的常见标识，也能比较同一文本行。明确抵触会停止，字段不全提示回查。多条件段仅在全部条件都声明 pins 时按允许的组合核对。范围能被机器区分时优先填写。 |
| `same` | 只在两组确有各自依据时给某个事实加 `"same":{"另一组":"@7.3"}`。核对另一处字面值及其 pins。单位、预算和含义仍须分别核对。有差异时改为两个事实。 |
| `sums` | 如 `[["all","train","val","test"]]`。仅用于已核实同口径、互斥且穷尽的非负十进制计数。差额只提示，不改数。 |
| `parts` | 原顺序数组。id 用原字符串或整数，heading 是可选小节名。scope 用字符串或列表，写实际使用的条件。text 写正文，flow 写四项步骤。至少给其中一种。src 单独列操作或判断依据。之前步骤的输出用 `{{out:原号}}`。要在正文显示原编号时写入 text。 |
| `issues` | 每项给 kind、problem、impact、ask。用 parts 列相关原号，用 src 指向冲突双方或说明缺口的上下文。完全未供材料可无 src，明确检索范围。 |
| `changes` | 每项写 text，注明原表述、改动及依据，parts 与 src 的用法同上。无原稿时按约定记录新写范围。 |
| `locations_only` | 设为 true 可省去材料定位表和 sources 中的短引。正文、原值、表头和文件名仍可能含敏感内容，需另行检查与去标识。 |

`build` 重建工作目录下的 `view/`，非空才生成相应 Markdown。正文在 chapter.md，附表在 steps.md、parameters.md、queries.md、changes.md 和 sources.md，整稿在 bundle.md。表中横线表示该格没有写入内容，不能当作缺失原因。段落的 direct_sources 对应当前操作，facts 指向原值，inputs_from 指向上游步骤，避免把上游全部原件当作下游依据。

`record.json` 提供 `/chapter`、`/bundle`、`/parts`、`/facts`、`/sources`、`/issues`、`/changes` 和 `/tables/steps` 等。每条来源的 used_by 反查所支持的段号、事实键、问题和改动序号，后两种序号从 1 开始。用仅含 `$view` 的对象按 JSON Pointer 注入一个完整值，例如 `{"$view":"/parts/0/text"}`。检查最终的字段含义和类型，表中 E 号要配材料定位表，事实键要配参数表。若只交正文则把来源嵌入指定结果字段。不要机械照搬内部结构。

参数表的字符位置从 1 开始，包含两端，按段号对应的正文或流程单元格原字符串计，含空格和标记。`/mentions` 适合程序复核，每个占位符保留 part、field、key、component、text、sources 及从零开始、右端不含的 start 和 end。位置只适用于本次编排的原字符串。改写或渲染后重新定位。

指定 phase、stage 或阶段时，工具会比对取值所在分句中的训练、验证、测试字样。提示只表示有混用可能。涉及多阶段、否定、比较、隐含步骤或手写值时需自行回查。表述中的操作、因果与数量关系不能只靠词面核实。

## 简写、核验和恢复

- 直接路径在 start 后写 draft，接着 save、check。无需 plan。正文可用 `[[q:4|逐字短引]]` 展开核过的原句，`[[loc:4|逐字短引]]` 只展开位置，`[[ref:4|逐字短引]]` 展开位置和短引。仅处理 draft 的字符串值。无需标记的场合可直接填原件定位。
- `--emit chapter.md 章节.md` 发布本次生成的 Markdown，可重复使用。其他原生格式先真正制作并放入输出目录。`--need 相对文件名` 检查非空附件。`--artifact /files/0/path` 从结果字段读相对文件名。`--present /result/text` 指定非空内容。
- 如任务要求逐项对应，给 save、check 加 `--exact /items /sections id source_id`，分别是输入数组、结果数组和两边标识字段。纯标量数组的字段写点号。允许一对多用 `--cover`。检查覆盖关系，原排列和科学含义要另外核实。
- 输入、工作、输出目录分开。每个任务用独立工作目录。相同文件可重跑。已保存同案结果用 save 加 `--replace` 更新，重列附件，旧件在工作目录 evidence 内备份。手改附件、索引版本变化、编号越界或短引不匹配时先核对真实文件，勿直接绕过错误。
- save 识别常见必填键、类型和枚举，无法覆盖所有契约。check 对照工作回执核实版本与附件。若约定超出脚本能力，按原字段自行组装、解析并回读。无权读取或运行失败时交已有部分，单列未核范围。
