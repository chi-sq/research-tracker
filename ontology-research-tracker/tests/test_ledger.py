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
            with open(tsv, encoding="utf-8") as f:
                lines = f.read().splitlines()
            self.assertEqual(lines[0], "id\tpublished\tsource\ttitle\tsummary")
            cols = lines[1].split("\t")
            self.assertEqual(len(cols), 5)
            self.assertLessEqual(len(cols[4]), 11)  # "line1 line2..." truncated <= 8 chars + ellipsis tolerance
            self.assertNotIn("\n", lines[1])

if __name__ == "__main__":
    unittest.main()
