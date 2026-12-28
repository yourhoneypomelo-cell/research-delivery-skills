# 结果字段、版本与失败恢复

## 目录与依赖

`run.py` 的所有子命令和 `talk.py build` 都可加 `--input input --work work --out output`，三个目录彼此独立。默认分别为 `/input`、`/app/work`、`/app/output`。保持同案同目录，需要另做独立报告时用新的工作区和输出目录。输入只用普通文件。不要把临时图片、草稿和版本目录混进原始材料。

- Python 3.9+ 标准库完成常规文本、JSON、CSV、DOCX 文字索引、PPTX/POTX 读写、计时、证据绑定和 JSON 交付。PDF 文字使用 Poppler `pdftotext`、PyMuPDF 或 pypdf。`run.py start --ocr 2 --lang chi_sim+eng` 可尝试两处文字稀少页或单图，需要 pdftoppm、Tesseract 及相应语言包。先读实图，OCR 不作为已验证事实。可选 openpyxl 读取工作表，未执行公式。
- 默认 `talk.py build plan.json` 用 PATH 中的 `soffice` 或 `libreoffice` 隔离配置、无界面导出 Impress PDF。`--timeout 85` 为外部渲染进程的默认秒数。PyMuPDF 或 Poppler 的 pdftoppm 可裁 PDF、逐页转 PNG。Pillow 可另做总览。有 `fc-match` 时记录字体映射；声明字体不等于实际字体。Windows 上仅对可信文件可选 `--engine powerpoint`，需 PowerPoint 和 pywin32，只读无窗口打开并导出。
- 不依赖下载、远程模型或外部文件服务。安装和来源见 [SUBMISSION.md](../SUBMISSION.md)。没有相应工具时保留已经产出的部分，列明未做项。

## 一次构建保留什么

|文件或字段|内容与复核方式|
|---|---|
|`talk.pptx`|标题、正文、脚注、表格、图片对象和单独的演讲者备注。按传入版式建立关系，核对母版、主题和版式的内容摘要，回读页序、ID、对象与备注|
|`evidence.json`|`pages` 包括主张、讲述目的、秒数、强度、限制、出处、实际文字、对象 `bindings`、逐个数值 `value_bindings`、问答回指。`anchors` 区分位置、逐字短引和人工读图|
|`speaker.md`|分秒累计的逐页提词、非朗读操作、过渡、备答与来源|
|`review.json`|输入摘要、版本、模板关系、原页到新页、修改前内容、保留与删除页、字体、实际渲染状态、逐页提示。重要取舍由 `strategy`、`why`、`changes` 和 `exclusions` 补足|
|`talk.pdf`、`slide-*.png`|真实导出和逐页预览。总览仅便于筛查布局，最后回原尺寸核对。只看 PPTX XML 不能确认放映正常|
|工作区 `versions/`|每次构建的版本、输入计划和附件。`talk-latest.json` 关联最近一次成功写出的稿件和散列。人工修改附件后先按新版本复核，勿继续套用旧记录|

先读命令返回的 `status`、`timing`、`check`、`gaps` 和 `alerts`。再查看 `review.json`。`pages[n].shapes` 是真实对象，`changes` 含变动对象原文，`speaker_notes` 是备注全文；`render.pages` 中的 `missing_text` 提示文字丢失或提取顺序改变。使用 PyMuPDF 时另有文字边界、字体和相撞线索。两个文本框的空白相交不一定遮字，按预览核实。位图细字、复杂公式、字体替代、图表缓存、组合形状、动画和放映行为仍需独立核实。

## 按工作单生成 result.json

完整阅读 `output_contract`，保留所有字段、嵌套、枚举、文件命名和原始标识。不要把内部计划或整份审计记录直接作为正式答案。手工写 `draft.json` 时可以直接写实际内容，也可以只对需要重复的信息使用以下取值。示例键名完全按实际任务替换。

```json
{
  "presentation":{"$talk":"/files/deck"},
  "schedule":{"$talk":"/timing"},
  "slide_map":{"$pages":{
    "n":{"$page":"/page"},
    "message":{"$page":"/claim"},
    "locations":{"$page":"/sources"},
    "supports":{"$page":"/evidence"},
    "seconds":{"$page":"/seconds"},
    "notes":{"$page":"/speaker_notes"},
    "questions":{"$page":"/qa"}
  }},
  "status":"partial",
  "uncertainty":["示意写法，换成本案真实未核项"]
}
```

- `$talk` 使用工作区 `talk-latest.json` 的 JSON Pointer；`$pages` 按最终顺序循环，`$page` 只在其中取当前页字段。数组和数字保留实际类型。可选 `/files/pdf`、`/files/png` 仅在实际生成后才存在。投影前核对输入版本和 PPTX 指纹。不要填不存在的路径。若契约要求内联全部事实、逐页映射或逐项修改，就把内容放入对应字段，只给文件名不够。
- `[[ref:12|逐字短引]]` 可在草稿字符串内展开成位置和核过的短引。`[[loc:12]]` 仅取位置。使用段号前回查真实索引，严格限制敏感材料引文。`case_id` 缺省时按输入原值补入，不允许改成另一个类型。
- 只允许指定文件时，先在独立工作目录构建，再按要求复制最终所需文件并在交付根保存结果。若不交付辅助文件，仍将被要求的源定位、计时、版本、修改、渲染和未决项投影到实际契约中。不要把工作目录当作可访问的最终链接。

```sh
S=/skills/weekly-skill/scripts
python3 "$S/run.py" save --artifact /presentation --present /slide_map
python3 "$S/run.py" check
```

`--artifact` 指向存放附件相对路径的字段，`--need 文件名` 可重复，`--present` 检查非空。参数按实际字段调整。可选 `--exact /输入列表 /结果列表 id source_id` 按标识比对，允许一对多时用 `--cover`。`save` 核对常见显式约束并原子写入，`check` 重读结果和登记过的附件。工具无法完整理解自然语言或复杂 Schema，最后逐项人工对照原始字段。必要时按真实格式直接写入并回读。

## 有限时间内恢复

1. **尽早留版。** 默认先提交到本地输出目录，再开始导出。时间紧可 `build plan.json --engine skip` 先做原生稿，在 `draft.json` 如实记录未渲染并 save，随后正常 build，更新为最终契约并 `save --replace`。前版保存在工作区，不能把旧版 PDF 混入新稿。
2. **生成失败。** 退出码 2 表示 talk 命令失败，按报错的证据键、页、对象或路径修正。若 `from` 漏页、短引不符或表格归属错，回到实际材料。角色不一致时检查 `layout` 与 `map_ph`。未授权不要删页或把原稿重建成图片。缺必要材料时只交有证据部分并明确影响。
3. **导出失败。** `render.status` 可能为 `not_requested`、`unavailable`、`failed`、`pdf_only` 或 `rendered`。查看 `reason` 和实际存在的文件，检查渲染器、隐藏页、字体及输出名。剩余时间允许时重导出。`review_required` 只说明导出成功仍待复核。无预览时不要宣称渲染合格，不能把文件名当作已完成。
4. **区分三类限制。** 原材料缺图或报告中没有该项，需说明缺什么、核过哪里。信息矛盾或无法辨认时列出冲突与保守结论。程序出错或超时则记录失败步骤、有效产物和未完成内容。按真实枚举写状态，部分完成也要交付可用文件。最后把文件名、秒数合计、问答页码、来源和实际改动再对一遍。
