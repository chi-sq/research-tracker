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
