# 本体与知识管理研究跟踪 · 使用说明

这套工具是一个 Claude Code skill（`ontology-research-tracker`）：每次运行会抓取最近一周（首跑 30 天）全球本体 / 知识图谱 / 知识工程 / 企业知识建模方向的论文、开源项目与头部厂商动态，产出一份中文**技术报告**，并维护跨周去重台账（下周只报新增）。

## 技术方案与实现机制

本方案以 Claude Code 的 Skill 机制为核心，构建了一个 `ontology-research-tracker` 研究追踪 skill。该 skill 封装了领域知识（专题分类体系、相关度评分规则、信源与厂商清单、报告模板、不编造等红线约束）和标准化工作流，使 Claude 无需每次重新设计流程，即可按需触发并稳定执行同一套流程。

实现机制上采用「Skill 编排 + 确定性工具 + 多智能体并行 + 持久化状态」：

- **工具层**：确定性采集、去重与台账管理，负责多源抓取、跨周状态和去重记录；
- **编排层**：主智能体根据运行上下文选择时间窗口与运行模式，按 skill 定义的流程串联采集、筛选、精读、研判与成文；
- **并行智能体层**：将候选条目分批派发给多个子智能体并行初筛、打分分类；主智能体专注深读重点论文、追踪厂商与标准动态并做综合研判；
- **质量层**：通过固定报告模板、事实与链接核对、计数一致性校验和自检步骤，抑制幻觉、保证结论可追溯。

借助 Claude Code 提供的工具调用、子智能体编排、上下文管理与异常降级能力，该 skill 实现了按周重复、增量跟踪、可复现且可追溯的研究跟踪闭环。

## 一、怎么跑（最常用）

1. 连上 VPN。
2. 打开终端，进入项目目录并启动 Claude Code：

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
claude
```

3. 在 Claude Code 里输入（不带参数即可）：

```
/ontology-research-tracker
```

也可以直接用自然语言说，例如「跑一下本周的本体研究跟踪」「生成本周研究跟踪报告」，效果相同。

4. 等它跑完（常规周约 10–20 分钟，首跑 30 天约 25–40 分钟），打开 `reports/YYYY-Www.md` 阅读，例如 `reports/2026-W53.md`。

> 提示：如果不是在项目目录里启动的 Claude Code，skill 找不到 `state/`、`reports/`，会先问你确认工作目录——所以最省事就是先 `cd` 到本目录。

## 二、指令速查

| 你想做的事 | 输入 |
|---|---|
| 常规周报（7 天增量 + 回查上期跟踪项） | `/ontology-research-tracker` |
| 强制首跑 / 重看最近 30 天 | `/ontology-research-tracker --first` |
| 自定义窗口天数 | `/ontology-research-tracker --days 14` |
| 只更新厂商与标准动态（不动台账、不覆盖周报） | `/ontology-research-tracker --vendor-only` |
| 只看某个专题 | `/ontology-research-tracker --topic T5` |

专题编号：T1 本体构建/学习/匹配/对齐 · T2 知识表示与语义网 · T3 知识图谱构建/推理/查询 · T4 LLM×知识图谱 · T5 企业知识建模与知识管理 · T6 评测/数据集/工具与标准（也可写中文专题名）。

## 三、跑完之后看哪里

```
reports/2026-W53.md          ← 你要读的研究跟踪报告（每周一份，YYYY-Www 按 ISO 周）
reports/partial/             ← --vendor-only / --topic 的局部输出
data/raw/YYYY-Www.json       ← 本周原始采集条目（全部字段）
data/digest/YYYY-Www.tsv     ← 初筛用的摘要表；batch-*.json 打分；decisions.json 台账决定
state/seen.jsonl             ← 已见条目台账（reported / watch / seen / dropped）
state/last_run.json          ← 上次运行时间与窗口
state/sources.json           ← 各信源采集水位（断点续采用）
```

- 同周重跑是安全的：以 `reports/YYYY-Www.md` 整份重写，已报条目不会丢。
- 「持续跟踪项」（watch）每周最多 5 条，下次运行会各回查 1 次，4 周后自动过期。

## 四、想定制默认行为

在项目目录（和 `reports/` 同级）新建 `tracker.config.json`，只写要改的键即可（不存在则用默认值）：

```json
{
  "mailto": "you@example.com",
  "arxiv": { "max_results": 80 },
  "hackernews": { "min_points": 10 },
  "github": { "min_stars": 5 },
  "vendors_remove": ["Meta"],
  "vendors_add": [
    { "name": "Snowflake", "focus": "语义视图/业务本体",
      "query": "Snowflake semantic view business ontology {month} {year}",
      "url": "https://www.snowflake.com/en/blog/" }
  ]
}
```

完整字段说明、默认检索式与厂商清单（Palantir、OpenAI、Anthropic、Google、Microsoft、Neo4j、Graphwise、Stardog、TopQuadrant、Franz、国内蚂蚁/阿里/华为/百度/腾讯/字节 等）见 `ontology-research-tracker/references/sources.md`。若想临时关掉某个结构化信源：`"openalex": {"enabled": false}`。

## 五、每周自动跑（可选）

- Claude Code 内定时：`/loop 7d /ontology-research-tracker`
- 或系统 crontab（每周一 9:00）：

```
0 9 * * 1 cd "/Users/liyan/liyan-workspace/research-tracker" && claude -p "/ontology-research-tracker" >> logs/tracker.log 2>&1
```

（cron 方式要求当时 VPN 已连；日志目录 `logs/` 需先建好。）

## 六、出问题怎么办

| 现象 | 处理 |
|---|---|
| 输入 `/` 后看不到 `ontology-research-tracker` | 确认 `~/.claude/skills/ontology-research-tracker` 符号链接存在；重开一个 Claude Code 会话 |
| 报告里附录 B 显示某信源失败 | 正常降级：下次运行会自动从断点补采。想立刻补：用与本次相同的窗口参数重跑，如 `python3 ~/.claude/skills/ontology-research-tracker/scripts/collect.py --days 7 --sources arxiv --out data/raw/$(date +%G-W%V).json` 后重新跑 skill |
| 某条厂商动态缺失 | 厂商页面多为前端渲染或防抓取，报告已注明来源；属正常情况 |
| 想重开一个新周期 | 可删除 `state/` 目录后跑 `--first`（会丢失去重历史，慎用） |

更详细的降级策略见 `ontology-research-tracker/references/troubleshooting.md`；报告模板见 `ontology-research-tracker/references/report-template.md`。

## 七、目录结构

```
research-tracker/
├── README.md                     ← 本文件
├── reports/                      ← 周度技术报告
├── data/  state/                 ← 运行产物与台账（已在 .gitignore）
├── docs/superpowers/             ← 设计文档（specs）与实施计划（plans）
└── ontology-research-tracker/    ← skill 源码（= ~/.claude/skills/ontology-research-tracker）
    ├── SKILL.md                  ← 给 Claude 的工作流（你一般不用读）
    ├── scripts/collect.py        ← 采集脚本（arXiv/OpenAlex/OpenAI RSS/HN/GitHub）
    ├── scripts/ledger.py         ← 台账与去重
    ├── references/               ← 信源与厂商清单 / 分类与评分 / 报告模板 / 故障手册
    └── tests/                    ← 45 个单元测试（python3 -m unittest discover -s tests）
```
