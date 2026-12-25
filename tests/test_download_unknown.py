from copy import deepcopy
import unittest
from pathlib import Path
from scripts.download_unknown import reconcile, attach_reconciliation

D="2026-12-26"; T=lambda minute:f"{D}T00:{minute:02}:00Z"
K=dict(release="math-exams",asset="a.pdf",subject="数学一",coverage="2000—2026")
def report():
    return dict(version=1,zone="Asia/Shanghai",start=D,end=D,collectedAt=T(55),asOf=T(55),eventsTruncated=False,timedRequests=2,
                rows=[dict(**K,source="website",day=D,requests=2)],
                events=[dict(**K,source="website",occurredAt=T(27),requests=2)])
def history():
    return {"downloads":{"assets":{"1":["math-exams","a.pdf"],"2":["math-exams","b.pdf"],"9":["metadata","foo.png"]},
            "samples":{T(20):{"counts":{"1":10,"2":7,"9":1}},T(30):{"counts":{"1":15,"2":7,"9":20}},
                       T(40):{"counts":{"1":16,"2":8,"9":100}},T(59):{"counts":{"1":200,"2":8,"9":101}}},
            "renamed_assets":{}}}
def result(h=None,r=None,since=T(19)):
    return reconcile(history() if h is None else h,report() if r is None else r,since)
class UnknownReconciliationTests(unittest.TestCase):
    def test_aligned_raw_same_asset_absent_is_not_zero_and_measured_three_unaffected(self):
        r=report();before=deepcopy(r);x=result(r=r)
        self.assertEqual(r,before)
        self.assertEqual(x["method"],"release_delta_minus_requests")
        self.assertEqual(set(x["assets"]),{"1","2"});self.assertEqual(len(x["intervals"]),2)
        a,=x["intervals"][0]["rows"]
        self.assertEqual(a,{"assetId":"1","status":"estimated","rawDelta":5,"tracked":2,"unknown":3})
        self.assertEqual(x["intervals"][0]["zeroAssetIds"],["2"]);self.assertEqual(x["intervals"][1]["rows"][0]["unknown"],1)
        self.assertNotIn("occurredAt",a);self.assertNotIn("source",a)
    def test_marker_and_complete_archive_are_mandatory(self):
        self.assertEqual(result(since=None)["intervals"],[])
        r=report();r["eventsTruncated"]=True;self.assertEqual(result(r=r)["intervals"],[])
        self.assertEqual(result(since=T(25))["intervals"][0]["rows"][0]["status"],"coverage_unknown")
        self.assertEqual(result(since=T(50))["intervals"],[])
    def test_reset_mismatch_missing_and_changed_id_do_not_generate_unknown(self):
        for value,want in [(9,"counter_reset"),(11,"attribution_exceeds_raw"),(None,"missing_baseline")]:
            h=history()
            if value is None: del h["downloads"]["samples"][T(30)]["counts"]["1"]
            else: h["downloads"]["samples"][T(30)]["counts"]["1"]=value
            row=result(h=h)["intervals"][0]["rows"][0]
            self.assertEqual(row["status"],want);self.assertIsNone(row["unknown"])
        h=history();a=h["downloads"];a["assets"]["3"]=list(a["assets"]["1"])
        del a["samples"][T(30)]["counts"]["1"];a["samples"][T(30)]["counts"]["3"]=15
        rows=result(h=h)["intervals"][0]["rows"]
        self.assertTrue(all(r["status"]=="asset_changed" and r["unknown"] is None for r in rows if r["assetId"] in {"1","3"}))
        h=history();h["downloads"]["renamed_assets"]["1"]="rename.pdf"
        self.assertEqual(result(h=h)["intervals"][0]["rows"][0]["status"],"asset_changed")
    def test_legacy_residual_same_file_unavailable_unrelated_asset_unaffected(self):
        r=report();r["rows"][0]["requests"]=4
        w=result(r=r)["intervals"][0];a,=w["rows"]
        self.assertEqual(a["status"],"legacy_time_unknown");self.assertIsNone(a["unknown"]);self.assertEqual(w["zeroAssetIds"],["2"])
    def test_boundary_and_raw_registry_gap(self):
        r=report();r["events"][0]["occurredAt"]=T(30)
        for window in result(r=r)["intervals"]:
            self.assertEqual(window["rows"][0]["status"],"boundary_time_unknown")
        h=history();h["downloads"]["samples"][T(30)]["counts"]["999"]=4
        for window in result(h=h)["intervals"]:self.assertEqual(window["rows"],[])
    def test_inconsistent_source_evidence_rejected_never_called_unknown(self):
        for change in ("source","total"):
            r=report()
            if change=="source":r["events"][0]["source"]="Unknown"
            else:r["timedRequests"]=0
            with self.assertRaises(ValueError):result(r=r)


    def test_optional_failed_estimate_never_discards_measured_data(self):
        r=report();old=deepcopy(r)
        self.assertFalse(attach_reconciliation(r,Path("not-present-here"),T(19),Path(".")))
        self.assertEqual(r,old)
        self.assertTrue(attach_reconciliation(r,Path("not-present-here"),None,Path(".")))
        self.assertEqual(r["reconciliation"]["intervals"],[])
        self.assertEqual(r["events"],old["events"])

    def test_common_projection_is_accepted_by_owner_boundary(self):
        from scripts.owner_dashboard.bundle import clean_extra
        src=report();src["reconciliation"]=result(r=src)
        self.assertIs(clean_extra("download-sources",src),src)

    def test_compact_zeros_prove_membership_and_cannot_mask_a_nonzero_row(self):
        from scripts.owner_dashboard.bundle import clean_extra
        src=report();r=result(r=src);src["reconciliation"]=r
        self.assertEqual(r["intervals"][0]["zeroAssetIds"],["2"])
        self.assertEqual(clean_extra("download-sources",src),src)
        for bad in (["1"],["2","2"],["absent"],[12]):
            x=deepcopy(src);x["reconciliation"]["intervals"][0]["zeroAssetIds"]=bad
            with self.assertRaises(ValueError):clean_extra("download-sources",x)
        w=deepcopy(src);w["reconciliation"]["coverageSince"]=None
        with self.assertRaises(ValueError):clean_extra("download-sources",w)
