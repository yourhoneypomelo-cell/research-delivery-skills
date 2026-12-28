# 读材料和执行查询

先看任务要求的工作单位。一篇文章、一个版本、一条原始响应、一条引用、一条待导入记录可能需要各自的编号和结果。把每个请求交付的位置记在工作稿中，按需要选用下面的功能。

## 选择材料

运行 `python3 /skills/weekly-skill/scripts/search.py inspect` 查看当前任务、文件和 JSON 数组位置。显示会截短，继续读原件。先在工作目录写 plan.json。只有 question 和非空 sources 必填。暂不写 groups、lookup 和 seeds 可先 run 核对题录与编号。每个来源是一条相对路径，或带参数的对象。相对根是输入目录，禁止绝对路径、链接、上跳和网址。

| 选项 | 解释 |
|---|---|
| file、at、db | 文件名，文件内 JSON Pointer，来源标签。无 at 时取根。db 默认是文件名。引用 case.json 必须指到实际材料。路径里的 ~ 写成 ~0，/ 写成 ~1，数组从 0 起。 |
| as | 默认 records 检索题录。references 显式纳入二手参考文献。edges 读有向边。text 把获准原文接到一条题录。prior 只比对已有清单。status 仅登记响应状态。 |
| map | 从规范字段映射到单条记录的原键名或 / 开头的相对指针。值为 null 关闭该字段。原值缺失标 mapped_missing，检查拼写。只有明确字段归属才映射。 |
| single、keyed | 单条对象不应解包时设 single 为 true。按键存储的记录字典用 keyed 为 true。两者互斥。若字典键本身就是稳定标识，再设 key_as 为 id、doi、pmid 或 pmcid，位置标为 [key]。prior 的键到状态值字典也用此法。 |
| of、field | 仅用于 text。of 取唯一指向单条题录的标识，或先 run 核实再指定 @r 加行号。field 默认 text，只有确实是摘要等独立字段才改。 |

下面只示范形状，按任务选项，勿把多次示意读取重复计数。相同文件的不同数组分别给出 at。单个材料的来源上下文在 sources 的 context、request_loc 和原响应里查，另记实际检索的范围、时间或快照版本。没有给出的时间戳、检索式或许可状态不要自行添加。

```json
{"question":"按实际工作单填写",
 "sources":[
   {"file":"case.json","at":"/materials/docs","db":"文档","map":{"id":"doc_id","title":"/meta/title","year":"/meta/year","abstract":"excerpt"}},
   {"file":"response.json","at":"/response","db":"响应"},
   {"file":"graph.tsv","as":"edges","map":{"from":"citing","to":"cited"}},
   {"file":"collection.json","as":"prior","at":"/library"},
   {"file":"article.pdf","as":"text","of":"原文档编号"}
 ]}
```

- 支持 JSON 对象、数组、常见 Crossref message 或 message.items、Europe PMC resultList.result、嵌套的 response 等结构。若多个响应块并列，分别指到每个真实数组。解包只选首个可识别容器。JSONL 每个非空行单读，CSV、TSV 需唯一表头。逐条检查数据库报告总数与实际留存窗口。异常响应、解析失败、未知结构或丢记录均须核实，不能算“检索零结果”。
- 规范元数据键为 id、doi、pmid、pmcid、title、authors、venue、year、type、version、state、url。检索字段为 title、keywords、abstract、text。另有 references 以及边字段 from、to、relation。原始 ID 有多套时保留对照，优先映射工作单要求的那套。未经确认，不把响应编号、库内编号和全局标识互换。MED 的纯数字 id 可作 PMID，其他裸数字不作此推断。
- 出版方留存页只从本地 citation_* 元标签提取题录，位置为 #meta 加字段和 sources.meta_positions 的行列。普通文字或 PDF 用 text 角色接到已核题录。PDF 按物理页读文本层，文字文件的 #p1 表示该文件文本。独占一行的常见参考文献标题会触发截断，须检查误截、多栏和扫描页。提取失败、标签变形、跨页词或复杂结构需直接核原件。正文命中须区分实证、背景和转述，不以可访问题录推定可访问全文。
- 原 JSON Pointer 之前的 # 用来分隔文件。JSONL 附 L 行，表格附 L 起止行和列名。单条 v 保存解析值，where 指字段位置，alternatives 保存多值，segments 保存检索用原文字段。文献的来源始终是原件，工作索引只作导航。

## 用查询检验意图

先独立写清对象、关系、条件和预期证据。研究范围是实际任务给定的库、窗口与文献类型。把同一概念的原词、异拼、缩写、语言变体放在同一组。把相关但不等义的技术分开，用额外轮次观察结果。不要用过宽的单词替代完整术语。缩写要检查展开形式和歧义。阴性研究仍可能正面回答问题。

