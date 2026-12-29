# Grant Proposal Evidence Weaver

这是一个由运行时材料驱动的基金申请书写作 Skill。它不携带固定案例答案。使用者将当前案例放在 `/input`，调用 `SKILL.md` 指示的流程，并在 `/app/output` 获得可编辑章节稿和机器可读的来源记录。

## 输入

- `/input/case.json`
- `/input/task.md`
- `case.json` 指向的论文、PDF、表格、组织方工作单和其他材料

## 输出

- `grant_draft.md`，七要素章节正文
- `evidence_map.json`，论断到来源的映射
- `goal_matrix.json`，目标、工作包、里程碑、指标和计划单位矩阵
- `change_log.json`，生成记录、改写理由和人工确认项
- `GITHUB_URL.txt`，本题公开作品 URL
- `result.json`，状态、产物哈希、检查、限制和输入哈希

## 使用边界

只依据案例文件写作。没有申请人前期成果、资源证明或真实资助指南时，必须保留缺口。`organizer_workorder` 只描述本次评测要求，不是现实政策或资助承诺。`result.json` 中的 `complete` 只在结构、来源和计划检查都完成时使用。

## 公开仓库

本题发布在 `https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-challenge-d403dce6`。本地包保持 Harbor 所需的根目录布局，仓库分支内把本题文件放在 `challenge-d403dce6/` 独立目录中。分支和目录会在发布后通过远程树和文件哈希复核。

## 自查

先检查七个章节都包含实质正文，再检查每个数字、引用和关键论断是否有 `E-###` 来源。最后运行 `tools/validate_result.py /app/output` 做结构和哈希检查，并由人工复核科学事实、边界标注和未解决问题。
