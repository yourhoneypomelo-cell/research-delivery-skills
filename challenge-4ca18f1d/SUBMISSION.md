# SUBMISSION.md

## 好任务

本作品面向材料科学中“多孔材料的气体吸附与孔结构表征”这一已声明子领域。输入可以是新建术语表、既有术语表审计或带变更请求的维护任务，输出是可回溯的中英术语、待补证项、来源、证据、变更和运行记录。它不处理没有声明领域、没有离线材料或需要在线检索才能完成的任务。保留证据链值得做，因为术语表的可复用性取决于概念边界和来源定位，而不是关键词数量。

## 好作品

Skill 入口位于 `SKILL.md`，执行器位于 `scripts/build_terms.py`。执行器读取每个 case 的 `input.json`，检查题面引用的 `materials/` 路径，按 `build`、`audit` 或 `maintain` 生成独立的 `outputs/C01`、`outputs/C02` 和 `outputs/C03`。规则是先登记来源，再建立 evidence，再写入 collected term。缺少 literature ID、原文短引或具体定位时，候选项进入 `pending.json`。维护模式保留 `before`、`after` 和变更理由。整个流程强制离线，不下载或访问网络。

## 好效果

本地运行读取了挑战题面和公开数据清单，确认网络未使用，并生成三个 case 的完整七文件输出。公开数据清单只含三个 case 输入和三份公共说明，题面所引用的 `materials/` 目录没有下发。因此本次实际结果为 C01、C02、C03 均 0 条 collected、3 条 pending，并在 `sources.json` 和 `run-log.json` 中逐项记录缺失路径。没有虚构文献标识、引文或评分对照。补齐真实离线材料后，执行器可以继续从 pending 项建立证据，但当前包不能声称已完成学术核验，GitHub 仓库链接已写入 GITHUB_URL.txt，但本地没有核实题目专用的仓库相对路径，因此不声称文件已经发布。
