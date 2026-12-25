import base64,gzip,hashlib,json,re,tempfile,unittest
from pathlib import Path
from scripts.owner_dashboard import bundle,aggregates,public_stage,publish

def sample():
    return {"schema":"project-metrics.v1","repository":"CHNragdoll/anki-pipeline","collected_at":"2026-12-25T01:02:03Z",
            "stars":42,"forks":7,"apkg_downloads_all_releases":35,
            "history":{"views":{"2026-12-25":{"count":12345}}},"current_assets":[{"tag":"sample","name":"sample.pdf","downloads":12,"published":True}],
            "commit_days":{"2026-12-25":4},"star_roster_comparison":{"status":"compared","collected_at":"2026-12-25T01:00:00Z",
            "previous_count":2,"current_count":4,"added":3,"removed":1}}
class Store:
    def __init__(self): self.rows={};self.current=None;self.damage=False
    def put_many(self,rows):
        for r in rows: self.rows[r["key"]]=(base64.b64decode(r["value"]),r["metadata"])
    def get(self,k):
        if k==publish.CURRENT:return self.current
        if self.damage:return b"bad"
        return self.rows[k][0]
    def metadata(self,k): return self.rows[k][1]
    def put(self,k,data):self.current=data
class Tests(unittest.TestCase):
    def test_schema(self):
        for side in ("old","new","nested"):
            s=sample();h=s["history"]
            if side=="old":s["unexpected"]=[]
            if side=="new":h["new_extension"]=42
            if side=="nested":s["books"]=[{"access_token":"synthetic"}]
            with self.assertRaises(ValueError):bundle.reviewed_snapshot(s,h)
    def test_native_tables(self):
        s=sample();out=aggregates.from_snapshot(s);self.assertEqual(set(out),{"git","reconciliation","forks"})
        self.assertEqual(out["reconciliation"]["rows"][0]["difference"],0)
        cf=aggregates.from_cloudflare({"schema_version":1,"timezone":"UTC","collected_at":s["collected_at"],
            "days":[{"date":"2026-12-25","host":"kaoyan.dad.ac.cn","views":12}],"uv_days":[{"scope":"dad.ac.cn","date":"2026-12-25","visitors":99}]})
        self.assertIsNone(cf["rows"][0]["uniqueVisitors"]);self.assertEqual(cf["rows"][0]["pageViews"],12)
    def make(self,tmp,s,name):
        out=tmp/name
        (tmp/"input").mkdir(exist_ok=True);(tmp/"input/snapshot.json").write_bytes(bundle.packed_json(s))
        (tmp/"input/history.json").write_bytes(bundle.packed_json(s["history"]))
        ui=tmp/"ui";ui.mkdir(exist_ok=True)
        for name in ("html","js","css"):(ui/("owner-dashboard."+name)).write_text("synthetic")
        template=tmp/"template";template.write_text('<body><script type="application/json">__METRICS_JSON__</script><script>var trusted=1</script></body>')
        ch=tmp/"chart";ch.write_text("var chart=1")
        bundle.assemble(tmp/"input",ui,template,[ch],out,{})
        self.assertEqual(out.stat().st_mode&0o777,0o700);self.assertEqual((out/"current.json").stat().st_mode&0o777,0o600)
        return publish.validated(out)
    def test_generation_switches_and_failure(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);s=sample();db=Store()
            for i in range(4):
                idx,rows=self.make(p,s,"out"+str(i))
                self.assertEqual(idx["summary"],{"stars":42,"forks":7,"ankiDownloads":35})
                self.assertEqual(publish.publish(db,idx,rows)["slot"],"ab"[i%2])
            self.assertEqual(len(db.rows),2*len(rows));old=db.current;db.damage=True
            idx,rows=self.make(p,s,"failed")
            with self.assertRaises(RuntimeError):publish.publish(db,idx,rows)
            self.assertEqual(db.current,old)
    def test_hashes_and_escaped_json(self):
        t=(bundle.ROOT/"scripts/project_metrics_dashboard.html").read_text()
        raw,hashes=bundle.make_report(t,{"books":[{"name":"</script><script>unsafe()</script>"}]},
          [(bundle.ROOT/"apps/star-roster"/(p+".js")).read_text() for p in ("MetricsForecast","MetricsCharts","MetricsAtlasCharts")])
        src=re.findall(r'<script>(.*?)</script>',raw.decode(),re.DOTALL)
        self.assertEqual(len(src),4);self.assertEqual(hashes,["sha256-"+base64.b64encode(hashlib.sha256(x.encode()).digest()).decode() for x in src]);self.assertNotIn(b"<script>unsafe()",raw)
    def test_fresh_public_stage(self):
        s=sample();s["traffic_sample"]={"marker":"NEVER-PUBLISH-ME"}
        with tempfile.TemporaryDirectory() as t:
            dst=Path(t)/"site"
            def render(p,_):
                data=json.loads((p/"snapshot.json").read_bytes());self.assertEqual(data["current_assets"][0]["downloads"],12)
                (p/"index.html").write_text(json.dumps(data))
            public_stage.stage(s,dst,"https://owner.example.test/",render)
            for f in dst.rglob("*"):
                if f.is_file():self.assertNotIn("NEVER-PUBLISH-ME",f.read_text());self.assertNotIn('"stars"',f.read_text())
            self.assertFalse((dst/"history.json").exists());self.assertFalse((dst/"snapshot.json").exists())
            self.assertIn("owner.example.test",(dst/"analystic/index.html").read_text())
            with self.assertRaises(FileExistsError):public_stage.stage(s,dst,"https://owner.example.test",render)
    def test_bad_staging_not_published(self):
        with tempfile.TemporaryDirectory() as t:
            def render(p,_): (p/"history.json").write_text("{}")
            with self.assertRaises(ValueError):public_stage.stage(sample(),Path(t)/"site","https://owner.example.test/",render)
    def test_optional(self):
        r={"version":1,"zone":"Asia/Shanghai","start":"2026-12-25","end":"2026-12-25","collectedAt":"2026-12-25T01:00:00Z","rows":[]}
        self.assertIs(bundle.clean_extra("download-sources",r),r)
        r["rows"].append({"raw":"private"})
        with self.assertRaises(ValueError):bundle.clean_extra("download-sources",r)
if __name__=="__main__":unittest.main()
