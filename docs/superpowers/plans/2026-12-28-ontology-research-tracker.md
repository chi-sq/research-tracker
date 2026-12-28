# ontology-research-tracker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个安装在 `~/.claude/skills/ontology-research-tracker` 的 Claude Code skill——零依赖 Python 采集脚本 + 台账去重 + 中文技术报告工作流——并用真实数据跑出第一份《本体与知识管理研究跟踪报告》。

**Architecture:** 源码放在工作区 `research-tracker/ontology-research-tracker/`（git 管理），`~/.claude/skills/ontology-research-tracker` 是指向它的符号链接。`scripts/collect.py` 用 stdlib `urllib` 抓 arXiv/OpenAlex/OpenAI RSS/HN/GitHub → `data/raw/<week>.json`；`scripts/ledger.py` 做跨周去重/台账/持续跟踪；`SKILL.md` 指挥 Claude 用子智能体初筛、WebFetch 深读重点论文、WebSearch/WebFetch 追踪厂商动态，按 `references/report-template.md` 写成技术报告。

**Tech Stack:** Python 3.9 标准库（`urllib`、`xml.etree`、`json`、`difflib`、`unittest`）、Markdown、Claude Code skill（SKILL.md + references + scripts）。

**Spec:** `/Users/liyan/liyan-workspace/research-tracker/docs/superpowers/specs/2026-12-28-ontology-research-tracker-design.md`（执行前先读它；本计划与 spec 冲突时以 spec 为准，唯一例外见 Task 3 的 `effective_since` 细化说明）

## Global Constraints

- Python 3.9，**只用标准库**，不引入任何 pip 依赖；测试用 `unittest`。
- 所有脚本必须可从任意 cwd 调用；相对路径（`data/`、`state/`、`reports/`、`tracker.config.json`）一律相对 **cwd**，脚本自身路径通过 `Path(__file__)` 定位。
- 工作目录路径含中文与空格可能：脚本中所有路径用 `pathlib.Path`，不拼接 shell 字符串。
- 网络：arXiv 用 `https://export.arxiv.org/api/query`（必须 https，跟随重定向），查询间隔 ≥3s；GitHub 搜索间隔 ≥2s、总查询 ≤3；单个请求超时 20s、重试 1 次。
- 单源失败不得中断整体；全部源失败时 `collect.py` 退出码 1，否则 0。
- 台账 `state/seen.jsonl` 写入必须是原子的（写 `.tmp` 后 `os.replace`）。
- 条目 id 规则：`arxiv:<无版本号id>` / `openalex:W...` / `openai:<sha1(link)[:12]>` / `hn:<objectID>` / `github:<full_name>`。
- 报告文件：`reports/YYYY-Www.md`；局部运行：`reports/partial/YYYY-MM-DD-<mode>.md`。
- SKILL.md < 500 行；细节全部放 `references/`。
- git 仓库根：`/Users/liyan/liyan-workspace/research-tracker`，Task 1 中仓库内已设置 `git config user.name`/`user.email`（全局未配置）。
- 报告红线：不编造标题/日期/摘要/实验数字；没有来源就不写。

## Review Focus

1. **同周重跑**：同一 ISO 周第二次运行必须重新生成整份报告且保留已报条目——由 `ledger.check_week` 的 `first_seen_week == week` 规则保证，Task 4 测试 `test_check_same_week_rerun_keeps_reported` 固定。
2. **单源异常（超时/5xx/空响应/坏 JSON/坏 XML）**：必须被捕获并写入 `stats.per_source[src].error`，其它源照常产出，退出码仍为 0——Task 3 测试 `test_collect_isolates_source_failure`、`test_collect_all_sources_fail_exit_1` 固定。
3. **arXiv id 版本号与协议**：`http://arxiv.org/abs/2612.12345v2` 与 `...v1` 必须归并为同一个 `arxiv:2612.12345`；401 重定向到 https 要能用——Task 2 测试 `test_fetch_arxiv_normalizes_id_and_version` 固定。
4. **OpenAlex 字段缺失**：`abstract_inverted_index` 为 null、`primary_location.source` 为 null、`doi` 缺失时不得崩溃——Task 2 测试 `test_fetch_openalex_handles_missing_fields` 固定。
5. **跨源/跨周近似重复标题与中文路径**：arXiv 与 OpenAlex 同文、标题仅差标点/大小写时必须只保留一条；中英文混合标题归一化不得丢字——Task 4 测试 `test_check_dedupes_same_title_across_sources`、`test_norm_title_cjk` 固定。

---

### Task 1: 仓库骨架 + collect.py 基础工具

**Files:**
- Create: `/Users/liyan/liyan-workspace/research-tracker/.gitignore`
- Create: `ontology-research-tracker/scripts/collect.py`
- Create: `ontology-research-tracker/tests/test_collect_utils.py`
- Symlink: `~/.claude/skills/ontology-research-tracker` → `/Users/liyan/liyan-workspace/research-tracker/ontology-research-tracker`

**Interfaces:**
- Produces: `DEFAULT_CONFIG: dict`、`load_config(path: str | None = "tracker.config.json") -> dict`、`in_window(date_str: str, since: str, until: str) -> bool`、`effective_since(global_since: str, watermark: str | None, until: str, max_lookback_days: int = 30) -> str`、`http_get(url: str, timeout: int = 20, retries: int = 1, headers: dict | None = None) -> bytes`

- [ ] **Step 1: 初始化仓库与目录（不提交）**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
git init && git config user.name "liyan" && git config user.email "liyan@localhost"
mkdir -p ontology-research-tracker/{scripts,references,tests}
ln -s "/Users/liyan/liyan-workspace/research-tracker/ontology-research-tracker" ~/.claude/skills/ontology-research-tracker
```
`.gitignore` 内容：
```
data/
state/
reports/partial/
__pycache__/
*.pyc
.DS_Store
```

- [ ] **Step 2: 写失败测试** `tests/test_collect_utils.py`

```python
import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect

class TestInWindow(unittest.TestCase):
    def test_boundaries_inclusive(self):
        self.assertTrue(collect.in_window("2026-12-21", "2026-12-21", "2026-12-28"))
        self.assertTrue(collect.in_window("2026-12-28", "2026-12-21", "2026-12-28"))
        self.assertFalse(collect.in_window("2026-12-20", "2026-12-21", "2026-12-28"))
        self.assertFalse(collect.in_window("2026-12-29", "2026-12-21", "2026-12-28"))
    def test_iso_datetime_and_empty(self):
        self.assertTrue(collect.in_window("2026-12-24T10:00:00Z", "2026-12-21", "2026-12-28"))
        self.assertFalse(collect.in_window("", "2026-12-21", "2026-12-28"))

class TestEffectiveSince(unittest.TestCase):
    def test_uses_older_watermark(self):
        self.assertEqual(collect.effective_since("2026-12-25", "2026-12-10", "2026-12-28"), "2026-12-10")
    def test_watermark_newer_is_ignored(self):
        self.assertEqual(collect.effective_since("2026-12-25", "2026-12-27", "2026-12-28"), "2026-12-25")
    def test_no_watermark(self):
        self.assertEqual(collect.effective_since("2026-12-25", None, "2026-12-28"), "2026-12-25")
    def test_floor_30_days(self):
        self.assertEqual(collect.effective_since("2026-12-25", "2026-01-01", "2026-12-28"), "2026-11-28")

