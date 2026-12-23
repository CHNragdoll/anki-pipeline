import datetime as dt
import unittest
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
