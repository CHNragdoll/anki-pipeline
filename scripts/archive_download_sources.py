"""Fetch the authenticated aggregate document only from the fixed owner endpoint."""
import json
import os
import sys
import urllib.request
from pathlib import Path

URL = "https://kaoyan.dad.ac.cn/api/download-source/report"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        return None

def fetch_report():
    token=os.environ["DOWNLOAD_SOURCE_REPORT_TOKEN"]
    if not token:
        raise ValueError("missing report credential")
    req=urllib.request.Request(URL,headers={"Authorization":"Bearer "+token,"Accept":"application/json",
                                            "User-Agent":"Anki-Pipeline-Report-Collector/1.0"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as res:
        data=res.read(8*1024*1024+1)
    if len(data)>8*1024*1024:
        raise ValueError("source report exceeds limit")
    report=json.loads(data)
    if report.get("version")!=1 or report.get("zone")!="Asia/Shanghai" or not isinstance(report.get("rows"),list):
        raise ValueError("source report unavailable")
    return data

if __name__=="__main__":
    Path(sys.argv[1]).write_bytes(fetch_report())