class TestLoadConfig(unittest.TestCase):
    def test_missing_file_returns_defaults(self):
        cfg = collect.load_config("/nonexistent/tracker.config.json")
        self.assertEqual(cfg["hackernews"]["min_points"], 20)
    def test_override_merges_per_source(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tracker.config.json")
            json.dump({"hackernews": {"min_points": 5}, "extra": {"x": 1}}, open(p, "w"))
            cfg = collect.load_config(p)
            self.assertEqual(cfg["hackernews"]["min_points"], 5)
            self.assertIn("queries", cfg["hackernews"])  # defaults kept
            self.assertEqual(cfg["extra"], {"x": 1})
    def test_invalid_json_falls_back(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tracker.config.json")
            open(p, "w").write("{not json")
            cfg = collect.load_config(p)
            self.assertEqual(cfg["arxiv"]["max_results"], 60)

class TestHttpGet(unittest.TestCase):
    def test_retries_once_then_raises(self):
        calls = []
        def boom(req, timeout=None):
            calls.append(1); raise OSError("timeout")
        with mock.patch("collect.urllib.request.urlopen", side_effect=boom):
            with self.assertRaises(OSError):
                collect.http_get("https://example.org", timeout=1, retries=1)
        self.assertEqual(len(calls), 2)
```

- [ ] **Step 3: 运行测试确认失败**

Run: `cd "/Users/liyan/liyan-workspace/research-tracker/ontology-research-tracker" && python3 -m unittest discover -s tests -v`
Expected: FAIL / ERROR（`No module named collect`）

- [ ] **Step 4: 实现 `scripts/collect.py` 基础部分**

`DEFAULT_CONFIG` 精确值（所有查询字符串原样照抄）：
```python
DEFAULT_CONFIG = {
    "mailto": "ontology-tracker@example.com",
    "max_lookback_days": 30,
    "arxiv": {"enabled": True, "max_results": 60, "sleep": 3.0, "queries": [
        '(cat:cs.AI OR cat:cs.CL OR cat:cs.LG OR cat:cs.DB OR cat:cs.SI OR cat:cs.LO) AND (abs:ontology OR abs:"knowledge graph" OR abs:"knowledge graphs" OR abs:"knowledge engineering" OR abs:"knowledge representation" OR abs:"semantic web" OR abs:"knowledge management" OR abs:"ontology learning" OR abs:"ontology matching" OR abs:"ontology alignment" OR abs:ontological)',
        'abs:"knowledge graph" AND (abs:LLM OR abs:"language model" OR abs:agent OR abs:GraphRAG)',
        'abs:ontology AND (abs:enterprise OR abs:"business process" OR abs:"data governance" OR abs:"semantic layer" OR abs:"digital twin" OR abs:manufacturing)',
    ]},
    "openalex": {"enabled": True, "per_page": 50, "queries": ["ontology learning", "knowledge graph ontology"]},
    "openai_rss": {"enabled": True, "url": "https://openai.com/news/rss.xml"},
    "hackernews": {"enabled": True, "min_points": 20, "queries": ["ontology", "knowledge graph", "graphrag", "Palantir ontology", "knowledge engineering"]},
    "github": {"enabled": True, "min_stars": 10, "sleep": 2.0, "queries": [
        "ontology in:name,description,topics stars:>={min_stars} pushed:>{since}",
        "knowledge graph in:name,description,topics stars:>={min_stars} created:>{since}",
        "graphrag OR \"knowledge graph\" in:name,description,topics stars:>={min_stars} pushed:>{since}",
    ]},
}
```

- `load_config`：文件不存在或 JSON 非法 → `sys.stderr.write` 警告并返回 `copy.deepcopy(DEFAULT_CONFIG)`；存在则对每个 key：两边都是 dict → `{**default[key], **override[key]}`，否则覆盖。
- `in_window`：`date_str[:10]` 与 `since`/`until` 做字符串 `<=` 比较；空串返回 False。
- `effective_since`：`floor = date(until) - timedelta(days=max_lookback_days)`；`base = min(global_since, watermark) if watermark else global_since`；返回 `max(base, floor.isoformat())`。
- `http_get`：构造 `urllib.request.Request(url, headers={"User-Agent": "ontology-research-tracker/1.0 (research aggregator)"} | (headers or {}))`；attempts = retries + 1，循环调用 `urllib.request.urlopen(req, timeout=timeout).read()`；异常时 `time.sleep(1)` 后重试，最后一次抛出。
- 文件顶部 `#!/usr/bin/env python3` 与 `if __name__ == "__main__": sys.exit(main())`（`main` 在 Task 3 加，此时先留 `def main(argv=None): return 0`）。

- [ ] **Step 5: 测试通过**

Run: `python3 -m unittest discover -s tests -v`
Expected: 9 tests OK

- [ ] **Step 6: Commit**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
git add .gitignore ontology-research-tracker
git commit -m "feat: skill skeleton with collect.py config/date/http utilities"
```

---

### Task 2: 五个信源 fetcher

**Files:**
- Modify: `ontology-research-tracker/scripts/collect.py`
- Create: `ontology-research-tracker/tests/test_collect_fetchers.py`

**Interfaces:**
- Consumes: `in_window`, `http_get`（Task 1）
- Produces（全部签名一致，返回已按窗口过滤的 `list[dict]`，条目字段为 `id, source, kind, title, url, published, authors, venue, summary, meta`）：
  - `fetch_arxiv(cfg: dict, since: str, until: str, http=http_get, sleep=time.sleep) -> list[dict]`
  - `fetch_openalex(cfg, since, until, http=http_get, sleep=time.sleep)`（内部另需 `mailto`、`until`）
  - `fetch_openai_rss(cfg, since, until, http=http_get, sleep=time.sleep)`
  - `fetch_hackernews(cfg, since, until, http=http_get, sleep=time.sleep)`
  - `fetch_github(cfg, since, until, http=http_get, sleep=time.sleep)`
  - `reconstruct_abstract(inv: dict | None) -> str`
  - `FETCHERS: dict[str, Callable]`（注意 `fetch_openalex` 需要 `mailto`：统一由 `collect()` 注入——约定 fetcher 的 `cfg` 里已含 `mailto` 与 `min_stars` 等顶层项，见 Task 3 `_source_cfg`）

> fetcher 的 `cfg` 约定：`collect()` 传入 `{**DEFAULT_CONFIG[src], "mailto": cfg["mailto"], ...}`，即每个 fetcher 只读自己的 `cfg` 子树即可拿到需要的顶层参数。

- [ ] **Step 1: 写失败测试** `tests/test_collect_fetchers.py`

```python
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect

ARXIV_XML = b'''<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/abs/2612.01234v2</id><published>2026-12-24T10:00:00Z</published>
<title>A  New
 Ontology Matcher</title><summary>We propose X.</summary>
<author><name>Alice Zhang</name></author><author><name>Bob Li</name></author>
<category term="cs.AI"/></entry>
<entry><id>http://arxiv.org/abs/2611.00001v1</id><published>2026-11-01T10:00:00Z</published>
<title>Old Paper</title><summary>Old.</summary><author><name>C</name></author><category term="cs.CL"/></entry>
</feed>'''

OPENALEX_JSON = b'''{"results":[
 {"id":"https://openalex.org/W111","doi":null,"title":"Ontology Learning Revisited","publication_date":"2026-12-22",
  "authorships":[{"author":{"display_name":"Carol Wu"}}],"primary_location":null,"type":"article","cited_by_count":3,
  "abstract_inverted_index":{"We":[0],"study":[1],"ontologies":[2]}},
 {"id":"https://openalex.org/W222","doi":"https://doi.org/10.1/abc","title":"No Abstract Work","publication_date":"2026-12-23",
  "authorships":[],"primary_location":{"source":{"display_name":"J. Knowledge"}},"type":"article","cited_by_count":0,
  "abstract_inverted_index":null}
]}'''

RSS_XML = b'''<?xml version="1.0"?><rss version="2.0"><channel><title>OpenAI News</title>
<item><title>Launch: Memory Tools</title><link>https://openai.com/index/memory-tools/</link>
<pubDate>Mon, 22 Dec 2026 10:00:00 GMT</pubDate><description><![CDATA[<p>We introduce <b>memory</b> tools.</p>]]></description></item>
<item><title>Old</title><link>https://openai.com/index/old/</link>
<pubDate>Mon, 01 Jun 2026 10:00:00 GMT</pubDate><description>old</description></item>
</channel></rss>'''

HN_JSON = b'''{"hits":[
 {"objectID":"111","title":"Ontology tool","url":"https://example.org/o","created_at":"2026-12-23T05:00:00.000Z","points":50,"num_comments":10,"story_text":null},
 {"objectID":"222","title":"Low points","url":"https://example.org/l","created_at":"2026-12-23T05:00:00.000Z","points":3,"num_comments":0}
]}'''

GH_JSON = b'''{"items":[
 {"full_name":"acme/ontotool","html_url":"https://github.com/acme/ontotool","description":"Ontology toolkit","stargazers_count":120,
  "forks_count":8,"language":"Python","created_at":"2026-12-20T00:00:00Z","updated_at":"2026-12-25T00:00:00Z","pushed_at":"2026-12-25T00:00:00Z",
  "owner":{"login":"acme"},"topics":["ontology","rdf"]}
]}'''

def fake_http(body, capture=None):
    def _get(url, timeout=20, retries=1, headers=None):
        if capture is not None:
            capture.append((url, headers or {}))
        return body
    return _get

class TestFetchers(unittest.TestCase):
    SINCE, UNTIL = "2026-12-21", "2026-12-28"

    def test_reconstruct_abstract(self):
        self.assertEqual(collect.reconstruct_abstract({"study":[1],"We":[0],"ontologies":[2]}), "We study ontologies")
        self.assertEqual(collect.reconstruct_abstract(None), "")

    def test_fetch_arxiv_normalizes_id_and_version(self):
        items = collect.fetch_arxiv(dict(collect.DEFAULT_CONFIG["arxiv"]), self.SINCE, self.UNTIL,
                                    http=fake_http(ARXIV_XML), sleep=lambda s: None)
        self.assertEqual(len(items), 1)
        it = items[0]
        self.assertEqual(it["id"], "arxiv:2612.01234")
        self.assertEqual(it["url"], "https://arxiv.org/abs/2612.01234")
        self.assertEqual(it["title"], "A New Ontology Matcher")
        self.assertEqual(it["published"], "2026-12-24")
        self.assertEqual(it["authors"], ["Alice Zhang", "Bob Li"])
        self.assertEqual(it["kind"], "paper")

    def test_fetch_arxiv_dedupes_across_queries_and_uses_https(self):
        urls = []
        cfg = dict(collect.DEFAULT_CONFIG["arxiv"]); cfg["queries"] = cfg["queries"][:2]
        items = collect.fetch_arxiv(cfg, self.SINCE, self.UNTIL, http=fake_http(ARXIV_XML, urls), sleep=lambda s: None)
        self.assertEqual(len(items), 1)
        self.assertEqual(len(urls), 2)
        self.assertTrue(all(u.startswith("https://export.arxiv.org/api/query?") for u, _ in urls))

    def test_fetch_openalex_handles_missing_fields(self):
        cfg = dict(collect.DEFAULT_CONFIG["openalex"]); cfg["queries"] = ["q"]; cfg["mailto"] = "x@y.z"
        items = collect.fetch_openalex(cfg, self.SINCE, self.UNTIL, http=fake_http(OPENALEX_JSON), sleep=lambda s: None)
        self.assertEqual([i["id"] for i in items], ["openalex:W111", "openalex:W222"])
        self.assertEqual(items[0]["summary"], "We study ontologies")
        self.assertEqual(items[0]["url"], "https://openalex.org/W111")
        self.assertEqual(items[1]["summary"], "")
        self.assertEqual(items[1]["venue"], "J. Knowledge")
        self.assertEqual(items[1]["url"], "https://doi.org/10.1/abc")

    def test_fetch_openai_rss_filters_window_and_strips_html(self):
        cfg = dict(collect.DEFAULT_CONFIG["openai_rss"])
        items = collect.fetch_openai_rss(cfg, self.SINCE, self.UNTIL, http=fake_http(RSS_XML), sleep=lambda s: None)
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["id"].startswith("openai:"))
        self.assertEqual(len(items[0]["id"]), len("openai:") + 12)
        self.assertEqual(items[0]["published"], "2026-12-22")
        self.assertEqual(items[0]["summary"], "We introduce memory tools.")
        self.assertEqual(items[0]["url"], "https://openai.com/index/memory-tools/")

    def test_fetch_hackernews_filters_points(self):
        cfg = dict(collect.DEFAULT_CONFIG["hackernews"]); cfg["queries"] = ["ontology"]
        items = collect.fetch_hackernews(cfg, self.SINCE, self.UNTIL, http=fake_http(HN_JSON), sleep=lambda s: None)
        self.assertEqual([i["id"] for i in items], ["hn:111"])
        self.assertEqual(items[0]["meta"]["points"], 50)

    def test_fetch_github_parses_repo(self):
        cfg = dict(collect.DEFAULT_CONFIG["github"]); cfg["queries"] = cfg["queries"][:1]; cfg["min_stars"] = 10
        items = collect.fetch_github(cfg, self.SINCE, self.UNTIL, http=fake_http(GH_JSON), sleep=lambda s: None)
        self.assertEqual(items[0]["id"], "github:acme/ontotool")
        self.assertEqual(items[0]["kind"], "repo")
        self.assertEqual(items[0]["meta"]["stars"], 120)
        self.assertEqual(items[0]["venue"], "GitHub")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest discover -s tests -v`
Expected: `AttributeError: module 'collect' has no attribute 'reconstruct_abstract'` 等

- [ ] **Step 3: 实现五个 fetcher 与 `reconstruct_abstract`**

- **fetch_arxiv**：每个 query 用 `urllib.parse.urlencode({"search_query": q, "start": 0, "max_results": cfg["max_results"], "sortBy": "submittedDate", "sortOrder": "descending"})` 拼到 `https://export.arxiv.org/api/query?`；相邻 query 之间 `sleep(cfg["sleep"])`；`ET.fromstring`，命名空间 `{"a": "http://www.w3.org/2005/Atom"}`；每条 entry：`raw_id = entry.find("a:id").text` → `short = raw_id.rsplit("/abs/", 1)[-1]` → `nover = re.sub(r"v\d+$", "", short)`；`title = " ".join(t.split())`；`summary = " ".join(s.split())[:1200]`；`published = entry.find("a:published").text[:10]`；`meta = {"categories": [c.get("term") for c in entry.findall("a:category", ns)]}`；最后按 `in_window(published, since, until)` 过滤并按 id 去重（保留首次）。
- **reconstruct_abstract**：`inv` 为空 → `""`；否则 `[(pos, word) ...]` 展开、按 pos 排序、空格连接。
- **fetch_openalex**：URL `https://api.openalex.org/works?` + `urlencode({"search": q, "filter": f"from_publication_date:{since},to_publication_date:{until}", "sort": "publication_date:desc", "per-page": cfg["per_page"], "mailto": cfg["mailto"], "select": "id,doi,title,publication_date,authorships,primary_location,type,cited_by_count,abstract_inverted_index"})`；`wid = w["id"].rsplit("/", 1)[-1]`；`url = w.get("doi") or (((w.get("primary_location") or {}).get("landing_page_url")) or w["id"])`；`venue = (((w.get("primary_location") or {}).get("source") or {}).get("display_name")) or "OpenAlex"`；`authors = [a["author"]["display_name"] for a in (w.get("authorships") or [])[:5] if (a.get("author") or {}).get("display_name")]`；`title = w.get("title") or ""`；`published = (w.get("publication_date") or "")[:10]`；`meta = {"cited_by_count": w.get("cited_by_count", 0), "type": w.get("type")}`；`venue` 保留，`kind="paper"`。
- **fetch_openai_rss**：`ET.fromstring`；遍历 `.//item`；`link = (item.findtext("link") or "").strip()`；`pub_raw = item.findtext("pubDate") or ""` → `email.utils.parsedate_to_datetime(pub_raw).strftime("%Y-%m-%d")`（解析失败跳过该条）；`desc = html.unescape(re.sub(r"<[^>]+>", " ", item.findtext("description") or ""))` → `" ".join(desc.split())[:1200]`；`id = "openai:" + hashlib.sha1(link.encode()).hexdigest()[:12]`；`venue="OpenAI News"`、`kind="news"`、`authors=[]`。
- **fetch_hackernews**：`since_ts = int(datetime.datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc).timestamp())`；URL `https://hn.algolia.com/api/v1/search_by_date?` + `urlencode({"query": q, "tags": "story", "numericFilters": f"created_at_i>{since_ts}", "hitsPerPage": 30})`；`json.loads`；过滤 `hits` 中 `(h.get("points") or 0) >= cfg["min_points"]` 且 `in_window(h["created_at"], since, until)`；`url = h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}"`；`story = html.unescape(re.sub(r"<[^>]+>", " ", h.get("story_text") or ""))`；`summary = (" ".join([h["title"], story.strip()])).strip()[:1200]`；`meta = {"points": h.get("points"), "num_comments": h.get("num_comments"), "query": q}`；`kind="forum"`、`venue="Hacker News"`、`authors=[]`。
- **fetch_github**：`headers = {"Accept": "application/vnd.github+json"}`，`os.environ.get("GITHUB_TOKEN")` 存在时加 `"Authorization": f"Bearer {token}"`；对每个 `q_tpl`：`q = q_tpl.format(since=since, min_stars=cfg["min_stars"])`，URL `https://api.github.com/search/repositories?` + `urlencode({"q": q, "sort": "stars", "order": "desc", "per_page": 20})`；相邻 query `sleep(cfg["sleep"])`；`json.loads`；对每个 repo：`full = it["full_name"]`，`published = (it.get("pushed_at") or it.get("updated_at") or it.get("created_at") or "")[:10]`；`summary = (" ".join(filter(None, [it.get("description") or "", ("Topics: " + ", ".join(it.get("topics") or [])) if it.get("topics") else ""])))[:1200]`；`meta = {"stars": it.get("stargazers_count", 0), "forks": it.get("forks_count", 0), "language": it.get("language"), "created_at": (it.get("created_at") or "")[:10], "pushed_at": (it.get("pushed_at") or "")[:10], "query": q}`；`authors = [(it.get("owner") or {}).get("login", "")]`；`venue="GitHub"`、`kind="repo"`；过滤 `in_window(published, since, until)`；按 id 去重。
- 文件末尾定义 `FETCHERS = {"arxiv": fetch_arxiv, "openalex": fetch_openalex, "openai_rss": fetch_openai_rss, "hackernews": fetch_hackernews, "github": fetch_github}`。
- `xml.etree.ElementTree.fromstring` 解析后返回值统一 `list[dict]`，每个 dict 用 `make_item(...)` 小助手产出 10 个固定字段（缺省 `authors=[]`、`meta={}`）。

- [ ] **Step 4: 测试通过**

Run: `python3 -m unittest discover -s tests -v`
Expected: 全部 OK（含 Task 1 的 9 个）

- [ ] **Step 5: Commit**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
git add ontology-research-tracker
git commit -m "feat: add five source fetchers to collect.py"
```

---

### Task 3: collect() 编排、水位续采与 CLI

**Files:**
- Modify: `ontology-research-tracker/scripts/collect.py`（替换 Task 1 的占位 `main`）
- Create: `ontology-research-tracker/tests/test_collect_pipeline.py`

**Interfaces:**
- Consumes: `FETCHERS`, `load_config`, `effective_since`, `DEFAULT_CONFIG`
- Produces:
  - `load_watermarks(path: str) -> dict[str, str]`（文件不存在返回 `{}`）
  - `save_watermarks(path: str, watermarks: dict[str, str]) -> None`
  - `collect(cfg: dict, since: str, until: str, sources: list[str] | None = None, watermarks: dict | None = None, http=http_get, sleep=time.sleep) -> dict`
    返回 `{"run_at": iso, "window": {"since": since, "until": until}, "stats": {"per_source": {src: {"fetched": int, "effective_since": str, "error": str | None}}}, "items": [...]}`
  - `main(argv: list[str] | None = None) -> int`

**细化说明（对 spec 5.2 的一处细化）**：`effective_since = max(floor, min(global_since, watermark))` **始终**生效，`--since` 也遵守已有水位（避免首跑失败后重跑漏源）。`--no-watermark` 禁用。

- [ ] **Step 1: 写失败测试** `tests/test_collect_pipeline.py`

```python
import io, json, os, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect

def item(i, title="T"):
    return {"id": i, "source": "x", "kind": "paper", "title": title, "url": "https://e.org/" + i,
            "published": "2026-12-24", "authors": [], "venue": "arXiv", "summary": "s", "meta": {}}

class TestCollect(unittest.TestCase):
    def cfg(self):
        return collect.load_config("/nonexistent")

    def test_collect_isolates_source_failure(self):
        fake = {"arxiv": mock.Mock(side_effect=RuntimeError("down")), "hackernews": mock.Mock(return_value=[item("hn:1")])}
        with mock.patch.dict(collect.FETCHERS, fake, clear=True):
            out = collect.collect(self.cfg(), "2026-12-21", "2026-12-28", http=lambda *a, **k: b"", sleep=lambda s: None)
        self.assertIn("down", out["stats"]["per_source"]["arxiv"]["error"])
        self.assertIsNone(out["stats"]["per_source"]["hackernews"]["error"])
        self.assertEqual([i["id"] for i in out["items"]], ["hn:1"])

    def test_collect_dedupes_ids_across_sources(self):
        fake = {"arxiv": mock.Mock(return_value=[item("a:1")]), "openalex": mock.Mock(return_value=[item("a:1"), item("a:2")])}
        with mock.patch.dict(collect.FETCHERS, fake, clear=True):
            out = collect.collect(self.cfg(), "2026-12-21", "2026-12-28", http=lambda *a, **k: b"", sleep=lambda s: None)
        self.assertEqual([i["id"] for i in out["items"]], ["a:1", "a:2"])

    def test_sources_filter_and_effective_since(self):
        seen = {}
        def fake_arxiv(cfg, since, until, http=None, sleep=None):
            seen["arxiv"] = since; return [item("arxiv:2612.1")]
        def fake_hn(cfg, since, until, http=None, sleep=None):
            seen["hn"] = since; return []
        with mock.patch.dict(collect.FETCHERS, {"arxiv": fake_arxiv, "hackernews": fake_hn}, clear=True):
            out = collect.collect(self.cfg(), "2026-12-25", "2026-12-28",
                                  watermarks={"arxiv": "2026-12-10"}, http=lambda *a, **k: b"", sleep=lambda s: None)
        self.assertEqual(seen["arxiv"], "2026-12-10")
        self.assertEqual(seen["hn"], "2026-12-25")
        self.assertEqual(out["stats"]["per_source"]["arxiv"]["effective_since"], "2026-12-10")

    def test_main_updates_watermarks_and_writes_out(self):
        with tempfile.TemporaryDirectory() as d:
            state = os.path.join(d, "state", "sources.json")
            out = os.path.join(d, "data", "raw", "2026-W53.json")
            os.makedirs(os.path.dirname(state), exist_ok=True)
            json.dump({"arxiv": "2026-12-10", "hackernews": "2026-12-01"}, open(state, "w"))
            fake = {"arxiv": mock.Mock(return_value=[item("arxiv:2612.1")]), "hackernews": mock.Mock(side_effect=RuntimeError("x"))}
            with mock.patch.dict(collect.FETCHERS, fake, clear=True), mock.patch("sys.stdout", new_callable=io.StringIO):
                code = collect.main(["--days", "3", "--until", "2026-12-28", "--out", out, "--state", state])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(out))
            wm = json.load(open(state))
            self.assertEqual(wm["arxiv"], "2026-12-28")
            self.assertEqual(wm["hackernews"], "2026-12-01")

    def test_main_all_sources_fail_exit_1_and_still_writes(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "raw.json")
            fake = {"arxiv": mock.Mock(side_effect=RuntimeError("x"))}
            with mock.patch.dict(collect.FETCHERS, fake, clear=True), mock.patch("sys.stdout", new_callable=io.StringIO):
                code = collect.main(["--days", "3", "--until", "2026-12-28", "--out", out, "--sources", "arxiv",
                                     "--state", os.path.join(d, "s.json")])
            self.assertEqual(code, 1)
            self.assertTrue(os.path.exists(out))

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest discover -s tests -v`
Expected: `AttributeError: module 'collect' has no attribute 'collect'`

- [ ] **Step 3: 实现 `load_watermarks` / `save_watermarks` / `collect` / `main`**

- `load_watermarks`：文件不存在 → `{}`；否则 `json.load`（坏文件按 `{}` 处理并 stderr 警告）。
- `save_watermarks`：`Path(path).parent.mkdir(parents=True, exist_ok=True)`，写临时文件再 `os.replace`。
- `collect`：
  - 顺序 `["arxiv", "openalex", "openai_rss", "hackernews", "github"]`，只取 `enabled` 且 `src in FETCHERS` 且（`sources is None` 或 `src in sources`）的源（测试会用 `patch.dict(FETCHERS, ...)` 只注入部分源）；
  - 每源 `src_cfg = dict(cfg[src]); src_cfg.setdefault("mailto", cfg["mailto"])`；`eff = effective_since(since, (watermarks or {}).get(src), until, cfg["max_lookback_days"])`；
  - `try: items = FETCHERS[src](src_cfg, eff, until, http=http, sleep=sleep)`，`except Exception as e: items = []; err = f"{type(e).__name__}: {e}"`；
  - 累加 items 时按 `id` 去重（保留先出现的）。
  - `run_at` 用 `datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")`。
