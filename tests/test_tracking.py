"""TEST inputs only: verify tracking presentation, public input and archives."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import importlib.util
spec = importlib.util.spec_from_file_location("daily_site", Path(__file__).resolve().parents[1] / "tools/site.py")
daily_site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daily_site)


class TrackingTests(unittest.TestCase):
    def write(self, root, name, order, date, **extra):
        source = {"schema_version": 1, "order": order, "title": name, "kind": "事件",
                  "summary": "TEST 目前的认识",
                  "updates": [{"id": "test-step", "date": date, "title": "TEST 进展",
                               "body": "TEST 不需要先上日报。",
                               "sources": [{"label": "TEST 来源", "url": "https://example.org/evidence"}], **extra}]}
        path = root / "tracking" / (name + ".json")
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(source), encoding="utf-8")
        return source

    def test_only_current_updates_float_above_stable_order(self):
        import tracking
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "old-first", 10, "2099-01-01")
            self.write(root, "old-second", 20, "2099-01-02")
            self.write(root, "fresh", 40, "2099-01-03", recorded_on="2099-01-05")
            cards = list(tracking.drafts(root))
            issue = {"date": "2099-01-05", "html": "editions/today.html"}
            week = {"date": "2099-01-04", "html": "research/2099-01-04/index.html"}
            out = daily_site.render([issue], [week], cards)
            self.assertIn("右滑进追踪", out)
            self.assertIn('href="tracking/fresh/index.html#test-step"', out)
            self.assertLess(out.index("tracking/fresh"), out.index("tracking/old-first"))
            self.assertLess(out.index("tracking/old-first"), out.index("tracking/old-second"))
            self.assertEqual(out.count('class="tracking-badge"'), 1)
            self.assertIn('href="research/2099-01-04/index.html"', out)
            self.assertIn('id="research-archive"', out)
            self.assertNotIn('class="tracking-badge"', daily_site.render([{**issue, "date": "2099-01-06"}], [week], cards))

    def test_detail_keeps_sources_and_stable_return(self):
        import tracking
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "sample", 10, "2099-01-01")
            card, = tracking.drafts(root)
            html = tracking.render(card)
            self.assertIn('id="test-step"', html)
            self.assertIn('href="https://example.org/evidence"', html)
            self.assertIn('href="../../index.html#research"', html)

    def test_private_field_and_nonweb_scheme_rejected(self):
        import tracking
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = self.write(root, "sample", 10, "2099-01-01")
            for bad in ({**source, "internal_questions": []}, {**source, "updates": [
                {**source["updates"][0], "sources": [{"label": "TEST", "url": "obsidian://note"}]}]}):
                (root / "tracking/sample.json").write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError):
                    list(tracking.drafts(root))
