---
name: grant-proposal-evidence-weaver
description: "Create source-grounded, editable Chinese grant-application section drafts from supplied case materials. Use this Skill for fund proposal writing, seven-element mapping, evidence tracing, citation-safe rewriting, and plan consistency checks."
---

# Grant Proposal Evidence Weaver

本 Skill 用于依据运行时提供的真实材料，生成可编辑、可回溯的基金申请书章节稿。它是一套读取材料、组织论证、检查一致性和保留边界的工作流，不包含任何固定案例答案。

## 运行边界

- 完整读取 `/input/task.md`、`/input/case.json` 以及 `/input` 下所有与本案例相关的文件。若 `case.json` 指向 `organizer-workorder.json`、论文、PDF、表格或其他资源，先解析实际文件，再开始写作。
- 事实只能来自当前案例文件和其中明确给出的来源。不得联网补充事实，不得凭领域标签猜测数据，不得把论文作者的结果写成申请人的已完成成果。
- 在 `/app/work` 保存可重现的中间记录，在 `/app/output` 保存最终可编辑产物、证据映射、检查记录和 `result.json`。不要把答案写入 Skill 本体，也不要提交预先写好的正式案例答案。
- 文字自述不能替代运行证据。遇到材料缺失、来源冲突、无法核实的引文、未知指南或无法判断的资助条件，保留问题并把结果标为 `needs_review` 或 `partial`。
- 保留原始 `case_id` 和 `output_contract` 字段。结果字段缺失时应补齐，不能删掉输入合同要求的字段。

## 何时调用

当任务涉及基金申请书、科研立项依据、科学问题、研究目标、研究内容、创新点、技术路线、研究基础或可行性时调用本 Skill。若任务只要求与申请书无关的科学计算、数据分析或格式转换，不要把本 Skill 的七要素流程强行套用。

## 核心术语和证据状态

对每条重要事实分配稳定的 `E-###` 编号。每条记录至少包括来源文件、精确定位、原文摘录或可复核的文本哈希、用途和状态。状态只使用以下值。

- `observed` 表示材料直接报告的事实、数值、条件、术语或引用。
- `derived` 表示由材料中明确数字经过可复算运算得到的结果，记录运算式和输入证据。
- `proposed` 表示本申请拟开展的工作、计划指标、备选方案或预算组织单位。
- `missing` 表示题目要求但材料没有提供的内容。
- `conflict` 表示不同材料对同一事实给出不一致说法，保留两边定位并请求确认。

在正文中使用清楚的状态词，例如“论文报告”“本案例材料显示”“拟开展”“计划达到”“待申请人确认”。没有 `observed` 或可复算 `derived` 证据时，不得把句子写成已完成结果。不要用“首次”“国际领先”“填补空白”等不可核验修饰替代差异证据。

## 工作流程

### 1. 盘点输入和约束

先递归列出输入文件，记录相对路径、大小、SHA-256、文件类型和读取状态到 `/app/work/inventory.json`。读取后再建立以下摘要。

- `case_id`、题目、领域、难度、材料版本和任务指令。
- `output_contract` 的原始字段和任何额外字段。
- `organizer_workorder` 的权威范围、七个 section、正文长度、计划月份、规划单位上限、目标数量和必需附件。
- 论文或其他原始来源的作者、标题、DOI、URL 和材料内定位。URL 只能作为材料中给出的来源记录，不能因为 URL 存在就联网扩大证据。
- 运行环境可用的解析工具和实际解析结果。PDF 先读取文本层，只有确实没有文本层时才使用 OCR，并在检查记录里说明。

若任务说明与 `organizer_workorder` 冲突，按当前案例明确给出的直接约束处理，并在 `change_log` 和 `uncertainty` 中列出冲突。`organizer_workorder` 不是现实资助机构政策，不能写成政策承诺。

### 2. 建立事实和来源账本

创建 `/app/work/evidence_ledger.json`。把数字、单位、样本、实验条件、显著性、引用、研究基础、平台条件和政策口径逐项登记。对每条论断保留以下信息。

