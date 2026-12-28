#!/usr/bin/env python3
"""Deterministic source collector for the ontology-research-tracker skill.

Stdlib only (Python 3.9+). All relative paths (config, state, out) are
resolved against the current working directory.
"""
import argparse
import copy
import datetime
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

USER_AGENT = "ontology-research-tracker/1.0 (research aggregator)"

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


def load_config(path="tracker.config.json"):
    """Return DEFAULT_CONFIG deep-copied, with optional per-key overrides."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return cfg
    p = Path(path)
    if not p.is_file():
        return cfg
    try:
        override = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(override, dict):
            raise ValueError("config root must be an object")
    except Exception as exc:  # malformed config must never break a run
        sys.stderr.write(f"warning: ignoring malformed config {path}: {exc}\n")
        return cfg
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(cfg.get(key), dict):
            cfg[key] = {**cfg[key], **val}
        else:
            cfg[key] = val
    return cfg


def in_window(date_str, since, until):
    """True when the ISO date/datetime string falls in [since, until] inclusive."""
    if not date_str:
        return False
    d = date_str[:10]
    return since <= d <= until


def effective_since(global_since, watermark, until, max_lookback_days=30):
    """Per-source window start.

    An explicit global_since (e.g. the stored week window_start on a same-week
    rerun) is always honored as-is. A watermark (last successful end date, or
    the start of a previously failed window) may pull the start earlier than
    global_since, but never further back than the lookback floor.
    """
    floor = (datetime.date.fromisoformat(until)
             - datetime.timedelta(days=max_lookback_days)).isoformat()
    if not watermark:
        return global_since
    return min(global_since, max(watermark, floor))


def http_get(url, timeout=20, retries=1, headers=None):
    """GET url and return the response body bytes; retry `retries` times."""
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    attempts = retries + 1
    last_exc = None
    for i in range(attempts):
        try:
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception as exc:
            last_exc = exc
            if i < attempts - 1:
                time.sleep(1)
    raise last_exc


def make_item(id, source, kind, title, url, published, authors=None, venue="", summary="", meta=None):
    """Build a standardized item dict (fixed 10 fields)."""
    return {
        "id": id,
        "source": source,
        "kind": kind,
        "title": title,
        "url": url,
        "published": published,
        "authors": list(authors or []),
        "venue": venue,
        "summary": summary,
        "meta": dict(meta or {}),
    }


def _dedupe_by_id(items):
    seen = set()
    out = []
    for it in items:
        if it["id"] in seen:
            continue
        seen.add(it["id"])
        out.append(it)
    return out


def _clean_text(raw, limit=1200):
    return " ".join((raw or "").split())[:limit]


ATOM_NS = {"a": "http://www.w3.org/2005/Atom"}
AFEED_TAG = "{http://www.w3.org/2005/Atom}feed"
ARXIV_ID_RE = re.compile(r"^(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})$")


def fetch_arxiv(cfg, since, until, http=http_get, sleep=time.sleep):
    items = []
    queries = cfg.get("queries") or []
    for idx, q in enumerate(queries):
        if idx > 0:
            sleep(cfg.get("sleep", 3.0))
        qs = urllib.parse.urlencode({
            "search_query": q,
            "start": 0,
            "max_results": cfg.get("max_results", 60),
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        })
        body = http("https://export.arxiv.org/api/query?" + qs)
        root = ET.fromstring(body)
        if root.tag != AFEED_TAG:
            raise ValueError("arXiv: response is not an Atom feed (rate-limit or error page?)")
        for entry in root.findall("a:entry", ATOM_NS):
            raw_id = (entry.findtext("a:id", default="", namespaces=ATOM_NS) or "").strip()
            title = _clean_text(entry.findtext("a:title", default="", namespaces=ATOM_NS), 2000)
            if "/api/errors" in raw_id or title.strip().lower() == "error":
                detail = _clean_text(entry.findtext("a:summary", default="", namespaces=ATOM_NS), 300)
                raise ValueError(f"arXiv API error: {detail or title}")
            short = raw_id.rsplit("/abs/", 1)[-1] if "/abs/" in raw_id else ""
            nover = re.sub(r"v\d+$", "", short)
            if not nover or not ARXIV_ID_RE.match(nover):
                continue
            summary = _clean_text(entry.findtext("a:summary", default="", namespaces=ATOM_NS))
            published = (entry.findtext("a:published", default="", namespaces=ATOM_NS) or "")[:10]
            if not in_window(published, since, until):
                continue
            authors = [a.findtext("a:name", default="", namespaces=ATOM_NS)
                       for a in entry.findall("a:author", ATOM_NS)][:5]
            cats = [c.get("term") for c in entry.findall("a:category", ATOM_NS)]
            items.append(make_item(
                id="arxiv:" + nover, source="arxiv", kind="paper", title=title,
                url="https://arxiv.org/abs/" + nover, published=published,
                authors=authors, venue="arXiv", summary=summary,
                meta={"categories": cats},
            ))
    return _dedupe_by_id(items)


def reconstruct_abstract(inv):
    """Rebuild plain text from OpenAlex abstract_inverted_index."""
    if not inv:
        return ""
    pairs = []
    for word, positions in inv.items():
        for pos in positions or []:
            pairs.append((pos, word))
    pairs.sort(key=lambda p: p[0])
    return " ".join(w for _, w in pairs)


def fetch_openalex(cfg, since, until, http=http_get, sleep=time.sleep):
    items = []
    queries = cfg.get("queries") or []
    for q in queries:
        qs = urllib.parse.urlencode({
            "search": q,
            "filter": f"from_publication_date:{since},to_publication_date:{until}",
            "sort": "publication_date:desc",
            "per-page": cfg.get("per_page", 50),
            "mailto": cfg.get("mailto", DEFAULT_CONFIG["mailto"]),
            "select": "id,doi,title,publication_date,authorships,primary_location,type,cited_by_count,abstract_inverted_index",
        })
        data = json.loads(http("https://api.openalex.org/works?" + qs))
        for w in data.get("results") or []:
            wid = (w.get("id") or "").rsplit("/", 1)[-1]
            if not wid:
                continue
            published = (w.get("publication_date") or "")[:10]
            if not in_window(published, since, until):
                continue
            loc = w.get("primary_location") or {}
            url = w.get("doi") or loc.get("landing_page_url") or w.get("id")
            venue = ((loc.get("source") or {}).get("display_name")) or "OpenAlex"
            authors = [a["author"]["display_name"]
                       for a in (w.get("authorships") or [])[:5]
                       if (a.get("author") or {}).get("display_name")]
            items.append(make_item(
                id="openalex:" + wid, source="openalex", kind="paper",
                title=_clean_text(w.get("title") or "", 2000), url=url, published=published,
                authors=authors, venue=venue,
                summary=_clean_text(reconstruct_abstract(w.get("abstract_inverted_index"))),
                meta={"cited_by_count": w.get("cited_by_count", 0), "type": w.get("type")},
            ))
    return _dedupe_by_id(items)


def fetch_openai_rss(cfg, since, until, http=http_get, sleep=time.sleep):
    items = []
    root = ET.fromstring(http(cfg.get("url", DEFAULT_CONFIG["openai_rss"]["url"])))
    for item in root.iter("item"):
        link = (item.findtext("link") or "").strip()
        pub_raw = (item.findtext("pubDate") or "").strip()
        try:
            published = email.utils.parsedate_to_datetime(pub_raw).strftime("%Y-%m-%d")
        except Exception:
            continue
        if not in_window(published, since, until):
            continue
        desc = html.unescape(re.sub(r"<[^>]+>", " ", item.findtext("description") or ""))
        title = _clean_text(item.findtext("title") or "", 500)
        items.append(make_item(
            id="openai:" + hashlib.sha1(link.encode("utf-8")).hexdigest()[:12],
            source="openai_rss", kind="news", title=title, url=link, published=published,
            authors=[], venue="OpenAI News", summary=_clean_text(desc),
        ))
    return _dedupe_by_id(items)


def fetch_hackernews(cfg, since, until, http=http_get, sleep=time.sleep):
    items = []
    since_ts = int(datetime.datetime.strptime(since, "%Y-%m-%d")
                   .replace(tzinfo=datetime.timezone.utc).timestamp())
    for q in cfg.get("queries") or []:
        qs = urllib.parse.urlencode({
            "query": q, "tags": "story",
            "numericFilters": f"created_at_i>{since_ts}", "hitsPerPage": 30,
        })
        data = json.loads(http("https://hn.algolia.com/api/v1/search_by_date?" + qs))
        for h in data.get("hits") or []:
            if (h.get("points") or 0) < cfg.get("min_points", 20):
                continue
            if not in_window(h.get("created_at") or "", since, until):
                continue
            story = html.unescape(re.sub(r"<[^>]+>", " ", h.get("story_text") or ""))
            summary = _clean_text(" ".join([h.get("title") or "", story.strip()]))
            items.append(make_item(
                id="hn:" + str(h.get("objectID")), source="hackernews", kind="forum",
                title=_clean_text(h.get("title") or "", 500),
                url=h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                published=(h.get("created_at") or "")[:10], authors=[], venue="Hacker News",
                summary=summary,
                meta={"points": h.get("points"), "num_comments": h.get("num_comments"), "query": q},
            ))
    return _dedupe_by_id(items)


def fetch_github(cfg, since, until, http=http_get, sleep=time.sleep):
    items = []
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for idx, q_tpl in enumerate(cfg.get("queries") or []):
        if idx > 0:
            sleep(cfg.get("sleep", 2.0))
        q = q_tpl.format(since=since, min_stars=cfg.get("min_stars", 10))
        qs = urllib.parse.urlencode({"q": q, "sort": "stars", "order": "desc", "per_page": 20})
        data = json.loads(http("https://api.github.com/search/repositories?" + qs, headers=headers))
        for it in data.get("items") or []:
            full = it.get("full_name") or ""
            if not full:
                continue
            published = (it.get("pushed_at") or it.get("updated_at") or it.get("created_at") or "")[:10]
            if not in_window(published, since, until):
                continue
            topics = it.get("topics") or []
            summary = _clean_text(" ".join(filter(None, [
                it.get("description") or "",
                ("Topics: " + ", ".join(topics)) if topics else "",
            ])))
            items.append(make_item(
                id="github:" + full, source="github", kind="repo",
                title=full, url=it.get("html_url") or ("https://github.com/" + full),
                published=published,
                authors=[(it.get("owner") or {}).get("login", "")], venue="GitHub",
                summary=summary,
                meta={
                    "stars": it.get("stargazers_count", 0), "forks": it.get("forks_count", 0),
                    "language": it.get("language"),
                    "created_at": (it.get("created_at") or "")[:10],
                    "pushed_at": (it.get("pushed_at") or "")[:10],
                    "query": q,
                },
            ))
    return _dedupe_by_id(items)


FETCHERS = {
    "arxiv": fetch_arxiv,
    "openalex": fetch_openalex,
    "openai_rss": fetch_openai_rss,
    "hackernews": fetch_hackernews,
    "github": fetch_github,
}


SOURCE_ORDER = ["arxiv", "openalex", "openai_rss", "hackernews", "github"]


def load_watermarks(path):
    """Per-source last-successful-date map; missing/bad file -> {}."""
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("watermarks root must be an object")
        return {str(k): str(v) for k, v in data.items()}
    except Exception as exc:
        sys.stderr.write(f"warning: ignoring malformed watermark file {path}: {exc}\n")
        return {}


def save_watermarks(path, watermarks):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(p) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(watermarks, f, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(tmp, p)


def collect(cfg, since, until, sources=None, watermarks=None, http=http_get, sleep=time.sleep):
    """Run every enabled source, isolating failures; merge items deduped by id."""
    per_source = {}
    all_items = []
    seen_ids = set()
    for src in SOURCE_ORDER:
        if src not in FETCHERS:
            continue
        src_cfg = cfg.get(src) or {}
        if not src_cfg.get("enabled", True):
            continue
        if sources is not None and src not in sources:
            continue
        eff = effective_since(since, (watermarks or {}).get(src), until,
                              cfg.get("max_lookback_days", 30))
        run_cfg = dict(src_cfg)
        run_cfg.setdefault("mailto", cfg.get("mailto", DEFAULT_CONFIG["mailto"]))
        err = None
        try:
            items = FETCHERS[src](run_cfg, eff, until, http=http, sleep=sleep) or []
        except Exception as exc:
            items = []
            err = f"{type(exc).__name__}: {exc}"
        per_source[src] = {"fetched": len(items), "effective_since": eff, "error": err}
        for it in items:
            if it["id"] in seen_ids:
                continue
            seen_ids.add(it["id"])
            all_items.append(it)
    return {
        "run_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "window": {"since": since, "until": until},
        "stats": {"per_source": per_source},
        "items": all_items,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Collect ontology/KM research sources into one JSON file.")
    ap.add_argument("--days", type=int, default=7, help="window length in days (default 7)")
    ap.add_argument("--since", help="window start YYYY-MM-DD (overrides --days)")
    ap.add_argument("--until", help="window end YYYY-MM-DD (default today)")
    ap.add_argument("--out", required=True, help="output JSON path")
    ap.add_argument("--sources", help="comma-separated subset of sources")
    ap.add_argument("--config", default="tracker.config.json", help="optional override config")
    ap.add_argument("--state", default="state/sources.json", help="watermark file")
    ap.add_argument("--no-watermark", action="store_true", help="ignore/do not update watermarks")
    args = ap.parse_args(argv)

    until = args.until or datetime.date.today().isoformat()
    since = args.since or (datetime.date.fromisoformat(until)
                           - datetime.timedelta(days=args.days)).isoformat()
    sources = [s.strip() for s in args.sources.split(",") if s.strip()] if args.sources else None

    cfg = load_config(args.config)
    wm = {} if args.no_watermark else load_watermarks(args.state)
    out = collect(cfg, since, until, sources=sources, watermarks=wm or None)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    per_source = out["stats"]["per_source"]
    if not args.no_watermark:
        for src, st in per_source.items():
            if st["error"] is None:
                wm[src] = until
            elif src not in wm:
                # Failed source with no prior watermark: remember the start of
                # the failed window so the next run catches up from there.
                wm[src] = st["effective_since"]
        if wm:
            save_watermarks(args.state, wm)

    sys.stdout.write(json.dumps({
        "out": str(out_path), "items": len(out["items"]),
        "window": out["window"], "stats": out["stats"],
    }, ensure_ascii=False) + "\n")
    return 0 if any(st["error"] is None for st in per_source.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
