# 样式与原生编辑

任务给的样例、期刊细则和文种优先。选择性修改 `plan.json` 的 `style` 对象。若约束互相冲突，保留原事实，说明分别会影响哪些位置，给出有依据的处理。

## 行内与文后

|参数|作用|
|---|---|
|`inline`|`numeric` 默认 `[1,3–5]`。`super` 是纯文本上标数字。`author` 用 `fix.ID.label`。`tex` 用 TeX 键，`pandoc` 用 Pandoc 键。|
|`left`、`right`、`sep`、`dash`|指定括号、分隔符和范围连接符。如 `"left":"［","right":"］","sep":"，","dash":"–"`。标签内不要使用组间分隔符。单点页码或前缀用 `wrap`。|
|`compress`、`sort`|连续至少 3 项压缩，0 禁用，可设 2。数字制默认按新号升序。作者年、键制默认沿用组内选择顺序，按要求在 `set` 调整。|
|`listing`、`format`|文后序号取 `number`、`dot` 或 `plain`，表示方括号、点号或无号。`keep` 使用原 `entry`，`fields` 给核对清单，`gb-j` 和 `apa-j` 有限支持期刊条目。自定 `display` 优先于模板。|
|`heading`、`gap`|没有内嵌列表时的追加标题，空字符串省略。文本表每条间 1 或 2 个换行，Word 每条一段。已有标题直接在标记稿修改。|
|`word_super`|DOCX 用 `"inline":"numeric","word_super":true` 得到原生上标方括号，`false` 用基线，未设时继承。勿同时套 Unicode 上标。|

**顺序编码。** 默认按最终阅读顺序，首次共引依选择顺序定号。若要求置标点后，将句号和标记的位置一起调整。需要保留断号、分章重起、特殊注序或全书共用编号时，按任务选择分开或统一映射。保留原始不连续编号的校勘任务直接给原号对照表，不套连续重排。

**作者年。** 例如 `"style":{"inline":"author","format":"apa-j"}`，为每个主记录写 `label`，如 `Example, 2022a`，并提供全体 `order`。按要求核作者排序、同姓缩写、同作者同年 a/b 与年份字段联动。括号式和叙述式分开，必要时移动正文中的姓名并用 `wrap` 调整。引语页码属于该次引用，别把引语页码写成整篇论文页码。组内不同文献各有页码时可拆成相邻标记，独立核定左右文字。

**脚注与键制。** 脚注号指向注释，注中引号再指向作品。不要把脚注序号当文献号。Markdown 的 `[^n]` 等先确认是原注标记，再用 `ignore` 保留该锚点，单独处理注内引文。原生脚注、交叉引用用原格式编辑。TeX 建议 `--placement separate`、`"style":{"inline":"tex","format":"fields"}` 与 `"exports":["bib"]`，将清洗库按项目原文件名放回副本。核对 `\citep`、`\citet`、前后注与转义。已有命令转回 `tex` 时沿用原命令和方括号参数。`\nocite`、通配键、宏、注释和编译器管理的列表需单独判断。勿执行不可信构建脚本。

## 读写字段

|标准字段|输入映射示意|
|---|---|
|`key`、`number`|BibTeX 键、RIS ID、JSON id 用作键。`原编号`、`序号`、`refno`、`old_number` 用作旧号。BibTeX `number` 表期号，不能充当旧号。|
|`type`、`author`、`title`、`title_alt`|文种、作者串、题名、译题。RIS TY/AU/TI，EndNote 标记 %0/%A/%T，常见 CNKI RefWorks 标签 RT/A1/T1，CSL 名字数组。|
|`journal`、`year`、`volume`、`issue`、`pages`、`eid`|期刊或会议载体、出版年、卷、期、起止页、文章号。RIS JO/JF、PY、VL、IS、SP/EP；CSL container-title 与 issued 的首年。核纸本年和在线年。|
|`doi`、`url`、`pmid`、`version`|DOI、访问地址、数据库标识、版次。保留原串，模板对 DOI 去常见前缀、转比较键。异常后缀、转义、括号、末尾标点查原件。|
|`entry`、`abstract`|已格式化的单行条目，不含序号；摘要仅供核其实际包含的结论。题名或摘要不等于已读全文。|

输入支持 UTF-8 的 JSON/CSL 数组、JSONL、带标题 CSV/TSV、常见普通 BibTeX 值、RIS、EndNote 标记文本、常见 CNKI 导出变体和一行一条文本。字段别名见 `scripts/catalog.py`。不支持二进制 EndNote 库，BibTeX 字符串宏、拼接、复杂转义及非常规标签要对照原导出。编码问题在副本中按实际编码严格转码，保留行号，不能用替换字符掩盖丢字。

`exports` 交换范围包括键、常见文种、作者、题名、载体、年卷期页、DOI、URL、出版者和摘要。`author` 多人用 `; ` 或 ` and ` 分开，逗号可能在姓名内部。花括号内的机构名视作整体。版本信息在本工具中以 BibTeX 的 `version` 或 RIS 的 `M3` 传递，预印本导出为通用文种加版本，使用前核对接收软件的解释。BibTeX 可带 `eid`、`pmid`、`title_alt` 扩展字段，RIS 无此映射。脚本回读所支持的交换字段，目标软件能否识别、TeX 转义和编译效果需另核。

## 两个有限模板

- `gb-j` 给常见 GB/T 7714—2015 顺序编码期刊骨架“作者. 题名[J]. 刊名, 年, 卷(期): 页. DOI: 标识.”。`names` 由编辑者按语种处理姓、名缩写、作者截断和“等”或“et al.”。电子预发表、专著、章节、会议、学位论文、数据集和网站等核对各自资源类型、出版项、日期、访问路径，按任务手工给 `display`。没有 DOI 不编造。
- `apa-j` 给常见 APA 7 期刊 Markdown 条目，作者、括号年、题名、斜体刊名与卷、期、页或文章号、DOI 链接。需自行核实姓名、年份后缀、句首大写和专名。无期或页时检查实际出版状态。Word 不解析 Markdown 星号，原生斜体、段落缩进及特殊标点需按任务在文档中落实并重新核对。

## DOCX 回填与预览

扫描行号是主文档 XML 中的段序，表格单元段落计入。只在原段内编辑，文末可连续增删普通段。保留段落数、表格结构和非参考表的位置，避免末尾额外换行。修改时尽量继承相邻运行样式，重排过的条目需复查斜体。文本框、域、超链接、控件、修订、自动列表和锚点等复杂位置可能拒写。脚本不刷新 Zotero/EndNote 域，不改脚注部件、页眉、图片内文字。核对原件结构，保留域的任务须用支持该域的原生流程，不得强制拆域。

交付 Office 时在允许的离线环境用已有渲染器导出真实预览。例如当 LibreOffice 可用且原件可信，可为本次运行使用独立工作配置目录。

```sh
mkdir -p /app/work/preview
libreoffice -env:UserInstallation=file:///app/work/lo-profile --headless --convert-to pdf --outdir /app/work/preview /app/output/manuscript.docx
```

打开预览检查首末页、每个改动区、表格、跨页条目、字号与升降位置。最终 Word 若另有编辑，另存版本重新回读，不能沿用旧回执。没有渲染器或转换出错时报告实际核过的结构与未核版面，勿生成替代预览。
