# 学术写作 Benchmark Skill · local package

本目录提供一个可加载的学术写作 Benchmark Skill 及其通用资源。它要求运行时读取实际 `/input/case.json`、`/input/task.md` 和题目资源，再生成可编辑产物、来源映射、修改记录、不确定性和 `result.json`。目录不包含固定案例答案或预先生成的正式测评结果。

文件入口是 [SKILL.md](SKILL.md)。`templates/` 提供题面规划和可观察评分锚点模板，`scripts/validate_result.py` 是不联网的结果结构检查器。使用时以现场题面和 `output_contract` 为准，保留所有原始字段并核对事实来源。

此分支对应 Bohrium Play challenge `benchmark-d57ad64a` 的本地准备包。当前只完成本地答题、验证和封包，没有执行 Bohrium 官方 send/upload。
