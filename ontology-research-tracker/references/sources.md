# 信源、检索式与厂商关注清单

本文件是 `scripts/collect.py` 默认配置与 SKILL.md 第 6 步（厂商与标准动态）的权威说明。修改默认检索式时，请同步修改 `scripts/collect.py` 中的 `DEFAULT_CONFIG` 与本文件（`tests/test_references.py` 会校验两者一致）。

## 一、结构化信源（由 collect.py 采集）

| 源 | 键名 | 接口 | 说明 / 限制 |
|---|---|---|---|
| arXiv | `arxiv` | `https://export.arxiv.org/api/query`（必须 https，跟随 301） | 3 条查询，每条 `max_results=60`，相邻查询间隔 3s（遵守 arXiv ≤1 req/3s） |
| OpenAlex | `openalex` | `https://api.openalex.org/works` | 2 条 search 查询，per-page 50，带 `mailto`；摘要由 `abstract_inverted_index` 还原；噪音偏多（Zenodo/非同行评议），作补充发现源 |
| OpenAI News RSS | `openai_rss` | `https://openai.com/news/rss.xml` | 历史条目 ~1500 条，脚本按窗口日期过滤 |
| Hacker News | `hackernews` | `https://hn.algolia.com/api/v1/search_by_date` | `tags=story`，`points >= 20` |
| GitHub Search | `github` | `https://api.github.com/search/repositories` | 3 条查询，`sort=stars`，`stars >= 10`；未认证 10 次/分钟，查询间间隔 2s；设置环境变量 `GITHUB_TOKEN` 可提高配额 |

不在采集范围内、也不要尝试用脚本直连：Semantic Scholar（429 限流）、Crossref（超时）、Google News RSS（不可达）、Reddit（不可达）、Palantir 官方博客（直连 403）、Bing News（302）。厂商动态一律走 WebSearch / WebFetch。

### arXiv 默认查询（与 DEFAULT_CONFIG 完全一致，逐行照抄）

1. 核心：
```
(cat:cs.AI OR cat:cs.CL OR cat:cs.LG OR cat:cs.DB OR cat:cs.SI OR cat:cs.LO) AND (abs:ontology OR abs:"knowledge graph" OR abs:"knowledge graphs" OR abs:"knowledge engineering" OR abs:"knowledge representation" OR abs:"semantic web" OR abs:"knowledge management" OR abs:"ontology learning" OR abs:"ontology matching" OR abs:"ontology alignment" OR abs:ontological)
```
2. LLM×KG：
```
abs:"knowledge graph" AND (abs:LLM OR abs:"language model" OR abs:agent OR abs:GraphRAG)
```
3. 企业/业务本体：
```
abs:ontology AND (abs:enterprise OR abs:"business process" OR abs:"data governance" OR abs:"semantic layer" OR abs:"digital twin" OR abs:manufacturing)
```

### OpenAlex 默认查询

- `ontology learning`
- `knowledge graph ontology`

### Hacker News 默认查询

- `ontology`
- `knowledge graph`
- `graphrag`
- `Palantir ontology`
- `knowledge engineering`

### GitHub 默认查询模板（`{since}`、`{min_stars}` 由脚本填充）

- `ontology in:name,description,topics stars:>={min_stars} pushed:>{since}`
- `knowledge graph in:name,description,topics stars:>={min_stars} created:>{since}`
- `graphrag OR "knowledge graph" in:name,description,topics stars:>={min_stars} pushed:>{since}`

## 二、厂商与机构关注清单（由 WebSearch / WebFetch 追踪）

第 6 步对清单中每一家发 **1 条** WebSearch 查询（把 `{month}`、`{year}` 替换为报告期所在月份与年份，如 `December 2026`），命中重点结果再 WebFetch 原文。只写与本体 / 知识表示 / 知识图谱 / 知识管理 / 企业知识建模相关的动态；无动态写「本期无相关动态」，不凑数。常规每家 0–2 条。

### 海外平台与模型厂商

| 厂商 | 关注点 | WebSearch 查询模板 | 重点 WebFetch |
|---|---|---|---|
| Palantir | Foundry Ontology、AIP、Object/Action Types、Agent SDK、AIP Evals、决策模型 | `Palantir Foundry Ontology release notes {month} {year}` | `https://www.palantir.com/docs/foundry/release-notes/{year}`、`https://www.palantir.com/docs/foundry/announcements`、`https://www.palantir.com/docs/foundry/ontology/` |
| OpenAI | 企业知识检索、memory/connectors、AgentKit、企业数据平台 | `OpenAI enterprise knowledge retrieval memory {month} {year}` | `https://openai.com/news/rss.xml`（已在 raw 中）、`https://platform.openai.com/docs` |
| Anthropic | Model Context Protocol（MCP）、Agent Skills、Claude memory/projects、上下文管理 | `Anthropic MCP Model Context Protocol Claude memory {month} {year}` | `https://www.anthropic.com/news`、`https://modelcontextprotocol.io` |
| Google | Knowledge Graph、Gemini Enterprise、Vertex AI Search / RAG Engine、Agent Builder | `Google Knowledge Graph Gemini Enterprise Vertex AI knowledge {month} {year}` | `https://blog.google/technology/ai/`、`https://cloud.google.com/blog/products/ai-machine-learning` |
| Microsoft | GraphRAG（Microsoft Research）、Azure AI Search、Microsoft Fabric、Copilot 语义索引、NL2SQL 语义模型 | `Microsoft GraphRAG Fabric semantic model Azure AI Search {month} {year}` | `https://www.microsoft.com/en-us/research/project/graphrag/`、`https://learn.microsoft.com/en-us/fabric/` |
| Meta | Llama 生态、知识检索与 agent memory 研究 | `Meta Llama knowledge graph retrieval agent memory {month} {year}` | `https://ai.meta.com/blog/` |
| AWS | Amazon Neptune（含 Neptune Analytics / GraphRAG）、Bedrock Knowledge Bases | `AWS Neptune graph knowledge Bedrock Knowledge Bases {month} {year}` | `https://aws.amazon.com/blogs/database/`、`https://aws.amazon.com/bedrock/knowledge-bases/` |
| Databricks / Snowflake | 语义层（semantic views / semantic model）、Cortex Analyst、Genie、Unity Catalog 指标与元数据 | `Databricks semantic layer OR Snowflake semantic view Cortex {month} {year}` | `https://www.databricks.com/blog`、`https://www.snowflake.com/en/blog/` |

