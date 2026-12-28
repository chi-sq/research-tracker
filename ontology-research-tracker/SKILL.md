---
name: ontology-research-tracker
description: 生成/更新面向本体（ontology）、知识图谱（knowledge graph）、知识工程、知识管理与企业知识建模方向的研究跟踪报告（技术报告取向）；每周汇总全球最新论文、开源与标准进展、头部厂商（Palantir、OpenAI、Anthropic、Google、Microsoft、Neo4j、国内大厂等）产品与技术动态，用真实数据产出中文深度技术报告。当用户说"跑一下本周的本体研究跟踪""生成本周研究跟踪报告""ontology research tracker weekly report"时触发；支持参数 --days N、--first、--vendor-only、--topic <专题>。
---

# 本体与知识管理研究跟踪报告（ontology-research-tracker）

## 定位与读者

- **读者**：做本体 / 知识工程方向研究的团队（当前跟踪学术前沿）；后续也要为企业级知识建模方案选型（对团队内部或客户）积累厂商与产品情报。
- **产出**：一份**中文技术报告取向**的研究跟踪报告（不是资讯汇编式周报）。正文以问题定义、方法/架构、实验数字、技术判断为主体；清单类内容放第四章与附录。
- **分工**：`scripts/collect.py` 确定性采集结构化信源；子智能体并行初筛；Claude 用 WebFetch 精读重点论文、用 WebSearch/WebFetch 追踪厂商动态并写成报告；`scripts/ledger.py` 管跨周台账。

## 输入参数

从用户请求中解析（无参数 = 默认行为）：

| 参数 | 含义 |
|---|---|
| （无） | 常规运行：有上次记录则窗口 7 天；无记录则首跑 30 天 |
| `--first` | 强制首跑：窗口 30 天（忽略上次记录；仍遵守每源水位） |
| `--days N` | 显式指定窗口 N 天 |
| `--vendor-only` | 局部运行：只做厂商/标准动态解读，输出 `reports/partial/<date>-vendor.md`（见第 12 步） |
| `--topic <T1..T6 或中文名>` | 局部运行：只输出该专题的论文拆解/简述，输出 `reports/partial/<date>-topic-<tag>.md` |

## 路径与约定

- 本 skill 目录：`SKILL_DIR=~/.claude/skills/ontology-research-tracker`（是符号链接）。脚本一律用绝对路径调用：`python3 ~/.claude/skills/ontology-research-tracker/scripts/collect.py`、`.../scripts/ledger.py`。
- **所有数据路径相对当前工作目录（cwd）**：`data/raw/`、`data/digest/`、`state/`、`reports/`、`tracker.config.json`。若 cwd 不在项目目录（看不到 `state/` 且用户未指定），先与用户确认工作目录，再继续。
- 周编号：`WEEK=$(date +%G-W%V)`（ISO 周，如 `2026-W53`）；今天：`date +%F`。
- 周报文件：`reports/YYYY-Www.md` → 实际为 `reports/$WEEK.md`。
- 可选配置 `tracker.config.json` 存在则会被脚本自动读取；不存在用默认值。
- 遇到具体异常，先读 `references/troubleshooting.md` 的降级策略。

## 工作流（按顺序执行；除第 4 步子智能体并行外，其余由主智能体完成）

### Step 1 准备

1. `WEEK=$(date +%G-W%V)`、`TODAY=$(date +%F)`。
2. 读 `state/last_run.json`（不存在=首次）：
   - 不存在或用户传 `--first` → `DAYS=30`，collect 用 `--days 30`；
   - 存在且 `week == $WEEK` → **同周重跑**：collect 用 `--since <last_run.window_start>`（重新覆盖整周，台账会保留本周已报条目）；
   - 存在且不同周 → `DAYS=7`，collect 用 `--days 7`；
   - 用户传 `--days N` → 用 `--days N`。
3. 若 `tracker.config.json` 存在可快速看一眼覆盖项；无则不处理。

### Step 2 采集

```bash
python3 ~/.claude/skills/ontology-research-tracker/scripts/collect.py --days 30 --out data/raw/$WEEK.json
# 或同周重跑：--since <window_start>
# 或常规：--days 7
```

- 读取 stdout 的一行 JSON 摘要，记下 `stats.per_source` 中每个源的 `fetched`、`effective_since`、`error`，以及 `window.since` / `window.until`（后面写附录 B 和 `state/last_run.json` 要用）。失败源照实记录，不要重试到卡死（按 `references/troubleshooting.md` 最多重跑一次）。
- 若 `data/raw/$WEEK.json` 已有旧内容且今天是同周重跑，collect 会覆盖它（窗口已含整周，覆盖即可）。

### Step 3 去重

```bash
python3 ~/.claude/skills/ontology-research-tracker/scripts/ledger.py check --week $WEEK --raw data/raw/$WEEK.json --out data/digest/$WEEK.new.json --tsv data/digest/$WEEK.tsv
```

