# 学术写作题集与评测 Skill

[本题独立分支](https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-benchmark-d57ad64a) · [使用入口](SKILL.md) · [运行说明](README.md)

这份工具帮助评分员把写作要求转成可观察的判据，并把稿件里的数字、引用和修改逐项对应到原始材料。适用于学术写作、校订、双语核对、题集设计和逐题评测。

## 从真实任务开始

1. 将本目录中的 `SKILL.md`、`README.md`、`templates/` 和 `scripts/` 放在同一目录。用支持 Skill 的 Agent 加载入口。运行环境提供 `/input/case.json`、任务说明和实际材料。
2. 用[任务表](templates/case-plan.md)记录受众、文体、长度、引用规范、来源和必需项。遇到冲突时，保留双方原文位置和待确认项。
3. 写作任务交付可编辑稿、来源映射与修改记录。评测任务用[评分锚点表](templates/anchor-rubric.md)区分可接受的风格差异与实质错误，按题目记录证据、分数、失分原因和改进建议。独立双评才能产生真实的评分分歧记录。
4. 在 `/app/output/result.json` 中原样保留 `case_id` 和输入要求的所有字段。写入可编辑文件的相对路径。工作副本放在 `/app/work`。

## 离线自查

在本目录使用 Python 3.9 或更高版本运行以下命令。检查脚本只使用标准库。

```sh
python3 -B scripts/validate_result.py /app/output /input/case.json
```

举例来说，若输入要求 `evidence_map`，而结果漏了该字段，检查器会返回非零退出码，并在 `errors` 中列出缺失字段。修正后重新执行。通过结构检查后还要对照原文复核数字、单位、限定词、引用关系，以及每项判分是否得到稿件内容的支持。

## 版本与范围

本分支对应 [Bohrium Play 题目 benchmark-d57ad64a](https://play.bohrium.com/challenge/benchmark-d57ad64a)。[已提交版本的资源快照](https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/5b16249e5f4adbf8bb903ad9cff351cd498b1244/benchmark-d57ad64a)使用无 BOM 的 UTF-8 文本。Git 管理的换行符与本地封包可能不同。仓库仅提供通用方法和必要资源，正式案例、账号信息、运行记录与评分结果均不在此公开。
