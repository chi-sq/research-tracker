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

    def test_explicit_window_start_not_clamped_by_floor(self):
        # same-week rerun on the next day: explicit --since (stored window_start) must be honored
        self.assertEqual(collect.effective_since("2026-11-28", "2026-12-28", "2026-12-29"), "2026-11-28")
        self.assertEqual(collect.effective_since("2026-11-28", None, "2026-12-29"), "2026-11-28")


class TestLoadConfig(unittest.TestCase):
    def test_missing_file_returns_defaults(self):
        cfg = collect.load_config("/nonexistent/tracker.config.json")
        self.assertEqual(cfg["hackernews"]["min_points"], 20)

    def test_override_merges_per_source(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tracker.config.json")
            with open(p, "w") as f:
                json.dump({"hackernews": {"min_points": 5}, "extra": {"x": 1}}, f)
            cfg = collect.load_config(p)
            self.assertEqual(cfg["hackernews"]["min_points"], 5)
            self.assertIn("queries", cfg["hackernews"])  # defaults kept
            self.assertEqual(cfg["extra"], {"x": 1})

    def test_invalid_json_falls_back(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tracker.config.json")
            with open(p, "w") as f:
                f.write("{not json")
            cfg = collect.load_config(p)
            self.assertEqual(cfg["arxiv"]["max_results"], 60)


class TestHttpGet(unittest.TestCase):
    def test_retries_once_then_raises(self):
        calls = []

        def boom(req, timeout=None):
            calls.append(1)
            raise OSError("timeout")

        with mock.patch("collect.urllib.request.urlopen", side_effect=boom):
            with self.assertRaises(OSError):
                collect.http_get("https://example.org", timeout=1, retries=1)
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
