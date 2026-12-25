"""Prepare a private, versioned read-only dashboard bundle. No network or cloud writes.

Run on the trusted metrics runner, *outside the repository and Pages artifact*.
Only the five explicit AggregateTable keys, Fork table, Git table, and download
source schema are accepted as optional inputs. Never copy an arbitrary directory.
"""
from __future__ import annotations
import argparse
import base64
import gzip
import hashlib
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXTRAS = {"download-sources","cloudflare","search-console","ga4","reconciliation","forks","git"}
# Compressed KV values have a 25 MiB ceiling; leave headroom and fail before publishing.
MAX_VALUE = 24 * 1024**2
MAX_BULK = 70 * 1024**2
SNAP_KEYS=set("schema repository collected_at stars forks open_issues_and_prs license apkg_downloads_all_releases pdf_downloads_all_releases downloads_all_releases current_assets release_totals books languages commits_30_days commit_days default_branch commit_coverage_start commit_coverage_end current_stargazer_dates star_roster_comparison traffic_sample traffic_unavailable history download_slots download_slot_releases".split())
HISTORY_KEYS=set("views views_window clones clones_window stars popular_traffic downloads star_forecasts stars_beijing".split())
REJECT_KEYS={"password","passphrase","secret","email","authorization","cookie","set-cookie","api_key","access_token","refresh_token","private_key","client_secret","privatekey","star_roster","token","stargazers","users"}
SOURCE_FIELDS = {"day","source","release","asset","subject","coverage","requests"}
# Fixed, reviewed table dimensions/metrics. Arbitrary raw rows, user identifiers,
# credentials, local paths and report-specific private metadata are not accepted.
TABLE_FIELDS = {
 "cloudflare": {"day","site","requests","visits","bytes","cachedRequests","cachedBytes","pageViews","uniqueVisitors"},
 "search-console": {"day","site","clicks","impressions","ctr","position"},
 "ga4": {"day","site","views","visitors","sessions","downloadClicks"},
 "reconciliation": {"day","start","end","added","removed","net","observed","difference"},
 "forks": {"day","total","added","removed","net"},
 "git": {"day","commits","merges","changedFiles","additions","deletions"},
}
SITES = {"kaoyan.dad.ac.cn","chnragdoll.github.io","yanxishi.dad.ac.cn","anki-pipeline","yanxishi","all"}

def packed_json(x):
    return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()

def timestamp(s):
    if not isinstance(s,str) or "T" not in s: raise ValueError("missing explicit timestamp")
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    if d.tzinfo is None: raise ValueError("timezone required")
    return s

def day(s):
    if not isinstance(s,str) or not re.fullmatch(r"\d{4}-\d\d-\d\d",s): raise ValueError("date required")
    datetime.strptime(s,"%Y-%m-%d")
    return s

def clean_extra(key,obj):
    if key not in EXTRAS or not isinstance(obj,dict) or obj.get("version")!=1: raise ValueError("unknown supplemental report")
    rows=obj.get("rows")
    if not isinstance(rows,list) or len(rows)>200000: raise ValueError("invalid rows")
    if key=="download-sources":
        if set(obj)!={"version","zone","collectedAt","start","end","rows"} or obj["zone"]!="Asia/Shanghai":
            raise ValueError("invalid download-source envelope")
        timestamp(obj["collectedAt"]); day(obj["start"]); day(obj["end"])
        if obj["start"]>obj["end"]: raise ValueError("inverted date range")
        for r in rows:
            if not isinstance(r,dict) or set(r)!=SOURCE_FIELDS or r["source"] not in {"website","legacy","readme"}:
                raise ValueError("invalid download-source record")
            if not obj["start"]<=day(r["day"])<=obj["end"] or type(r["requests"]) is not int or r["requests"]<0: raise ValueError("invalid request counts")
            for field in ["release","asset","subject","coverage"]:
                v=r[field]
                if not isinstance(v,str) or len(v)>255 or any(ord(c)<32 for c in v) or any(c in v for c in "\\/<>"): raise ValueError("invalid asset dimension")
        return obj
    if set(obj)!={"version","generatedAt","columns","rows"}: raise ValueError("invalid aggregate envelope")
    timestamp(obj["generatedAt"])
    cols=obj["columns"]
    if not isinstance(cols,list) or not cols or any(not isinstance(c,dict) or set(c)!={"key","label"} or c["key"] not in TABLE_FIELDS[key] or not isinstance(c["label"],str) or len(c["label"])>40 for c in cols):
        raise ValueError("unreviewed table columns")
    ids={c["key"] for c in cols}
    if len(cols)!=len(ids) or "day" not in ids: raise ValueError("duplicate columns or missing day")
    for r in rows:
        if not isinstance(r,dict) or not set(r)<=ids: raise ValueError("unknown row field")
        day(r.get("day"))
        for k,v in r.items():
            if k=="site" and v not in SITES: raise ValueError("unreviewed site")
            if k not in {"day","site"} and v is not None and type(v) not in (int,float): raise ValueError("expected aggregate number")
    return obj

def reviewed_snapshot(snap,history):
    if (not isinstance(snap,dict) or snap.get("schema")!="project-metrics.v1" or snap.get("repository")!="CHNragdoll/anki-pipeline"
            or set(snap)-SNAP_KEYS or not isinstance(history,dict) or set(history)-HISTORY_KEYS
            or not isinstance(snap.get("history",{}),dict) or set(snap.get("history",{}))-HISTORY_KEYS):
        raise ValueError("unreviewed metrics schema; preserve the previous bundle")
    # Reject unexpected identity/credential containers even below known report
    # dimensions. Accept only the data of the existing aggregate producer.
    for root in (snap,history):
        todo=[root]
        while todo:
            value=todo.pop()
            if isinstance(value,dict):
                if any(str(k).lower() in REJECT_KEYS for k in value): raise ValueError("private identity or credential field")
                todo.extend(v for v in value.values() if isinstance(v,(list,dict)))
            elif isinstance(value,list): todo.extend(v for v in value if isinstance(v,(list,dict)))
    return timestamp(snap["collected_at"])

