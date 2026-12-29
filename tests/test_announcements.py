import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.library import announcements as ann, sync


def row(id_, date, **kwargs):
    return dict(id=id_, category="公告", title=id_, summary="", href="", created_at=date,
                expires_at=None, discussion=None, hidden=False, **kwargs) if not kwargs else {
        **dict(id=id_, category="公告", title=id_, summary="", href="", created_at=date,
               expires_at=None, discussion=None, hidden=False), **kwargs
    }


def config(rows=(), pins=()):
    return dict(version=1, manual=list(rows), carousel=list(pins))


class AnnouncementTests(unittest.TestCase):
    def test_merge_created_dates_hidden_expired_and_explicit_order(self):
        rows=[row("site", "2026-01-03T01:00:00Z", discussion=10, title="<b>plain text</b>"),
              row("hidden", "2026-01-04T01:00:00Z", discussion=11, hidden=True, summary="must-not-leak"),
              row("ended", "2000-01-01T00:00:00Z", discussion=12, expires_at="2000-01-02T00:00:00Z"),
              row("other", "2026-01-02T12:00:00Z")]
        discussion=[dict(number=n,title=str(n),created_at=d) for n,d in [
            (10,"2026-01-10T00:00:00Z"),(11,"2026-01-11T00:00:00Z"),(12,"2026-01-12T00:00:00Z"),
            (13,"2026-01-05T01:00:00Z"),(14,"2026-01-01T00:00:00Z")]]
        result=ann.project(config(rows, ["site:other","discussion:13","site:site","site:ended"]),discussion,True)
        self.assertEqual([r["key"] for r in result["announcements"]],["discussion:13","site:site","site:other","discussion:14"])
        self.assertEqual([r["key"] for r in result["carousel"]],["site:other","discussion:13","site:site"])
        self.assertNotIn("must-not-leak",json.dumps(result))
        self.assertEqual(result["announcements"][1]["title"],"<b>plain text</b>")
        self.assertEqual(result["announcements"][1]["href"],ann.REPO+"/discussions/10")
        self.assertTrue(result["discussionSyncAvailable"])
    def test_one_static_pin_and_no_unselected_fallback(self):
        cfg=config([row("a","2026-01-03T01:00:00Z")],["site:a"])
        feed=ann.project(cfg,[],False)
        self.assertEqual(len(feed["carousel"]),1)
        self.assertEqual(ann.project(config([],["discussion:42"]),[],True)["carousel"],[])
        self.assertFalse(feed["discussionSyncAvailable"])
    def test_schema_rejects_ambiguous_or_unsafe_input(self):
        r=row("ok","2026-01-03T01:00:00Z")
        for url in ["javascript:alert(1)","data:text/html,x","//evil.example","https://user:pw@example.com/",
                    "https://stats.dad.ac.cn./","https://STATS.dad.ac.cn/","https://127.0.0.1/","https://example.invalid:0443/",
                    "https://example.invalid:","https://example.invalid:444/","/\\evil.example","https://host.local/"]:
            with self.subTest(url=url),self.assertRaises(ValueError):ann.validate(config([{**r,"href":url}]))
        for url in ["","/catalog/annual2027/","https://github.com/CHNragdoll/anki-pipeline/","https://example.invalid:443/"]:
            self.assertTrue(ann.url(url))
        for bad in [config([r,r]),config([r],["site:no"]),
                    config([{**r,"hidden":True}],["site:ok"]),
                    config([{**r,"discussion":7}],["discussion:7"]),
                    config([r],["site:ok","site:ok"]),
                    config([{**r,"expires_at":"2025-01-01T00:00:00Z"}]),
                    config([{**r,"title":"\ufeff"}]),config([{**r,"title":"\u0085"}]),
                    config([{**r,"secret":"should fail"}]),config([{**r,"created_at":"2026-02-30T00:00:00Z"}])]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):ann.validate(bad)
    def test_sync_only_announcements_use_created_time_and_failure_aborts(self):
        rows=[dict(number=1,title="old edited recently",created_at="2026-01-01T00:00:00Z",updated_at="2026-12-01T00:00:00Z",category={"slug":"announcements"}),
              dict(number=2,title="new",created_at="2026-01-02T00:00:00Z",updated_at="2026-02-01T00:00:00Z",category={"slug":"announcements"}),
              dict(number=3,title="not official",created_at="2026-12-01T00:00:00Z",category={"slug":"q-a"})]
        def provider(path):
            return rows if path.startswith("discussions") else []
        with patch.object(sync,"readme_slots",return_value={}),patch.object(sync,"api",side_effect=provider):
            self.assertEqual([d["number"] for d in sync.metadata()["discussions"]],[2,1])
        def broken(path):
            if path.startswith("discussions"):raise subprocess.CalledProcessError(1,["fixture"])
            return []
        with patch.object(sync,"readme_slots",return_value={}),patch.object(sync,"api",side_effect=broken),self.assertRaises(RuntimeError):sync.metadata()
    def test_checked_in_source_valid(self):
        actual=ann.read_config(Path(__file__).resolve().parents[1]/"scripts/library/announcements.json")
        self.assertEqual(actual["version"],1)
        self.assertLessEqual(len(actual["carousel"]),5)


if __name__=="__main__":
    unittest.main()
