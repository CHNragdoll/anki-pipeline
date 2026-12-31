import hashlib
import json
import re
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit

from scripts.render_exam_pages import FEATURED, ROOT, RELEASES, SITE, PAGES_MIRROR, readme_slots, render


class LibraryTest(unittest.TestCase):
    def test_versioned_favicons_on_both_public_hosts(self):
        from scripts.owner_dashboard.public_stage import stage

        # Exercise the actual public-only publishing path, including the
        # allowlist, not just the templates. No private data is needed.
        class Icons(HTMLParser):
            def __init__(self):
                super().__init__()
                self.links = []
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "link" and attrs.get("rel") in {"icon", "apple-touch-icon"}:
                    self.links.append(attrs)

        expected = {
            "anki-pipeline-favicon-v20261228.ico": ("favicon.ico", "icon", "image/x-icon"),
            "anki-pipeline-favicon-v20261228.png": ("favicon.png", "icon", "image/png"),
            "anki-pipeline-touch-v20261228.png": ("apple-touch-icon.png", "apple-touch-icon", None),
        }
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "public"
            stage({"collected_at": "2026-12-28T05:00:00Z"}, output,
                  "https://owner.example.test/", render)
            for filename, (old_name, _, _) in expected.items():
                self.assertEqual((output / "library" / filename).read_bytes(),
                                 (output / old_name).read_bytes())
            urls = (output / "sitemap.txt").read_text().splitlines()
            self.assertGreater(len(urls), 150)
            for canonical in urls:
                route = canonical.removeprefix(SITE).lstrip("/")
                page = output / route / "index.html"
                parser = Icons()
                parser.feed(page.read_text())
                self.assertEqual(len(parser.links), 3, route)
                for root in (SITE + "/", PAGES_MIRROR):
                    url = urljoin(root, route)
                    actual = {}
                    for link in parser.links:
                        target = urljoin(url, link["href"])
                        filename = urlsplit(target).path.rsplit("/", 1)[-1]
                        self.assertEqual(target, urljoin(root, "library/" + filename), route)
                        actual[filename] = (link["rel"], link.get("type"))
                    self.assertEqual(actual, {k: (v[1], v[2]) for k, v in expected.items()}, route)

    def test_anonymous_download_settings_live_in_footer_without_top_banner(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {"DOWNLOAD_ATTRIBUTION_ENABLED":"1"}):
            output=Path(directory)
            for measurement in ("", "G-TEST"):
                render(output,measurement)
                for route in ("index.html", "math/index.html", "catalog/annual2027/index.html", "resources/politics.anki/index.html"):
                    html=(output/route).read_text()
                    self.assertNotIn('id="download-channel-notice"',html)
                    self.assertNotIn('下载按钮按入口匿名计数。设置或使用原始直链',html)
                    self.assertIn('data-source-tracking="1"',html)
                    self.assertEqual(html.count('id="download-analytics-notice"'),1)
                    footer=html[html.index('<footer'):html.index('</footer>')]
                    self.assertEqual(footer.count('id="download-source-controls"'),1)
                    self.assertIn('id="download-source-allowed"',footer)
                    self.assertIn('docs/DIRECT_DOWNLOADS.md',footer)
                    self.assertIn('不保存 IP、Cookie 或身份',footer)
                    self.assertEqual('id="download-analytics-controls"' in footer,bool(measurement))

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
                self.assertIn("2028 红宝书 Anki", cards)
                self.assertIn("6,593 词 · 正序与乱序", cards)
                self.assertNotIn("2027 红宝书", cards)
                # Featured recommendations are navigational cards, not resource rows.
                # Preserve the original direct grid children and leave the download/interaction controls on the destination.
                self.assertNotIn("data-interaction-slot", cards)
                self.assertNotIn("data-ri-like", cards)
                self.assertNotIn("data-ri-thread", cards)
                self.assertNotIn("<article", cards)
                self.assertIn(f'href="{ "./" if limit == 4 else "../../" }resources/redbook2028.anki/"', cards)

            for route in ("index.html", "math/index.html", "catalog/annual2027/index.html",
                          "resources/redbook2027.anki/index.html", "resources/redbook2028.anki/index.html",
                          "resources/redbook2028shuffle.anki/index.html"):
                page = (output / route).read_text()
                self.assertIn("download-analytics.js?v=6", page)
                self.assertEqual(page.count('id="download-analytics-notice"'), 1)
                self.assertEqual(page.count('id="download-analytics-controls"'), 1)
                self.assertIn('id="download-analytics-limited"', page)
                self.assertIn('id="download-analytics-reject"', page)
                self.assertNotIn('data-limited-analytics="allowed"', page)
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
            source_catalog=json.loads((output / "download-source-catalog.json").read_text())
            self.assertEqual(source_catalog["pages"], [url.removeprefix(SITE) for url in urls])
            self.assertNotIn("/analystic/", source_catalog["pages"])
            self.assertEqual(len(source_catalog["pages"]),len(set(source_catalog["pages"])))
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
            annual_items = {r['id']: r for r in catalog['items'] if r['group'] == 'annual2027'}
            core = annual_items['annual2027.core']['members']
            self.assertEqual(len(core), 26)
            self.assertEqual(core[-1]['pdf'], annual_items['annual2027.englishErrata']['pdf'])
            self.assertIn('英语', core[-1]['label'])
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
                "./catalog/translation/", "./resources/redbook2028.anki/",
            ])
            self.assertIn('class="deck-row"', picks)
            self.assertIn('class="deck-star"', picks)
            self.assertNotIn('__DECK_ICON__', html)
            trials = output / "library/trials"
            self.assertEqual(len(list(trials.glob("*/front.html"))), 14)
            for asset in trials.rglob("*"):
                if asset.suffix in {".html", ".js", ".css"}:
                    self.assertFalse(re.search(rb"/Users/|192\.168\.|localhost:8765", asset.read_bytes()), str(asset))
            for deck in ("redbook2026", "redbook2027", "redbook2028", "liuxiaoyan2027"):
                back = (trials / deck / "back.html").read_text()
                self.assertIn("cigen:size", back)
                self.assertNotIn('scrolling="auto"', back)
                page = (output / f"resources/{deck}.anki/index.html").read_text()
                self.assertIn('sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox"', page)
                links = re.findall(r'<a [^>]*class="sentence-jump"[^>]*>', back)
                self.assertEqual(len(links), 459 if deck == "redbook2028" else 26)
                for link in links:
                    self.assertIn('href="https://yanxishi.dad.ac.cn/yanxishi/app/#work/', link)
                    self.assertIn('target="_blank"', link)
                    self.assertIn('rel="noopener"', link)
            other = (output / "resources/cs408.anki/index.html").read_text()
            self.assertIn('sandbox="allow-scripts allow-popups"', other)
            trial = (output / "resources/redbook2027.anki/index.html").read_text()
            self.assertIn('trials/redbook2027/front.html', trial)
            self.assertIn('在本地用 Anki 打开', trial)
            # col.models CSS from the published APKGs. Update when re-extracting cards.
            native_css = {}
            native_css.update(dict.fromkeys(['cs408'],
                "614f4529e1b10e24a37155e0b97ada907d5d9fbb7f18a5b68a402dd5bed412c2"))
            native_css.update(dict.fromkeys(['economics396', 'management199'],
                "f576b2086227e4791169eb08293c4414f08cb8f28b4583fa929e6551bbd2667c"))
            native_css.update(dict.fromkeys(['liuxiaoyan2027'],
                "d25797c12f1f87a53bd7412822229ba9fb85f03790652cda989e41d85a5ce319"))
            native_css.update(dict.fromkeys(['math1', 'math2', 'math3'],
                "02dc7e2dd4c75f8d7dbb6ee15e52e61a6366dcaa7e1b69c721d63c8dddf15996"))
            native_css.update(dict.fromkeys(['politics'],
                "5611369c3bba168e22a79d16ec52c07b9b1c4d90a4012cf74553c0cf59b91ead"))
            native_css.update(dict.fromkeys(['redbook2026', 'redbook2027', 'redbook2028'],
                "82535812f237ab74a107b8c9e60d753f1ef545fa077cd5f391a1a786476f936e"))
            for front in trials.glob("*/front.html"):
                for side in (front, front.with_name("back.html")):
                    self.assertIn('../height.js', side.read_text())
                    markup = side.read_text()
                    self.assertNotIn('../theme.css', markup)
                    link = re.search(r'href="([^"]*_study_[a-f0-9]+[.]css)"', markup)
                    css = ((side.parent / link[1]).read_bytes() if link else
                           re.search(r'<style>(.*?)</style>', markup, re.S)[1].encode())
                    self.assertEqual(hashlib.sha256(css).hexdigest(), native_css["redbook2028" if side.parent.name.startswith("redbook2028") else side.parent.name], side)
                    for clip in re.findall(r'src="([^"]+\.mp3)"', side.read_text()):
                        self.assertTrue((side.parent / clip).is_file(), clip)
            by_id = {row["id"]: row for row in catalog["items"]}
            for deck in (*native_css, "redbook2028shuffle"):
                slot = deck + ".anki"
                page = (output / "resources" / slot / "index.html").read_text()
                self.assertEqual(page.count('class="continue-study"'), 1)
                block = page.split('class="continue-study">')[1].split('</section>')[0]
                self.assertLess(page.index('class="continue-study"'), page.index('<aside id="related"'))
                self.assertIn(f'href="{by_id[slot]["url"]}" data-download-slot="{slot}"', block)
                if deck in ("redbook2026", "liuxiaoyan2027", "redbook2028", "redbook2028shuffle"):
                    self.assertNotIn("yanxishi", block)
                    self.assertEqual(block.count("<a "), 1)
                else:
                    route = ("words/b71b4d8856ddf97fd689420b2a39cc0a51e4c9ae8686c2bcb544c2dd9c50b264"
                             if deck == "redbook2027" else "papers/" + deck)
                    self.assertIn(f'href="https://yanxishi.dad.ac.cn/yanxishi/app/#{route}"', block)
                    self.assertEqual(block.count("<a "), 2)
            editions = {"redbook2028": ("正序版", "Ordered"), "redbook2028shuffle": ("乱序版", "Shuffled")}
            for deck, (title, variant) in editions.items():
                slot = deck + ".anki"
                page = (output / "resources" / slot / "index.html").read_text()
                self.assertIn(f'<strong aria-current="page">{title}</strong>', page)
                other, = editions.keys() - {deck}
                self.assertIn(f'href="../../resources/{other}.anki/">{editions[other][0]}</a>', page)
                self.assertIn(f'trials/{deck}/front.html', page)
                words = ("people", "point") if deck == "redbook2028" else ("social", "study")
                for i, word in enumerate(words):
                    folder = deck + ("-" + word if i else "")
                    self.assertIn(f'data-card="{folder}"', page)
                    self.assertIn(f'<h1 class="word">{word}</h1>', (trials / folder / "front.html").read_text())
                    back = (trials / folder / "back.html").read_text()
                    for vol in (1, 2):
                        self.assertIn(f'/app/#work/english{vol}/2027/', back)
                    self.assertNotIn('/app/recall/', back)
                self.assertIn('sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox"', page)
                self.assertEqual(by_id[slot]["url"], f"{RELEASES}/download/redbook-2028/2028-RedBook-{variant}.apkg")
                self.assertIn("english", by_id[slot]["groups"])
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
                    self.assertEqual(routes[:4], ["catalog/annual2027/", "catalog/notes/", "catalog/translation/", "resources/redbook2028.anki/"])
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
