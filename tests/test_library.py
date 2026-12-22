import json
import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote

from scripts.render_exam_pages import ROOT, RELEASES, SITE, readme_slots, render


class LibraryTest(unittest.TestCase):
    def test_downloads_and_statistics(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            home = output / "index.html"
            home.write_text('<nav></nav><script id="metrics-data"></script>')
            data = {"download_slots": [{"id": "annual2027.core", "points": [{"total": 91}, {"total": 92}]}],
                    "current_assets": [{"tag": "exams-2027", "name": "2027-math-politics-english.zip",
                                        "downloads": 3}]}
            (output / "snapshot.json").write_text(json.dumps(data))
            render(output, "G-TEST")
            self.assertIn("download-analytics-enabled", home.read_text())
            render(output)
            html = home.read_text()
            self.assertNotIn("download-analytics-enabled", html)
            stats = (output / "analystic/index.html").read_text()
            self.assertIn('id="metrics-data"', stats)
            self.assertIn('href="../">资料首页', stats)
            self.assertNotIn('id="metrics-data"', html)
            self.assertIn('./analystic/', html)
            self.assertIn('location.search+location.hash', (output / "stats.html").read_text())
            self.assertIn(f"<loc>{SITE}/</loc>", (output / "sitemap.xml").read_text())
            catalog = json.loads(re.search(r'id="catalog">(.*?)</script>', html)[1])
            def schema(page):
                return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page)[1])

            self.assertEqual(schema(html)["url"], SITE + "/")
            self.assertIn("<title>2028 考研资料", html)
            titles = set()
            for path in output.glob("*/*/index.html"):
                page = path.read_text()
                title = re.search("<title>(.*?)</title>", page)[1]
                self.assertNotIn(title, titles)
                titles.add(title)
                url = SITE + "/" + path.parent.relative_to(output).as_posix() + "/"
                self.assertEqual(schema(page)["url"], url)
                self.assertEqual(schema(page)["breadcrumb"]["itemListElement"][-1]["item"], url)
            annual = (output / "catalog/annual2027/index.html").read_text()
            self.assertIn("2027 考研真题与答案详解", annual)
            self.assertIn("考后回忆整理版", annual)
            expected = readme_slots((ROOT / "README.md").read_text())
            self.assertEqual(len(catalog["items"]), len(expected))
            for item in catalog["items"]:
                self.assertTrue(item["url"].startswith(RELEASES + "/download/"))
                self.assertEqual(expected[tuple(unquote(item["url"]).rsplit("/", 2)[1:])], item["id"])
            counts = {item["id"]: item["count"] for item in catalog["items"]}
            self.assertEqual(counts["annual2027.core"], 92)
            for paths in catalog["previews"].values():
                for path in paths:
                    self.assertTrue((output / path).is_file())
            for key, title in catalog["titles"].items():
                page = (output / "catalog" / key / "index.html").read_text()
                self.assertIn(f"<h1>{title}</h1>", page)
                self.assertIn(f'href="{SITE}/catalog/{key}/"', page)
                self.assertNotIn("<dialog", page)
                self.assertIn(f'href="./catalog/{key}/"', html)
                listing = schema(page)["mainEntity"]["itemListElement"]
                self.assertTrue(listing)
                self.assertEqual([row["url"] for row in listing],
                                 [SITE + "/resources/" + item["id"] + "/" for item in catalog["items"]
                                  if key in item["groups"]])
                for row in listing:
                    self.assertIn(row["url"].replace(SITE, "../.."), page)
            for item in catalog["items"]:
                page = (output / "resources" / item["id"] / "index.html").read_text()
                payload = json.loads(re.search(r'id="catalog">(.*?)</script>', page)[1])
                self.assertEqual(payload["items"], [item])
                self.assertIn(f'href="../../catalog/{item["group"]}/"', page)
                for child in item.get("members", []):
                    self.assertIn(f'href="../../resources/{child["id"]}/"', page)
                    child_page = (output / "resources" / child["id"] / "index.html").read_text()
                    self.assertIn(f'href="{item["url"]}">下载整包 ZIP', child_page)
                    self.assertEqual(schema(child_page)["mainEntity"]["numberOfPages"], child["pdf"]["total"])
                if item["url"].endswith(".pdf"):
                    sample = item["pdf"]
                    directory = output / "samples" / sample["key"]
                    self.assertTrue((directory / "cover.webp").is_file())
                    self.assertTrue(sample["years"])
                    self.assertGreaterEqual(len(set(sample["pages"])), min(10, sample["total"]))
                    for number in sample["pages"]:
                        self.assertTrue(1 <= number <= sample["total"])
                        self.assertTrue((directory / f"{number}.webp").is_file())
