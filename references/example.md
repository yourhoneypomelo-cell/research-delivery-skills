# 一次离线调用示例

以下单位、材料和数字均为虚构，只演示接口。在独立的空目录执行命令，先建 input 和 work 两个文件夹。下列文件均用 UTF-8。命令中的脚本路径按安装目录替换。

## 读材料

`input/case.json`

```json
{"case_id":0,"output_contract":{"required":["case_id","text","sources","reasoning","status","changes","uncertainty"],"properties":{"text":{"type":"string"},"sources":{"type":"array"}}}}
```

`input/task.md`

```text
写两段中文短引言，含文末条目。解释值班员的复核负担，注意两项既有研究的单位。标出本文结果能回答什么。附逐句来源和推导关系。
```

`input/notes.txt`

```text
北堤组（2021）《降雨中的水位告警》 堤岸观测
值班员逐条复核夜间水位告警。同一阵降雨可能在连续多个窗口触发告警。
固定阈值法在雨夜的窗口误报率为2%，未统计每夜误报次数。
东港组（2023）《短时告警的合并》 港区测报
将相隔不足十分钟的告警合并为一次，按夜统计误报次数。样本仅含晴夜。
本文方法第2节。在同一组雨夜回放记录上比较保留逐条告警和按不足十分钟间隔合并告警两种设置，统计每夜误报次数。
表2　雨夜平均每夜误报次数　逐条 3.1　合并 1.8
表2注　仅做单站回放，未记录漏报。
```

```sh
python3 /skills/weekly-skill/scripts/run.py start --input input --work work --out output
python3 /skills/weekly-skill/scripts/run.py read 1 8 --input input --work work --out output
```

## 在原文上划定论证范围

`work/cards.txt`

```text
@N|1-3|北堤组|2021|降雨中的水位告警|堤岸观测
@E|4-5|东港组|2023|短时告警的合并|港区测报
@.|6-8
?q|雨夜合并告警会如何改变每夜的误报复核次数？|天气=雨夜;单位=每夜
b|N:2
n|N:3|q|逐窗判定|天气=雨夜;单位=每窗|窗口误报率2%|未统计每夜次数
e|E:5|q|按事件计数|天气=晴夜;单位=每夜|按间隔合并后逐夜计数|仅晴夜
m|.:6|q|同批回放|天气=雨夜;单位=每夜|同批记录比较两种设置|回放
r|.:7~逐条 3.1　合并 1.8|q
s|.:8|q
```

```sh
python3 /skills/weekly-skill/scripts/run.py board --input input --work work --out output
```

示意对照中 n 和 e 各与目标同一项，不能拼成一项雨夜按夜统计的既有实验。两条前提能解释要补的观察。表注还限制了能给出的结论。

`work/draft.md`

```text
同一场雨可能在相邻窗口反复触发水位告警，每条告警都需要值班员复核{{b}}。采用固定阈值时，雨夜的窗口误报率为2%，但这项研究没有统计每夜的误报次数{{n}}。东港组将间隔不足十分钟的告警合为一次，直接统计每夜的误报次数，却只观察了晴夜{{e}}。

把这条合并规则用于雨夜，值班员每夜要复核的误报次数会怎样变化{{gap:n,e}}？我们回放了同一批雨夜记录，分别按原始告警和合并后的告警计数{{own:m}}。逐条计数时平均每夜有3.1次误报，合并后为1.8次{{own:r}}。这项单站回放未记录漏报，因而无法判断合并是否也掩盖了真实事件{{own:s}}。
```

```sh
python3 /skills/weekly-skill/scripts/run.py write --input input --work work --out output
```

## 取结果并复读

先读 `work/view/paper.md`、`review.md`。下面由作者填写的状态和边界只适用于这个示例。

`work/draft.json`

```json
{
  "text":"[[use:/paper]]",
  "sources":"[[use:/claims]]",
  "reasoning":"[[use:/links]]",
  "status":"complete",
  "changes":["依据给定记录新写，分开报告窗口比例与按夜次数。"],
  "uncertainty":["仅单站回放，无漏报记录。不能推断实际部署表现。"]
}
```

```sh
python3 /skills/weekly-skill/scripts/run.py save --input input --work work --out output --present /text
python3 /skills/weekly-skill/scripts/run.py check --input input --work work --out output
```

**示意输出节选**（`output/result.json`）　`case_id` 为数字 0。正文开头如下。

> 同一场雨可能在相邻窗口反复触发水位告警，每条告警都需要值班员复核[1]。采用固定阈值时，雨夜的窗口误报率为2%，但这项研究没有统计每夜的误报次数[1]。

`P2.1` 的作者推论回到 n、e，即 `notes.txt L3` 和 `L5`。紧接着的回应分别回到第 6 行方法、第 7 行表格和第 8 行表注。条目按首次显式引用排为北堤组、东港组。实际任务若要求自己的字段、篇幅、格式或证据标识，须按该任务改写。