- `main(argv=None)`：
  - argparse：`--days`（int，默认 7）、`--since`（覆盖 days）、`--until`（默认今天本地日期）、`--out`（required）、`--sources`（逗号分隔）、`--config`（默认 `tracker.config.json`）、`--state`（默认 `state/sources.json`）、`--no-watermark`（store_true）；
  - `since = args.since or (date(until) - timedelta(days=args.days)).isoformat()`；
  - 读水位 → `collect(..., watermarks=wm or None)` → 写 `--out`（mkdir parents）→ 对每个 `error is None` 的源 `wm[src] = until`，若 `not args.no_watermark` 且水位文件可写则 `save_watermarks`；
  - stdout 打印一行 JSON 摘要 `{"out": ..., "items": n, "stats": {...}}`；
  - 返回 `0 if any(per_source[src]["error"] is None) else 1`（无任何启用的源 → 1）。

- [ ] **Step 4: 测试通过**

Run: `python3 -m unittest discover -s tests -v`
Expected: 全部 OK

- [ ] **Step 5: Commit**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
git add ontology-research-tracker
git commit -m "feat: collect() orchestration with per-source watermarks and CLI"
```

---

### Task 4: ledger.py 台账与去重

**Files:**
- Create: `ontology-research-tracker/scripts/ledger.py`
- Create: `ontology-research-tracker/tests/test_ledger.py`

**Interfaces:**
- Produces:
  - `norm_title(title: str) -> str`
  - `load_seen(path: str) -> dict[str, dict]`（缺失文件 → `{}`）
  - `save_seen(path: str, records: dict) -> None`（原子写 JSONL）
  - `is_dup_title(norm: str, seen_norms: dict[str, str], threshold: float = 0.92) -> str | None`（传入 `{norm_title: id}` 或 `{norm_title: "__batch__"}`；返回命中的 canonical key 或 None；先用长度比快速排除 `abs(len(a)-len(b))/max(len(a),len(b)) > 0.15`，再用 `difflib.SequenceMatcher(None, a, b).ratio()`）
  - `check_week(records: dict, week: str, items: list[dict]) -> tuple[list[dict], dict]`
    返回 `(kept_items, stats)`；`stats = {"total", "new", "same_week", "excluded_seen", "dropped_dup"}`
  - `commit(records: dict, week: str, decisions: list[dict]) -> dict`（`{"added", "updated"}`；就地修改 `records`）
  - `watch_list(records: dict, today: str) -> list[dict]`
  - `expire(records: dict, today: str) -> int`
  - `write_tsv(items: list[dict], path: str, max_chars: int = 400) -> None`
  - `main(argv: list[str] | None = None) -> int`
- CLI：
  - `ledger.py check --week W --raw PATH [--out PATH] [--tsv PATH] [--state PATH]` → stdout JSON `{"week", "stats", "items"}`；`--tsv` 列：`id\tpublished\tsource\ttitle\tsummary`
  - `ledger.py commit --week W --decisions PATH [--state PATH]` → stdout `{"added": n, "updated": m}`
  - `ledger.py watch-list [--today YYYY-MM-DD] [--state PATH]` → stdout JSON list
  - `ledger.py expire [--today YYYY-MM-DD] [--state PATH]` → stdout `{"expired": n}`
  - 所有子命令 `--state` 默认 `state/seen.jsonl`。

- [ ] **Step 1: 写失败测试** `tests/test_ledger.py`

```python
import json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ledger

