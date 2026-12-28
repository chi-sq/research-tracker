#!/usr/bin/env python3
"""Cross-week dedupe ledger for the ontology-research-tracker skill.

Stdlib only (Python 3.9+). Relative paths are resolved against cwd.
"""
import argparse
import datetime
import difflib
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_STATE = "state/seen.jsonl"


def norm_title(title):
    """Lowercase, keep ASCII alphanumerics + CJK, drop everything else."""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", (title or "").lower())


def load_seen(path):
    """Read JSONL records into {id: record}; missing file -> {}."""
    p = Path(path)
    if not p.is_file():
        return {}
    records = {}
    with open(p, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                records[rec["id"]] = rec
            except Exception as exc:
                sys.stderr.write(f"warning: skipping malformed ledger line {lineno}: {exc}\n")
    return records


def save_seen(path, records):
    """Atomically rewrite the JSONL ledger."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(p) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for rec in records.values():
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    os.replace(tmp, p)


def is_dup_title(norm, index, threshold=0.92):
    """Return the value whose key matches `norm` exactly or fuzzily, else None.

    `index` maps normalized titles to a canonical id (or a marker string like
    "__batch__"). Length ratio > 15% is rejected before SequenceMatcher runs.
    """
    if not norm or not index:
        return None
    for cand, val in index.items():
        if cand == norm:
            return val
        la, lb = len(norm), len(cand)
        if max(la, lb) == 0:
            continue
        if abs(la - lb) / max(la, lb) > 0.15:
            continue
        if difflib.SequenceMatcher(None, norm, cand).ratio() >= threshold:
            return val
    return None


def check_week(records, week, items):
    """Filter raw items to those to include in report for `week`.

    Rules: an id already in the ledger is kept only when first seen this week
    (same-week rerun keeps already-reported items); titles matching the ledger
    or an earlier kept item are dropped as duplicates / already seen.
    """
    norm_idx = {r["norm_title"]: r["id"] for r in records.values() if r.get("norm_title")}
    batch_norms = {}
    kept = []
    stats = {"total": len(items), "new": 0, "same_week": 0, "excluded_seen": 0, "dropped_dup": 0}
    for item in items:
        rec = records.get(item["id"])
        if rec is not None:
            if rec.get("first_seen_week") == week:
                kept.append(item)
                stats["same_week"] += 1
            else:
                stats["excluded_seen"] += 1
            continue
        t = norm_title(item.get("title") or "")
        if not t:
            kept.append(item)
            stats["new"] += 1
            continue
        canonical = norm_idx.get(t)
        if canonical is not None:
            if records[canonical].get("first_seen_week") == week:
                stats["dropped_dup"] += 1
            else:
                stats["excluded_seen"] += 1
            continue
        if is_dup_title(t, batch_norms):
            stats["dropped_dup"] += 1
            continue
        hit = is_dup_title(t, norm_idx)
        if hit is not None:
            if records[hit].get("first_seen_week") == week:
                stats["dropped_dup"] += 1
            else:
                stats["excluded_seen"] += 1
            continue
        kept.append(item)
        stats["new"] += 1
        batch_norms[t] = item["id"]
    return kept, stats


def commit(records, week, decisions):
    """Upsert decision records into `records` in place; return counts."""
    added = updated = 0
    for d in decisions:
        rid = d["id"]
        if rid in records:
            rec = records[rid]
            updated += 1
        else:
            rec = {"id": rid, "first_seen_week": week}
            records[rid] = rec
            added += 1
        rec.update({
            "norm_title": norm_title(d.get("title") or ""),
            "title": d.get("title") or "",
            "url": d.get("url") or "",
            "topic": d.get("topic") or "",
            "score": d.get("score"),
            "status": d.get("status") or "seen",
            "last_seen_week": week,
        })
        if d.get("watch_until"):
            rec["watch_until"] = d["watch_until"]
        else:
            rec.pop("watch_until", None)
    return {"added": added, "updated": updated}


def watch_list(records, today):
    """Active watch entries: status=watch and not yet expired."""
    return [r for r in records.values()
            if r.get("status") == "watch"
            and (not r.get("watch_until") or r["watch_until"] >= today)]


def expire(records, today):
    """Downgrade expired watch entries to seen in place; return count."""
    n = 0
    for r in records.values():
        if r.get("status") == "watch" and r.get("watch_until") and r["watch_until"] < today:
            r["status"] = "seen"
            r.pop("watch_until", None)
            n += 1
    return n


def write_tsv(items, path, max_chars=400):
    """Write digest TSV: id, published, source, title, summary(<=max_chars)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)

    def san(s):
        return " ".join((s or "").split())

    with open(p, "w", encoding="utf-8") as f:
        f.write("id\tpublished\tsource\ttitle\tsummary\n")
        for it in items:
            summary = san(it.get("summary"))
            if len(summary) > max_chars:
                summary = summary[:max_chars] + "…"
            f.write("\t".join([
                it.get("id", ""), it.get("published", ""), it.get("source", ""),
                san(it.get("title")), summary,
            ]) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ledger for cross-week research tracking dedupe.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="filter raw items down to this week's items")
    c.add_argument("--week", required=True)
    c.add_argument("--raw", required=True)
    c.add_argument("--out")
    c.add_argument("--tsv")
    c.add_argument("--state", default=DEFAULT_STATE)

    cm = sub.add_parser("commit", help="upsert decisions into the ledger")
    cm.add_argument("--week", required=True)
    cm.add_argument("--decisions", required=True)
    cm.add_argument("--state", default=DEFAULT_STATE)

    wl = sub.add_parser("watch-list", help="list active watch entries")
    wl.add_argument("--today", default=datetime.date.today().isoformat())
    wl.add_argument("--state", default=DEFAULT_STATE)

    ex = sub.add_parser("expire", help="expire watch entries past watch_until")
    ex.add_argument("--today", default=datetime.date.today().isoformat())
    ex.add_argument("--state", default=DEFAULT_STATE)

    args = ap.parse_args(argv)

    if args.cmd == "check":
        with open(args.raw, encoding="utf-8") as f:
            raw = json.load(f)
        records = load_seen(args.state)
        kept, stats = check_week(records, args.week, raw.get("items") or [])
        result = {"week": args.week, "stats": stats, "items": kept}
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            with open(out_p, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
        if args.tsv:
            write_tsv(kept, args.tsv)
        sys.stdout.write(json.dumps({"week": args.week, "stats": stats}, ensure_ascii=False) + "\n")
        return 0

    if args.cmd == "commit":
        with open(args.decisions, encoding="utf-8") as f:
            data = json.load(f)
        decisions = data.get("items", []) if isinstance(data, dict) else data
        records = load_seen(args.state)
        counts = commit(records, args.week, decisions)
        save_seen(args.state, records)
        sys.stdout.write(json.dumps(counts, ensure_ascii=False) + "\n")
        return 0

    if args.cmd == "watch-list":
        records = load_seen(args.state)
        sys.stdout.write(json.dumps(watch_list(records, args.today), ensure_ascii=False, indent=2) + "\n")
        return 0

    if args.cmd == "expire":
        records = load_seen(args.state)
        n = expire(records, args.today)
        if n:
            save_seen(args.state, records)
        sys.stdout.write(json.dumps({"expired": n}, ensure_ascii=False) + "\n")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
