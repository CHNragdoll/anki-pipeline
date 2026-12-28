"""Regression for the 2026-12-28 archive failure, using synthetic rows only."""
import base64
import copy
import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scripts.owner_dashboard import bundle, cloudflare_partitions as cp
from scripts.owner_dashboard import history_tables as ht, persistent_history as ph, publish as pub

AT = "2026-12-28T04:00:00Z"


def report(rows):
    return ht.v2("cloudflare", AT, [ht.table("cloudflare", "dimensions", "假数据", rows)])


def make_row(i):
    day=(datetime(2026, 12, 1, tzinfo=timezone.utc)+timedelta(days=i//25000)).date().isoformat()
    return {"day":day, "at":day+"T00:00:00Z", "kind":"path", "site":"synthetic.invalid",
            "window":"7", "label":"/test/"+str(i), "count":i}


class Store:
    def __init__(self):
        self.values={}
        self.meta={}
        self.writes=[]
    def get(self,key):
        return self.values.get(key)
    def metadata(self,key):
        return self.meta.get(key)
    def partition_keys(self,prefix):
        return {k:self.meta.get(k) for k in self.values if k.startswith(prefix)}
    def put_many(self,rows):
        for row in rows:
            self.values[row["key"]]=base64.b64decode(row["value"])
            self.meta[row["key"]]=row["metadata"]
            self.writes.append(row["key"])
    def put(self,k,data):
        self.values[k]=data


def mapped_report(manifest, parts, release="a"*32):
    core={"shell":b"shell","css":b"css","js":b"js","report":b"report","snapshot":b"{}","history":b"{}",
          "cloudflare":bundle.packed_json(manifest)}
    index={"version":1,"generatedAt":AT,"release":release,"available":sorted(core),
           "reportScriptHashes":["sha256-"+"A"*43+"="],"reportBytes":6,"historyImportVersion":1,
           "cloudflareParts":sorted(parts)}
    def pair(raw):
        return (base64.b64encode(raw).decode(),hashlib.sha256(raw).digest())
    mapped={k:pair(gzip.compress(v,mtime=0)) for k,v in core.items()}
    mapped.update({"cloudflare-parts/"+k:pair(v) for k,v in parts.items()})
    return index,mapped


class CloudflarePartitions(unittest.TestCase):
    def test_over_legacy_limit_lossless_and_next_run_preserves_all(self):
        rows=[make_row(i) for i in range(200001)]
        old=report(rows[:200000])
        fresh=report(rows[-2:])
        merged=ph.merged_tables("cloudflare",AT,old,fresh)
        self.assertEqual(len(merged["tables"][0]["rows"]),200001)
        manifest,parts=cp.partition(merged)
        self.assertGreater(len(parts),1)
        self.assertEqual(sum(p["rows"] for p in manifest["tables"][0]["parts"]),200001)
        restored=cp.unpack(manifest,parts.get)
        self.assertCountEqual([r["count"] for r in restored["tables"][0]["rows"]],range(200001))
        self.assertEqual(restored["tables"][0]["coverage"],merged["tables"][0]["coverage"])
        next_report=ph.merged_tables("cloudflare",AT,old,restored,report([make_row(200001)]))
        manifest2,parts2=cp.partition(next_report)
        self.assertEqual(sum(d["rows"] for d in manifest2["tables"][0]["parts"]),200002)
        self.assertGreaterEqual(len(parts.keys() & parts2.keys()),len(parts)-1)
        self.assertEqual(len(cp.unpack(manifest2,parts2.get)["tables"][0]["rows"]),200002)

    def test_old_v2_migration_then_partitioned_prior_read_and_reuse(self):
        previous=report([make_row(i) for i in (0,25000,50000)])
        store=Store()
        store.put(pub.CURRENT,bundle.packed_json({"version":1,"release":"f"*32,"slot":"a",
            "generatedAt":AT,"available":["cloudflare"],"historyImportVersion":1}))
        key="owner/v1/slot-a/cloudflare"
        store.values[key]=gzip.compress(bundle.packed_json(previous));store.meta[key]={"release":"f"*32}
        self.assertEqual(ph.read_prior(store)["cloudflare"],previous)
        next_report=ph.merged_tables("cloudflare",AT,previous,report([make_row(50001)]))
        manifest,parts=cp.partition(next_report)
        index,mapped=mapped_report(manifest,parts)
        promoted=pub.publish(store,index,mapped)
        self.assertEqual(promoted["slot"],"b")
        self.assertEqual(len(ph.read_prior(store)["cloudflare"]["tables"][0]["rows"]),4)
        old_writes=len([k for k in store.writes if k.startswith(cp.PART_PREFIX)])
        manifest2,parts2=cp.partition(ph.merged_tables("cloudflare",AT,next_report,report([make_row(50002)])))
        index2,mapped2=mapped_report(manifest2,parts2,"b"*32)
        pub.publish(store,index2,mapped2)
        self.assertEqual(len(ph.read_prior(store)["cloudflare"]["tables"][0]["rows"]),5)
        self.assertEqual(len([k for k in store.writes if k.startswith(cp.PART_PREFIX)]),old_writes+1)

    def test_missing_or_tampered_part_never_promotes_or_resets(self):
        manifest,parts=cp.partition(report([make_row(0),make_row(25000)]))
        digest=next(iter(parts))
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            cp.unpack(manifest,lambda k:b"tampered" if k==digest else parts[k])
        bad=copy.deepcopy(manifest);bad["tables"][0]["parts"][0]["rows"]+=1
        with self.assertRaisesRegex(ValueError,"row count mismatch"):
            cp.unpack(bad,parts.get)
        index,mapped=mapped_report(manifest,parts)
        store=Store()
        pub.publish(store,index,mapped)
        pointer=store.get(pub.CURRENT)
        store.values[cp.PART_PREFIX+digest]=b"tampered"
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            ph.read_prior(store)
        index2,mapped2=mapped_report(manifest,parts,"b"*32)
        with self.assertRaisesRegex(RuntimeError,"partition digest mismatch"):
            pub.publish(store,index2,mapped2)
        self.assertEqual(store.get(pub.CURRENT),pointer)

    def test_bundle_validation_and_downgrade_guard(self):
        manifest,parts=cp.partition(report([make_row(0)]))
        index,mapped=mapped_report(manifest,parts)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d);(path/"cloudflare-parts").mkdir()
            rows=[]
            for k,(encoded,_) in mapped.items():
                raw=base64.b64decode(encoded)
                if k.startswith("cloudflare-parts/"):
                    (path/(k+".gz")).write_bytes(raw)
                else:
                    (path/(k+".gz")).write_bytes(raw)
                    rows.append({"key":"owner/v1/"+index["release"]+"/"+k,"value":encoded,"base64":True})
            (path/"current.json").write_bytes(bundle.packed_json(index));(path/"objects.bulk.json").write_bytes(bundle.packed_json(rows))
            self.assertEqual(pub.validated(path)[1],mapped)
            (path/"cloudflare-parts"/(next(iter(parts))+".gz")).write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError,"invalid prepared"):
                pub.validated(path)
        store=Store();pub.publish(store,index,mapped)
        downgrade={**index,"release":"c"*32};downgrade.pop("cloudflareParts")
        pointer=store.get(pub.CURRENT)
        with self.assertRaisesRegex(ValueError,"refuse to downgrade"):
            pub.publish(store,downgrade,{})
        self.assertEqual(store.get(pub.CURRENT),pointer)

    def test_assemble_mixed_tables_roundtrip_and_small_series_do_not_add_kv_writes(self):
        day="2026-12-28"
        cloud=ht.v2("cloudflare",AT,[
            ht.table("cloudflare","daily","daily",[{"day":day,"site":"synthetic.invalid","at":AT,"requests":1}]),
            ht.table("cloudflare","dimensions","dimensions",[make_row(0),make_row(25000)])])
        with tempfile.TemporaryDirectory() as directory:
            tmp=Path(directory);source=tmp/"source";source.mkdir();ui=tmp/"ui";ui.mkdir()
            snap={"schema":"project-metrics.v1","repository":"CHNragdoll/anki-pipeline","collected_at":AT,
                  "stars":3,"forks":1,"history":{}}
            (source/"snapshot.json").write_bytes(bundle.packed_json(snap))
            (source/"history.json").write_text("{}")
            for suffix in ("html","js","css"):(ui/("owner-dashboard."+suffix)).write_text("synthetic")
            template=tmp/"template";template.write_text('<body><script type="application/json">__METRICS_JSON__</script><script>var x=1</script></body>')
            chart=tmp/"chart";chart.write_text("var y=1")
            extra=tmp/"cf.json";extra.write_bytes(bundle.packed_json(cloud))
            index=bundle.assemble(source,ui,template,[chart],tmp/"out",{"cloudflare":extra})
            self.assertEqual(len(index["cloudflareParts"]),2)
            index,mapped=pub.validated(tmp/"out")
            manifest=json.loads(gzip.decompress(base64.b64decode(mapped["cloudflare"][0])))
            self.assertEqual(manifest["tables"][0]["rows"],cloud["tables"][0]["rows"])
            store=Store();pub.publish(store,index,mapped)
            self.assertEqual(ph.read_prior(store)["cloudflare"],cloud)
            copy_index,copy_parts=cp.partition(cloud)
            self.assertEqual(set(copy_parts),set(index["cloudflareParts"]))
            self.assertEqual(copy_index,manifest)

    def test_eventual_visibility_and_no_negative_probe_or_duplicate_writes(self):
        manifest,parts=cp.partition(report([make_row(0),make_row(25000)]))
        index,mapped=mapped_report(manifest,parts)
        class Lag(Store):
            def __init__(self):
                super().__init__();self.reads={}
            def get(self,k):
                if k.startswith(cp.PART_PREFIX):
                    if k not in self.values:raise AssertionError("must not probe a missing key before write")
                    self.reads[k]=self.reads.get(k,0)+1
                    if self.reads[k]<2:return None
                return super().get(k)
            def metadata(self,k):
                if k.startswith(cp.PART_PREFIX) and self.reads.get(k,0)<3:return None
                return super().metadata(k)
        s=Lag()
        with patch.object(pub.time,"sleep") as sleep:
            pub.publish(s,index,mapped)
            self.assertEqual(sleep.call_count,2)
        self.assertEqual(len([k for k in s.writes if k.startswith(cp.PART_PREFIX)]),len(parts))
        self.assertEqual(len(ph.read_prior(s)["cloudflare"]["tables"][0]["rows"]),2)

    def test_partition_timeout_preserves_pointer_and_never_rewrites(self):
        manifest,parts=cp.partition(report([make_row(0)]))
        index,mapped=mapped_report(manifest,parts)
        class Stalled(Store):
            def get(self,k):
                if k.startswith(cp.PART_PREFIX):return None
                return super().get(k)
        s=Stalled()
        with patch.object(pub.time,"sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError,"still unavailable"):
                pub.publish(s,index,mapped)
            self.assertEqual(sleep.call_count,4)
        self.assertIsNone(s.get(pub.CURRENT))
        self.assertEqual(len(s.writes),1)

    def test_list_prefix_and_cursor_without_value_lookup(self):
        from urllib.parse import parse_qs,urlsplit
        kv=pub.KV("a"*32,"b"*32,"synthetic")
        first=cp.PART_PREFIX+"a"*64;second=cp.PART_PREFIX+"b"*64
        requests=[]
        def request(method,route,**unused):
            requests.append(parse_qs(urlsplit(route).query))
            if len(requests)==1:
                return bundle.packed_json({"success":True,"result":[{"name":first,"metadata":{"sha256":"a"*64}}],"result_info":{"cursor":"opaque+/="}})
            return bundle.packed_json({"success":True,"result":[{"name":second,"metadata":{"sha256":"b"*64}}],"result_info":{}})
        with patch.object(kv,"request",request):
            self.assertEqual(kv.partition_keys(cp.PART_PREFIX),{first:{"sha256":"a"*64},second:{"sha256":"b"*64}})
        self.assertEqual(requests[0]["prefix"],[cp.PART_PREFIX])
        self.assertEqual(requests[1]["prefix"],[cp.PART_PREFIX])
        self.assertEqual(requests[1]["cursor"],["opaque+/="])

    def test_other_report_budget_and_private_field_guards_remain(self):
        row={"day":"2026-12-28","at":AT,"runId":1,"attempt":1,"total":1}
        with self.assertRaisesRegex(ValueError,"row budget"):
            ht.v2("forks",AT,[ht.table("forks","observations","synthetic",[row]*200001)])
        invalid=report([make_row(0)])
        invalid["tables"][0]["rows"][0]["secret"]="never"
        with self.assertRaisesRegex(ValueError,"unexpected history field"):
            cp.partition(invalid)


if __name__=="__main__":
    unittest.main()