W = "2026-W53"

def it(i, title, source="arxiv"):
    return {"id": i, "title": title, "url": "https://e.org/" + i, "published": "2026-12-24",
            "source": source, "summary": "line1\nline2\ttab"}

class TestNormTitle(unittest.TestCase):
    def test_norm_title_cjk(self):
        self.assertEqual(ledger.norm_title("本体匹配：综述！"), "本体匹配综述")
        self.assertEqual(ledger.norm_title("Ontology Matching: A Survey!"), "ontologymatchingasurvey")
        self.assertEqual(ledger.norm_title("Ontology  Matching"), ledger.norm_title("ontology matching"))

class TestCheckWeek(unittest.TestCase):
    def test_check_excludes_old_keeps_same_week(self):
        recs = {
            "arxiv:1": {"id": "arxiv:1", "norm_title": "oldpaper", "first_seen_week": "2026-W52", "last_seen_week": "2026-W52", "status": "reported"},
            "arxiv:2": {"id": "arxiv:2", "norm_title": "reportedthisweek", "first_seen_week": W, "last_seen_week": W, "status": "reported"},
        }
        kept, stats = ledger.check_week(recs, W, [it("arxiv:1", "Old Paper"), it("arxiv:2", "Reported This Week"), it("arxiv:3", "Brand New")])
        self.assertEqual([i["id"] for i in kept], ["arxiv:2", "arxiv:3"])
        self.assertEqual(stats, {"total": 3, "new": 1, "same_week": 1, "excluded_seen": 1, "dropped_dup": 0})

    def test_check_dedupes_same_title_across_sources(self):
        kept, stats = ledger.check_week({}, W, [it("arxiv:9", "Ontology Matching: A Survey", "arxiv"),
                                                 it("openalex:W9", "ontology matching a survey", "openalex")])
        self.assertEqual([i["id"] for i in kept], ["arxiv:9"])
        self.assertEqual(stats["dropped_dup"], 1)

    def test_check_fuzzy_title_duplicate(self):
        recs = {"arxiv:5": {"id": "arxiv:5", "norm_title": "graphbasedontologylearningforindustry", "first_seen_week": "2026-W50", "last_seen_week": "2026-W50", "status": "reported"}}
        kept, stats = ledger.check_week(recs, W, [it("openalex:W5", "Graph-Based Ontology Learning for Industry", "openalex")])
        self.assertEqual(kept, [])
        self.assertEqual(stats["excluded_seen"], 1)

    def test_check_same_week_rerun_keeps_reported(self):
        decs = [{"id": "arxiv:7", "title": "Some Paper", "url": "https://e.org/7", "topic": "t1", "score": 5, "status": "reported"}]
        recs = {}
        ledger.commit(recs, W, decs)
        kept, stats = ledger.check_week(recs, W, [it("arxiv:7", "Some Paper")])
        self.assertEqual([i["id"] for i in kept], ["arxiv:7"])
        self.assertEqual(stats["new"], 0)

