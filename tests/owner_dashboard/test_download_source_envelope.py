"""Strict owner-only v1 acceptance for legacy, timed, and optional estimated data."""
from copy import deepcopy
import unittest
from scripts.owner_dashboard.bundle import clean_extra

def fixture():
    at="2026-12-26T01:00:00Z";d="2026-12-26"
    label=dict(release="math-exams",asset="test.pdf",subject="数学",coverage="2026")
    dim=dict(**label,source="website")
    row=dict(**dim,day=d,requests=5)
    env=dict(version=1,zone="Asia/Shanghai",start=d,end=d,collectedAt=at,rows=[row])
    timed=dict(asOf=at,eventsTruncated=False,timedRequests=2,events=[dict(**dim,occurredAt="2026-12-26T00:45:00Z",requests=2)])
    unknown=dict(version=1,method="release_delta_minus_requests",asOf=at,coverageSince="2026-12-26T00:00:00Z",
                 assets={"1":label},intervals=[dict(start="2026-12-26T00:30:00Z",end=at,
                 rows=[dict(assetId="1",status="estimated",rawDelta=5,tracked=2,unknown=3)])])
    return env,timed,unknown

class SourceReportV1Tests(unittest.TestCase):
    def test_legacy_timed_and_separate_optional_estimate(self):
        env,timed,unknown=fixture()
        for r in (env,{**env,**timed},{**env,**timed,"reconciliation":unknown}):
            self.assertEqual(clean_extra("download-sources",r),r)
    def test_denies_identity_false_timestamps_overcount_and_wrong_fourth_source(self):
        env,timed,unknown=fixture()
        for field,val in (("ip","synthetic"),("requests",6),("occurredAt","2026-12-26"),("source","Unknown")):
            r=deepcopy({**env,**timed});r["events"][0][field]=val
            with self.subTest(field=field),self.assertRaises(ValueError):clean_extra("download-sources",r)
        for mod in ("total","duplicate","outside","extra","cutoff"):
            r=deepcopy({**env,**timed,"reconciliation":unknown})
            if mod=="total":r["reconciliation"]["intervals"][0]["rows"][0]["unknown"]=400
            if mod=="duplicate":r["events"]*=2
            if mod=="outside":r["events"][0]["occurredAt"]="2026-12-27T00:00:00Z"
            if mod=="extra":r["eventsNext"]="unexpected-not-archive"
            if mod=="cutoff":r["reconciliation"]["asOf"]="2026-12-26T01:00:30Z"
            with self.subTest(mod=mod),self.assertRaises(ValueError):clean_extra("download-sources",r)
