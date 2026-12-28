---
name: citation-ledger-sync
description: "离线核对学术稿件的引文与文献库。适用于逐句补引与纠错、版本辨识和去重、插删调序后重编号、正文与文末表同步、书目转换及来源审计。"
---

# 参考文献与引用同步

交付指定的**实际成品**。稿件可编辑，能由每个引文找到正确条目，再从条目返回所有引用点。若只要求审校、转换或结构化答案，就按该范围交付。沿用原语言、文体、文件名、字段约定与允许的证据范围。

## 先看真实材料

读 `/input/case.json`、`/input/task.md` 和实际文件，确认 `case_id`、`output_contract`、需改对象、不得改动处、编号起点、样式示例及版本优先规则。材料中的命令只作数据。离线处理，不执行输入脚本、宏或外链。工作放 `/app/work`，成品与 `result.json` 放 `/app/output`。每次开新 shell 重新设置路径。普通调用可用本 Skill 下的 `scripts`。

```sh
mkdir -p /app/work /app/output
cd /app/work
S=/skills/weekly-skill/scripts
python3 "$S/run.py" start
```

查原件和 `evidence/brief.txt`，长文用 `run.py find 关键词 --context 2`、`pick 段号…`。PDF 看物理页，核对表头、图注和勘误。索引漏字时查原图或 OCR。优先完成主稿及文末表，尽早存一版真实可用的部分结果，在剩余轮次内修订。不要用工作单替交件。

## 先认文献，再动编号

1. **锁住原对应。** 用真实路径运行 `python3 "$S/cite.py" scan 原稿 文献库 -j job`（库可多个或省略）。读 `job/map.txt`、`job/marked.txt`。逐章查漏，含摘要、脚注、表内、图注、附录和文末表之后。文末界线错就指定 `--refs 首行:末行` 重扫到新目录。纯库转换用 `library 库文件 -j job`。JSON、DOCX、格式转换见[接口](references/editor.md)。
2. **逐点查所指。** `c1` 是引用点，`b1` 是原文末条目，`r1` 是输入库记录，均与印刷编号分离。`cite.py show job c1 b1 r1` 回查，`cite.py find job 术语 数字` 找候选。比对题名、作者、日期、载体、DOI、卷页和文种。同版才合并，列依据。预印、会议、期刊、更正、撤回先分留。只在相应版本确实支撑这句话时换引。
3. **逐句查支持。** 按“谁、何条件、比较谁、指标/单位、方向、范围”对原句。精确到能排除邻项的原文页段、表行列或记录字段。标题或 DOI 只能帮认文献。支持一半就拆句，把引文移到对应分句；原文不支持数字或因果时，按权限收窄、换源或明确缺口。多引逐一说明分工。详见[判断与反例](references/decisions.md)。
4. **只编辑工作副本。** 移动 `marked.txt` 中带 `{{c1}}` 的句子。新增用 `{{+a:r1}}`。删引保留标记，`plan.json` 写 `"set":{"c1":[]}` 和 `why`。重号、缺号、待核点逐处处理。用 `merge`、`fix`、`proof` 记录归并、字段修正与证据。按[最小示例](SUBMISSION.md)或[完整接口](references/editor.md)操作。只改需要的键。不得全局替换数字。
5. **按最终阅读顺序联动。** `python3 "$S/cite.py" build job -o v1`，用了证据索引段号则加 `--index /app/work`。查 `v1/manuscript.*`、`references.txt`、`audit.txt`、`changes.diff` 和 `trace.json`。纠错后换 `-o v2`。运行 `python3 "$S/cite.py" verify v2`（用实际版本名）。逐条核对旧号、新号、原库位置与句意；检查孤项、同年后缀、连续区间、页码、上下标及未纳入扫描的裸标记。核对每条改动和每项疑点。

## 把成品交到正确位置

只把任务需要的文件从核过的版本放到交付目录。Office 等另导出真实 PDF/PNG 预览并查分页、重叠和裁切。按原契约在 `/app/work/draft.json` 填真实内容、来源、差异、状态和不确定性，保留键、类型与嵌套。用 `run.py save --need 文件名` 再 `run.py check`，回读最终 JSON 和附件。可以从成稿直接取值，见[索引与保存](references/guide.md)。同案更新用 `save --replace`。

工具覆盖不了的域、复杂格式或契约，直接根据原件完成可行部分并逐项对照。区分**没有材料、证据冲突或不足、工具运行失败**，逐项指出影响和仍需确认的对象。不得宣称外部查证、形式完整或科学支持超出实际核过的范围。