class TestCommitWatchExpire(unittest.TestCase):
    def test_commit_upsert(self):
        recs = {}
        r1 = ledger.commit(recs, W, [{"id": "a:1", "title": "T", "url": "u", "topic": "t1", "score": 4, "status": "seen"}])
        self.assertEqual(r1, {"added": 1, "updated": 0})
        self.assertEqual(recs["a:1"]["norm_title"], "t")
        self.assertEqual(recs["a:1"]["first_seen_week"], W)
        r2 = ledger.commit(recs, W, [{"id": "a:1", "title": "T", "url": "u", "topic": "t1", "score": 5, "status": "watch", "watch_until": "2027-01-25"}])
        self.assertEqual(r2, {"added": 0, "updated": 1})
        self.assertEqual(recs["a:1"]["score"], 5)
        self.assertEqual(recs["a:1"]["status"], "watch")
        self.assertEqual(recs["a:1"]["watch_until"], "2027-01-25")

    def test_watch_list_and_expire(self):
        recs = {}
        ledger.commit(recs, W, [
            {"id": "a:1", "title": "T1", "url": "u", "topic": "t", "score": 5, "status": "watch", "watch_until": "2027-01-25"},
            {"id": "a:2", "title": "T2", "url": "u", "topic": "t", "score": 5, "status": "watch", "watch_until": "2026-12-30"},
            {"id": "a:3", "title": "T3", "url": "u", "topic": "t", "score": 5, "status": "reported"},
        ])
        self.assertEqual([r["id"] for r in ledger.watch_list(recs, "2026-12-28")], ["a:1", "a:2"])
        self.assertEqual(ledger.expire(recs, "2026-12-31"), 1)
        self.assertEqual(recs["a:2"]["status"], "seen")
        self.assertNotIn("watch_until", recs["a:2"])
        self.assertEqual([r["id"] for r in ledger.watch_list(recs, "2026-12-31")], ["a:1"])

    def test_save_and_load_roundtrip_and_tsv(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "state", "seen.jsonl")
            recs = {"a:1": {"id": "a:1", "norm_title": "t", "first_seen_week": W, "last_seen_week": W, "status": "seen"}}
            ledger.save_seen(p, recs)
            self.assertEqual(ledger.load_seen(p), recs)
            tsv = os.path.join(d, "digest.tsv")
            ledger.write_tsv([it("a:1", "Title", "arxiv")], tsv, max_chars=8)
            lines = open(tsv, encoding="utf-8").read().splitlines()
            self.assertEqual(lines[0], "id\tpublished\tsource\ttitle\tsummary")
            cols = lines[1].split("\t")
            self.assertEqual(len(cols), 5)
            self.assertLessEqual(len(cols[4]), 11)  # "line1 line2..." truncated <= 8 chars + ellipsis tolerance
            self.assertNotIn("\n", lines[1])

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest discover -s tests -v`
Expected: `No module named ledger`

- [ ] **Step 3: 实现 `scripts/ledger.py`**

- `norm_title = lambda s: re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", s.lower())`（写为普通函数）。
- `load_seen`：逐行 `json.loads`，跳过空行；返回 `{rec["id"]: rec}`。
- `save_seen`：确保父目录存在；写 `path + ".tmp"`，每行 `json.dumps(rec, ensure_ascii=False)`，`os.replace`。
- `check_week(records, week, items)`：
  - `id_idx = records`；`norm_idx = {r["norm_title"]: r["id"] for r in records.values() if r.get("norm_title")}`；
  - 按顺序遍历 items，维护 `batch_norms: dict[norm_key → id]`：
    1. `rec = records.get(item["id"])`：若存在且 `rec["first_seen_week"] == week` → 保留，`same_week += 1`；若存在且 `< week` → `excluded_seen += 1`，跳过。
    2. 否则 `t = norm_title(item["title"])`：若 `t` 为空 → 保留（视为 new）。
    3. `t in norm_idx` → canonical = `norm_idx[t]`，对应 `records[canonical]`：若 `first_seen_week == week` 且 `canonical == item["id"]` → 已在 1 保留；否则若 `first_seen_week == week` → `dropped_dup += 1`；否则 `excluded_seen += 1`；跳过。
    4. `is_dup_title(t, batch_norms)` 命中 → `dropped_dup += 1`；否则对 `norm_idx` 做模糊匹配 `is_dup_title(t, norm_idx)`：命中旧的 → `excluded_seen += 1`；命中当周的 → `dropped_dup += 1`；命中后跳过。
    5. 否则保留，`new += 1`，`batch_norms[t] = item["id"]`。
  - 注意 `is_dup_title` 返回的是传入 dict 的 key（`norm_title` 字符串），然后用 `id 来源` 判定新旧；实现时为 `norm_idx` 的 value 是 id，所以 `is_dup_title` 直接返回 value 更合适——**签名改为**：`is_dup_title(norm: str, index: dict[str, str], threshold: float = 0.92) -> str | None`，返回命中的 **value**（canonical id 或 `"__batch__"` 标记）。batch 传 `{t: "__batch__"}`。
