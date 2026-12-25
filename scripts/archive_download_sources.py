"""Fetch the authenticated aggregate document only from the fixed owner endpoint."""
import json
import os
import re
from datetime import datetime, timedelta, timezone
import sys
import urllib.request
from pathlib import Path
if __package__:
    from .download_page_urls import validate_event_pages
else:
    from download_page_urls import validate_event_pages

URL = "https://kaoyan.dad.ac.cn/api/download-source/report"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        return None

def fetch_report(day=None):
    token=os.environ["DOWNLOAD_SOURCE_REPORT_TOKEN"]
    if not token:
        raise ValueError("missing report credential")
    def page(url):
        req=urllib.request.Request(url,headers={"Authorization":"Bearer "+token,"Accept":"application/json",
                                            "User-Agent":"Anki-Pipeline-Report-Collector/1.0"})
        with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as res:
            data=res.read(8*1024*1024+1)
        if len(data)>8*1024*1024:
            raise ValueError("source report page exceeds limit")
        return json.loads(data)
    if day is not None:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",day): raise ValueError("invalid partition day")
        datetime.strptime(day,"%Y-%m-%d")
    report=page(URL+"?detail=2"+("&day="+day if day else ""))
    if report.get("version")!=1 or report.get("zone")!="Asia/Shanghai" or not isinstance(report.get("rows"),list):
        raise ValueError("source report unavailable")
    if "events" in report:
        seen=set()
        event_list=[]
        current=report
        previous=None
        timed={}
        while True:
            if any(current.get(k)!=report.get(k) for k in ("version","zone","start","end","asOf","collectedAt")):
                raise ValueError("inconsistent report cutoff")
            events=current["events"]
            if not isinstance(events,list) or len(events)>500: raise ValueError("invalid detail page")
            for row in events:
                t=row["occurredAt"]
                key=(t,row["source"],row["release"],row["asset"])
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",t) or (previous is not None and key>=previous):
                    raise ValueError("inconsistent timed record order")
                dt=datetime.strptime(t,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                day=dt.astimezone(timezone(timedelta(hours=8))).date().isoformat()
                if not report["start"]<=day<=report["end"] or type(row["requests"])!=int or row["requests"]<1:
                    raise ValueError("invalid timed count")
                validate_event_pages(row)
                daily=(day,*key[1:]);timed[daily]=timed.get(daily,0)+row["requests"]
                previous=key
            event_list.extend(events)
            cursor=current.get("eventsNext")
            if type(current["eventsTruncated"]) is not bool or bool(cursor)!=current["eventsTruncated"]:
                raise ValueError("inconsistent detail continuation")
            if cursor is None: break
            if not events or not isinstance(cursor,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,800}",cursor) or cursor in seen:
                raise ValueError("invalid detail continuation")
            seen.add(cursor)
            current=page(URL+"?cursor="+cursor)
        daily={(r["day"],r["source"],r["release"],r["asset"]):r["requests"] for r in report["rows"]}
        if sum(timed.values())!=report["timedRequests"] or any(n>daily.get(k,-1) for k,n in timed.items()):
            raise ValueError("timed and daily request counts do not reconcile")
        report.update(events=event_list,eventsTruncated=False)
        report.pop("eventsNext",None)
    return json.dumps(report,ensure_ascii=False,separators=(",",":")).encode()


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path);parser.add_argument("day",nargs="?")
    parser.add_argument("--history",type=Path,help="Optional current private raw GitHub history for estimated Unknown")
    args=parser.parse_args()
    payload=fetch_report(args.day)
    if args.history:
        if __package__:
            from .download_unknown import attach_reconciliation
        else:
            from download_unknown import attach_reconciliation
        source=json.loads(payload)
        if not attach_reconciliation(source,args.history,os.environ.get("DOWNLOAD_CHANNEL_COVERAGE_SINCE"),
                                     Path(__file__).resolve().parents[1]):
            print("Unknown estimate unavailable; preserving the independently measured source report.",file=sys.stderr)
        payload=json.dumps(source,ensure_ascii=False,separators=(",",":")).encode()
    args.output.write_bytes(payload)
