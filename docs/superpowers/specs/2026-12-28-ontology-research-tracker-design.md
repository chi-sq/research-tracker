# 本体与知识管理研究跟踪 Skill（ontology-research-tracker）设计文档

日期：2026-12-28（v2：报告体例改为技术报告；加入国内厂商默认清单；吸收构建审阅意见）
状态：待批准

## 1. 意图与背景

**给谁用**：一个做本体（ontology）/ 知识工程（knowledge engineering）方向研究的团队。团队当前跟踪学术前沿；后续也要为企业级知识建模方案选型（对团队内部或客户）积累厂商与产品情报。

**要什么**：一个 Claude Code skill。每周调用一次，自动采集并汇总全球「本体 & 知识管理」相关的最新论文、研究成果、开源/标准进展，以及 Palantir、OpenAI 等头部公司的产品与技术动态，输出一份**中文研究跟踪报告——技术报告取向**（不是资讯汇编式的"周报"）。

**"技术报告取向"的含义（用户明确纠正）**：
- 正文以**技术内容**为主体：问题定义、方法/架构机制、实验设置与关键数字、局限与开放问题、与我方研究的关系；专题进展用连贯的技术分析行文，而不是条目罗列。
- 只对少量最重要的论文做深度技术拆解（读 arXiv abs/HTML 全文页），其余作为清单附录。
- 厂商动态同样从技术视角写：产品架构、新增能力的技术含义、文档/release notes 里的细节，而不是公关稿摘要。
- 篇幅 6000–12000 字左右（中文），结构完整、可直接作为团队周度技术研讨材料。

**为什么用 Claude Code harness + 单个 skill**：不引入外部服务/数据库/调度系统；复用 Claude 的 WebSearch/WebFetch 做研判和厂商动态，用一个零依赖脚本做确定性采集。调度（每周定时触发）不在本 skill 内实现，只需在文档里给出一行接入方式（如 `/loop`、cron、系统定时任务调用 `claude -p "/ontology-research-tracker"`）。

**成功的样子**：
- 在项目目录里一次调用，25–40 分钟左右产出一份有技术含量的研究跟踪报告文件。
- 每条内容都有链接，能回溯到原始来源；数据源失败有记录、不中断。
- 第二次及以后运行只纳入「本周新增」，并附「上期跟踪项更新」，不重复上周内容。
- 零配置可用；可改配置但不强制。

## 2. 目标 / 非目标 / 反目标

**目标**
- 覆盖三类内容：学术论文（主体）、开源与标准进展、头部厂商与产品动态。
- 面向研究团队的技术筛选与拆解 + 面向选型的企业知识建模技术评估信号，两者分板块呈现。
- 增量跟踪：已见条目台账（ledger）跨周持久化，去重、只报新增、支持「持续跟踪项」的更新检查。
- 可维护：信源、检索词、关注厂商集中在一个可编辑的配置文件里。

**非目标（本期不做）**
- 不做全文翻译或逐段复述论文；技术拆解基于摘要 + arXiv HTML 全文页（能取到就取，取不到降级到摘要并在文中标注）。
- 不做通用 AI 日报/泛新闻摘要，不收录与本体、知识表示、知识图谱、知识管理、企业语义建模无关的内容。
- 不自动推送（邮件/IM/飞书），不发布 Artifact/网页——只产出本地 Markdown 文件。
- 不需要任何付费 API key；GitHub token 为可选增强。
- 不在 skill 内实现定时调度。
- 不追踪市场行情、投融资八卦（除非直接影响企业知识建模产品能力）。

**反目标（即使能跑也算失败）**
- 报告读起来像"链接合集 + 一句话摘要"，没有方法/实验/对比层面的技术分析。
- 被低质量内容淹没（同义重复、泛 AI 论文、厂商公关稿）。
- 来源不明的条目、编造的链接、摘要、实验数字。
- 每周跑出几乎一样的内容。

## 3. 约束与环境事实（已实测）