- stdout 打印 `{"week","stats"}`：`new` 是新条目数、`same_week` 是同周重跑保留的已报条目数（台账按 `first_seen_week == 当前周` 判定，所以同周重跑不会丢已报条目）、`excluded_seen` 是历史见过被剔除、`dropped_dup` 是同批重复被合并。
- 后续筛选只看 `data/digest/$WEEK.new.json` 里的 `items` 和 `$WEEK.tsv`。若 `items` 为空：仍继续 Step 6–11，报告照模板写（论文部分写「本期无新增相关论文」，其余照常）。

### Step 4 初筛（并行子智能体）

1. 把 `data/digest/$WEEK.tsv` 按每批 ~40 行切分（写 `data/digest/$WEEK.batch-1.tsv` 等，含表头）。批数 = ceil((行数-1)/40)：常规周（~50 条）2 批，首跑 30 天（~300 条）约 8 批；每轮并行派最多 4 个子智能体，超过 4 批时分轮次进行，务必覆盖全部行。
2. 每条消息里**并行**派 3–4 个 general-purpose 子智能体（Agent 工具），prompt 需包含：
   - 批次文件路径 `data/digest/$WEEK.batch-<n>.tsv`（列：id、published、source、title、summary 截断 400 字）；
   - 读 `~/.claude/skills/ontology-research-tracker/references/taxonomy.md`，按里面的专题（T1–T6）与 0–5 评分规则为每行打分；
   - 输出为一个 JSON 数组写入 `data/digest/$WEEK.batch-<n>.json`，每项 `{"id","topic","score","summary_zh"}`：`topic` ∈ T1..T6，`score` 为整数 0–5，`summary_zh` ≤60 字的中文一句话（点出方法或贡献；噪音条目可写空串）；
   - 不要联网，不要遗漏任何 id；同分不用排序。
3. 主智能体合并所有 batch JSON（确保 id 集合与 TSV 一致），按 `taxonomy.md` 名额规则选出：
   - **技术拆解（深读）4–6 篇**：score 5 优先，其次 4，且方法上有实质内容；
   - **专题简述 6–12 篇**：score ≥4 或 3 且方法有新意；
   - 附录 A 全量：score ≥3。
4. 将所有条目（含 0–2 分）的 topic/score/summary_zh 记下来，Step 10 写 decisions 用。

### Step 5 重点论文技术拆解

对每篇深读论文（4–6 篇）：

1. 用 WebFetch 抓 `https://arxiv.org/abs/<arxiv-id>` 与 `https://arxiv.org/html/<arxiv-id>`（OpenAlex 来源用其落地页/DOI 页）；HTML 失败重试一次，仍失败降级为仅摘要，并在来源行标注「基于摘要，未见全文」。
2. 从抓到的原文提取：研究问题与动机、方法与架构（核心机制/流程/关键设计选择）、实验设置与结果（数据集、基线、指标、**原文里的数字**）、局限与开放问题。
3. 按 `references/report-template.md` 第二章的五字段写每篇 300–600 字：`问题与动机 / 方法与架构 / 实验与结果 / 局限与开放问题 / 对我方团队的含义`。摘要没给的数字写「摘要未给出」，绝不编造。

### Step 6 厂商与标准动态（技术视角）

1. 读 `~/.claude/skills/ontology-research-tracker/references/sources.md` 第二节厂商与标准清单（含 WebSearch 查询模板与重点 WebFetch URL）。若 cwd 存在 `tracker.config.json` 且含厂商覆盖字段：`vendors_remove` 中的厂商跳过；`vendors_add` 中的 `{name, focus, query, url}` 追加待查；`vendors` 非空时整体替换默认清单。
2. 对清单中每一家发 **1 条** WebSearch（把 `{month}`、`{year}` 替换为当前月份与年份，如 `December 2026`）；同时查看 raw 里已有的 `openai_rss`、`hackernews` 条目是否相关。
3. 命中重点结果后 WebFetch 原文（尤其 `palantir.com/docs/foundry/release-notes/<year>`、AIPCon、各厂商官方文档/博客）；403 时按 troubleshooting 改用搜索摘要并注明。
4. 只保留与本体 / 知识表示 / 知识图谱 / 知识管理 / 企业知识建模相关的动态；**从技术视角写**：数据模型/架构/新能力细节 + 为什么和我们的研究或选型有关 + 链接。每家 0–2 条；无动态写「本期无相关动态」。
5. 标准/会议动态（W3C、ISWC/ESWC 等）写入报告第五章。

### Step 7 上期跟踪项更新

```bash
python3 ~/.claude/skills/ontology-research-tracker/scripts/ledger.py watch-list --today $TODAY
```

- 输出 JSON 列表（status=watch 且未过期，来自历史周）。对每一项做 1 次 WebSearch 看是否有新进展（新版本、新论文、已被跟进）；写入报告第九章（新进展 / 仍无更新）。没有跟踪项时写「首次运行，无历史跟踪项」。
- 若本次是局部运行，不需要执行 expire。
- 常规运行在 Step 10 之前执行：
```bash
python3 ~/.claude/skills/ontology-research-tracker/scripts/ledger.py expire --today $TODAY
```