def make_report(template, data, scripts):
    if template.count("__METRICS_JSON__")!=1: raise ValueError("dashboard template marker changed")
    # Hash reviewed code *before* adding snapshot data. The inert JSON cannot close its script.
    active=re.findall(r"<script>(.*?)</script>",template,re.DOTALL)
    if len(active)!=1 or template.count("</body>")!=1: raise ValueError("dashboard executable layout changed")
    if any("</script" in s.lower() for s in scripts): raise ValueError("unexpected script delimiter")
    payload=packed_json(data).decode().replace("&","\\u0026").replace("<","\\u003c").replace(">","\\u003e")
    report=template.replace("__METRICS_JSON__",payload).replace("</body>","".join("<script>"+s+"</script>" for s in scripts)+"</body>")
    for alias in ("workbooks","english","math","politics","cs408","management199","economics396","answer-sheets"):
        report=report.replace(f'href="./{alias}/',f'href="https://kaoyan.dad.ac.cn/{alias}/')
    hashes=["sha256-"+base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in active+scripts]
    return report.encode(),hashes

def assemble(source,ui,template,charts,destination,extras=None,google_export=None):
    # Destination is newly created mode 0700. No live upload, credentials, keys, or report samples in Git.
    destination=Path(destination).resolve()
    if destination.is_relative_to(ROOT.resolve()) or destination.is_relative_to(Path(source).resolve()):
        raise ValueError("private output must be outside repository and source")
    if destination.exists(): raise FileExistsError(destination)
    extras=extras or {}
    if set(extras)-EXTRAS: raise ValueError("unrecognized supplemental input")
    snap=json.loads((source/"snapshot.json").read_bytes()); history=json.loads((source/"history.json").read_bytes())
    moment=reviewed_snapshot(snap,history)
    report,hashes=make_report(template.read_text(),snap,[p.read_text() for p in charts])
    blobs={"shell":(ui/"owner-dashboard.html").read_bytes(),"css":(ui/"owner-dashboard.css").read_bytes(),
           "js":(ui/"owner-dashboard.js").read_bytes(),"report":report,"snapshot":packed_json(snap),"history":packed_json(history)}
    from .aggregates import from_cloudflare, from_snapshot, from_google_export
    for key,aggregate in from_snapshot(snap).items(): blobs[key]=packed_json(aggregate)
    if google_export:
        for key,aggregate in from_google_export(json.loads(Path(google_export).read_bytes())).items():
            if key in extras: raise ValueError("duplicate Google input")
            blobs[key]=packed_json(aggregate)
    for key,path in extras.items():
        data=json.loads(Path(path).read_bytes())
        if key=="cloudflare" and isinstance(data,dict) and data.get("schema_version")==1: data=from_cloudflare(data)
        blobs[key]=packed_json(clean_extra(key,data))
    release=uuid.uuid4().hex
    dest=destination; dest.mkdir(mode=0o700,parents=False)
    rows=[]
    for key,data in blobs.items():
        zipped=gzip.compress(data,compresslevel=6,mtime=0)
        if len(zipped)>MAX_VALUE: raise ValueError(f"{key} exceeds KV limit; do not update pointer")
        p=dest/(key+".gz"); p.write_bytes(zipped); p.chmod(0o600)
        rows.append({"key":"owner/v1/"+release+"/"+key,"base64":True,"value":base64.b64encode(zipped).decode()})
    if len(packed_json(rows))>MAX_BULK: raise ValueError("encoded bundle exceeds publication budget")
    index={"version":1,"generatedAt":moment,"release":release,"available":sorted(blobs),"reportScriptHashes":hashes,
           "summary":{out:snap[k] for out,k in (("stars","stars"),("forks","forks"),("ankiDownloads","apkg_downloads_all_releases"),("pdfDownloads","pdf_downloads_all_releases")) if type(snap.get(k)) is int and snap[k]>=0},
           "reportBytes":len(report)}
    for file,obj in (("current.json",index),("objects.bulk.json",rows)):
        p=dest/file; p.write_bytes(packed_json(obj)); p.chmod(0o600)
    return index

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--render",type=Path,required=True);ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--ui",type=Path,default=ROOT/"apps/owner-analytics-ui")
    ap.add_argument("--google-export",type=Path,help="explicit Google-only export from Star app; never a full archive")
    ap.add_argument("--extra",action="append",default=[],metavar="KEY=AGGREGATE_JSON")
    a=ap.parse_args()
    pairs=[s.split("=",1) for s in a.extra]
    if any(len(p)!=2 for p in pairs) or len(dict(pairs))!=len(pairs): ap.error("invalid or duplicate --extra")
    charts=[ROOT/"apps/star-roster"/(name+".js") for name in ["MetricsForecast","MetricsCharts","MetricsAtlasCharts"]]
    index=assemble(a.render,a.ui,ROOT/"scripts/project_metrics_dashboard.html",charts,a.output,dict(pairs),a.google_export)
    print(f"Prepared {len(index['available'])} private objects, data as of {index['generatedAt']}; not published.")
if __name__=="__main__": main()
