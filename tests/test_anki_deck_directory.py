import json
from pathlib import Path
import tempfile
import unittest
from scripts.library.deck_directory import read_outlines, render_directory, tree


class DeckDirectoryTest(unittest.TestCase):
    def setUp(self):
        self.item = {"url": "https://example.test/releases/download/book/deck%20a.apkg",
                     "file": {"digest": "sha256:" + "a" * 64}}
        self.rows = [{"path": "示例::Unit 10", "cards": 9}, {"path": "示例::Unit 2", "cards": 4},
                     {"path": "示例::Unit 2::子组", "cards": 1}, {"path": "示例", "cards": 2},
                     {"path": '示例::<x>&"', "cards": 0}]

    def render(self, rows=None):
        return render_directory(self.item, {"deck a.apkg": {"decks": self.rows if rows is None else rows,
                                                              "sha256": "a" * 64}})

    def test_nested_subtotals_and_exact_paths(self):
        root = tree(self.rows)
        self.assertEqual(root["total"], 16)
        self.assertEqual(root["children"]["示例"]["children"]["Unit 2"]["total"], 5)
        html = self.render()
        self.assertIn("16 张卡片", html)
        self.assertIn('data-deck-path="示例::Unit 2::子组"', html)
        self.assertLess(html.index('data-deck-path="示例::Unit 2"'), html.index('data-deck-path="示例::Unit 10"'))
        self.assertNotIn("<x>", html)
        self.assertIn('&lt;x&gt;&amp;&quot;', html)

    def test_empty_stale_and_future_asset(self):
        self.assertIn("尚未提供", self.render([]))
        self.item["file"]["digest"] = "b" * 64
        self.assertIn("尚未提供", self.render())
        self.assertNotIn("Unit 2", self.render())
        self.item["url"] = "/new.apkg"
        self.assertIn("尚未提供", render_directory(self.item, {}))

    def test_bad_rows_rejected(self):
        for rows in [self.rows + [self.rows[0]], [{"path": "x::", "cards": 1}],
                     [{"path": "x", "cards": -1}], [{"path": "x", "cards": False}]]:
            with self.assertRaises(ValueError):
                tree(rows)

    def test_read_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "decks.json"
            self.assertEqual(read_outlines(source), {})
            source.write_text(json.dumps({"schema": 1, "assets": {"deck.apkg": {}}}))
            self.assertIn("deck.apkg", read_outlines(source))
            source.write_text('{"schema":2}')
            with self.assertRaises(ValueError):
                read_outlines(source)


