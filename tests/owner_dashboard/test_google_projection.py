import unittest
from scripts.owner_dashboard.aggregates import from_google_export
class Tests(unittest.TestCase):
    def test_only_daily(self):
        e={"schema_version":1,"repository":"CHNragdoll/anki-pipeline","exported_at":"2026-12-25T10:01:00Z","datasets":[
            {"id":"search_console","status":"ok","data":{"days":[{"keys":["2026-12-25"],"clicks":4,"impressions":20,"ctr":.2,"position":3.0}],"queries":[{"keys":["PRIVATE QUERY"]}]}},
            {"id":"ga4_download_clicks","status":"ok","data":{"timezone":"Asia/Shanghai","rows":[{"day":"2026-12-25","page":"/privatepath","slot":"skip","count":2},{"day":"2026-12-25","count":3}]}}]}
        output=from_google_export(e)
        self.assertNotIn("PRIVATE QUERY",str(output));self.assertNotIn("privatepath",str(output));self.assertEqual(output["ga4"]["rows"][0]["downloadClicks"],5)
        e["datasets"].append({"id":"star_roster","status":"ok","data":{}})
        with self.assertRaises(ValueError):from_google_export(e)