在 plan.json 可加入以下字段。示意词均需按题修改。没有 rounds 时，先在各组首词上执行，再用整组词扩展，最后允许必要组缺一组。没有新别称或仅有一组时略过不适用的轮次。组内任一表达命中即可。must 默认为全部概念，其余组只加权。fields 默认 title、keywords、abstract，需查正文时显式加 text。

```json
{"groups":{"object":["对象原词","同义词"],"method":["方法全称","简称"],"outcome":["结果指标"]},
 "must":["object","method"],"years":[2015,2024],"exclude":["editorial"],
 "rounds":[
   {"id":"q1","why":"限定首词和题名，建立精确起点","terms":{"object":["对象原词"],"method":["方法全称"]},"fields":["title"]},
   {"id":"q2","why":"在完整题录中核实别称带来的新增"},
   {"id":"q3","why":"方法可能只在正文或由指标间接表达","all":["object"],"any":["method","outcome"],"min_any":1,"fields":["title","abstract","text"]}
 ]}
```

显式 rounds 覆盖默认轮次。每轮都从顶层设置开始，不继承上一轮。all 默认 must，any 默认空，min_any 默认至少命中 any 中一组，空 any 时为 0。none 指本轮不得出现的概念组。terms 只替换指定组。dbs 可限制为实际 db 名数组。排除词 exclude 与含端点的 years 只标风险，须在筛选时按任务执行，不因字段缺失误删。用 none 前核实它是否会漏掉提及对照或否定的研究。

**每轮都在同一原始记录内判断**，不会跨库拼凑必要概念。匹配处理大小写、常见全半角、空白与连字符，西文词有边界，中文可连续匹配。没有分词、自动词干化或翻译。记录首个较少否定提示的命中位置，若只有疑似否定仍留作复核。每轮 retrieval 存实际命中、span、原文、上下文及风险，nonhits 留未满足的条件。by_source、works、added、cumulative 分别用于核查来源、版本去重后的集合、首次新增和累计数。序号按输入顺序生成，同一设置可复跑。调整来源后重新看编号。

term_clues 从已召回题录的主题词、括号里的候选缩写给出样本和位置。回原文确认词义，再把确有依据的新词放到新一轮 terms。保留早期轮次的字段和词表，检验实际新增、误检、丢失与重复成本。先前真实请求与后来在本地材料上重跑的查询须分开说明。

## 版本、引用和增量

- **身份**。同 DOI、PMID 或 PMCID 才尝试自动归并。清理 DOI 前缀及解析地址，保留原位置。题名、版次、强标识或明显出版阶段矛盾时保留分立项与 collisions。题名规范化仅用于提示，不能单凭同名合并。trust_ids 默认为 false，只有明示所有来源共用同一稳定 ID 体系时才设 true。版本信息不足、标识误载或题名轻微差异仍需人工核定。合并依据在 works 的 links，冲突与状态在 flags、variants 和 records 的 notice_fields。确认主版后再决定是否并列其他版本。
- **精确定位**。lookup 是实际待核标识数组。用原 ID、裸 DOI 或带 doi:、pmid:、pmcid: 前缀的对应标识。以 id: 开头可指原 ID，@r1 表示内部第 1 条。结果逐项见 lookups。遇 ambiguous 和 contradictory_ids 停止自动指认。不要用内部行号冒充来源 ID。
- **留存引用**。seeds 使用相同标识格式。方向以原始 citing → cited 为准，backward 查它引用谁，forward 查现有边中谁引用它，direction 默认 both，depth 默认 1，可设 0 至 8。仅对确认为引用的边使用 edges。反向格式用 map 调换起终点并核清 relation，不能只凭名字推测方向。内嵌 reference 列表也保留边，默认不把参考条目变为论文。如任务允许把该列表也检索，另给同一文件的实际列表 at，设 as 为 references。无独立题录的二手条目带 reference_only。每个种子到每个可达节点记录一条最短路径，全部原边另存 graph.edges。未闭合、冲突、自环和不明关系不扩展，留证据与缺口。记录引用只说明输入里的关系。
- **本地增量**。已有记录或已知标识数组用 prior，登录、写库和远端查新均不执行。delta 逐文献列出旧行、相同键、旧状态和字段差异。matched 表示标识匹配，metadata_difference 表示发现差异，先查版本和日期口径。identity_conflict、title_only_review、unknown 留待核定。absent_in_supplied_list 只表示在可比的所给清单中未找到，仍要核对清单完整性和 ID 命名空间。若任务区分已排队、已导入、已拒绝、需更新，逐条引用原状态和本地规则给出动作与理由。不得把建议写成已发生的导入事件。