class DeckPreviewIntegrationTest(unittest.TestCase):
    def test_live_source_gate_and_candidate_status(self):
        from scripts.library.deck_directory import select_outline
        released = {"deck.apkg": {"sha256": "a"*64, "decks": [{"path": "old", "cards": 1}]}}
        new = {"book.anki": {"release_sha256": "a"*64, "sha256": "b"*64,
                             "decks": [{"path": "new::nested", "cards": 2}]}}
        item = {"id": "book.anki", "url": "https://repo.example/deck.apkg", "file": {"digest": "sha256:"+"a"*64}}
        self.assertEqual(select_outline(item, released, new), (new["book.anki"], new["book.anki"], True))
        html=render_directory(item, released, new)
        self.assertIn("新版预览 · 待发布",html)
        self.assertIn("下载仍为当前公开版",html)
        self.assertIn('data-deck-path="new::nested"', html)
        item["file"]["digest"] = "b"*64
        item["url"] = "https://repo.example/a-new-filename.apkg"
        self.assertEqual(select_outline(item, released, new), (new["book.anki"], new["book.anki"], False))
        self.assertNotIn("待发布", render_directory(item, released, new))
        for unknown in ("c"*64, "sha512:"+"b"*64, "", None):
            item["file"]["digest"]=unknown
            self.assertEqual(select_outline(item, released, new), (None,None,False))
            self.assertNotIn("new::nested",render_directory(item, released, new))

    def test_every_public_asset_and_candidate_face_matches_pins(self):
        import re
        from pathlib import Path
        from scripts.render_exam_pages import ROOT, download_sources, readme_slots
        from scripts.library.deck_directory import read_previews
        folder=ROOT/"scripts/library"
        released=read_outlines(folder/"deck-tree-v1.json")
        checks={n:h for n,h in re.findall(r'\| \[([^\]]+\.apkg)\]\([^)]+\) \| \d+ \| `([a-f0-9]{64})`',
                    (ROOT/"docs/EXAM_DOWNLOAD_CHECKSUMS.md").read_text())}
        slots={v:n for (_,n),v in readme_slots(download_sources.original((ROOT/"README.md").read_text())).items()
               if v.endswith(".anki")}
        registered=json.loads((ROOT/"assets/project-metrics/current-anki.json").read_text())
        self.assertEqual(set(slots.values()),set(released))
        self.assertEqual({entry["asset"] for entry in registered},set(released))
        for entry in registered:
            name=entry["asset"]
            self.assertEqual(released[name]["sha256"], checks[name])
            self.assertEqual(tree(released[name]["decks"])["total"],entry["cards"])
        previews=read_previews(folder/"deck-preview-v1.json",released,folder/"candidate-trials")
        self.assertEqual(set(previews),set(slots)-{"redbook2028.anki","redbook2028shuffle.anki"})
        for slot,new in previews.items():
            # When these candidates are later published, the checksum registry
            # can intentionally transition from the captured released SHA.
            self.assertEqual(new["release_sha256"],released[slots[slot]]["sha256"])
        self.assertEqual(sum(tree(previews.get(slot,released[asset])["decks"])["total"]
                             for slot,asset in slots.items()),35184)

    def test_public_render_preserves_actual_attachment_and_selects_correct_preview(self):
        from scripts.render_exam_pages import ROOT, render, readme_slots, download_sources
        from scripts.library.deck_directory import trial_revision
        from urllib.parse import quote
        import re
        folder=ROOT/"scripts/library"
        releases=read_outlines(folder/"deck-tree-v1.json")
        previews=json.loads((folder/"deck-preview-v1.json").read_text())["slots"]
        slots={v:n for (_,n),v in readme_slots(download_sources.original((ROOT/"README.md").read_text())).items()
               if v.endswith(".anki")}
        # Exercise actual renderer with a pending revision, current candidate, unknown
        # SHA, and the two original published Red Book variants simultaneously.
        files={slot:{"name":name,"digest":"sha256:"+releases[name]["sha256"],"size":12345,"date":"2026-12-31"}
               for slot,name in slots.items()}
        files["math2.anki"]["digest"]="sha256:"+previews["math2.anki"]["sha256"]
        files["math3.anki"]["digest"]="sha256:"+"f"*64
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/"public.json").write_text(json.dumps({"files":files}))
            from scripts.owner_dashboard.public_stage import stage
            output=root/"public"
            stage({"collected_at":"2026-12-31T13:00:00Z"},output,"https://owner.example.test/",render)
            self.assertFalse((output/"snapshot.json").exists())
            self.assertFalse(any(f.suffix in {".apkg",".sqlite",".pem",".key"} for f in output.rglob("*")))
            for slot in slots:
                page=(output/"resources"/slot/"index.html").read_text()
                row=json.loads(re.search(r'<script[^>]* id="catalog">([^<]*)</script>',page)[1])["items"][0]
                self.assertEqual(row["file"], {k:files[slot][k] for k in ("digest","size","date")})
                self.assertTrue(row["url"].endswith("/"+quote(slots[slot],safe="")))
                self.assertIn('class="wrap collection"',page)
                self.assertIn('<aside id="related"></aside>',page)
                self.assertIn('data-download-slot="'+slot, page)
                if slot in previews and slot!="math3.anki":
                    candidate=previews[slot]; rev=trial_revision(candidate); deck=slot.removesuffix(".anki")
                    self.assertIn(f'../../library/candidate-trials/{rev}/{deck}/front.html',page)
                    self.assertIn('src="../../library/trials/trial.js?v=5"',page)
                    self.assertEqual("新版预览 · 待发布" in page,slot!="math2.anki")
                    self.assertIn(f'{tree(candidate["decks"])["total"]:,} 张卡片',page)
                    self.assertEqual((output/"library"/"candidate-trials"/rev/deck/"back.html").read_bytes(),
                                     (folder/"candidate-trials"/deck/"back.html").read_bytes())
                else:
                    self.assertNotIn('library/candidate-trials/',page)
                    self.assertNotIn("新版预览 · 待发布",page)
                    if slot=="math3.anki":
                        self.assertIn("当前附件尚未提供牌组目录",page)
                    else:
                        self.assertIn("6,594 张卡片",page)
            page=(output/"resources/math1.questions/index.html").read_text()
            self.assertNotIn('class="deck-directory"',page)
            self.assertNotIn('deck-detail.css',page)
