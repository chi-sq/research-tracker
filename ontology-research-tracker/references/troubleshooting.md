# 故障与降级手册

原则：任何一个数据源、网页或工具失败都**不中断**整次运行；降级处理并在报告附录 B 如实记录。

## 采集脚本 collect.py

| 症状 | 处理 |
|---|---|
| 某源 `stats.per_source[src].error` 非空 | 继续用其它源；报告附录 B 如实写明失败源与错误摘要；下次运行该源按 `state/sources.json` 水位自动补采（最多回溯 30 天）。若该源此前从未成功，脚本会把本次失败窗口的起点记为水位，下次从那里补采 |
| arXiv 超时 / 429 / 「Rate exceeded」 | 在 `tracker.config.json` 中把 `arxiv.sleep` 加到 5.0、`max_results` 降到 30，用**与本次相同的 `--days N` 或 `--since`（和相同的 `--until`）** 重跑一次 `collect.py`（例如 `--days 30 --sources arxiv`；不要用默认 7 天，否则会推进水位跳过旧窗口）；仍失败就按上一条降级 |
| arXiv 返回 301 / 空响应 | 脚本已强制 `https://export.arxiv.org` 并跟随重定向；空响应按超时处理（重跑） |
| arXiv 返回 HTML 错误页或 Atom 错误条目 | 脚本会把非 Atom feed 或 `api/errors` 条目判为源错误（`stats.per_source.arxiv.error` 非空，水位不推进到本次 `until`）；等待 30 秒后用相同窗口（`--days`/`--since`/`--until`）重跑 `--sources arxiv` 即可 |
| OpenAlex 超时 / 5xx | 重跑一次；仍失败则记录并继续（OpenAlex 是补充源，不影响 arXiv 主体） |
| GitHub 403 且响应含 `rate limit` / `X-RateLimit-Remaining: 0` | 未认证 10 次/分钟被限流：等待 60 秒后用与本次相同的窗口（`--days`/`--since`/`--until`）重跑 `--sources github`；频繁触发就设置环境变量 `GITHUB_TOKEN` |
| OpenAI RSS 解析失败或 0 条 | 记录即可（OpenAI 动态仍可通过第 6 步 WebSearch 获得） |
| 全部源失败（退出码 1） | 检查网络/VPN 是否开启；确认 `--out` 目录可写；报告仍可产出但需在附录 B 醒目说明；不要编造数据 |
| `tracker.config.json` 损坏 | 脚本会打印 warning 并回退默认配置；修正 JSON 即可（JSON 不能有注释和尾逗号） |
| `state/sources.json` 损坏 | 脚本按空水位处理（等价于没有补采记录，回到全局窗口，而不是 30 天首跑窗口）；确认后用相同窗口参数重跑即可 |
| `state/seen.jsonl` 某行损坏 | `ledger.py` 会跳过该行并打印 warning；检查该行是否为非法 JSON；不要手工删合法行 |
| 找不到 `state/` 或 `data/` | 确认在 `research-tracker/` 目录下运行命令（所有相对路径相对 cwd） |

## 网页抓取 WebFetch / 搜索 WebSearch

| 症状 | 处理 |
|---|---|
| WebFetch 403（如 `blog.palantir.com`） | 改用 WebSearch 获取摘要，在报告来源中注明「据搜索摘要」；可尝试同厂商官方文档/release notes URL |
| WebFetch arXiv HTML 页 404 / 超时 | 重试一次；仍失败则仅基于摘要写拆解，并在来源行标注「基于摘要，未见全文」 |
| WebFetch 返回截断或内容不含所需信息 | 用 `offset` 继续读；或换 abs 页摘要；不要臆补 |
| WebSearch 结果全无相关 | 写「本期无相关动态」/「未发现」，不得为了凑板块编造 |
| 搜索结果是旧闻（日期不在本期窗口） | 不写入本期动态；如需背景可在文中一句话带过并标明年份 |

## 不要尝试直连的源

Semantic Scholar（429）、Crossref（超时）、Google News RSS（不可达）、OpenAlex 之外的聚合站、Reddit（不可达）——都不在采集范围内；也不要用 curl 去硬抓 Palantir 官方博客（403）。厂商动态只走 WebSearch / WebFetch。

## 局部运行

- `--vendor-only`：只做第 6 步厂商与标准动态 + 写入 `reports/partial/<date>-vendor.md`，不读改 `state/*`。
- `--topic <T1..T6 或中文名>`：只输出该专题的论文拆解/简述到 `reports/partial/<date>-topic-<tag>.md`，不读改 `state/*`。
- 局部运行不执行 `ledger.py commit`、不写 `state/last_run.json`、不覆盖 `reports/YYYY-Www.md`。
