#!/usr/bin/env python3
"""Deterministic source collector for the ontology-research-tracker skill.

Stdlib only (Python 3.9+). All relative paths (config, state, out) are
resolved against the current working directory.
"""
import copy
import datetime
import json
import sys
import time
import urllib.request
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
    """Per-source window start: the earlier of global_since and the source's
    last-successful watermark, never further back than the lookback floor."""
    floor = (datetime.date.fromisoformat(until)
             - datetime.timedelta(days=max_lookback_days)).isoformat()
    base = min(global_since, watermark) if watermark else global_since
    return max(base, floor)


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


def main(argv=None):
    return 0


if __name__ == "__main__":
    sys.exit(main())