- `commit(records, week, decisions)`：对每条 `d`：若 `d["id"] in records` → `updated += 1`，更新 `title/url/norm_title/topic/score/status`、`last_seen_week = week`，`watch_until`：有则设、无则 pop；否则 `added += 1`，新建 `{"id", "norm_title", "title", "url", "topic", "score", "status", "first_seen_week": week, "last_seen_week": week}` 并在有 `watch_until` 时加入。
- `watch_list(records, today)`：`[r for r in records.values() if r.get("status") == "watch" and (not r.get("watch_until") or r["watch_until"] >= today)]`。
- `expire(records, today)`：`status == "watch"` 且 `watch_until` 存在且 `< today` → `status = "seen"`、`pop("watch_until")`，计数。
- `write_tsv`：`sanitize = lambda s: " ".join((s or "").split())`；summary 截断到 `max_chars`，超出加 `…`；写 UTF-8，`\t` 连接。
- `main`：argparse 子命令（`check/commit/watch-list/expire`），`--today` 默认 `date.today().isoformat()`；`check` 的 `--out` 写 UTF-8 JSON（`ensure_ascii=False, indent=2`），stdout 同内容。

- [ ] **Step 4: 测试通过**

Run: `python3 -m unittest discover -s tests -v`
Expected: 全部 OK

- [ ] **Step 5: Commit**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
git add ontology-research-tracker
git commit -m "feat: ledger.py with cross-week dedupe, watch list and atomic persistence"
```

---

### Task 5: references 四份文档

**Files:**
- Create: `ontology-research-tracker/references/sources.md`
- Create: `ontology-research-tracker/references/taxonomy.md`
- Create: `ontology-research-tracker/references/report-template.md`
- Create: `ontology-research-tracker/references/troubleshooting.md`
- Create: `ontology-research-tracker/tests/test_references.py`

**Interfaces:**
- Consumes: `collect.DEFAULT_CONFIG`（一致性测试）
- Produces: 四份参考文档；后续 SKILL.md 与报告生成均引用它们。

- [ ] **Step 1: 写一致性测试** `tests/test_references.py`

```python
import sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import collect

