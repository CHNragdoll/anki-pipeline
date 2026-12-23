import json
import re
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from urllib.parse import unquote

from scripts.render_exam_pages import FEATURED, ROOT, RELEASES, SITE, readme_slots, render


class LibraryTest(unittest.TestCase):
    def test_downloads_and_statistics(self):
        extra = ("resources/politics.anki/", "政治", "政治原卡", "多选题", None)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            home = output / "index.html"
            home.write_text('<nav></nav><script id="metrics-data"></script>')
            data = {"download_slots": [{"id": "annual2027.core", "points": [{"total": 91}, {"total": 92}]}],
                    "current_assets": [{"tag": "exams-2027", "name": "2027-math-politics-english.zip",
                                        "downloads": 3}]}
            (output / "snapshot.json").write_text(json.dumps(data))
            with patch("scripts.render_exam_pages.FEATURED", FEATURED[:4] + (extra,)):
                render(output, "G-TEST")
            for page, limit in [("index.html", 4), ("catalog/featured/index.html", 5)]:
                cards = (output / page).read_text().split('<div class="features">')[1].split("</div>")[0]
                self.assertEqual(cards.count("<a href="), limit)
                self.assertEqual("政治原卡" in cards, limit == 5)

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
            self.assertEqual(SITE, "https://kaoyan.dad.ac.cn")
            urls = (output / "sitemap.txt").read_text().splitlines()
            self.assertEqual(urls, re.findall(r"<loc>(.*?)</loc>", (output / "sitemap.xml").read_text()))
            self.assertEqual(urls[0], SITE + "/")
            self.assertTrue(all(url.startswith(SITE + "/") for url in urls))
            for key in ("math", "politics", "english", "cs408", "management199", "economics396"):
                self.assertIn(f'../catalog/{key}/', (output / key / "index.html").read_text())
            self.assertIn(f"Sitemap: {SITE}/sitemap.xml", (ROOT / "deploy/kaoyan/worker.mjs").read_text())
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
            for slot in ("cs408", "economics396"):
                row = next(r for r in catalog["items"] if r["id"] == "annual2027." + slot)
                self.assertEqual(len(row["members"]), 4)
                for member in row["members"]:
                    page = (output / "resources" / member["id"] / "index.html").read_text()
                    self.assertIn('aria-current="location" href="../../catalog/annual2027/"', page)
            expected = readme_slots((ROOT / "README.md").read_text())
            self.assertEqual(len(catalog["items"]), len(expected))
            for item in catalog["items"]:
                self.assertTrue(item["url"].startswith(RELEASES + "/download/"))
                self.assertEqual(expected[tuple(unquote(item["url"]).rsplit("/", 2)[1:])], item["id"])
            counts = {item["id"]: item["count"] for item in catalog["items"]}
            self.assertEqual(counts["annual2027.core"], 92)
            feed = json.loads((output / "library/downloads.json").read_text())
            self.assertEqual(feed, {"updated": catalog["updated"], "counts": counts})
            self.assertIn('href="./catalog/featured/">查看全部', html)
            picks = html.split('<div class="features">', 1)[1].split('</section>', 1)[0]
            self.assertEqual(re.findall(r'<a href="([^"]+)"', picks), [
                "./catalog/annual2027/", "./catalog/notes/",
                "./catalog/translation/", "./resources/redbook2027.anki/",
            ])
            self.assertIn('class="deck-row"', picks)
            self.assertIn('class="deck-star"', picks)
            self.assertNotIn('__DECK_ICON__', html)
            trials = output / "library/trials"
            self.assertEqual(len(list(trials.glob("*/front.html"))), 10)
            for asset in trials.rglob("*"):
                if asset.suffix in {".html", ".js", ".css"}:
                    self.assertFalse(re.search(rb"/Users/|192\.168\.|localhost:8765", asset.read_bytes()), str(asset))
            for deck in ("redbook2026", "redbook2027", "liuxiaoyan2027"):
                back = (trials / deck / "back.html").read_text()
                self.assertIn("cigen:size", back)
                self.assertNotIn('scrolling="auto"', back)
                self.assertEqual((trials / deck / "back.html").read_text().count('href="https://yanxishi.dad.ac.cn/yanxishi/app/#work/'), 26)
            trial = (output / "resources/redbook2027.anki/index.html").read_text()
            self.assertIn('trials/redbook2027/front.html', trial)
            self.assertIn('在本地用 Anki 打开', trial)
            for front in trials.glob("*/front.html"):
                for side in (front, front.with_name("back.html")):
                    self.assertIn('../height.js', side.read_text())
                    self.assertIn('../theme.css', side.read_text())
                    for clip in re.findall(r'src="([^"]+\.mp3)"', side.read_text()):
                        self.assertTrue((side.parent / clip).is_file(), clip)
            by_id = {row["id"]: row for row in catalog["items"]}
            self.assertIn("politics", by_id["sheet.politics.new"]["groups"])
            self.assertIn("english", by_id["sheet.english-1.old"]["groups"])
            self.assertNotIn("cs408", by_id["sheet.math.new"]["groups"])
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
                expected_ids = [item["id"] for item in catalog["items"] if key in item["groups"]]
                if key == "featured":
                    self.assertNotIn('id="filter"', page)
                    self.assertNotIn('id="related"', page)
                    routes = re.findall(r'<a href="../../([^"]+)"', page.split('<div class="features">')[1].split('</main>')[0])
                    self.assertEqual([row["url"] for row in listing], [f"{SITE}/{route}" for route in routes])
                    self.assertEqual(routes[:4], ["catalog/annual2027/", "catalog/notes/", "catalog/translation/", "resources/redbook2027.anki/"])
                    continue
                self.assertEqual([row["url"] for row in listing],
                                 [f"{SITE}/resources/{slot}/" for slot in expected_ids])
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