### Step 8 研判与成文

综合本期全部材料（论文 + 开源/标准 + 厂商 + 上期跟踪）写：

- **本期核心结论**（3–5 行）与 **第一章 核心技术判断**（3–5 条，每条用本周 ≥2 个条目的证据并带链接）；
- **第三章 技术专题进展综述**：按本周有 2 篇以上高分论文的专题，各写 150–350 字连贯段落（方法脉络、共识与分歧），不要用列表；
- **第五章 开源项目与标准进展**、**第六章 厂商动态解读**（按 Step 6）；
- **第七章 企业知识建模选型视角**：0–4 条信号 → 对选型维度的含义（建模能力 / 推理与查询 / 数据治理 / 生态集成 / 锁定风险 / 成熟度）；没有写「本期无明显信号」；
- **第八章 后续研究方向与验证建议**：2–4 条可执行建议。

### Step 9 写报告

- 按 `~/.claude/skills/ontology-research-tracker/references/report-template.md` 完整写入 `reports/$WEEK.md`（模板 9 章 + 附录 A/B 齐全，删除写作要求引用块）。同周重跑 = 整份覆盖重写。
- 论文标题保留英文原名并给中文要点标题；专有名词保留英文；中文报告；全文 6000–12000 字，技术分析篇幅明显大于清单。

### Step 10 更新台账与运行状态

1. 构造 `data/digest/$WEEK.decisions.json`：`{"items": [{"id","title","url","topic","score","status","watch_until"?}]}`，覆盖 Step 3 中所有新条目（及同周已报条目）：
   - `topic` 用 T1–T6；`score` 0–5；
   - `status`：`reported`（写入报告正文：深读或简述）/ `seen`（见过未入选，含 3 分未选）/ `watch`（持续跟踪）/ `dropped`（0–2 分噪音或弱相关）；
   - `watch` 每周 ≤5 条（主智能体挑选，如即将 GA 的能力、值得追后续的预印本）；`watch_until` = 今天 + 28 天的 `YYYY-MM-DD`。
2. 执行：
```bash
python3 ~/.claude/skills/ontology-research-tracker/scripts/ledger.py commit --week $WEEK --decisions data/digest/$WEEK.decisions.json
```
   记下 stdout 的 `{"added","updated"}`，核对与报告附录 B 的计数一致。
3. 写 `state/last_run.json`：`{"run_at": "<ISO 时间>", "week": "$WEEK", "window_start": "<本次 collect 窗口起点>", "window_end": "<本次 collect 窗口终点>"}`（用 Step 2 输出里的 `window`）。
4. 重新生成完后可把 decisions 的计数更新进报告附录 B（若与写入时不一致）。

### Step 11 自检（写报告后逐条核对，不通过就修正）

1. 模板的 9 个章节标题 + 附录 A、B 全部存在；第二章每篇深读都有五个固定字段（问题与动机 / 方法与架构 / 实验与结果 / 局限与开放问题 / 对我方团队的含义）。
2. 报告中每个链接 `](http...)` 都真实来自 `data/raw/$WEEK.json` 或本次 WebSearch/WebFetch 的实际返回结果；不存在编造的标题、日期、摘要或实验数字。
3. 附录 B 的计数与 `ledger.py commit` 输出一致；失败源、补采（effective_since 早于全局窗口）与降级说明如实列出。
4. 技术分析篇幅（第一、二、三、六、七、八章）明显大于清单（第四章、附录 A）。
5. 篇幅 `wc -m reports/$WEEK.md` ≥ 6000 字符。
6. `state/seen.jsonl` 无重复 id：`python3 -c "import json;r=[json.loads(l) for l in open('state/seen.jsonl') if l.strip()];assert len(r)==len({x['id'] for x in r})"`。

### Step 12 局部运行（`--vendor-only` / `--topic`）

- 不读改 `state/*`（不写 last_run.json、不 commit、不 expire、不覆盖 `reports/$WEEK.md`）。
- `--vendor-only`：只做 Step 6（可看 raw 中已有的 openai_rss/hackernews，如有）+ 选型视角，写入 `reports/partial/$(date +%F)-vendor.md`。
- `--topic <T>`：从 `data/raw/` 最新一份 raw（或用户指定的）中按关键词+读摘要筛出该专题条目，做拆解/简述，写入 `reports/partial/$(date +%F)-topic-<tag>.md`。

## 红线

- **不编造**：没有来源就不写；搜索无果就写「未发现」；实验数字只引用抓取到的原文；链接必须真实可达的原文地址。
- 只收录与本体、知识表示、知识图谱、知识管理、企业知识建模相关的条目；同形异义（哲学 ontological、无关医学等）一律 dropped。
- 不把清单堆砌当报告；判断要有证据。
- 厂商动态从技术视角写，不写公关稿形容词。

## 调度提示

本 skill 不内置定时。可每周手动调用 `/ontology-research-tracker`，或用 `/loop`、cron 定时执行 `claude -p "/ontology-research-tracker"`（在项目目录下运行）。