class TestReferences(unittest.TestCase):
    def test_all_reference_files_exist(self):
        for f in ["sources.md", "taxonomy.md", "report-template.md", "troubleshooting.md"]:
            self.assertTrue((ROOT / "references" / f).is_file(), f)
            self.assertGreater((ROOT / "references" / f).stat().st_size, 300, f)

    def test_sources_md_lists_every_default_query(self):
        txt = (ROOT / "references" / "sources.md").read_text(encoding="utf-8")
        for q in collect.DEFAULT_CONFIG["arxiv"]["queries"]:
            self.assertIn(q, txt)
        for q in collect.DEFAULT_CONFIG["openalex"]["queries"]:
            self.assertIn(q, txt)
        for q in collect.DEFAULT_CONFIG["hackernews"]["queries"]:
            self.assertIn(q, txt)

    def test_sources_md_has_all_vendors(self):
        txt = (ROOT / "references" / "sources.md").read_text(encoding="utf-8")
        for v in ["Palantir", "OpenAI", "Anthropic", "Google", "Microsoft", "Neo4j", "Graphwise",
                  "Stardog", "TopQuadrant", "W3C", "ISWC", "蚂蚁", "阿里", "华为", "百度", "腾讯", "字节"]:
            self.assertIn(v, txt)

    def test_taxonomy_has_topics_and_scores(self):
        txt = (ROOT / "references" / "taxonomy.md").read_text(encoding="utf-8")
        for k in ["T1", "T2", "T3", "T4", "T5", "T6", "本体构建", "知识表示", "知识图谱", "LLM", "企业知识建模", "评测", "0–5", "0.92"]:
            self.assertIn(k, txt)

    def test_report_template_has_all_sections(self):
        txt = (ROOT / "references" / "report-template.md").read_text(encoding="utf-8")
        for h in ["一、本期核心技术判断", "二、重点论文技术拆解", "三、技术专题进展综述", "四、本期其他值得关注的论文",
                  "五、开源项目与标准进展", "六、头部厂商技术动态解读", "七、企业知识建模选型视角",
                  "八、后续研究方向与验证建议", "九、上期跟踪项更新", "附录 A", "附录 B", "问题与动机", "方法与架构",
                  "实验与结果", "局限与开放问题", "对我方团队的含义"]:
            self.assertIn(h, txt)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest discover -s tests -v`
Expected: FAIL（文件不存在）

- [ ] **Step 3: 写四份文档**

- **sources.md**：信源总表（结构化源 + 各自采集方式/频率限制）、与 `collect.py` 一致的 arXiv/OpenAlex/HN/GitHub 默认查询（arXiv 查询整行照抄 `DEFAULT_CONFIG`）、厂商关注清单（按 spec 5.8 全部列出：Palantir、OpenAI、Anthropic、Google、Microsoft、Meta、AWS、Databricks/Snowflake；Neo4j、Graphwise、Stardog、TopQuadrant、Franz、GraphDB/Protégé/Apache Jena；国内：蚂蚁、阿里、华为、百度、腾讯、字节；标准与会议：W3C OWL/SHACL/RDF-star/SPARQL 1.2、OMG、ISWC、ESWC、K-CAP、FOIS、JIST、Ontology Summit、ACL/EMNLP/NeurIPS KG workshop）、**WebSearch 查询模板**（每家 1 条，带当前月份年份，例如 `Palantir Foundry Ontology release notes {month} {year}`、`OpenAI enterprise knowledge retrieval memory {month} {year}`、`蚂蚁 知识图谱 本体 {month} {year}`）、重点 WebFetch URL 清单（`https://www.palantir.com/docs/foundry/release-notes/{year}`、`https://www.palantir.com/docs/foundry/announcements`、OpenAI RSS、各厂商文档/博客根）、`tracker.config.json` 覆盖示例（增删厂商与阈值）。
- **taxonomy.md**：六个专题标签 **T1 本体构建/学习/匹配/对齐**、**T2 知识表示与语义网**、**T3 知识图谱构建/推理/查询**、**T4 LLM×知识图谱**、**T5 企业知识建模与知识管理**、**T6 评测/数据集/工具与标准**（每项给英文关键词与判定示例）；相关度 **0–5** 评分细则（照抄 spec 5.4，含 OpenAlex 上限 3、同形异义噪音 0–1）；名额（深读 4–6、专题简述 6–12、附录 ≥3）；空白判定：如 arXiv/OpenAlex 同文，以 arXiv 版为准；`0.92` 为标题近似重复阈值说明。
- **report-template.md**：完整照抄 spec 5.6 的骨架（标题行、核心结论、一至九章与附录 A/B），并在每章下方用引用块加「写作要求」（如：第二章每篇必须有「问题与动机 / 方法与架构 / 实验与结果 / 局限与开放问题 / 对我方团队的含义」五个固定字段、300–600 字、实验数字必须来自抓取原文，抓不到全文时在来源行标注「基于摘要，未见全文」；第三章必须写成连贯段落而非列表；第四章只 2–3 句；第六章每条三要素 技术要点/与我们关系/链接；附录 B 必须列出失败源与补采情况、台账计数与 watch 项；篇幅 6000–12000 字、技术分析篇幅明显大于清单）。
- **troubleshooting.md**：逐条降级策略——某源 `error` 非空 → 报告附录 B 如实记录并继续；arXiv 限流/超时 → 查询间隔加到 5s、`max_results` 降到 30 重跑一次；WebFetch 403（Palantir blog 等）→ 改用 WebSearch 摘要并在来源中注明；WebFetch arXiv HTML 失败 → 重试一次 → 仅用摘要并标注；Semantic Scholar / Crossref / Google News 不在采集范围内（分别 429/超时/不可达），不要尝试直连；`tracker.config.json` 损坏会被忽略并回到默认值；`state/seen.jsonl` 损坏（某行非 JSON）→ 跳过该行并警告；GitHub 未认证触发 rate limit（403 + `X-RateLimit-Remaining: 0`）→ 等待下一分钟或设置 `GITHUB_TOKEN` 后重跑该源；cwd 不对导致找不到 `state/` → 确认在 `research-tracker/` 目录运行。

- [ ] **Step 4: 测试通过**

Run: `python3 -m unittest discover -s tests -v`
Expected: 全部 OK

- [ ] **Step 5: Commit**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
git add ontology-research-tracker
git commit -m "docs: add skill references (sources, taxonomy, report template, troubleshooting)"
```

---

### Task 6: SKILL.md 和工作流

**Files:**
- Create: `ontology-research-tracker/SKILL.md`
- Create: `ontology-research-tracker/tests/test_skill.py`

**Interfaces:**
- Consumes: 全部 scripts 与 references
- Produces: 可被 Claude Code 发现的 skill `ontology-research-tracker`

- [ ] **Step 1: 写测试** `tests/test_skill.py`

```python
import re, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

class TestSkillMd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.txt = (ROOT / "SKILL.md").read_text(encoding="utf-8")

    def test_frontmatter(self):
        m = re.match(r"^---\n(.*?)\n---\n", self.txt, re.S)
        self.assertIsNotNone(m)
        fm = m.group(1)
        self.assertIn("name: ontology-research-tracker", fm)
        d = re.search(r"description:\s*(.+)", fm).group(1)
        for kw in ["本体", "知识图谱", "知识工程", "研究跟踪报告", "ontology", "knowledge graph"]:
            self.assertIn(kw, d)
        self.assertLessEqual(len(fm.splitlines()), 4)  # name + description (one line each) + optional metadata

    def test_under_500_lines(self):
        self.assertLess(len(self.txt.splitlines()), 500)

    def test_references_every_script_and_reference_file(self):
        for p in ["scripts/collect.py", "scripts/ledger.py", "references/sources.md", "references/taxonomy.md",
                  "references/report-template.md", "references/troubleshooting.md"]:
            self.assertIn(p, self.txt, p)
            self.assertTrue((ROOT / p).is_file(), p)

    def test_workflow_commands_present(self):
        for s in ["collect.py --days", "ledger.py check", "ledger.py commit", "ledger.py watch-list",
                  "ledger.py expire", "reports/YYYY-Www.md", "reports/partial/", "data/digest/", "tracker.config.json",
                  "--vendor-only", "--topic", "--first", "first_seen_week", "不编造", "未发现"]:
            self.assertIn(s, self.txt, s)

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest discover -s tests -v`
Expected: FAIL（SKILL.md 不存在）

- [ ] **Step 3: 写 `SKILL.md`**

结构（按顺序、控制在 ~200–300 行）：
1. frontmatter：`name: ontology-research-tracker`；`description:` 单行中文+英文触发语（生成/更新本体、知识图谱、知识工程、知识管理、企业知识建模方向的研究跟踪报告/技术报告；每周跟踪；ontology research tracker weekly report；参数 `--days N`、`--first`、`--vendor-only`、`--topic <专题>`）。
2. 定位与读者：团队本体/知识工程研究 + 后续企业知识建模选型；输出是**中文技术报告**（不是资讯周报）。
3. 输入参数解析规则（默认无参、`--first`→30 天、`--days N`、`--vendor-only`、`--topic <T1..T6 或中文名>`）。
4. 路径与约定：脚本用 `~/.claude/skills/ontology-research-tracker/scripts/...`；一切数据相对 cwd；`WEEK=$(date +%G-W%V)`；周报文件名 `reports/$WEEK.md`。
5. 工作流步骤 1–12（照 spec 5.5 展开，含精确命令）：
   - Step 1 准备：读 `state/last_run.json`（不存在→首跑 30 天；`week == $WEEK`→同周重跑，`--since <window_start>`；否则 `--days 7`）；读 `tracker.config.json`（可选）。
   - Step 2 采集：`python3 ~/.claude/skills/ontology-research-tracker/scripts/collect.py --days N --out data/raw/$WEEK.json`；检查 stdout 的 stats。
   - Step 3 去重：`python3 .../ledger.py check --week $WEEK --raw data/raw/$WEEK.json --out data/digest/$WEEK.new.json --tsv data/digest/$WEEK.tsv`。
   - Step 4 初筛：按 TSV 每 ~40 行一批，**并行**派 3–4 个 general-purpose 子智能体（给每个子智能体：批次 TSV 文件路径、`references/taxonomy.md` 路径、输出 JSON schema `[{"id","topic","score","summary_zh"}]`，`summary_zh ≤60 字`，结果写到 `data/digest/$WEEK.batch-<n>.json`）；主智能体合并筛选。
   - Step 5 重点论文拆解：4–6 篇，每篇 WebFetch `https://arxiv.org/abs/<id>` 与 `https://arxiv.org/html/<id>`（失败按 troubleshooting 降级）；按 report-template 五字段写作。
   - Step 6 厂商与标准动态：读 `references/sources.md` 的厂商清单，每家 1 条 WebSearch（模板带当月年份），命中后 WebFetch；OpenAI RSS 与 HN 的结果已在 raw 中；按技术视角写；无动态写「本期无相关动态」。
   - Step 7 上期跟踪：`ledger.py watch-list --week $WEEK`，每项 1 次 WebSearch；结束 `ledger.py expire`。
   - Step 8 研判与成文：核心技术判断（3–5 条，每条 ≥2 条本周证据）、专题综述、选型视角、后续建议。
   - Step 9 写报告：按 `references/report-template.md` 写入 `reports/$WEEK.md`（同周重跑整份覆盖）。
   - Step 10 更新台账：构造 `data/digest/$WEEK.decisions.json`（schema `{"items":[{"id","title","url","topic","score","status","watch_until"?}]}`，`topic` 用 `T1..T6`，`status` ∈ reported/seen/watch/dropped，watch ≤5 条、`watch_until`=4 周后的日期），执行 `python3 .../ledger.py commit --week $WEEK --decisions data/digest/$WEEK.decisions.json`，写 `state/last_run.json` `{run_at, week, window_start, window_end}`（window_start 为本次 collect 的 since，window_end=until）。
   - Step 11 自检：逐条核对链接真实存在于 raw 或 WebSearch/WebFetch 结果、无编造数字、附录 B 计数与 commit 输出一致、技术分析篇幅 > 清单篇幅、模板 9 章齐全。
   - Step 12 局部运行：`--vendor-only` / `--topic` 不读改 `state/*`、不 commit、输出 `reports/partial/$(date +%F)-<mode>.md`。
