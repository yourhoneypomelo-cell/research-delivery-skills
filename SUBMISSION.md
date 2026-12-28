# 参考文献与引用同步 · 2.0

入口为 [SKILL.md](SKILL.md)。适用于离线稿件校订、引用点审计、书目去重与转换。核心脚本为本地 Python 源码，材料索引及按契约保存沿用前版，引用编辑与回读独立运行。解包后保留目录结构即可调用，无需安装服务、联网、账户或项目私有文件。脚本按 UTF-8 读写。

## 最小调用示例

以下是虚构的接口演示。假设在 Skill 根目录的 shell 中，已有 Python 3.9+，使用一个新的练习目录。演示在第一句插入一引、删除第二句的冗引，把旧号 8 重新排号，并从图注回指。

```sh
S="$PWD/scripts"
mkdir example && cd example
cat > paper.md <<'EOF'
晨间按整点记录。
晚间记录两次[8,3]。
图注　深色代表晚间[8]。
## 参考文献
[3] 空白表模板
[8] 夜间手记
EOF
cat > refs.json <<'EOF'
[{"entry":"晨间手记","abstract":"晨间均在整点记录。"},{"entry":"夜间手记","abstract":"晚间记录两次，图中深色标出晚间。"}]
EOF
python3 "$S/cite.py" scan paper.md refs.json -j job
cat job/map.txt
cat job/marked.txt
```

`c1` 是旧组引，`c2` 是图注。表中旧号 3 对应 `b1`，8 对应 `b2`。示例核过原稿与手记，再写两份工作文件。

```sh
cat > job/marked.txt <<'EOF'
晨间按整点记录{{+m:r1}}。
晚间记录两次{{c1}}。
图注　深色代表晚间{{c2}}。
## 参考文献
{{refs}}
EOF
cat > job/plan.json <<'EOF'
{
  "merge":[["b2","r2","原表第 8 条与库中第二条原文同名，练习材料只给出这一份夜间手记，次数与图例亦相符"]],
  "set":{"c1":["r2"]},
  "why":{"+m":"晨间手记限定记录时刻","c1":"空白表不能证明实际记录次数，删掉旧号 3"},
  "omit":{"b1":"模板未再引用，保留原件"},
  "proof":[
    ["+m","r1","晨间按整点记录","support",["r1","晨间均在整点记录"],"时间与动作一致"],
    ["c1","r2","晚间记录两次","support",["r2","晚间记录两次"],"只支持晚间次数"],
    ["c2","r2","深色代表晚间","support",["r2","图中深色标出晚间"],"图例与该时段一致"]
  ]
}
EOF
python3 "$S/cite.py" build job -o v1
python3 "$S/cite.py" verify v1
cat v1/manuscript.md
cat v1/audit.txt
```

**示意输出**如下，仅说明接口。

```text
晨间按整点记录[1]。
晚间记录两次[2]。
图注　深色代表晚间[2]。
## 参考文献
[1] 晨间手记
[2] 夜间手记
```

`v1/references.txt` 与稿内列表同步。`trace.json` 的 `references` 中 `r2` 应指回 `c1,c2`，`reverse` 可查 `b1` 的移出理由。把旧标题换成不对应的另一份手记时，需要重新核对身份。即使编号整齐，仍须检查证据是否支持每句。

## 文件与依赖

|任务|资源与使用条件|
|---|---|
|定位材料、核对草稿契约和附件|`scripts/run.py` 调用 `manuscript.py`、`delivery.py`、`paperio.py`。见[索引与保存](references/guide.md)。|
|原稿、库、映射、渲染与回读|`scripts/cite.py` 调用同目录 `catalog.py`、`slots.py`、`blocks.py`、`sync.py`、`styles.py`、`audit.py` 和 `paperio.py`。核心用 Python 3.9+ 标准库。|
|可选 Word 原稿|`wordpatch.py` 需要运行环境预装 lxml 4.9+。改普通段落和表格文字，复杂结构需原生编辑。渲染需实际可用的 Office 渲染器。|
|可选原文索引|PDF 依次尝试预装 Poppler 的 pdftotext、PyMuPDF（fitz）或 pypdf。OCR 需 pdftoppm、Tesseract 和语言包。工作表需 openpyxl。依赖缺少时转用可用阅读器并说明限制。|

[编辑器参数和字段映射](references/editor.md)列出适用格式、模板边界与失败处置。[案例判断与反例](references/decisions.md)说明版本、引用落点和人工核验。模板是常见期刊条目的有限实现，具体规范及原件优先。脚本不访问 DOI 注册库，不能仅据题名、匹配分或文本包含关系认定结论成立。

## 维护与复用

规则变更时，输入别名改 `catalog.FIELDS`，引用识别改 `slots.SCAN`，显示格式改 `styles.py` 并同步 `audit.decode_mark`。复跑示例，交换两句后检查图注随夜间手记重新变为 `[1]`；再用错误短引试验，生成应停止并保留旧目录。工具不定义最终 JSON 的领域字段，任务要求优先。
