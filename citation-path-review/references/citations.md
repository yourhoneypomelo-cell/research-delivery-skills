# 引文追踪与关联文献发现

先核对任务、种子标识、检索范围、允许的资料、导入轮次和原始交付字段。只分析本轮允许的本地快照。用材料里的题名、作者、年份、版本和标识确认种子。匹配无把握时保留候选身份并说明缺口。优先查证保留图的方向定义及其边证据，再决定是否纳入原始响应中的额外边。

## 最小调用

以下是自造示例。把这个对象存入工作目录的 `toy.json`，字母只是局部 ID。

```json
{"nodes":[{"id":"S","references":["R"]},{"id":"R","references":["K"]},
          {"id":"C","references":["S","P"]},{"id":"P","references":["R"]}]}
```

```sh
python3 /skills/weekly-skill/scripts/citations.py toy.json --seed S -o /app/work/trace.json
```

示意输出节选为 `backward` 中的 `{"node":"K","depth":2,"path":["S","R","K"],"edges":["e5","e4"]}`。前向一跳是 C。P 与 S 同被 C 引用，又都引用 R。这两条关联均不能写成 S 与 P 直接引用。

## 把命令换成现场输入

脚本版本 `citation-review/1`，仅需 Python 3.9+ 标准库。可同时给多个 UTF-8 JSON 或 JSONL 文件。下面的文件名和变量是占位，运行前换成实际路径和种子。

```sh
python3 /skills/weekly-skill/scripts/citations.py "$graph" "$records" "$crossref" "$epmc" \
  --edges-from "$graph" --seed "$seed" --depth 2 -o /app/work/trace-1.json
```

- 若仅允许保留图供边，用 `--edges-from` 指定已列为位置参数的图文件，可重复。其余文件仅补节点记录。默认从全部传入文件取边。`--seed` 可重复，用局部 ID、完整 DOI、`PMID:123` 或 `PMC123`。裸数字按局部 ID 处理。
- 可读 `nodes/records/documents/papers` 列表、Crossref 的 `message` 或 `message.items` 和 Europe PMC 的 `resultList.result`。同一记录的 `id/doc_id/paper_id`、`doi/DOI`、`pmid/PMID`、`pmcid`、`aliases` 建立对照。Europe PMC 的 `source=MED` 配合 `id` 识别 PMID。不同表若复用了局部编号，映射时先加来源前缀。
- `A.reference`、`A.references`、`A.referenceList.reference` 列举 A 引用的文献。`A.cited_by`、`A.citationList.citation` 列举引用 A 的文献。数组项可为标识或记录。无明确父文献的响应、含义不明的 `citations`、只有计数或非结构化文本的条目不可自动建边。
- 图用 `edges/links`。推荐 `{"citing":"A","cited":"B","evidence":"原文件#/路径","context":"原文有则保留"}`，方向恒为 A 引用 B。`source/target`、`from/to` 需明确 `relation` 为 `cites` 或 `cited_by` 等。仅在所有未标方向的边遵循同一明确约定时，才可附 `--direction citing-to-cited --direction-evidence '文件及具体条款'`，反向约定用 `cited-to-citing`。先抽查一条已知边。方向冲突、未知关系、明确不保留的边进入 `issues`。
- 其他结构先在工作目录映射成示例格式，给每条记录和边保留原文件与字段定位。不要把原始响应中的列表顺序、检索命中、相似主题、年份或引用次数转换成引用关系。

## 复核与交付

1. 查 `inputs` 的文件、SHA-256 和取边范围，逐项处理 `issues`。`nodes` 给出别名、逐来源元数据、`signals` 和缺项。规范标识按 DOI、PMID、PMCID、局部 ID 顺序选取。冲突别名停用，传递冲突组隔离，同题名只提示复核。对照作者、年份、版本关系、卷页和出版方证据再决定归并。保留版本各自标识、边和判断依据。撤稿、更正或权限状态以原材料明确记录为准。
2. 每个 `seeds` 项分别列出 `backward` 后向和 `forward` 前向。广度优先搜索按层、同一父节点下按规范 ID 依次遍历，去环，每方向每目标保留一条最短路径。`path` 按遍历顺序列节点，`edges` 回查总边表中的施引者、被引者和全部 `evidence[].at` 文件定位。前向遍历时实际引用箭头与路径顺序相反。边号只在本轮有效。
3. `related` 按无直接引用优先、见证数之和降序、ID 升序排列。`co_cited` 是共同施引者，`coupled` 是共同参考文献。每项 `via` 和两条边可回指。该顺序用于复核。围绕问题逐篇写出纳入、待核或排除理由，用原材料证明方法、数据或任务关联。仅有边的 `endpoint_only` 节点先核身份。没有引用语境时不得断言采用、改进或反驳。
4. 默认每方向两层，可用 `--depth N` 或 `--limit N` 限定每种子每方向候选数，后者默认不限。关联仅查两边见证，独立于遍历限制。`stop` 与 `beyond_depth/over_limit` 记录本地图耗尽、深度或数量截断及未展开节点。保留未查分支和原因。无本地边不能推出全球无引用。
5. 增量轮用当轮完整允许快照重跑，加 `--previous /app/work/trace-1.json -o /app/work/trace-2.json`。旧报告只用于比较，脚本不自动加入旧数据。`delta` 通过共有别名对照新增、本轮缺席、标识和元数据变化、证据位置变化及待核拆并。边对按施引者、被引者排列。本轮缺席须核对输入范围和失败记录。组织方已有状态需先按相同口径映射，单独记录实际导入、排除、查询及迭代原因。

输出是中间证据。逐种子核查 `status`，区分 `traced`、`no_local_edges` 和 `unresolved`。总状态 `review` 提示待核，`empty` 表示已定位的种子均无可用边，`failed` 表示无可读输入。坏文件、权限、接口异常或字段不支持时检查 `issues` 并保留已验证部分。按原任务的字段与格式交付候选、筛选依据、边与路径、来源定位、状态、限制及变化记录。脚本无法核验未提供的全文、实时覆盖、最新发表或全局新颖性。