6. 红线：不编造；没有来源不写；搜索无果写「未发现」；实验数字只引用抓取原文；论文标题保留英文原名加中文要点标题。
7. 调度提示（一行）：可用 `/loop` 或 cron `claude -p "/ontology-research-tracker"`。

- [ ] **Step 4: 测试通过**

Run: `python3 -m unittest discover -s tests -v`
Expected: 全部 OK

- [ ] **Step 5: Commit**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
git add ontology-research-tracker
git commit -m "feat: SKILL.md workflow for technical research tracking report"
```

---

### Task 7: 真实数据验收——跑出第一份技术报告

**Files:**
- 产出（runtime）：`data/raw/2026-W53.json`、`data/digest/2026-W53.*`、`state/seen.jsonl`、`state/sources.json`、`state/last_run.json`、`reports/2026-W53.md`

**Interfaces:**
- Consumes: 全部前面任务的产物
- Produces: 可验收的第一份技术报告与初始化好的台账

- [ ] **Step 1: 冒烟测试采集（真实网络）**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
python3 ~/.claude/skills/ontology-research-tracker/scripts/collect.py --days 30 --out data/raw/2026-W53.json; echo "exit=$?"
```
Expected: `exit=0`；输出的 `stats.per_source` 中至少 4 个源 `error` 为 null（`openai_rss`/`hackernews` 可能为 0 条但无 error）；`items` 数量 > 50；`arxiv` 条目 `published` 全部落在 2026-11-28 ~ 2026-12-28。

- [ ] **Step 2: 按 SKILL.md 完整执行一次工作流（Step 3–11）**

主智能体按 `SKILL.md` 步骤：ledger check → 并行子智能体初筛 → 精读 4–6 篇重点论文（WebFetch abs+HTML）→ 厂商动态 WebSearch/WebFetch（Palantir、OpenAI、Anthropic、Google、Microsoft、Neo4j/Graphwise 等、国内 6 家）→ 撰写并写入 `reports/2026-W53.md` → decisions 文件 → ledger commit → 写 last_run.json → 自检。

- [ ] **Step 3: 验收报告质量**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
grep -c '^## ' reports/2026-W53.md            # 期望 >= 9（一~九 + 附录）
grep -c '](http' reports/2026-W53.md          # 期望 >= 30
wc -m reports/2026-W53.md                     # 期望 >= 6000 字符
grep -c '问题与动机' reports/2026-W53.md        # 期望 >= 4（深读篇数）
grep -c '本期无相关动态' reports/2026-W53.md     # 允许出现（部分厂商）
python3 - <<'EOF'
import json,re
t=open('reports/2026-W53.md',encoding='utf-8').read()
for h in ["一、本期核心技术判断","二、重点论文技术拆解","三、技术专题进展综述","四、本期其他值得关注的论文","五、开源项目与标准进展","六、头部厂商技术动态解读","七、企业知识建模选型视角","八、后续研究方向与验证建议","九、上期跟踪项更新","附录 A","附录 B"]:
    assert h in t, h
recs=[json.loads(l) for l in open('state/seen.jsonl',encoding='utf-8') if l.strip()]
assert len({r['id'] for r in recs})==len(recs), "duplicate ids in ledger"
assert any(r['status']=='reported' for r in recs)
print("ledger ok:", len(recs), "records")
EOF
```
Expected: 全部断言通过。人工（用户）随后可抽查报告中的 3–5 个链接是否真实、数字是否与原文一致。

- [ ] **Step 4: 验证同周重跑幂等**

```bash
python3 ~/.claude/skills/ontology-research-tracker/scripts/ledger.py check --week 2026-W53 --raw data/raw/2026-W53.json | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['stats']); assert d['stats']['new']==0; assert d['stats']['same_week']>0"
```
Expected: `new == 0`，`same_week` ≥ 台账中 `first_seen_week == 2026-W53` 的数量，退出码 0。

- [ ] **Step 5: Commit**

```bash
cd "/Users/liyan/liyan-workspace/research-tracker"
git add reports/2026-W53.md
git commit -m "docs: first ontology & KM research tracking report (2026-W53)"
```

---

## 备注（自检结论）

- **Spec 覆盖**：5.1 布局→T1/T5/T6；5.2 collect.py→T1–T3；5.3 ledger.py→T4；5.4 taxonomy→T5（测试锁定关键词）；5.5 工作流→T6（SKILL.md）；5.6 报告模板→T5（测试锁定 11 个标题与 5 个字段）；5.7 触发边界→T6；5.8 厂商清单→T5 测试锁定全部厂商名；第 6/7 节决定→T3（水位细化）、T4（同周重跑）、T6（watch/局部运行）。真实数据验收→T7。
- **Review Focus 对应测试**：#1→T4 `test_check_same_week_rerun_keeps_reported`；#2→T3 `test_collect_isolates_source_failure`、`test_main_all_sources_fail_exit_1_and_still_writes`；#3→T2 `test_fetch_arxiv_normalizes_id_and_version`、`test_fetch_arxiv_dedupes_across_queries_and_uses_https`；#4→T2 `test_fetch_openalex_handles_missing_fields`；#5→T4 `test_norm_title_cjk`、`test_check_dedupes_same_title_across_sources`、`test_check_fuzzy_title_duplicate`。
- **对 spec 5.2 的可用性修正**：`effective_since` 对任何运行方式都取 `min(global_since, watermark)` 并受 30 天回溯下限约束——比 spec 的「`--since` 忽略水位」更安全；其余与 spec 一致。
