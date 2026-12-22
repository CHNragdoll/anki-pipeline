import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

helper = Path(__file__).resolve().parents[1] / "apps/star-roster/google_reports.py"
spec = importlib.util.spec_from_file_location("star_google_reports", helper)
reports = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reports)


class SiteSearchTest(unittest.TestCase):
    def test_queries_are_grouped_by_property_not_page_or_day(self):
        total = {"impressions": 120, "clicks": 8, "position": 4.3, "ctr": 8 / 120}
        keyword = dict(total, keys=["考研真题"], impressions=80, position=3.5, ctr=0.1)
        for site in reports.SEARCH_SITES.values():
            def request(endpoint, *, token, body):
                self.assertIn("/sites/" + quote(site, safe="") + "/", endpoint)
                self.assertEqual(body["startDate"], "2026-12-01")
                self.assertEqual(body["endDate"], "2026-12-07")
                self.assertIn(body["dimensions"], [[], ["query"]])
                return {"rows": [keyword if body["dimensions"] else total]}

            with patch.object(reports, "request", request):
                data = reports.search_reports("test", 7, ("2026-12-01", "2026-12-07"), site)
            self.assertEqual(data["site"], site)
            self.assertEqual(data["total"], total)
            self.assertEqual(data["queries"], [keyword])

    def test_empty_and_legacy_reports(self):
        with patch.object(reports, "request", return_value={}):
            data = reports.search_reports("test", 28, website=reports.SITE)
            self.assertIsNone(data["total"])
            self.assertEqual(data["queries"], [])
            self.assertEqual(reports.search_reports("test", 28), {"days": [], "pages": [], "queries": []})

    def test_query_pagination(self):
        def request(endpoint, *, token, body):
            if not body["dimensions"]:
                return {}
            if body["startRow"] == 0:
                return {"rows": [{}] * body["rowLimit"]}
            self.assertEqual(body["startRow"], 25000)
            return {"rows": [{"keys": ["末行"]}]}

        with patch.object(reports, "request", request):
            data = reports.search_reports("test", 90, website=reports.SITE)
        self.assertEqual(len(data["queries"]), 25001)
        self.assertEqual(data["queries"][-1]["keys"], ["末行"])
