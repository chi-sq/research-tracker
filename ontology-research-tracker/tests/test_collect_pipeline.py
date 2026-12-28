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
            with open(state, "w") as f:
                json.dump({"arxiv": "2026-12-10", "hackernews": "2026-12-01"}, f)
            fake = {"arxiv": mock.Mock(return_value=[item("arxiv:2612.1")]), "hackernews": mock.Mock(side_effect=RuntimeError("x"))}
            with mock.patch.dict(collect.FETCHERS, fake, clear=True), mock.patch("sys.stdout", new_callable=io.StringIO):
                code = collect.main(["--days", "3", "--until", "2026-12-28", "--out", out, "--state", state])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(out))
            with open(state) as f:
                wm = json.load(f)
            self.assertEqual(wm["arxiv"], "2026-12-28")
            self.assertEqual(wm["hackernews"], "2026-12-01")

    def test_same_week_rerun_next_day_keeps_window_start(self):
        seen = {}
        def fake_arxiv(cfg, since, until, http=None, sleep=None):
            seen["since"] = since; return [item("arxiv:2612.1")]
        with mock.patch.dict(collect.FETCHERS, {"arxiv": fake_arxiv}, clear=True):
            collect.collect(self.cfg(), "2026-11-28", "2026-12-29", watermarks={"arxiv": "2026-12-28"},
                            http=lambda *a, **k: b"", sleep=lambda s: None)
        self.assertEqual(seen["since"], "2026-11-28")

    def test_failed_first_run_source_catches_up_next_week(self):
        with tempfile.TemporaryDirectory() as d:
            state = os.path.join(d, "sources.json"); out = os.path.join(d, "raw.json")
            with mock.patch.dict(collect.FETCHERS, {"arxiv": mock.Mock(side_effect=RuntimeError("down"))}, clear=True), \
                 mock.patch("sys.stdout", new_callable=io.StringIO):
                code = collect.main(["--days", "8", "--until", "2026-12-28", "--out", out,
                                     "--sources", "arxiv", "--state", state])
            self.assertEqual(code, 1)
            with open(state) as f:
                self.assertEqual(json.load(f)["arxiv"], "2026-12-20")  # failed window start kept as watermark
            got = {}
            def fake_arxiv(cfg, since, until, http=None, sleep=None):
                got["since"] = since; return []
            with mock.patch.dict(collect.FETCHERS, {"arxiv": fake_arxiv}, clear=True), \
                 mock.patch("sys.stdout", new_callable=io.StringIO):
                code = collect.main(["--days", "7", "--until", "2027-01-04", "--out", out,
                                    "--sources", "arxiv", "--state", state])
            self.assertEqual(code, 0)
            self.assertEqual(got["since"], "2026-12-20")
            with open(state) as f:
                self.assertEqual(json.load(f)["arxiv"], "2027-01-04")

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
