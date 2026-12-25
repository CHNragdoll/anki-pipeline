"""Synthetic-only tests for durable private history and exact provenance."""
import hashlib,json,unittest
from unittest.mock import patch
from scripts.owner_dashboard import bundle,persistent_history as ph,history_tables as ht
AT="2026-01-03T12:00:00Z"
def table(k,tid,rows):return ht.table(k,tid,tid,rows,note="synthetic",complete=True)
def v2(k,tid,rows):return ht.v2(k,AT,[table(k,tid,rows)])
class Tests(unittest.TestCase):
 def test_v2_and_chart_scope(self):
  v=v2("forks","observations",[{"day":"2026-01-03","at":AT,"runId":1,"attempt":1,"total":4,"status":"actual"}])
  self.assertEqual(bundle.clean_extra("forks",v),v)
  v["tables"][0]["rows"][0]["secret"]="blocked"
  with self.assertRaises(ValueError):bundle.clean_extra("forks",v)
  ctx={"version":1,"generatedAt":AT,"atlas":{"events":[1],"runs":[{"time":1,"event":"schedule","outcome":"success","duration":10}],"commits":[{"time":1,"bot":True}]},"starRoster":{"counts":{"2026-01-03":{"sampleCount":3,"settledCount":4,"sampleTime":1}},"starSamples":[{"time":1000,"count":4}]}}
  self.assertEqual(bundle.clean_extra("chart-context",ctx),ctx)
  ctx["atlas"]["runs"][0]["token"]="no"
  with self.assertRaises(ValueError):bundle.clean_extra("chart-context",ctx)
 def test_prior_history_union_and_replacement(self):
  a=v2("forks","observations",[{"day":"2026-01-02","at":"2026-01-02T01:00:00Z","runId":1,"attempt":1,"total":4}])
  b=v2("forks","observations",[{"day":"2026-01-03","at":AT,"runId":2,"attempt":1,"total":5}])
  c=ph.merged_tables("forks",AT,a,b,b)
  self.assertEqual([r["runId"] for r in c["tables"][0]["rows"]],[1,2])
  a=v2("reconciliation","current",[{"day":"2026-01-02","at":"2026-01-02T01:00:00Z","accountId":1,"login":"synthetic"}])
  b=v2("reconciliation","current",[{"day":"2026-01-03","at":AT,"accountId":2,"login":"synthetic-new"}])
  self.assertEqual(ph.merged_tables("reconciliation",AT,a,b)["tables"][0]["rows"][0]["accountId"],2)
 def test_fixed_import_manifest_missing_or_corrupt_fails(self):
  data={k:bundle.packed_json({"version":1,"repository":ph.REPO,"fixture":k}) for k in ph.KINDS}
  m={"version":1,"items":{k:{"key":ph.KEYS[k],"bytes":len(v),"sha256":hashlib.sha256(v).hexdigest()} for k,v in data.items()}}
  class Store:
   def get(self,k):return self.items.get(k)
  s=Store();s.items={ph.MANIFEST:bundle.packed_json(m),**{ph.KEYS[k]:v for k,v in data.items()}}
  with patch.object(ph,"crypt",lambda v,_:v):
   self.assertEqual(set(ph.load_imports(s)),ph.KINDS)
   s.items[ph.KEYS["google"]]=b"invalid"
   with self.assertRaises(ValueError):ph.load_imports(s)
 def test_pdf_complete_arithmetic(self):
  full={"downloads_all_releases":13,"release_totals":{"pdf":{"release_downloads":8,"release_pdf_downloads":8},"anki":{"release_downloads":5,"release_apkg_downloads":5}}}
  self.assertEqual(bundle.summary_counts(full)["pdfDownloads"],8)
  full["downloads_all_releases"]=19
  self.assertNotIn("pdfDownloads",bundle.summary_counts(full))
 def test_exact_events_and_unknown(self):
  row={"day":"2026-01-03","source":"website","release":"r","asset":"a.pdf","subject":"数学","coverage":"2027","requests":5}
  event=({k:v for k,v in row.items() if k!="day"}|{"occurredAt":AT,"requests":2})
  rec={"version":1,"method":"release_delta_minus_requests","coverageSince":"2026-01-03T00:00:00Z","asOf":AT,"assets":{"1":{k:row[k] for k in ("release","asset","subject","coverage")}},"intervals":[{"start":"2026-01-03T10:00:00Z","end":AT,"rows":[{"assetId":"1","status":"estimated","rawDelta":9,"tracked":2,"unknown":7}]}]}
  x={"version":1,"zone":"Asia/Shanghai","start":row["day"],"end":row["day"],"collectedAt":AT,"rows":[row],"events":[event],"eventsTruncated":False,"asOf":AT,"timedRequests":2,"reconciliation":rec}
  self.assertEqual(bundle.clean_extra("download-sources",x),x)
  event["requests"]=6
  with self.assertRaises(ValueError):bundle.clean_extra("download-sources",x)
  event["requests"]=2;rec["intervals"][0]["rows"][0]["unknown"]=99
  with self.assertRaises(ValueError):bundle.clean_extra("download-sources",x)
 def test_verified_active_assets_only(self):
  s={"current_assets":[{"tag":"real","name":"a.pdf","published":True,"asset_id":1},{"tag":"retired","name":"old.pdf","published":False,"asset_id":2},{"tag":"unknown","name":"b.pdf","published":True,"asset_id":None}]}
  self.assertEqual(bundle.active_assets(s),[{"release":"real","asset":"a.pdf"}])
 def test_publisher_latch(self):
  from scripts.owner_dashboard.publish import publish
  class Store:
   def get(self,key):return bundle.packed_json({"version":1,"slot":"a","historyImportVersion":1})
   def put_many(self,rows):raise AssertionError("must fail before writes")
  with self.assertRaises(ValueError):publish(Store(),{"release":"0"*32},{})
