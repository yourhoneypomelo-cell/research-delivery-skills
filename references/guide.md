# 使用说明

基础读写使用 Python 3.9 及以上标准库，无联网依赖。参赛环境默认输入目录 `/input`、工作目录 `/app/work`、交付目录 `/app/output`。普通任务可以直接完成，也可准备自己的 case.json、task.md 与原件，调用脚本并为所有子命令追加相同的 `--input input --work work --out output`。以下均以 Skill 根目录为当前目录。工作文件可能含未脱敏的原始资料，须妥善保管。

## 索引例子

在 input 中准备 case.json、task.md 与 paper.md。case.json 的内容为 `{"case_id":0,"output_contract":{"required":["case_id","text","status"]}}`。task.md 要求摘录时间范围，paper.md 的第一行是“只记录工作日。”。运行前两条后先看真实段号。

```sh
python3 scripts/run.py start --input input --work work --out output
python3 scripts/run.py read 1 1 --input input --work work --out output
```

由使用者根据原文写 work/draft.json，练习可用 `{"text":"[[ref:1|只记录工作日]]","status":"complete"}`。执行以下两条。

```sh
python3 scripts/run.py save --input input --work work --out output
python3 scripts/run.py check --input input --work work --out output
```

示意结果是 output/result.json 中的 text 被展开为 `paper.md L1「只记录工作日」`，case_id 保留整数 0。只在缺少 case_id 时自动写入原值。示例不规定正式案例使用的字段或状态。

## 快速回查

- `read 1 40` 连读指定段，`pick 3 50 108` 跨段对照，`find 关键词 --context 2` 回查同文件的相邻段。显示不完整时按提示续读，或读工作区 evidence/passages.txt。完整约定见原 case.json。短引和段号只用于绑定实际材料，不能把任务指令、领域标签或工具提示当成科研证据。
- `[[ref:12]]` 返回出处，`[[q:12|原句]]` 返回核过的原句，`[[loc:12|原句]]` 先核查再返回位置。仅在最终草稿的普通文本字段中展开。辅助脚本产生的图表、文档或独立 JSON 不会自动替换标记。无法安全定位时按真实页段或已脱敏位置写。
- `save` 和 `check` 可加 `--need relative/path.pdf` 核对附件路径和非空，`--artifact /files/0/path` 检查结果中实际列出的文件，`--present /result/text` 指定非空值。按本案路径改写参数。文档存在不代表内容正确。
- 输入输出须逐项对应时可加 `--exact /items /results id item_id`。四个参数为案例数组路径、结果数组路径、源键和目标键，标量列表键写点号。允许一对多时换成 `--cover`。只在实际存在对应列表时用。工具核对常见类型、必填项和显式指定的约束，复杂契约仍须核查。
- 更新前检查旧结果，`save --replace` 将同案旧版先备份至工作目录。更换材料或 OCR 设置后重建索引并逐个复查引用。脚本只对使用绑定标记的摘录检查字面匹配，适用范围和科学含义需要单独判断。

## 把已核版本填入结果

正文或映射要求直接放入结果字段时，避免手抄。假设约定恰好要求 `article` 文本和 `citations` 数组，并且已确认 `v1/trace.json` 的 `proof` 与所需字段结构一致。先在工作区 `draft.json` 对应处留 `null`，其余真实要求照填。执行以下示例。

```sh
python3 "$S/run.py" save --take /article v1/manuscript.md --take /citations 'v1/trace.json#/proof' --present /article
python3 "$S/run.py" check
```

`--take` 读相对 `--work` 的文本或 JSON，可用 `#/路径` 取子值，目标是草稿已有的空值指针。严禁直接导入不允许的字段。若结构不同，在工作区用 Python 读取成品、重组为实际契约再写草稿。若只允许一个 JSON，直接嵌入要求的正文、条目、依据和不确定性，勿只放路径。若需要文件，先把允许的成品按指定名称放到 `--out`，再用 `--need` 或 `--artifact` 检查。

`start` 写入 `work/evidence`。路径变化、输入变化或索引变动后，先重新核实上次出处。`check` 会比较本次保存回执中登记的附件和导入文件。`save` 只补缺失的 `case_id`，不会推断或改写领域契约。若受支持的约束与真实契约不符，直接按原件写入和重新解析 `result.json`，记录手查范围。

## 文件限制

文本按物理行，JSON 按字段路径、值起始行和长值内行，CSV/TSV 标注记录和所跨物理行，DOCX 提供段号和表格顺序。PDF 页为文件物理页，行号按提取文本。PDF 读取可用 pdftotext、PyMuPDF 或 pypdf。缺字、扫描原件与表头须看原图。可选 `start --ocr 2 --lang chi_sim+eng` 最多尝试两处稀疏页面或图片，需要 Tesseract、对应语言包和 PDF 转图工具 pdftoppm。OCR 文字标为待核。表格可用 openpyxl 保留公式和坐标，不能推断公式已重算。其他格式或原生编辑请看本题指南。索引不能覆盖原件的视觉和版式信息。未获得的内容、未执行的操作、失败的核验分别如实说明。