- 平台：macOS，Python 3.9 系统自带（仅标准库可用，要求脚本零第三方依赖）；`curl`、`jq`、`node` 可用。
- 用户开启 VPN 后**可直接直连**：arXiv API（`https://export.arxiv.org/api/query`，必须 https 且跟随 301，单次 ~3s）、arXiv abs/HTML 页（WebFetch 可用）、OpenAlex API（`https://api.openalex.org/works`，200，含 `abstract_inverted_index`）、OpenAI News RSS（`https://openai.com/news/rss.xml`，200，历史条目 ~1500 条需按日期过滤）、HN Algolia（`https://hn.algolia.com/api/v1/search_by_date`，200）、GitHub Search API（`https://api.github.com/search/repositories`，200，未认证 10 次/分钟）、ACL Anthology、W3C、Jena（均 200）。
- 不稳定/不可直连：Crossref 超时；Semantic Scholar 429 限流；Google News RSS 000；Palantir 官方博客 403；Reddit 000；Bing News 302。这些不纳入脚本，厂商动态走 WebSearch/WebFetch。
- Claude Code 内置 WebSearch、WebFetch 在 VPN 下可用（已实测抓到 arXiv 列表与 Palantir 12 月动态，含 `palantir.com/docs/foundry/release-notes/2026`、AIPCon 等）。
- 工作目录 `/Users/liyan/liyan-workspace/research-tracker` 是空目录、非 git 仓库；用户级 skills 目录 `~/.claude/skills/`（已有 `a-stock-data` 作为自包含 skill 的参照）。

## 4. 方案选择

用户已选定 **方案 A：脚本采集 + 智能体研判**。被否决的：
- B（纯提示词多路检索）：最省事但 token 贵、每周覆盖不稳定、难做跨周去重。
- C（全程并行子智能体分轨）：并行快但 token 最高、格式易漂移。

方案 A 内的子选择：**论文初筛用 3–4 个并行子智能体分批打分**，主智能体汇总；**重点论文深读、厂商动态和最终写作由主智能体完成**，保持口径统一。

## 5. 设计

### 5.1 文件布局

Skill 包（自包含，安装到用户级，任何目录可用）：
```
~/.claude/skills/ontology-research-tracker/
  SKILL.md                       # 触发描述 + 工作流步骤 + 输出要求
  scripts/collect.py             # 零依赖采集脚本
  scripts/ledger.py              # 台账去重 / 提交 / 持续跟踪列表
  references/sources.md          # 信源、检索式、厂商关注清单、WebSearch 查询模板
  references/taxonomy.md         # 专题分类 + 相关度评分规则 + 精选阈值
  references/report-template.md  # 技术报告模板（章节骨架与每章写作要求）
  references/troubleshooting.md  # 网络/限流/解析失败的处理与降级
```

Skill 运行时的产出一律写到**当前工作目录**（cwd）：
```
reports/YYYY-Www.md              # 研究跟踪报告（技术报告），如 reports/2026-W53.md
reports/partial/YYYY-MM-DD-<mode>.md  # --vendor-only / --topic 的局部输出
data/raw/YYYY-Www.json           # 采集脚本原始输出（全量条目）
data/digest/YYYY-Www.tsv         # 初筛摘要（id, date, source, score, topic, title, abstract 截断）
state/seen.jsonl                 # 台账：每行一个已见条目
state/last_run.json              # 上次运行信息 {run_at, week, window_start, window_end}
state/sources.json               # 每个信源上次成功采集的截止日期（断点续采）
tracker.config.json              # 【可选】用户覆盖配置：额外关键词、增删厂商、阈值；不存在用默认
```

### 5.2 采集脚本 `scripts/collect.py`

