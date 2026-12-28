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

    def test_fetch_arxiv_rejects_html_error_page(self):
        cfg = dict(collect.DEFAULT_CONFIG["arxiv"]); cfg["queries"] = cfg["queries"][:1]
        with self.assertRaises(ValueError):
            collect.fetch_arxiv(cfg, self.SINCE, self.UNTIL,
                                http=fake_http(b"<html><body>rate limited</body></html>"), sleep=lambda s: None)

    def test_fetch_arxiv_rejects_api_error_entry(self):
        cfg = dict(collect.DEFAULT_CONFIG["arxiv"]); cfg["queries"] = cfg["queries"][:1]
        err = b'''<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/api/errors#incorrect_id_format_for_1234</id><title>Error</title>
<summary>incorrect id format</summary></entry></feed>'''
        with self.assertRaises(ValueError):
            collect.fetch_arxiv(cfg, self.SINCE, self.UNTIL, http=fake_http(err), sleep=lambda s: None)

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

if __name__ == "__main__":
    unittest.main()