### 知识建模 / 图数据库 / 语义网厂商与组织

| 厂商 | 关注点 | WebSearch 查询模板 |
|---|---|---|
| Neo4j | neo4j-graphrag、GraphRAG、Cypher、知识图谱建模、Aura | `Neo4j GraphRAG knowledge graph {month} {year}` |
| Graphwise（原 Ontotext + Semantic Web Company） | GraphDB、PoolParty、语义层、知识图谱平台 | `Graphwise Ontotext PoolParty GraphDB {month} {year}` |
| Stardog | Knowledge Graph Platform、Voicebox、推理与虚拟图 | `Stardog knowledge graph voicebox release {month} {year}` |
| TopQuadrant | TopBraid EDG、SHACL 合规与数据治理 | `TopQuadrant TopBraid EDG ontology governance {month} {year}` |
| Franz（AllegroGraph） | 神经符号 AI、向量+图混合 | `Franz AllegroGraph neuro-symbolic knowledge graph {month} {year}` |
| GraphDB / Protégé / Apache Jena 社区 | OWL 建模工具、Jena 新版本、推理器（HermiT/ELK） | `Protege ontology editor release OR Apache Jena release {month} {year}` |

### 国内厂商（用户选定的默认清单：每家 1 条查询）

| 厂商 | 关注点 | WebSearch 查询模板 |
|---|---|---|
| 蚂蚁 | 知识图谱、百灵大模型、蚂蚁数科知识/数据建模产品 | `蚂蚁 知识图谱 本体 知识库 {month} {year}` |
| 阿里 | 通义千问、阿里云百炼知识库/RAG、AnalyticDB 图引擎（GDB） | `阿里云 知识图谱 图数据库 百炼 知识库 {month} {year}` |
| 华为 | 华为云知识计算、盘古大模型、GES 图引擎 | `华为云 知识计算 图引擎 GES 知识图谱 {month} {year}` |
| 百度 | 文心大模型、千帆平台知识库、知识图谱 | `百度 知识图谱 千帆 知识库 文心 {month} {year}` |
| 腾讯 | 混元大模型、腾讯云知识引擎、图数据库 | `腾讯云 知识引擎 知识图谱 混元 {month} {year}` |
| 字节 | 豆包大模型、火山引擎知识库、方舟 | `字节 火山引擎 知识库 知识图谱 豆包 {month} {year}` |

### 标准与会议

| 对象 | 关注点 | WebSearch 查询模板 |
|---|---|---|
| W3C | OWL、SHACL、RDF-star / RDF 1.2、SPARQL 1.2、WebOnt 工作组、Knowledge Graph 标准 | `W3C ontology SHACL SPARQL RDF-star working group {month} {year}` |
| OMG | Ontology Definition Metamodel、语义标准化 | `OMG ontology standard {month} {year}` |
| 会议/征稿/最佳论文 | ISWC、ESWC、K-CAP、FOIS、JIST、Ontology Summit、ACL/EMNLP/NeurIPS KG workshop | `ISWC OR ESWC OR "K-CAP" knowledge graph ontology {year} call for papers OR best paper` |

## 三、可选配置 `tracker.config.json`

放在工作目录（cwd）下，缺省即用 `DEFAULT_CONFIG`。只写要覆盖的键，按源浅合并。厂商清单同样可在此覆盖（SKILL.md 第 6 步先读本文件第二节，再应用这里的覆盖）：`vendors_remove` 为要跳过的厂商名列表；`vendors_add` 为追加条目（`{"name","focus","query","url"}`，查询带 `{month} {year}` 占位符）；`vendors` 非空时整体替换默认厂商清单。示例（放宽阈值、加一条 arXiv 查询、关掉 OpenAlex、移除 Meta 并追加一家厂商）：

```json
{
  "mailto": "you@example.com",
  "arxiv": {
    "max_results": 80,
    "queries": [
      "(cat:cs.AI OR cat:cs.CL OR cat:cs.DB) AND (abs:ontology OR abs:\"knowledge graph\")",
      "abs:\"ontology matching\" OR abs:\"entity alignment\""
    ]
  },
  "openalex": { "enabled": false },
  "hackernews": { "min_points": 10 },
  "github": { "min_stars": 5 },
  "vendors_remove": ["Meta"],
  "vendors_add": [
    {"name": "Snowflake", "focus": "语义视图 / 业务本体", "query": "Snowflake semantic view business ontology {month} {year}", "url": "https://www.snowflake.com/en/blog/"}
  ]
}
```

公开邮箱（可选，用于 OpenAlex 礼貌池）：覆盖顶层键 `"mailto": "you@example.com"`。

厂商增删改优先用上述 `tracker.config.json` 覆盖（不改动 skill 安装目录）；也可直接修改本文件第二节表格，保持查询带 `{month} {year}` 占位符。
