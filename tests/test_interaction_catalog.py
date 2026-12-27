import unittest
from urllib.parse import quote

from scripts import interaction_catalog, download_sources
from scripts.project_download_slots import readme_slots, slot_details
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://github.com/CHNragdoll/anki-pipeline/releases/download/"


def item(slot, filename="old.pdf", **extra):
    return {"id": slot, "label": "资料", "url": BASE+"tag/"+quote(filename, safe=""), **extra}


class InteractionCatalogTests(unittest.TestCase):
    def test_version_and_parent_only(self):
        original = item("annual2027.core", "原版 + 1.zip", members=[
            item("annual2027.core-01", "child.pdf", parent="annual2027.core")
        ])
        first = interaction_catalog.build([original], {"annual2027.core": {
            "name": "原版 + 1.zip", "digest": "a"*64, "date": "2026-12-26", "assetId": 1234}})
        second = interaction_catalog.build([item("annual2027.core", "updated.zip")], {})
        self.assertEqual(first["version"], 1)
        self.assertEqual(list(first["slots"]), list(second["slots"]))
        self.assertEqual(first["slots"]["annual2027.core"], {
            "label": "资料", "version": "原版 + 1.zip", "file": "原版 + 1.zip",
            "digest": "a"*64, "digestSource": "release-metadata", "date": "2026-12-26", "assetId": 1234})
        self.assertEqual(second["slots"]["annual2027.core"]["version"], "updated.zip")

    def test_exact_published_checksum_and_live_precedence(self):
        line=f"| [old.pdf]({BASE}tag/old.pdf) | 12 | `{'a'*64}` |"
        rows=[item("x"),item("y","new.pdf"),dict(item("z"),url=BASE+"other/old.pdf")]
        results=interaction_catalog.build(rows,{},line)["slots"]
        self.assertEqual(results["x"]["digest"],"a"*64)
        self.assertEqual(results["x"]["digestSource"],"published-checksum")
        self.assertNotIn("digest",results["y"])
        self.assertNotIn("digest",results["z"])
        live=interaction_catalog.build(rows,{"x":{"name":"old.pdf","digest":"b"*64}},line)["slots"]["x"]
        self.assertEqual(live["digest"],"b"*64)
        self.assertEqual(live["digestSource"],"release-metadata")

    def test_fail_closed(self):
        bad = [
            [item("bad/id")], [item("math1.questions", "../x")],
            [item("child", parent="math1.questions")], [item("x"), item("x")],
            [dict(item("x"), url="https://some.other/asset.pdf")],
            [item("bad", "bad\nname")], []
        ]
        for rows in bad:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                interaction_catalog.build(rows, {})
        with self.assertRaises(ValueError):
            interaction_catalog.build([item("x")], {"x": {"name": "wrong.pdf"}})

    def test_current_actual_readme_slots(self):
        readme=download_sources.original((ROOT/"README.md").read_text())
        slots=readme_slots(readme)
        items=[{"id":slot,"label":slot_details(slot)[0],
            "url":f"{BASE}{quote(tag,safe='')}/{quote(name,safe='')}"}
            for (tag,name),slot in slots.items()]
        result=interaction_catalog.build(items,{},(ROOT/"docs/EXAM_DOWNLOAD_CHECKSUMS.md").read_text())
        self.assertEqual(set(result["slots"]),set(slots.values()))
        self.assertGreater(len(result["slots"]),100)
        self.assertIn("annual2027.core",result["slots"])
        self.assertIn("math1.questions",result["slots"])
        self.assertTrue(all(row["digestSource"]=="published-checksum" for row in result["slots"].values()))


if __name__ == "__main__":
    unittest.main()