```json
{
  "evidence_id": "E-001",
  "claim": "材料中可复核的短句",
  "status": "observed|derived|proposed|missing|conflict",
  "source_file": "relative/path",
  "locator": "page 2, paragraph 4 or JSON path",
  "quote_or_hash": "短摘录或文本哈希",
  "allowed_use": "background|question|goal|content|innovation|route|foundation|limit",
  "notes": "边界、运算式或冲突说明"
}
```

数字和单位采用“锁定”规则。每个数字在正文、矩阵和来源映射中的写法必须一致，换算要记录公式和舍入。引用必须回到材料中的 DOI、作者、题名或稳定定位。材料未提供申请人自有前期结果、设备、团队、伦理批准或真实指南时，明确写“材料未提供”，不要用原论文的作者、机构或结果补齐。

### 3. 先做七要素和一致性设计

七个章节必须都出现实质性正文，并能在以下链条中相互对应。

`立项依据 → 科学问题 → 研究目标 G1/G2/G3 → 研究内容工作包 WP1/WP2/WP3 → 技术路线步骤 → 阶段里程碑 → 可检验指标 → 研究基础与可行性`

若工作单要求三个目标，使用恰好三个有边界的目标，除非材料明确要求不同数量。每个目标至少有一个工作包、一个里程碑和一个指标。目标、内容、路线和指标的编号保持稳定，例如 `G1/WP1/M1/I1`。研究目标应是未来计划，不要写成保证实现的新结果。

对规划约束执行算术检查。所有计划月份在给定月份内，规划单位分项合计不超过题目上限，且规划单位按题面定义处理为组织方练习单位，不写成货币、已获经费或真实预算。若上限、月份或单位含义缺失，停止假设并记录人工确认项。

### 4. 起草可直接编辑的章节

创建 `/app/output/grant_draft.md`，按题目要求的体裁和受众写七节正文。每节包含论证段落、证据或计划依据和与其他要素的衔接。不要只给标题、写作建议或整篇空模板。

- **立项依据** 说明领域现状、材料支持的瓶颈、已有工作做到哪一步、仍缺什么以及本申请拟解决的边界。避免政策口号堆叠。
- **科学问题** 把宽泛兴趣收敛为可回答、可分解且有边界的问题，并说明它如何连接后续目标和工作包。
- **研究目标** 给出 G1、G2、G3 的对象、范围、计划产出和检验方式。目标数量、层次和指标必须与矩阵一致。
- **研究内容** 逐项写 WP1、WP2、WP3 的输入、方法、输出和证据来源。已发表结果与拟开展活动分段表达。
- **创新点** 对照材料中可核验的已有工作，写清差异、困难和可行依据。没有比较材料时，写出证据缺口而不是夸大新颖性。
- **技术路线** 按时间和依赖关系写步骤、关键节点、输入输出、风险与备选路线。不要只罗列方法名称。
- **研究基础与可行性** 只把材料明确属于申请人的证据写成基础。若材料只给论文外部作者、没有申请人证据或资源证明，保留“待申请人补充”的边界，并将拟开展活动写成计划。

建议在每节末尾保留轻量的 `证据与边界` 行，列出对应的 `E-###` 编号、计划编号和人工确认编号。这样第三方可以判断每句话的依据。

### 5. 生成配套交付物

至少生成以下文件，路径相对于 `/app/output`。

- `grant_draft.md`，七要素可编辑正文。
- `evidence_map.json`，论断、段落、来源定位、状态和限制的映射。
- `goal_matrix.json`，G1–G3、WP、月份、里程碑、指标、规划单位、风险和备选路线。
- `change_log.json`，生成或改写动作、原因、来源、人工确认项和未解决问题。
- `README.md`，调用方式、输入清单、输出说明、适用范围、限制、版本和自查步骤。
- `GITHUB_URL.txt`，第一行写题目提供的、无需登录即可访问的公开作品 URL。若运行时没有 URL，列出人工确认项并保持地址字段为空，不要伪造仓库、分支、提交或文件路径。
- `result.json`，机器可读的总结果。

`result.json` 至少使用下面的字段。`artifacts` 中的路径必须真实存在并包含计算出的 SHA-256。