- 调用：`python3 scripts/collect.py --days N --out data/raw/YYYY-Www.json [--since YYYY-MM-DD] [--sources a,b]`；`--days` 默认 7，首次运行由 SKILL.md 指定 30。
- **断点续采（解决源失败丢数据）**：每个信源有自己的截止水位 `state/sources.json[src].last_success_end`。上次运行时该源若失败，本次它的窗口起点 = 它自己的水位日期（最多回溯 30 天），其余源正常按全局窗口。采集成功后更新该源水位到本次窗口结束日。`--since` 显式传入时等价于首跑，忽略水位。
- 配置（内嵌默认值，可被 `tracker.config.json` 覆盖）：每个源一个 dict——`enabled`、`queries`、`max_results`、`min_points/min_stars` 等阈值。
- 默认信源与检索式（细节在 `references/sources.md`，脚本首部 `DEFAULT_CONFIG` 同步维护）：
  1. **arXiv**（3 个查询，每个 max 60，`sortBy=submittedDate`，每次请求间隔 ≥3 秒）：
     - 核心：`(cat:cs.AI OR cat:cs.CL OR cat:cs.LG OR cat:cs.DB OR cat:cs.SI OR cat:cs.LO) AND (abs:ontology OR abs:"knowledge graph" OR abs:"knowledge graphs" OR abs:"knowledge engineering" OR abs:"knowledge representation" OR abs:"semantic web" OR abs:"knowledge management" OR abs:"ontology learning" OR abs:"ontology matching" OR abs:"ontology alignment" OR abs:ontological)`
     - LLM×KG：`abs:"knowledge graph" AND (abs:LLM OR abs:"language model" OR abs:agent OR abs:GraphRAG)`
     - 企业/业务本体：`abs:ontology AND (abs:enterprise OR abs:"business process" OR abs:"data governance" OR abs:"semantic layer" OR abs:"digital twin" OR abs:manufacturing)`
     - 用户可在 config 里加查询。
  2. **OpenAlex**（2 个 search 查询，filter `from_publication_date`，sort `publication_date:desc`，per-page 50，带 `mailto` 参数；摘要由 `abstract_inverted_index` 还原）：`ontology learning`、`knowledge graph ontology`。OpenAlex 噪音大（Zenodo、非同行评议），只作 arXiv 的补充发现源，初筛降权。
  3. **OpenAI News RSS**：只取窗口内条目（title/link/pubDate/category）。
  4. **HN Algolia** `search_by_date`：关键词 `ontology`、`knowledge graph`、`graphrag`、`Palantir ontology`、`knowledge engineering`；`tags=story`；`points>=20`（可配置）。
  5. **GitHub Search API**：2–3 个查询，`q` 含主题词（ontology / "knowledge graph" / graphrag / "ontology learning" / "semantic modeling"……）in:name,description,topics，`pushed:>{since}`，`stars:>=10`，sort=stars；另一次 `created:>{since}` 查新建仓库。总查询数 ≤3，每次间隔 ≥2s；有 `GITHUB_TOKEN` 环境变量则带上。
- 统一条目字段（JSON `items[]`）：
  `id`（源前缀+源内唯一键：`arxiv:2612.12345` / `openalex:W...` / `openai:<guid或url哈希>` / `hn:<objectID>` / `github:<full_name>`）、`source`、`kind`（paper / repo / news / forum）、`title`、`url`、`published`（ISO 日期）、`authors`（前 5）、`venue`（期刊/会议或 "arXiv"）、`summary`（摘要/描述，≤1200 字符）、`meta`（评分/星数/分类等源特有字段）。
- 输出 JSON 结构：`{run_at, window:{since, until}, stats:{per_source:{fetched, in_window, effective_since, error?}}, items:[...]}`。
- 容错：每个源独立 try/except，失败的源写入 `stats.per_source.<src>.error` 并继续；单请求超时 20 秒、重试 1 次；全部源失败才非零退出。URL 用 stdlib `urllib` + 显式 UA。
- 不做语义过滤——筛选交给智能体。

### 5.3 台账 `scripts/ledger.py`

- `state/seen.jsonl` 每行：`{id, norm_title, url, first_seen_week, last_seen_week, topic, score, status, watch_until?}`；`status` ∈ `reported`（已写入某周报告）/ `seen`（见过未入选）/ `watch`（持续跟踪）/ `dropped`（噪音）。
- 去重键：`id`（精确）+ `norm_title`（小写、去标点空格的中英文归一化标题）——用于 arXiv 与 OpenAlex 同文合并、跨周重复合并。
- 子命令：
  - `check --week YYYY-Www --raw data/raw/X.json` → 输出「本周应纳入」条目 = 台账中不存在 **或** `first_seen_week == 当前周` 的条目（保证同周重跑时已报条目仍在报告里），并剔除 `first_seen_week < 当前周` 的旧条目；标题近似重复的新条目归并到 canonical id。
  - `commit --week YYYY-Www --decisions decisions.json` → 追加/更新台账（decisions 由主智能体产出：每条 id + topic + score + status + 可选 watch_until）。
  - `watch-list --week YYYY-Www` → 列出 status=watch 且未过期的条目（供「上期跟踪项更新」用）；`expire` 把超过 4 周的 watch 降级为 seen。
- 标题近似去重：归一化后相等或 `difflib.SequenceMatcher` 比值 ≥0.92 视为同一篇。

### 5.4 分类体系与评分（`references/taxonomy.md`）

