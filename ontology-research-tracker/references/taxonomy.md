# 专题分类与相关度评分规则

初筛子智能体（SKILL.md 第 4 步）和主智能体都用本文件打分、贴标签、筛选。

## 一、专题标签（每个条目只选一个主标签）

| 标签 | 专题 | 英文关键词 | 判定示例 |
|---|---|---|---|
| **T1** | 本体构建 / 学习 / 匹配 / 对齐 | ontology learning, ontology matching, alignment, mapping, enrichment, population, modularization, evolution, repair | 从文本/表格学习 OWL 公理；本体/概念对齐到大模型本体；本体演化与修复 |
| **T2** | 知识表示与语义网 | knowledge representation, description logic, OWL, SHACL, RDF, SPARQL, formal ontology, foundational ontology, neuro-symbolic, reasoning | 描述逻辑可满足性/查询蕴含；SHACL 约束验证；BFO/DOLCE 应用；神经符号推理 |
| **T3** | 知识图谱构建 / 推理 / 查询 | knowledge graph construction, extraction, completion, link prediction, KGQA, embedding, graph reasoning | 从非结构化文本抽 KG；KG 补全；KGQA；图上的逻辑查询 |
| **T4** | LLM × 知识图谱 | KG-grounded RAG, GraphRAG, KG-augmented LLM, agent memory, knowledge injection, LLM+KG, retrieval-augmented generation | GraphRAG 变体；用 KG 约束 LLM 输出；agent 长期记忆的符号结构；LLM 辅助本体构建若重点在 LLM 方法也可归 T4 |
| **T5** | 企业知识建模与知识管理 | enterprise knowledge graph, ontology-driven data modeling, semantic layer, data governance, knowledge management, enterprise ontology, digital twin semantics, business process ontology | 业务本体、企业知识图谱落地、语义层/指标语义、知识管理方法论、数字孪生本体 |
| **T6** | 评测 / 数据集 / 工具与标准 | benchmark, dataset, evaluation, ontology quality, tool, standard, survey | 新的本体匹配/对齐/GraphRAG 基准；工具系统论文（Protégé/Neo4j 类）；标准进展；综述 |

归属规则：
- 一篇论文同时涉及本体构建与 LLM 时，看主要贡献：方法在本体侧 → T1；方法在 LLM/RAG 侧 → T4。
- 纯粹的工程系统/工具论文归 T6。
- 综述论文归 T6，并在 `summary_zh` 中注明「综述」。
- 空白判定：同一篇论文同时出现 arXiv 与 OpenAlex 版本时，以 arXiv 版本为准（台账已按归一化标题近似去重，阈值 **0.92**，见 `scripts/ledger.py` 的 `is_dup_title`）。

## 二、相关度评分 0–5

| 分数 | 含义 | 例子 |
|---|---|---|
| **5** | 直接命中团队研究核心：本体/知识工程方法、本体匹配/对齐、知识表示形式化、企业本体建模 | 新的本体匹配方法；OWL/描述逻辑推理；企业本体建模框架 |
| **4** | 强相关：KG 构建与推理、LLM+KG/RAG 有实质方法新意、KG 评测基准 | GraphRAG 新架构；KG 补全模型；新对齐基准 |
| **3** | 邻接值得扫一眼：agent memory、一般 RAG、语义层产品对比/评测 | 通用 RAG 系统带一点结构化知识；agent 记忆综述 |
| **2** | 弱相关：泛用 LLM 论文里顺带提到 KG、碰词的文章 | 只在 related work 提了一句 knowledge graph |
| **0–1** | 噪音：同形异义或无关领域 | "ontological argument"（哲学）、非计算机语义的 ontology/philosophy、与知识建模无关的医学/生物个体研究、纯应用医学论文 |

补充规则：
- OpenAlex 来源若为 Zenodo / 预印本仓库且无明确方法贡献，**评分上限 3**。
- 无摘要且标题无法判断的条目，评分不超过 2。
- 中文/英文之外的论文按内容判断，不因语言降分。
- 同形异义噪音（0–1 分）不进报告正文、不写附录 A，只在 decisions 里记为 `dropped`。

## 三、名额与筛选阈值

- **技术拆解（深读）**：4–6 篇。优先 score 5，其次 4；且要求方法/架构上有实质内容（能写出「方法与架构」「实验与结果」）。最多 2 篇可来自 4 分但方法有新意的论文。
- **专题简述**：6–12 篇。score ≥4，或 3 分但有新意（如新工具/新数据集）。
- **附录 A 全量清单**：所有 score ≥3 的条目（含深读与简述，不重复计数也行，附录给全量表格）。
- 若本周高相关论文不足下限（如 4 分以上不足 6 篇），按实际情况写，并在附录 B 说明，不凑数。

## 四、输出的 decisions 约定

主智能体最终写入 `data/digest/<week>.decisions.json`：

```json
{"items": [
  {"id": "arxiv:2612.01234", "title": "…", "url": "https://arxiv.org/abs/2612.01234",
   "topic": "T4", "score": 5, "status": "reported"},
  {"id": "openalex:W123", "title": "…", "url": "…", "topic": "T1", "score": 2, "status": "seen"},
  {"id": "arxiv:2612.09999", "title": "…", "url": "…", "topic": "T1", "score": 5, "status": "watch",
   "watch_until": "2027-01-25"}
]}
```

- `topic` 用 `T1`–`T6`。
- `status` ∈ `reported`（写入报告正文：深读或简述）/ `seen`（见过未入选）/ `watch`（持续跟踪）/ `dropped`（噪音或弱相关）。
- `watch` 每周 ≤5 条，由主智能体挑选（即将 GA 的能力、值得追后续的预印本、刚成立的基准等）；`watch_until` 设为 4 周后的日期（YYYY-MM-DD）；下周每次运行各查 1 次 WebSearch，到期自动过期（`ledger.py expire`）。
- 每条进入决策的条目都应带上 `title` 与 `url`，用于台账归一化去重。