```json
{
  "case_id": "原样保留",
  "status": "complete|partial|needs_review|blocked",
  "objective": "本案例任务的一句话概括",
  "deliverable": "grant_draft.md 的相对路径",
  "preserved_facts": [
    {"evidence_id": "E-001", "fact": "事实摘要", "source": "relative/path#locator"}
  ],
  "evidence_map": "evidence_map.json",
  "change_log": "change_log.json",
  "artifacts": [
    {"path": "grant_draft.md", "kind": "editable", "sha256": "..."},
    {"path": "goal_matrix.json", "kind": "structured", "sha256": "..."}
  ],
  "checks": [],
  "uncertainty": [],
  "human_confirmation": [],
  "runtime": {"input_hashes": {}, "tool_versions": [], "commands": []}
}
```

`complete` 只适用于所有必需章节、映射和一致性检查完成且没有阻断性缺口的情况。存在材料缺失、冲突、无法核实来源、无法检查的工具条件或公开链接缺失时，使用 `needs_review` 或 `partial` 并在 `uncertainty` 中解释。不要用 `complete` 掩盖未解决问题。

### 6. 自查和独立验证

把每项检查写入 `result.json.checks`，包含 `name`、`method`、`status`、`evidence` 和 `limitations`。至少完成以下检查。

1. **结构检查**。七节正文存在且不是空标题，所有必需文件可读取，`case_id` 和合同字段保留。
2. **事实检查**。正文中的数字、单位、样本、条件和引用都能回到 `E-###`，没有材料外事实。
3. **已完成/拟开展检查**。论文结果、申请人证据、拟开展工作和计划指标使用不同状态词，未把原作者成果冒充申请人基础。
4. **七要素检查**。目标、内容、路线、指标逐条对应，创新点和可行性有证据或明确缺口。
5. **计划算术检查**。月份、规划单位总和、目标数量、里程碑和指标均符合当前案例约束。
6. **风险检查**。至少三项具体风险，分别给出触发条件和备选路线，不能只写“加强管理”。
7. **人工确认检查**。至少标记两项真实确认内容。若案例明确要求，必须包括申请人前期成果或资源证据和真实资助指南。
8. **冷读检查**。在不看中间推理的情况下，从 `grant_draft.md` 的每个关键论断跳转到证据映射，确认第三方能复核。

如果工具或输入不足，记录 `not_run`，不要把未执行的检查写成通过。可使用随附的 `tools/validate_result.py` 做结构检查，但它不能替代科学事实核验和人工审阅。

## 异常处理

- 找不到 `case.json`、任务文件或主要材料时，先写出带有缺失路径的部分 `result.json`，不要生成虚构稿件。
- PDF 没有可读文本时，记录 OCR 工具和页码。OCR 结果不确定的句子进入人工确认列表。
- 来源冲突时保留两条证据，正文使用谨慎表述并标记冲突。不要自行选择一个数字。
- 引用只有标题没有 DOI 或定位时，记录可用字段和缺口，不联网猜测引用。
- 运行时超长或章节不全时，保存已完成的可编辑部分，状态用 `partial`，并列出未完成章节和恢复步骤。
- 如果真实资助指南、申请人前期成果或资源条件未提供，仍可完成源材料限定草稿，但必须把这些缺口放入正文边界说明、`uncertainty` 和 `human_confirmation`。

## 最小调用示例

以下只是接口示例，不是正式案例答案，也不应被复制为固定输出。

```text
输入文件：/input/case.json、/input/task.md 和案例材料
调用：Use grant-proposal-evidence-weaver. Read every supplied file, build the evidence ledger,
write the seven-element editable section draft, map G1–G3 to work packages and milestones,
run the consistency checks, and save /app/output/result.json.
输出：/app/output/grant_draft.md、evidence_map.json、goal_matrix.json、change_log.json、README.md 和 result.json
```

## 随附资源

- `resources/seven_element_checklist.md` 是七要素、计划矩阵和边界标注的检查表。
- `resources/evidence_ledger_schema.json` 规定证据账本的最小字段。
- `resources/result_template.json` 是不含案例答案的结果骨架。
- `tools/validate_result.py` 只做本地结构和哈希检查，不替代内容判断。
