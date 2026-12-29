# 好任务

`boundary-aware-scientific-writing` 面向多轮科研写作中动作、对象、版本、
受众和修改范围会变化的任务。典型输入是原稿、修稿意见、证据记录、多个版本
附件，以及“忠实翻译”“投稿清稿”“只判断”“只改首句”这类自然请求。它输出
当轮要求的引文、译文、判断或局部改稿，并在动作或范围无法唯一确定时提出澄清。
它不替用户凭空补事实，不处理未提供的来源，也不把附件中的建议当成编辑授权。
这个任务值得做，因为跨轮沿用旧的清稿规则会损坏忠实翻译和引用，越过局部授权
会改写用户没有交给 Agent 的文本。

# 好作品

入口 `SKILL.md` 先要求读取当前题面、案例和材料，然后为每个交付件建立边界
ledger。ledger 固定记录 action、object、version、audience/purpose、span、
protected、evidence 和 uncertainty。规则按当前请求、明确源版本、用途、授权范围
的顺序解析，并将 quote、faithful translation、judgment、revision/cleaning 和
clarification 分成互斥的最小路径。

Skill 特别保护否定、模态、数字、单位、限制、阴性结果、引用和证据力度。它把
同一请求中的核对译文和投稿改稿独立处理，要求在版本切换时重新绑定源文件，并在
“继续处理”这类缺少用途或动作的请求上先澄清。六个质量闸门覆盖动作、对象/版本、
范围、语义、交付完整性和澄清。外层需要机器结果时，Skill 复用自然交付并提供
`case_id/result/evidence/status/uncertainties` 包装，避免用过程说明替代用户要的正文。

# 好效果

我已在本地完整读取题面、输出契约、三案入口资源和 Skill 包约束，并据此检查了
入口 frontmatter、文本文件类型、包内不含预制案例答案、结果包装字段以及忠实翻译、
局部授权、版本切换和歧义澄清规则。题面列出的具体案例材料未随本地公开资源一同
提供，因此没有声称运行过隐藏案例或编造案例分数。作品公开仓库根地址记录在
`GITHUB_URL.txt`，使用现有的 https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-challenge-7817b701 仓库 URL；没有附加未经核实的 branch、commit
或文件路径。


The repository URL in GITHUB_URL.txt is the exact public root supplied for this challenge. No unverified branch, commit, or repository-relative path is claimed.
