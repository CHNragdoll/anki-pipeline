import tempfile
import unittest
import urllib.error
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from scripts import download_sources as ds, archive_download_sources as collector
from scripts.project_download_slots import readme_slots

class DownloadSourcesTests(unittest.TestCase):
    def test_actual_readme_activation_preview_is_reversible_and_preserves_catalog(self):
        original=(Path(__file__).resolve().parents[1]/"README.md").read_text()
        direct=ds.original(original)
        staged=ds.instrument(direct)
        self.assertEqual(ds.original(staged),direct)
        self.assertEqual(ds.instrument(staged),staged)
        urls=ds.assets(direct)
        self.assertGreater(len(urls),100)
        self.assertEqual(staged.count(ds.PREFIX),len(ds.LINK.findall(direct)))
        self.assertEqual(readme_slots(direct),readme_slots(staged))
        self.assertEqual(ds.manifest(direct),ds.manifest(staged))
        self.assertEqual(set(ds.assets(ds.fallback(staged))),set(urls))
        self.assertNotIn(ds.PREFIX,ds.fallback(staged))

    def test_failed_readiness_cannot_edit_readme(self):
        text=(Path(__file__).resolve().parents[1]/"README.md").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            readme=Path(tmp)/"README.md";readme.write_text(text)
            with patch("sys.argv",["tool","activate","--readme",str(readme)]), patch.object(ds,"verify_live",side_effect=ValueError("not ready")):
                with self.assertRaises(ValueError):ds.main()
            self.assertEqual(readme.read_text(),text)
            self.assertFalse((readme.parent/"docs"/"DIRECT_DOWNLOADS.md").exists())


    def test_maintenance_verifier_uses_no_count_head_and_exact_redirect(self):
        urls=[ds.RELEASE+"math-exams/all-math.pdf",ds.RELEASE+"politics-exams/politics.pdf"]
        seen=[]
        class Result:
            status=200
            headers={"X-Download-Source-Version":"1"}
            def __enter__(self): return self
            def __exit__(self,*args): pass
        class Opener:
            def open(self,request,timeout):
                self_test.assertEqual(request.get_method(),"HEAD")
                self_test.assertEqual(request.get_header("Dnt"),"1")
                self_test.assertEqual(request.get_header("User-agent"),"Anki-Pipeline-Verification/1.0")
                seen.append(request.full_url)
                if request.full_url==ds.API+"health": return Result()
                original=request.full_url.removeprefix(ds.PREFIX)
                raise urllib.error.HTTPError(request.full_url,302,"Found",{"Location":original},BytesIO())
        self_test=self
        with patch.object(ds.urllib.request,"build_opener",return_value=Opener()):
            ds.verify_live(urls)
        self.assertEqual(set(seen),{ds.API+"health",*(ds.PREFIX+x for x in urls)})


    def test_archive_collector_identifies_itself_and_uses_only_fixed_report_endpoint(self):
        payload=b'{"version":1,"zone":"Asia/Shanghai","rows":[]}'
        self_test=self
        class Opener:
            def open(self,request,timeout):
                self_test.assertEqual(request.get_method(),"GET")
                self_test.assertEqual(request.full_url,collector.URL+"?detail=2")
                self_test.assertEqual(request.get_header("User-agent"),"Anki-Pipeline-Report-Collector/1.0")
                self_test.assertEqual(request.get_header("Authorization"),"Bearer synthetic-only")
                return BytesIO(payload)
        with patch.dict("os.environ",{"DOWNLOAD_SOURCE_REPORT_TOKEN":"synthetic-only"}),patch.object(collector.urllib.request,"build_opener",return_value=Opener()):
            self.assertEqual(collector.json.loads(collector.fetch_report()),collector.json.loads(payload))

    def test_collector_exhausts_offline_pages_and_rejects_partial_or_inconsistent_totals(self):
        import json
        start="2026-12-26"; at="2026-12-26T10:00:00Z"
        dim=dict(source="website",release="math",asset="x.pdf",subject="数学",coverage="2026")
        common=dict(version=1,zone="Asia/Shanghai",collectedAt=at,asOf=at,start=start,end=start)
        first=dict(**common,rows=[dict(**dim,day=start,requests=5)],timedRequests=3,
                   events=[dict(**dim,occurredAt="2026-12-26T09:00:00Z",requests=2,pages=[dict(url="https://kaoyan.dad.ac.cn/math/",evidence="tagged",requests=1)])],eventsNext="next1",eventsTruncated=True)
        last=dict(**common,events=[dict(**dim,occurredAt="2026-12-26T08:00:00Z",requests=1)],eventsNext=None,eventsTruncated=False)
        hits=[]
        class Read:
            def open(self,req,timeout):
                hits.append(req.full_url)
                return BytesIO(json.dumps(last if "cursor=" in req.full_url else first).encode())
        with patch.dict("os.environ",{"DOWNLOAD_SOURCE_REPORT_TOKEN":"synthetic"}),patch.object(collector.urllib.request,"build_opener",return_value=Read()):
            result=json.loads(collector.fetch_report(start))
            self.assertEqual(hits,[collector.URL+"?detail=2&day="+start,collector.URL+"?cursor=next1"])
            self.assertEqual(sum(x["requests"] for x in result["events"]),3)
            self.assertEqual(result["rows"][0]["requests"],5)
            self.assertFalse(result["eventsTruncated"])
            self.assertNotIn("eventsNext",result)
            self.assertEqual(result["events"][0]["pages"][0]["requests"],1)
            pg=first["events"][0]["pages"][0]; saved=dict(pg)
            for illegal in [{"requests":3},{"url":"https://kaoyan.dad.ac.cn/math/?identity=abc"},{"url":"https://outside.invalid/math/"},{"evidence":"readme-entry"}]:
                pg.update(illegal)
                with self.assertRaises(ValueError):collector.fetch_report(start)
                pg.clear();pg.update(saved)
            first["timedRequests"]=2
            with self.assertRaises(ValueError):collector.fetch_report(start)
            first["timedRequests"]=3;last["asOf"]="2026-12-26T10:00:01Z"
            with self.assertRaises(ValueError):collector.fetch_report(start)
