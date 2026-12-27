# Research delivery Skills · 科研材料与成果交付

五份可独立安装的科研工具。每份的 `SKILL.md` 是入口，`SUBMISSION.md` 说明适用条件。保留对应目录里的 `scripts/` 与 `references/` 即可单独使用。

| 任务 | 帮助完成的工作 | 公开题面 |
|---|---|---|
| [结构化笔记](paper-source-notes/) | 按原文章节和条件记录要点，把关键短引绑定到原文位置，输出 Markdown 和 JSON | [文献总结与结构化笔记](https://play.bohrium.com/challenge/product-arena-06-6d8cf72b) |
| [学术润色](academic-edit-audit/) | 保留可直接使用的原句，逐项改写、逆向核对原稿，并提示数字、引文和限定词变化 | [学术语言润色](https://play.bohrium.com/challenge/product-arena-02-7051d92d) |
| [引文关系](citation-path-review/) | 从种子论文出发，区分有向引用路径、共被引与文献耦合 | [引文追踪与关联文献发现](https://play.bohrium.com/challenge/challenge-60a8202d) |
| [数据图表](source-table-chart/) | 从实际数据列生成可编辑图表，核对字段、误差和导出文件，也可局部修改原图 | [科研数据图表生成与编辑](https://play.bohrium.com/challenge/challenge-1bd90d8a) |
| [定时汇报](audience-timed-talk/) | 以目标听众、时间和指定模板为约束，组织逐页论据、讲稿和问答 | [按听众与时长组织学术汇报](https://play.bohrium.com/challenge/challenge-20870c35) |

## 运行

按需选择一个目录，进入后执行 `python3 scripts/run.py --help`。通用读取和结果核对仅使用 Python 标准库，具体格式与绘制、渲染所需工具详见各自的专题指南。每个目录的 `references/guide.md` 有一份可独立执行的文本小样。

先确认可使用的原件和任务约束，再从实际内容撰写、制图或编辑。辅助脚本支持定位、检查和生成文件，不代替对原文与研究结论的判断。始终在原件以外的目录处理工作副本。受限材料、索引、评测记录和账号信息不应上传到公开仓库。