专题（报告按此分组）：
1. 本体构建 / 学习 / 匹配 / 对齐（ontology learning, matching, alignment, enrichment）
2. 知识表示与语义网（形式化本体、描述逻辑、OWL/SHACL/RDF/SPARQL、神经符号）
3. 知识图谱构建、补全、推理、查询
4. LLM × 知识图谱（KG-grounded RAG / GraphRAG / agent memory / 知识注入）
5. 企业知识建模与知识管理（本体驱动数据建模、语义层、企业知识图谱、知识管理方法、数字孪生语义）
6. 评测、数据集、工具与标准（基准、本体质量评估、标准组织进展）

相关度 0–5：
- 5 = 直接命中团队研究核心（本体/知识工程方法、本体匹配、知识表示形式化、企业本体建模）
- 4 = 强相关（KG 构建与推理、LLM+KG/RAG 方法有实质新意、KG 评测基准）
- 3 = 邻接值得扫一眼（agent memory、一般 RAG、语义层产品对比）
- 2 = 弱相关（泛用 LLM 论文里顺带提到 KG、碰词的文章）
- 0–1 = 噪音（同形异义：ontological argument、非计算机语义的 ontology/philosophy、无关医学/生物个体研究等）→ 不写入报告，只计数
- OpenAlex 来源若为 Zenodo/预印本仓库且无明确方法贡献，评分上限 3。
- 名额：**技术拆解（深读）4–6 篇**（score 5 优先，其次 4，并要求方法上有实质内容）；**专题简述** 6–12 篇（score ≥4，或 3 但有新意）；附录 A 全量列出 score ≥3 的条目。

### 5.5 工作流（SKILL.md 的骨架，按步执行）

1. **准备**：确定 ISO 周编号与窗口。读 `state/last_run.json` 与 `state/sources.json`：无上次运行则首跑 `--days 30`；若上次运行在同一 ISO 周（重跑），窗口起点沿用上周那次运行的 `window_start`，报告整份重新生成（已报条目保留，见 5.3 `check` 规则）；否则常规 7 天。读 `tracker.config.json`（可选）。
2. **采集**：运行 `collect.py` → `data/raw/YYYY-Www.json`；查看 `stats`，把失败源与补采情况记下（写到附录 B）。
3. **去重**：`ledger.py check --week <W> --raw ...` → 本周应纳入条目。若为 0，报告仍按模板输出（可短），但厂商/标准动态和上期跟踪照常。
4. **初筛（并行子智能体）**：把新条目按每批 ~40 条切分，生成 `data/digest/YYYY-Www.tsv`（id、日期、来源、标题、摘要截断 ≤400 字符）。并行派 3–4 个 general-purpose 子智能体，各按 `taxonomy.md` 打分、贴专题标签、写中文一句话结论（≤60 字，点出方法或贡献）；返回紧凑 JSON。主智能体合并，选出技术拆解 4–6 篇 + 专题简述 6–12 篇。
5. **重点论文技术拆解**：对入选深读的每篇，WebFetch arXiv abs 页 + `https://arxiv.org/html/<id>` 全文页（失败则重试一次，再失败降级为仅摘要并在文中标注「基于摘要，未见全文」）。提取并撰写：
   - 研究问题与动机（它要解决本体/KG 里的哪个具体问题，前人方法差在哪）
   - 方法与架构（核心机制、流程步骤、关键设计选择；必要时用极简文字流程表示）
   - 实验设置与关键结果（数据集、基线、指标与**实际数字**——只写抓取到的原文数字）
   - 局限与开放问题
   - 对我方团队的含义（可借鉴的方法点 / 可复现 / 与团队研究的差异）
   专题简述的条目：每条 2–3 句写清「做了什么 + 方法新在哪」。
6. **厂商与标准动态**：按 `references/sources.md` 的厂商清单，每家 1 条 WebSearch 查询（带月份/年份等时间限定词），叠加 OpenAI RSS、HN 命中结果；命中重点条目后 WebFetch 原文（尤其 `palantir.com/docs/foundry/release-notes/2026`、AIPCon、各公司博客/文档）。**从技术视角写**：产品架构与数据模型、新能力的技术含义、API/功能细节、对企业知识建模能力的改变；每条给出：技术要点、为什么和我们的研究/选型有关、来源链接。厂商条目同样走台账去重。常规每家 0–2 条，不凑数。
   - 默认厂商清单见 5.8。
