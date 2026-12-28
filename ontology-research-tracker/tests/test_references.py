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

    def test_config_example_is_valid_json_and_documents_vendor_overrides(self):
        import json, re
        txt = (ROOT / "references" / "sources.md").read_text(encoding="utf-8")
        m = re.search(r"```json\n(.*?)\n```", txt, re.S)
        self.assertIsNotNone(m)
        cfg = json.loads(m.group(1))
        self.assertIn("vendors_add", cfg)
        self.assertIn("vendors_remove", cfg)
        self.assertIn("vendors_remove", txt)
        sk = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("vendors_add", sk)
        self.assertIn("vendors_remove", sk)

if __name__ == "__main__":
    unittest.main()
