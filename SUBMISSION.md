# 按听众与时长组织学术汇报

**版本 3.0 · 入口 [SKILL.md](SKILL.md)**

适合从已有论文、研究记录、原图、真实模板及可选起始稿，交付可以继续编辑和上台讲解的限时汇报。工作对象是听众的判断、结论和依据、口播时间、原生文件及交付记录。科研结论取自实际授权材料。选择证据、确定结论强度和判断现场可读性需要调用者参与。

## 调用

将整个目录置于 Agent 的 Skill 目录，保留相对路径。读取入口和本次工作单。可用这样的请求触发本 Skill。

> 请从给定研究材料为指定听众准备限时汇报，沿用所附母版和原稿。逐页说明依据、取舍、可讲内容与预期追问，交付可编辑文件、来源映射和真实导出。

从交接记录到一页演示的[完整示例](references/example.md)包含输入、调用命令、成稿预期和结果结构示意。正式任务使用其实际材料和契约。简明流程如下，命令以默认目录为例。

```sh
S=/skills/weekly-skill/scripts
cd /app/work
python3 "$S/run.py" start
cat evidence/decks.txt evidence/pdf-pages.txt
# 依据原始材料与工作单编写 plan.json
python3 "$S/talk.py" build plan.json
# 核对导出与来源，按原始字段编写 draft.json
python3 "$S/run.py" save
python3 "$S/run.py" check
```

普通工作区可为 start、build、save 和 check 追加相同的 `--input input --work work --out output`。输入放 `case.json`、`task.md`、实际材料以及模板或起始演示。输出包括 PPTX、逐页证据 JSON、讲稿 Markdown、复核 JSON、PDF 与 PNG，以及按工作单写入的 `result.json`。文件名和交付子集服从用户约定。

## 可复用的做法

|问题|做法|复核位置|
|---|---|---|
|面对不同听众，哪些放上台|先写听众要作的判断和质疑，再决定证据顺序、限制和转场，次要比较留到追问|[讲述方法](references/story.md)及每页 `why`、`qa`、`uncertainty`|
|相邻列指向不同统计量|为关键量绑定表头、行名、列名及源位置，正文、表格和回答复用同一原值|[计划接口](references/plan.md)及 `anchors`、`value_bindings`、`bindings`|
|页数正确但时间失配|按固定页、口播量和停顿分配净秒数，同时报告估读偏差、容量和累计时间|`timing`、`speaker.md`、实际备注|
|套用模板时丢失原件|按真实母版关系编排或在起始稿上按 ID 修改；保留原生表格、可编辑文字和备注，回读实际包|[原稿编辑](references/edit.md)、母版/版式摘要及原页对象前后记录|
|导出的字、图或结论发生变化|从实际演示导出，分开记录可打开性、文字和位置线索、科学复核及仍待确认项|[交付与恢复](references/delivery.md)、预览及 `review.json`|

## 依赖、来源与安装

本目录的 Python 脚本与文档随作品提供。运行时使用本地原件，模板、字体和科研素材由用户或执行环境按其许可提供。以 Python 3.9+ 执行脚本，无须安装本项目。核心 PPTX、表格、备注和证据绑定使用标准库。下列为可按输入及环境选择的工具，推荐版本用于复现，不要求在线安装。

|来源与参考版本|用途与本地配置|
|---|---|
|Python 3.11，标准库|`run.py`、`manuscript.py`、`paperio.py`、`delivery.py` 管理原文和结果。`talk.py`、`story.py`、`values.py` 处理主张和时间。`package.py`、`shapes.py`、`compose.py` 处理包关系和页面。`proof.py` 处理裁图、导出和回读|
|LibreOffice Impress 7.4+|默认导出。安装本地办公套件及 Impress 组件，令 `soffice` 或 `libreoffice` 位于 PATH。使用独立临时配置|
|Poppler 22+ 或 PyMuPDF 1.23+|PDF 读取、裁图和预览。前者将 `pdftotext`、`pdftoppm`、可选 `pdffonts` 放入 PATH，后者用 Python 的 fitz 模块。pypdf 3+ 只备用于文字提取|
|Pillow 10+、openpyxl 3.1+、Tesseract 5、Fontconfig 2|分别用于可选总览、工作表、OCR 和 `fc-match` 字体线索。OCR 另需相应语言数据|
|Windows PowerPoint 16 和 pywin32 306+|可信本地文件可选 `--engine powerpoint`。默认路径不需要 Windows|
|python-pptx 1.0.2|仅用于示例里创建空模板，处理用户现有模板无需此包|

依赖来自上述项目或操作系统现有软件包，未捆绑第三方程序。需要补装 Python 可选项且环境允许时，从本地预置包目录执行例如 `python3 -m pip install --no-index --find-links /本地轮子目录 PyMuPDF Pillow`。离线环境不下载。已有 Poppler 即可在无第三方 Python 包时处理 PDF 及渲染后的逐页 PNG。

## 完成标准和适用边界

核对问题、方法、主要结果与限制能否连成面向听众的讲述。每一个事实、图表、数字、备答和必要限定应能回到实际材料。确认讲稿与主张一致，时长核算与真实试讲区分，页数和主备页口径正确，编辑要求与导出预览都已核查。缺材料、尚难判断、执行失败分别说明。

支持常规过渡格式 PPTX/POTX。复杂图表联动、宏、受保护文件、任意公式重建、动画重编及科研绘图不在通用自动处理范围。讲者可调整图片位置与大小，图片内部字符仍为像素。脚本能验证结构和部分字面关系，不能证明读图正确、因果成立或跨平台播放无差异。

维护时保留输入版本，先用自拟调用核对行列归属、页序、模板关系、备注和实际导出。比较不同方案时固定材料、目标、时长、原稿与软件条件，分别记录可追溯事实、需重写的页、口播超时与导出返工，区分客观记录与主观判断。示例不代表正式任务结果。