7. **上期跟踪更新**：`ledger.py watch-list --week <W>` → 对每项做 1 次 WebSearch 看是否有新进展（新版本、新论文、已被跟进）；无进展不写或一行带过；运行结束 `ledger.py expire`。
8. **研判与成文**：主智能体综合全部材料写：
   - 「本期核心技术判断」：3–5 条判断，每条用本周 ≥2 个条目的证据支撑（带链接）；
   - 「技术专题进展综述」：按有内容的专题写连贯段落（不是列表），说明本周该方向的方法脉络、共识与分歧；
   - 「企业知识建模选型视角」：技术评估信号（新能力 GA、数据模型/标准动向、生态与集成、厂商合作）；没有就写「本期无明显信号」；
   - 「后续研究方向与验证建议」：2–4 条可执行建议（读哪篇、复现什么、验证哪个厂商能力）。
9. **写报告**：按 `report-template.md` 写入 `reports/YYYY-Www.md`（同周重跑则整份覆盖）。
10. **更新台账**：`ledger.py commit` 写入所有入选与见过条目（reported / seen / watch / dropped），更新 `state/last_run.json`。`watch` 规则：每周最多 5 条，由主智能体挑选（即将 GA 的能力、值得追后续的预印本等），设 `watch_until`=4 周后。
11. **自检**：报告内每条都有 url 且 url 来自本周 raw 或 WebSearch/WebFetch 实际返回结果；不编造标题/日期/摘要/实验数字；附录计数与台账一致；数据源异常如实写入附录 B；报告正文「技术拆解/综述/研判」部分占比应明显大于清单部分。
12. **局部运行（`--vendor-only` / `--topic`）**：不读改 `state/*`、不改台账、不覆盖周报；只做对应步骤并写入 `reports/partial/YYYY-MM-DD-<mode>.md`。

### 5.6 技术报告模板（`references/report-template.md`）

```
# 本体与知识管理研究跟踪报告 · 2026 年第 53 周（12-21 ~ 12-28）
技术报告 · 面向团队本体/知识工程研究 · 兼顾企业知识建模选型

> 本期核心结论（3–5 行）：____
> 本期覆盖：新纳入论文 N 篇（技术拆解 M 篇 / 专题简述 K 篇）、开源项目 J 个、厂商动态 I 条；首跑/常规周；数据源 x/y 可用。

## 一、本期核心技术判断
1. **判断标题**：展开 2–4 句，说明技术依据与影响（证据：[A](url)、[B](url)）

## 二、重点论文技术拆解
### 2.1 <中文要点标题> — <英文原标题>
- **来源 / 日期**：arXiv 2612.xxxxx · 2026-12-24 · [abs](url) · [HTML](url)；机构：…；一作：…
- **专题**：本体匹配 / LLM×KG / …
- **问题与动机**：前人在哪个具体问题上不够……
- **方法与架构**：核心机制、流程、关键设计选择（必要时 1–2 行流程示意）
- **实验与结果**：数据集 …；对比 baseline …；指标 …；关键数字（仅引用原文）
- **局限与开放问题**：…
- **对我方团队的含义**：可借鉴 / 可复现 / 差异点；建议：精读 / 复现 / 存档

（4–6 篇，每篇 300–600 字）

## 三、技术专题进展综述
### 3.1 本体构建 / 学习 / 匹配 / 对齐
连贯段落综述本周多篇工作的脉络、方法差异、共识与分歧（不逐篇复述，引用 [n] / 链接）。
### 3.2 …（只写本周有内容的专题：知识表示与语义网、知识图谱构建与推理、LLM×KG、企业知识建模与知识管理、评测/数据集/工具）

## 四、本期其他值得关注的论文（专题简述）
- **<中文要点标题>**（[arXiv](url)，日期）——做了什么 + 方法新在哪（2–3 句）

## 五、开源项目与标准进展
- **<项目名>** [链接] ★stars：架构/能力做什么、与本体的关系、成熟度评估（实验/生产、维护活跃度）
- 标准/会议：……

## 六、头部厂商技术动态解读
### Palantir
- **<动态标题>**（日期，[来源](url)）：技术要点（数据模型/架构/新能力细节） + 对企业知识建模的含义
### OpenAI / Anthropic / Google / Microsoft / 图与知识建模厂商（Neo4j、Graphwise/Ontotext、Stardog、TopQuadrant 等）
### 国内厂商（蚂蚁、阿里、华为、百度、腾讯、字节）
（只列有相关动态的；无动态的合并一句"本期无相关动态"）

## 七、企业知识建模选型视角
- **信号**：……（依据：[链接]）→ 对选型的含义（建模能力 / 推理与查询 / 数据治理 / 生态集成 / 锁定风险 / 成熟度）

## 八、后续研究方向与验证建议
1. 读/复现 …；2. 验证 …；3. 关注 …

## 九、上期跟踪项更新
- [上次的名字]：新进展 / 仍无更新

## 附录 A：本期条目全量清单（相关度 ≥3）
| 标题 | 专题 | 来源 | 日期 | 相关度 | 链接 |

## 附录 B：数据源覆盖与异常
- arXiv：查询 3，取回 120，窗口内 45 ✅
- OpenAlex：取回 50，窗口内 50 ✅（噪音偏多）
- 失败/补采：…；Palantir 博客直连 403，已用 WebSearch 替代
- 本期台账新增：reported M + seen S + watch W + dropped D；watch 项：…
```

