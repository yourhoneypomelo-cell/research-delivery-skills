# 一次完整调用示例

这是自拟的机架记录练习，所有输入和示意输出仅说明接口。假设轮值人员只有 35 秒，需确认新旧两个记录周期，不评价设备性能。以下指令在 Skill 根目录的 shell 执行。使用一个全新的可写练习目录，保留原始材料。此处仅为取得带真实母版的空白模板而用本地 python-pptx 1.0.2，处理已有模板时可跳过这个依赖。

## 准备示例输入

```sh
mkdir -p practice/input practice/work
python3 - <<'PY'
from pathlib import Path
from pptx import Presentation
root=Path("practice/input")
Presentation().save(str(root/"layout.pptx"))
(root/"case.json").write_text('{"case_id":"sample-log","output_contract":{"required":["case_id","deck","outline","status","limitations"]}}',encoding="utf-8")
(root/"task.md").write_text("自拟示例。给接班人员一页可编辑交接简报，35 秒内讲清记录周期及其判断边界。",encoding="utf-8")
(root/"log.csv").write_text("版本,等待秒数,记录周期秒数\n旧版,5,30\n新版,10,20\n",encoding="utf-8")
PY
python3 scripts/run.py start --input practice/input --work practice/work --out practice/out
python3 scripts/run.py read 1 3 --input practice/input --work practice/work --out practice/out
cat practice/work/evidence/decks.txt
```

确认这份示例的段 1 为表头，段 2、3 分别是旧版和新版，版式 `[0,1]` 带标题和内容槽。新增输入可能改变段号。

## 制稿并读回

```sh
cat > practice/work/plan.json <<'JSON'
{
  "audience":"接班人员，熟悉设备但可能混淆等待与记录周期",
  "goal":"能在交接表中选对新版记录周期",
  "strategy":"同页并列新旧数值。只讲记录周期，等待秒数留到被追问时澄清。",
  "template":"layout.pptx","count":1,"budget_s":35,"time_mode":"ceiling","reserve_s":0,
  "evidence":{
    "L":{"short":"log.csv · 记录周期秒数列","finding":"新版记录周期为 {{L.now}} 秒",
      "values":{"old":[1,2,"旧版","记录周期秒数"],"now":[1,3,"新版","记录周期秒数"]}},
    "W":{"at":[3,"新版,10,20"],"short":"log.csv · 等待秒数列","finding":"新版等待 10 秒",
      "values":{"wait":[1,3,"新版","等待秒数"]}}
  },
  "pages":[{
    "layout":[0,1],"claim":"新版每 {{L.now}} 秒记录一次","refs":"L",
    "visual":{"table":[["版本","记录周期（秒）"],["旧版","{{L.old}}"],["新版","{{L.now}}"]],"refs":"L"},
    "points":["只看记录周期列","不要与等待时间混用"],
    "why":"交接时能直接对照版本","strength":"表格直接记录","limit":"这张表不能说明测量误差",
    "notes":"先在表格左边找到新版这一行，再看右边的记录周期。旧版是 {{L.old}} 秒，新版是 {{L.now}} 秒。交接时如果碰到两个不同的时间，请先确认列名，再读对应版本的数值。周期只说明隔多久记一条，单凭这张表还不能判断设备测得准不准。",
    "pause_s":3,"cue":"指新版行和记录周期列的交点",
    "qa":{"q":"为什么原表还有 {{W.wait}} 秒？","a":"{{W.wait}} 秒来自等待列。记录周期是 {{L.now}} 秒。","refs":["W","L"]}
  }]
}
JSON
python3 scripts/talk.py build practice/work/plan.json --input practice/input --work practice/work --out practice/out
```

示意输出目录 `practice/out` 中有 `talk.pptx`、`speaker.md`、`evidence.json` 和 `review.json`。正常导出时另有 `talk.pdf`、`slide-001.png`，具备 Pillow 时有总览。检查实际预览，确认原生表里旧版 30、新版 20，等待 10 秒留在备注。改成错误的行名会在生成前指出实际行名。换错成另一列但该列真实存在时，应据字段含义再判，必要时在具名取值中加 `expect`。

本示例要求 35 秒以内，答问另计。默认语速加 3 秒停顿，使用上限模式排定约 27 秒，余 8 秒，可留给听众找到交接表对应位置。若要求尽量讲满 35 秒，改用目标模式，补一次核对列名的演示和相应停顿，再实际试讲。

## 生成示例契约要求的结果

示例保留阶段状态。实际任务以已经执行的复核和真实状态枚举为准。

```sh
cat > practice/work/draft.json <<'JSON'
{
  "deck":{"$talk":"/files/deck"},
  "outline":{"$pages":{"page":{"$page":"/page"},"message":{"$page":"/claim"},"seconds":{"$page":"/seconds"},"evidence":{"$page":"/evidence"},"notes":{"$page":"/speaker_notes"}}},
  "status":"partial","limitations":["示例未做现场试讲，渲染状态见 review.json"]
}
JSON
python3 scripts/run.py save --input practice/input --work practice/work --out practice/out --artifact /deck --present /outline
python3 scripts/run.py check --input practice/input --work practice/work --out practice/out
```

`result.json` 的示意片段如下。其余字段由示例草稿和真实回读生成。

```json
{"case_id":"sample-log","deck":"talk.pptx","outline":[{"page":1,"message":"新版每 20 秒记录一次","seconds":27}]}
```
