# 科研成果跨文体改写

[本题公开分支](https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-challenge-a7eb6816)  ·  [作品目录](https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-challenge-a7eb6816/challenge-a7eb6816)  ·  版本 1.1.0

把一个研究结果写给另一群读者时，作者常常要在几句话里同时交代对象、变化幅度和结论边界。这个 Skill 把成稿和复核记录分开。读者能直接读正文，作者可以逐段核对数字的出处和每项删改的理由。

## 安装与使用

复制 `challenge-a7eb6816/` 中的文件并保留相对目录。由 Agent 加载同目录下的 [SKILL.md](SKILL.md)，给出材料、目标读者、体裁与篇幅。平台默认安装到 `/skills/weekly-skill`。本地可在该目录或任意工作副本中运行。工具均为本项目编写，使用 Python 3.9 及以上标准库，无需联网或安装扩展包。读图、OCR 和办公文件渲染按 [检查清单](resources/acceptance_checklist.md) 使用所在环境已有的软件。这些工具不自行生成科学结论。

## 最小调用示例（虚构材料，仅演示接口）

在空工作目录中保存以下两段 JSON。第一段是 `case.json`。实际运行直接读取来件。

```json
{
  "case_id": "demo-lamp",
  "task_instruction": "把灯具样机观察记录写成一段给社区读者的短讯。100个非空白字符内，保留定量条件和局限。",
  "source": "记录第1段：暗室测量了 8 盏样灯。通电 30 分钟后，平均照度比刚通电时低 6%（图 2）。仅测试这一批，未追查机制。第2段：重复说明测试环境为暗室。",
  "output_contract": {
    "case_id": "原值",
    "deliverable": "可编辑正文",
    "preserved_facts": "事实",
    "evidence_map": "逐段定位",
    "change_log": "改动及理由"
  }
}
```

向 Agent 提出“请给社区读者写一则短讯，保留样本、数值、图号和限制，按说明交付可编辑稿和对照表”。Agent 查原件，在 `packet.json` 中填写已核对的事实、亲自改写的段落和真实执行的检查。以下第二段展示这项编辑工作。

```json
{
  "case_id": "demo-lamp",
  "target": {
    "reader": "社区读者",
    "genre": "短讯",
    "goal": "判断是否能推广到家用灯"
  },
  "max_nonspace": 100,
  "status": "complete",
  "facts": [
    {
      "id": "A",
      "source": "case.json",
      "where": "/source 第1段首句",
      "fact": "暗室中测量 8 盏样灯",
      "force": "方法",
      "must": true
    },
    {
      "id": "B",
      "source": "case.json",
      "where": "/source 第1段第2句、图 2",
      "fact": "30 分钟后平均照度比刚通电时低 6%（图 2）",
      "force": "实测对比",
      "must": true
    },
    {
      "id": "C",
      "source": "case.json",
      "where": "/source 第1段末句",
      "fact": "仅这一批，未追查机制",
      "force": "范围",
      "must": true
    },
    {
      "id": "D",
      "source": "case.json",
      "where": "/source 第2段",
      "fact": "再次说明暗室",
      "force": "重复",
      "must": false
    }
  ],
  "parts": [
    {
      "text": "在暗室里，研究人员测了 8 盏样灯。通电 30 分钟后，灯光照到物体表面的平均照度比刚通电时低 6%（图 2）。这次只测了这一批，原因还不清楚。",
      "refs": [
        "A",
        "B",
        "C"
      ],
      "edit": "合并并释义",
      "why": "让读者知道测的是哪里有多亮，保留比较时点和样本范围。"
    }
  ],
  "omit": [
    {
      "refs": [
        "D"
      ],
      "edit": "删重",
      "why": "首句已说明暗室条件。"
    }
  ],
  "terms": [
    {
      "source": "照度",
      "form": "照度",
      "ref": "B"
    }
  ],
  "checks": [
    {
      "status": "passed",
      "evidence": "逐句对照记录第1段，样灯数量、比较起点、照度变化及限制均保留。"
    }
  ]
}
```

将 `S` 指向安装目录，执行下列命令。演示时输出到独立的 `demo-out`，实际交付按题目指定目录操作。

```sh
S=/skills/weekly-skill
python3 "$S/tools/compose.py" case.json packet.json demo-out
python3 "$S/tools/verify.py" case.json demo-out
```

**示意输出**

> 在暗室里，研究人员测了 8 盏样灯。通电 30 分钟后，灯光照到物体表面的平均照度比刚通电时低 6%（图 2）。这次只测了这一批，原因还不清楚。

`article.md` 是可直接继续编辑的短讯。`review.md` 将 P01 对应到 A、B、C，并说明删去 D 的原因。`evidence_map.json` 可从段落查到原记录。`result.json` 在原契约的顶层字段中写入正文和对应数据，附上运行状态与问题。实际稿件的来源与限制必须逐案核对。

## 复用与维护

- `parts` 按阅读顺序排列，一项是一段、一个标题或一个需要独立核对的结构块。合并段落可列多个 `refs`。拆分段落可重复引用同一事实。将半保留的事实拆细，再在 `omit` 记录整项删除。每个事实都须有去向。
- 可选项包括 `fields`（额外契约字段）、`version`（稿件版本）、`terms`、`uncertainty` 和 `human_confirmation`。只在规定按非空白字符计数时设 `max_nonspace`。一旦超长、缺必留项或存在待决问题，请按提示修订。缺少扩展字段时工具留空标为部分完成，须填实后重跑。
- 工具默认同时写四个文件。请为每一稿选择独立输出目录，不把原件放进去。非默认契约由 Agent 按原要求交付，例如双语分栏、嵌套结构或多个版本，各版本用同一事实编号分开复核。
- 更换学科时更新[术语表](resources/terminology_template.md)和[体裁卡](resources/genre_cards.md)。运行 `python3 "$S/tools/anchors.py" --self-check` 检查内置的数字与单位回归样例，再重走本页的最小示例。若更改默认字段，须同步调整组稿、回读和样例。只保留可公开的合成练习，不把真实来件加入资源。
- 改写质量可在相同原件、目标读者、体裁、字数规则和标准下盲核。分别统计无出处数值、错配单位、遗漏条件、需人工改写的段落和实际核对轮次。每处差异给出原文和改稿位置。没有对照记录时只报告本次发现。