### 5.7 SKILL.md 的触发与边界

- `name: ontology-research-tracker`，`description` 写明触发语：生成/更新本体、知识图谱、知识工程、知识管理、企业知识建模方向的研究跟踪报告；当用户说"跑一下本周的本体研究跟踪""生成本周研究跟踪报告"等时触发；支持参数：`--days N`、`--first`（首跑 30 天）、`--vendor-only`（只做厂商/技术动态解读）、`--topic <专题>`。
- 报告用中文；论文标题保留英文原名并给中文要点标题；专有名词保留英文。
- 红线：没有来源就不写；搜索无果就写「未发现」；实验数字只引用抓取到的原文。
- SKILL.md 控制长度（<500 行），细节放 references/。

### 5.8 默认厂商关注清单（`references/sources.md`）

- 海外平台/模型厂商：Palantir（Foundry Ontology、AIP、release notes）、OpenAI、Anthropic（MCP、Agent Skills、memory）、Google（Knowledge Graph、Gemini Enterprise/Vertex AI）、Microsoft（GraphRAG、Azure AI Search、Fabric、Copilot 语义索引）、Meta、AWS（Neptune、Bedrock Knowledge Bases）、Databricks / Snowflake（语义层、Cortex Analyst）。
- 知识建模/图数据库/语义网厂商：Neo4j、Graphwise（原 Ontotext + Semantic Web Company）、Stardog、TopQuadrant、Franz（AllegroGraph）、Ontotext/GraphDB、Protégé/Stanford、Apache Jena 社区。
- 国内厂商（用户选定加入默认清单）：蚂蚁、阿里、华为、百度、腾讯、字节——每家 1 条查询，聚焦其知识图谱/本体/企业知识建模相关产品与开源（如各自云厂商的知识引擎/图数据库/大模型知识库产品）。
- 标准与会议：W3C（OWL、SHACL、RDF-star、SPARQL 1.2、WebOnt 工作组）、OMG、ISWC / ESWC / K-CAP / FOIS / JIST、Ontology Summit、ACL/EMNLP/NeurIPS 中 KG 相关 workshop。
- 所有清单均可被 `tracker.config.json` 增删。

## 6. 用户已做的决定

- 方案 A（脚本采集 + 智能体研判）。
- 读者：团队本体/知识工程研究；兼顾后续企业级知识建模选型。
- 输出是**研究跟踪报告（技术报告取向）**，不是资讯周报：方法/架构/实验拆解 + 专题技术综述 + 选型技术信号。
- 中文 Markdown；按周存 `reports/YYYY-Www.md`；首跑 30 天、之后只报新增 + 上期跟踪更新。
- 国内厂商：加默认大厂清单（蚂蚁、阿里、华为、百度、腾讯、字节）。

## 7. 已定夺的构建细节（审阅后主智能体拍板）

- **同周重跑**：整周窗口重新生成整份报告，已报条目保留（`first_seen_week == 当前周` 的条目仍旧纳入）。
- **源失败补采**：每源独立水位 `state/sources.json`，下次从断点续采，最多回溯 30 天。
- **局部运行**：不碰 `state/*`、不覆盖周报，输出到 `reports/partial/`。
- **watch 规则**：每周 ≤5 条，主智能体挑选，每项下周 1 次 WebSearch，4 周后自动过期。
- 其余小项（`ledger.py` 是否独立文件、子智能体批大小、请求超时细节、附录列宽）留给构建者决定。
