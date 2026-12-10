"""Test public research rendering without importing private inputs."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import research
spec = importlib.util.spec_from_file_location("site_builder", Path(__file__).resolve().parents[1] / "tools/site.py")
site_builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_builder)


def issue():
    return {"schema_version": 1, "issue_date": "2099-02-05", "period": "2099-02-01—05",
            "items": [{"id": "test", "category": "TEST", "title": "TEST 研究",
                       "sections": [{"heading": "TEST 发现", "body": "TEST 研究正文。"}],
                       "sources": [{"label": "TEST 来源", "url": "https://example.org/report"}], "components": []}]}


class ResearchTests(unittest.TestCase):
    def test_public_reader_keeps_exact_copy_and_compact_masthead(self):
        out = research.render(issue())
        self.assertIn('>Research Weekly</h1>', out)
        self.assertIn('<span>Agent 记忆研究 · 2099-02-01—05</span>', out)
        self.assertIn('href="#p0">回到本期目录</a>', out)
        self.assertIn('href="../../index.html#research-archive">回到往期目录</a>', out)
        self.assertIn('data-edge-href="../../index.html#research"', out)
        self.assertIn('href="https://example.org/report"', out)
        self.assertIn('TEST 研究正文。', out)

    def test_front_page_keeps_canonical_and_archive_links_without_js(self):
        text = site_builder.render([{"date": "2099-02-05", "html": "editions/2099-02-05/issue.html"}],
                                   [{"date": "2099-02-05", "html": "research/2099-02-05/index.html"},
                                    {"date": "2099-01-29", "html": "research/2099-01-29/index.html"}])
        self.assertIn('id="daily-archive"', text)
        self.assertIn('id="research-archive"', text)
        self.assertIn('>Agent 记忆研究</', text)
        self.assertIn('href="research/2099-02-05/index.html"', text)
        self.assertIn('href="research/2099-01-29/index.html" data-issue-date="2099-01-29">', text)
        self.assertIn('href="editions/2099-02-05/issue.html"', text)
        module = re.search(r'<section id="research" data-panel>.*?</section>', text, re.S)[0]
        archive = re.search(r'<section id="research-archive" data-panel>.*?</section>', text, re.S)[0]
        self.assertNotIn('回到首页', module)
        self.assertIn('class="archive-up"', archive)
        self.assertIn('href="#research">回到研究目录</a>', archive)
        self.assertNotIn('字体试排', text)
        self.assertNotIn('<iframe src=', text, "最新一期不应阻塞首页加载")

    def test_private_fields_and_local_links_rejected(self):
        sample = issue()
        sample["notes"] = "TEST 不公开"
        with self.assertRaises(ValueError):
            research.render(sample)
        sample = issue()
        sample["items"][0]["sections"][0]["body"] = "[TEST](file:///private.txt)"
        with self.assertRaises(ValueError):
            research.render(sample)


if __name__ == "__main__":
    unittest.main()
