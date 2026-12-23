import datetime as dt
import contextlib
import io
import json
import unittest
from unittest.mock import patch
from scripts import cloudflare_metrics as cf

HOST = cf.HOSTS[0]
ZONE = 'a' * 32
START = dt.datetime(2026, 12, 22, tzinfo=dt.timezone.utc)
END = START + dt.timedelta(days=1)
STAMP = cf.iso(END)


def response(traffic=(), pages=()):
    return {'data': {'viewer': {'zones': [{'traffic': list(traffic), 'pages': list(pages)}]}}, 'errors': None}


def traffic(day='2026-12-22', count=42, visits=3, host=HOST):
    return {'count': count, 'sum': {'visits': visits}, 'dimensions': {'date': day, 'clientRequestHTTPHost': host}, 'avg': {'sampleInterval': 10}}


def pages(day='2026-12-22', count=17, host=HOST):
    return {'count': count, 'dimensions': {'date': day, 'clientRequestHTTPHost': host}}


class TestCloudflare(unittest.TestCase):
    def parse(self, payload):
        return cf.rows_from_response(payload, START, END, STAMP)

    def test_aggregate_sampling_already_weighted(self):
        row, = self.parse(response([traffic()], [pages()]))
        self.assertEqual((row['requests'], row['views'], row['visits'], row['sample_interval']), (42, 17, 3, 10))

    def test_unobserved_not_zero(self):
        row, = self.parse(response([traffic()], []))
        self.assertIsNone(row['views'])
        self.assertEqual(self.parse(response()), [])
        with self.assertRaises(ValueError): cf.merge(None, [], STAMP)

    def test_failure_and_unexpected_dimensions(self):
        with self.assertRaises(ValueError): self.parse({'errors': [{'message': 'failure'}]})
        with self.assertRaises(ValueError): self.parse(response([traffic(host='other.example')]))
        with self.assertRaises(ValueError): self.parse(response([traffic(), traffic()]))
        with self.assertRaises(ValueError): self.parse(response([traffic(count=-1)]))

    def test_history_revises_without_duplicate(self):
        old = self.parse(response([traffic()], [pages()]))
        earlier = dict(old[0], date='2026-10-01')
        previous = cf.merge(None, old + [earlier], STAMP)
        fresh = self.parse(response([traffic(count=40)], [pages(count=15)]))
        merged = cf.merge(previous, fresh, STAMP)
        self.assertEqual(len(merged['days']), 2)
        self.assertEqual(merged['days'][0], earlier)
        self.assertEqual(merged['days'][1]['views'], 15)

    def test_uv_query_has_no_identifiers_and_verifies_host(self):
        start, end = START.date(), END.date()
        for scope in (cf.ZONE_SCOPE, *cf.HOSTS):
            query = cf.uv_query(ZONE, start, end, scope)
            self.assertIn('uniq { uniques }', query)
            self.assertNotIn('clientIP', query)
            self.assertNotIn('userAgent', query)
            if scope != cf.ZONE_SCOPE:
                self.assertIn(scope, query)
                self.assertIn('dimensions { date clientRequestHTTPHost }', query)
        def result(host=None):
            dims = {'date': '2026-12-22'}
            if host:
                dims['clientRequestHTTPHost'] = host
            return {'data': {'viewer': {'zones': [{'uniques': [{'uniq': {'uniques': 12}, 'dimensions': dims}]}]}}}
        self.assertEqual(cf.uv_rows(result(), start, end, cf.ZONE_SCOPE, STAMP)[0]['visitors'], 12)
        self.assertEqual(cf.uv_rows(result(HOST), start, end, HOST, STAMP)[0]['scope'], HOST)
        with self.assertRaises(ValueError): cf.uv_rows(result(), start, end, HOST, STAMP)
        with self.assertRaises(ValueError): cf.uv_rows(result('foreign.example'), start, end, HOST, STAMP)
        with self.assertRaises(ValueError): cf.uv_rows({'errors': ['denied']}, start, end, HOST, STAMP)

    def test_daily_uv_retained_on_provider_failure_not_summed(self):
        old = {'scope': cf.ZONE_SCOPE, 'date': '2026-10-01', 'visitors': 9, 'collected_at': STAMP}
        old_host = dict(old, scope=HOST)
        def fetcher(token, query):
            if 'clientRequestHTTPHost' in query:
                return {'errors': [{'message': 'unsupported dimension'}]}
            return {'data': {'viewer': {'zones': [{'uniques': [
                {'uniq': {'uniques': 6}, 'dimensions': {'date': '2026-12-21'}},
                {'uniq': {'uniques': 7}, 'dimensions': {'date': '2026-12-22'}},
            ]}]}}}
        rows, status = cf.collect_uv('dummy', ZONE, {'uv_days': [old, old_host]}, END, fetcher)
        self.assertEqual(status[cf.ZONE_SCOPE], 'available')
        self.assertEqual(status[HOST], 'unavailable')
        self.assertEqual(len(rows), 4)
        self.assertIn(old, rows)
        self.assertIn(old_host, rows)
        self.assertEqual([r['visitors'] for r in rows if r['date'].startswith('2026-12')], [6, 7])
        self.assertNotIn(13, [r['visitors'] for r in rows])

    def test_detail_query_windows_privacy_and_scope(self):
        windows=cf.detail_windows(END)
        self.assertEqual(set(windows), {"24h","7","28","30"})
        for (a,b) in windows.values():
            self.assertLessEqual(b-a, dt.timedelta(days=30))
        for kind,fields in cf.DETAIL_FIELDS.items():
            for field in fields:
                q=cf.detail_query(ZONE,START,END,kind,field)
                self.assertIn(field,q)
                self.assertIn("clientRequestHTTPHost_in",q)
                self.assertNotIn("clientRequestQuery",q)
                self.assertNotIn("clientIP",q)
                self.assertNotIn("clientIp",q)
                self.assertNotRegex(q,r"\buserAgent\b")
                if kind=="path":
                    self.assertIn("clientRequestPath_in",q)
                    self.assertIn("/math/",q)
                    self.assertIn("/yanxishi/app/",q)
                    self.assertNotIn("/yanxishi/app/data/",q)
                if kind not in ("status","crawler"):
                    self.assertIn('edgeResponseContentTypeName: "html"',q)
        self.assertIn("datetimeHour",cf.hourly_query(ZONE,START,END))
        self.assertNotIn("date_ASC",cf.hourly_query(ZONE,START,END))
        with self.assertRaises(ValueError): cf.detail_query(ZONE,START,END,"country","clientIP")

    def test_detail_response_independent_scope_and_redaction(self):
        def payload(field, values):
            return {"data":{"viewer":{"zones":[{"detail":[{"count":n,"sum":{"visits":1},"dimensions":{"clientRequestHTTPHost":host,field:v}} for host,v,n in values]}]}}}
        rows, truncated=cf.detail_rows(payload("clientRefererHost",[(HOST,"chatgpt.com",4),(HOST,"private.unique.host",7),(HOST,"unknown.lan",2),(cf.HOSTS[1],"chatgpt.com",3)]),"referer","clientRefererHost")
        self.assertFalse(truncated)
        self.assertTrue(any(x["label"]=="其他来源（已归并）" and x["count"]==9 for x in rows))
        self.assertFalse(any("private" in x["label"] or ".lan" in x["label"] for x in rows))
        self.assertEqual(sum(x["count"] for x in rows if x["host"]==cf.HOSTS[1]),3)
        with self.assertRaises(ValueError): cf.detail_rows(payload("clientRequestPath",[(HOST,"/token-hidden",1)]),"path","clientRequestPath")
        with self.assertRaises(ValueError): cf.detail_rows(payload("clientCountryName",[("unexpected.host","CN",1)]),"country","clientCountryName")

    def test_detail_collection_independent_failures_and_hourly(self):
        windows=cf.detail_windows(END)
        old={"kind":"referer","window":"7","status":"available","rows":[{"host":HOST,"label":"github.com","count":1,"visits":1}],"start":STAMP,"end":STAMP,"collected_at":STAMP}
        def fetcher(token,document):
            if "clientCountryName" in document:
                return {"data":{"viewer":{"zones":[{"detail":[{"count":4,"sum":{"visits":3},"dimensions":{"clientRequestHTTPHost":HOST,"clientCountryName":"CN"}}]}]}}}
            if "datetimeHour" in document:
                hour=cf.iso(windows["24h"][0])
                return response([{"count":42,"sum":{"visits":3},"dimensions":{"datetimeHour":hour,"clientRequestHTTPHost":HOST}}],[{"count":17,"dimensions":{"datetimeHour":hour,"clientRequestHTTPHost":HOST}}])
            return {"errors":[{"message":"unavailable"}]}
        r=cf.collect_details("fake",ZONE,{"detail_sets":[old]},END,fetcher)
        self.assertEqual(len(r["detail_sets"]),len(cf.DETAIL_FIELDS)*4)
        self.assertEqual(next(x for x in r["detail_sets"] if x["kind"]=="referer" and x["window"]=="7")["status"],"stale")
        self.assertEqual(next(x for x in r["detail_sets"] if x["kind"]=="country" and x["window"]=="30")["status"],"available")
        self.assertEqual(r["hourly_status"],"available")
        self.assertEqual(r["hourly"][0]["views"],17)
        self.assertEqual(r["hourly"][0]["visits"],3)

    def test_local_helper_uses_stdin_and_selected_window(self):
        sample = {"token":"fake-local-test-token","zone":ZONE,"window":"24h","previous":{"schema_version":1}}
        output,err=io.StringIO(),io.StringIO()
        with patch("sys.stdin",io.StringIO(json.dumps(sample))), contextlib.redirect_stdout(output),contextlib.redirect_stderr(err),patch.object(cf,"collect",return_value={"test":"result"}) as collect:
            self.assertEqual(cf.local_main(),0)
        self.assertEqual(json.loads(output.getvalue()),{"test":"result"})
        self.assertNotIn(sample["token"],output.getvalue()+err.getvalue())
        collect.assert_called_once_with(sample["token"],ZONE,sample["previous"],selected_window="24h")
        sample["window"]="invalid"
        output,err=io.StringIO(),io.StringIO()
        with patch("sys.stdin",io.StringIO(json.dumps(sample))),contextlib.redirect_stdout(output),contextlib.redirect_stderr(err),patch.object(cf,"collect") as collect:
            self.assertEqual(cf.local_main(),1)
        collect.assert_not_called()
        self.assertEqual(output.getvalue(),"")
        self.assertNotIn(sample["token"],err.getvalue())

    def test_local_scope_only_queries_current_window_and_preserves_other_data(self):
        prev={"detail_sets":[{"kind":"country","window":"28","status":"available","rows":[{"host":HOST,"label":"CN","count":1,"visits":1}]}],"hourly":[{"host":HOST,"date":"2026-12-22T00:00:00Z"}]}
        calls=[]
        def unavailable(token,q):
            calls.append(q)
            return {"errors":[{"message":"test"}]}
        result=cf.collect_details("dummy",ZONE,prev,END,unavailable,selected_window="7")
        self.assertTrue(any(x["kind"]=="country" and x["window"]=="28" and x["status"]=="stale" for x in result["detail_sets"]))
        self.assertEqual(result["hourly_status"],"stale")
        self.assertTrue(all("datetimeHour" not in q for q in calls))
        self.assertTrue(all("2026-12-17T00:00:00Z" in q for q in calls))
        self.assertLess(len(calls),15)

    def test_query_minimal_and_utc_chunks(self):
        q = cf.query(ZONE, START, END)
        for field in ('requestSource: "eyeball"', 'edgeResponseContentTypeName: "html"', 'sum { visits }', 'clientRequestHTTPHost', *cf.HOSTS):
            self.assertIn(field, q)
        for field in ('userAgent', 'clientIP', 'clientRequestPath'):
            self.assertNotIn(field, q)
        calls=[]
        def mock(token, document):
            calls.append(document)
            return response([traffic()], [pages()]) if '2026-12-22T' in document or '2026-12-23T' in document else response()
        # Instead of date-specific mocked groups, check empty result is never fabricated.
        def empty(token, document):
            calls.append(document)
            return response()
        with self.assertRaises(ValueError): cf.collect('dummy', ZONE, None, END, empty)
        self.assertEqual(len(calls), 5)
        with self.assertRaises(ValueError): cf.query('bad', START, END)


if __name__ == '__main__': unittest.main()
