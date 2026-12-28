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
if __package__ and __package__.startswith("scripts."):
    from ..download_page_urls import validate_event_pages
else:
    import sys
    sys.path.insert(0,str(ROOT / "scripts"))
    from download_page_urls import validate_event_pages
EXTRAS = {"download-sources","cloudflare","search-console","ga4","reconciliation","forks","git","chart-context","activity"}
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
    if key not in EXTRAS or not isinstance(obj,dict): raise ValueError("unknown supplemental report")
    from .history_tables import validate_table_v2, validate_chart_context
    if key=="chart-context":return validate_chart_context(obj)
    if obj.get("version")==2:return validate_table_v2(key,obj)
    if obj.get("version")!=1:raise ValueError("unknown supplemental report version")
    rows=obj.get("rows")
    if not isinstance(rows,list) or len(rows)>200000: raise ValueError("invalid rows")
    if key=="download-sources":
        required={"version","zone","collectedAt","start","end","rows"}
        if not required<=set(obj) or set(obj)-required-{"events","eventsTruncated","asOf","timedRequests","reconciliation","activeAssets"} or obj["zone"]!="Asia/Shanghai":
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
        optional=set(obj)-required
        if optional-{"reconciliation","activeAssets"}:
            from zoneinfo import ZoneInfo
            if not {"events","eventsTruncated"}<=optional or type(obj["eventsTruncated"]) is not bool or not isinstance(obj["events"],list) or len(obj["events"])>200000:raise ValueError("invalid full event archive")
            limit=datetime.fromisoformat(obj["collectedAt"].replace("Z","+00:00"))
            if "asOf" in obj:
                if not isinstance(obj["asOf"],str) or not obj["asOf"].endswith("Z"):raise ValueError("invalid event cutoff")
                cutoff=datetime.fromisoformat(timestamp(obj["asOf"]).replace("Z","+00:00"));
                if cutoff>limit:raise ValueError("event cutoff after collection")
                limit=cutoff
            dims=("source","release","asset","subject","coverage")
            totals={};seen=set();timed={}
            for row in rows:
                k=(row["day"],*(row[d] for d in dims))
                if k in totals:raise ValueError("duplicate authoritative day partition")
                totals[k]=row["requests"]
            for row in obj["events"]:
                if not isinstance(row,dict) or set(row)-{"pages"}!=(SOURCE_FIELDS-{"day"})|{"occurredAt"} or row["source"] not in {"website","legacy","readme"}:raise ValueError("invalid exact source event")
                t=row["occurredAt"]
                if not isinstance(t,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",t):raise ValueError("invalid exact event second")
                z=datetime.fromisoformat(t.replace("Z","+00:00"))
                if z>limit or type(row["requests"]) is not int or row["requests"]<=0:raise ValueError("bad event count or cutoff")
                validate_event_pages(row)
                dimsval=tuple(row[d] for d in dims);key=(t,*dimsval);daily=(z.astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat(),*dimsval)
                if key in seen or daily not in totals:raise ValueError("duplicate event or no authoritative day")
                seen.add(key);timed[daily]=timed.get(daily,0)+row["requests"]
                if timed[daily]>totals[daily]:raise ValueError("timed events exceed daily authority")
            if "timedRequests" in obj and (type(obj["timedRequests"]) is not int or obj["timedRequests"]!=sum(timed.values())):raise ValueError("inexact timed requests total")
        if "reconciliation" in obj:
            estimate=validate_unknown(obj["reconciliation"])
            actual=obj.get("asOf",obj["collectedAt"])
            if datetime.fromisoformat(estimate["asOf"].replace("Z","+00:00"))!=datetime.fromisoformat(actual.replace("Z","+00:00")):
                raise ValueError("mismatched Unknown cutoff")
        if "activeAssets" in obj:
            active=obj["activeAssets"]
            if not isinstance(active,list) or len(active)>20000:raise ValueError("invalid current asset allowlist")
            seen=set()
            for row in active:
                if not isinstance(row,dict) or set(row)!={"release","asset"} or any(not safe_asset_label(row[k]) for k in ("release","asset")):raise ValueError("invalid verified current asset")
                key=(row["release"],row["asset"])
                if key in seen:raise ValueError("duplicate active asset")
                seen.add(key)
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

def safe_asset_label(v):
    return isinstance(v,str) and 0<len(v)<=255 and not any(ord(c)<32 or c in "\\/<>?#" for c in v)

def active_assets(snapshot):
    # Current published assets only, not historical cumulatives or guessed URLs.
    pairs={(r["tag"],r["name"]) for r in snapshot.get("current_assets",[]) if isinstance(r,dict) and r.get("published") is True and type(r.get("asset_id")) is int and r["asset_id"]>0 and safe_asset_label(r.get("tag")) and safe_asset_label(r.get("name"))}
    return [{"release":tag,"asset":name} for tag,name in sorted(pairs)]

def validate_unknown(x):
    if not isinstance(x,dict) or set(x)!={"version","method","coverageSince","asOf","assets","intervals"} or x["version"]!=1 or x["method"]!="release_delta_minus_requests":raise ValueError("invalid Unknown estimate envelope")
    def moment(v):
        t=datetime.fromisoformat(timestamp(v).replace("Z","+00:00"))
        if t.utcoffset().total_seconds()!=0:raise ValueError("Unknown estimate needs UTC boundaries")
        return t
    end=moment(x["asOf"]);since=moment(x["coverageSince"]) if x["coverageSince"] is not None else None
    if since and since>end:raise ValueError("invalid Unknown coverage")
    assets=x["assets"]
    if not isinstance(assets,dict) or len(assets)>20000:raise ValueError("invalid Unknown asset map")
    for k,v in assets.items():
        if not re.fullmatch(r"[1-9][0-9]*",k) or not isinstance(v,dict) or set(v)!={"release","asset","subject","coverage"}:raise ValueError("invalid stable asset identity")
        if any(not isinstance(s,str) or len(s)>255 or any(ord(c)<32 or c in "\\/<>"
            for c in s) for s in v.values()):raise ValueError("invalid Unknown label")
    if not isinstance(x["intervals"],list):raise ValueError("invalid Unknown intervals")
    statuses={"estimated","missing_baseline","asset_changed","counter_reset","attribution_exceeds_raw","legacy_time_unknown","coverage_unknown","boundary_time_unknown"}
    recent={};total=0;zero_total=0
    for period in x["intervals"]:
        if not isinstance(period,dict) or set(period) not in ({"start","end","rows"},{"start","end","rows","zeroAssetIds"}) or not isinstance(period["rows"],list):raise ValueError("invalid Unknown interval")
        a,b=moment(period["start"]),moment(period["end"])
        if a>=b or b>end:raise ValueError("invalid exact interval")
        zero=period.get("zeroAssetIds",[])
        if not isinstance(zero,list) or len(zero)>len(assets):raise ValueError("invalid compact verified-zero list")
        zero_total+=len(zero)
        if zero_total>2_000_000 or (zero and (since is None or a<since)):raise ValueError("invalid compact zero coverage")
        for aid in zero:
            if not isinstance(aid,str) or aid not in assets or (aid in recent and a<recent[aid]):
                raise ValueError("duplicate, overlapping or unregistered compact zero")
            recent[aid]=b
        for row in period["rows"]:
            total+=1
            if total>200000:raise ValueError("Unknown estimate budget exceeded; partition instead of truncating")
            if not isinstance(row,dict) or set(row)!={"assetId","status","rawDelta","tracked","unknown"} or row["assetId"] not in assets or row["status"] not in statuses:raise ValueError("invalid Unknown row")
            aid=row["assetId"]
            if aid in recent and a<recent[aid]:raise ValueError("overlapping or duplicate Unknown interval")
            recent[aid]=b
            raw,tracked,unknown=(row[k] for k in ("rawDelta","tracked","unknown"))
            if raw is not None and (type(raw) is not int or (raw<0 and row["status"]!="counter_reset")):raise ValueError("invalid raw delta")
            if tracked is not None and (type(tracked) is not int or tracked<0):raise ValueError("invalid tracked count")
            if row["status"]=="estimated":
                if since is None or a<since or not all(type(v) is int and v>=0 for v in (raw,tracked,unknown)) or raw-tracked!=unknown:raise ValueError("invalid aligned Unknown arithmetic")
            elif unknown is not None:raise ValueError("uncomparable estimate must remain unknown")
    return x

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

def assemble(source,ui,template,charts,destination,extras=None,google_export=None,local_import=False,star_archive=None,fork_archive=None):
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
        if key=="download-sources":data={**data,"activeAssets":active_assets(snap)}
        blobs[key]=packed_json(clean_extra(key,data))
    if local_import:
        from .publish import KV
        from .persistent_history import integrate
        store=KV(os.getenv("OWNER_CF_ACCOUNT"),os.getenv("OWNER_KV_NAMESPACE"),os.getenv("OWNER_KV_WRITE_TOKEN"))
        for key,data in integrate(store,snap,{k:Path(v) for k,v in extras.items()},star_archive,fork_archive).items():
            blobs[key]=packed_json(clean_extra(key,data))
    cloudflare_parts={}
    if "cloudflare" in blobs:
        cloud=json.loads(blobs["cloudflare"])
        if cloud.get("version")==2:
            from .cloudflare_partitions import partition
            cloud,cloudflare_parts=partition(cloud)
            blobs["cloudflare"]=packed_json(cloud)
    release=uuid.uuid4().hex
    dest=destination; dest.mkdir(mode=0o700,parents=False)
    if cloudflare_parts:
        part_dir=dest/"cloudflare-parts";part_dir.mkdir(mode=0o700)
        for digest,data in cloudflare_parts.items():
            path=part_dir/(digest+".gz");path.write_bytes(data);path.chmod(0o600)
    rows=[]
    for key,data in blobs.items():
        zipped=gzip.compress(data,compresslevel=6,mtime=0)
        if len(zipped)>MAX_VALUE: raise ValueError(f"{key} exceeds KV limit; do not update pointer")
        p=dest/(key+".gz"); p.write_bytes(zipped); p.chmod(0o600)
        rows.append({"key":"owner/v1/"+release+"/"+key,"base64":True,"value":base64.b64encode(zipped).decode()})
    if len(packed_json(rows))>MAX_BULK: raise ValueError("encoded bundle exceeds publication budget")
    index={"version":1,"generatedAt":moment,"release":release,"available":sorted(blobs),"reportScriptHashes":hashes,
           "summary":summary_counts(snap),
           "reportBytes":len(report)}
    if "cloudflare" in blobs and json.loads(blobs["cloudflare"]).get("version")==3:
        index["cloudflareParts"]=sorted(cloudflare_parts)
    if local_import:index["historyImportVersion"]=1
    for file,obj in (("current.json",index),("objects.bulk.json",rows)):
        p=dest/file; p.write_bytes(packed_json(obj)); p.chmod(0o600)
    return index

def summary_counts(snap):
    out={out:snap[k] for out,k in (("stars","stars"),("forks","forks"),("ankiDownloads","apkg_downloads_all_releases"),("pdfDownloads","pdf_downloads_all_releases")) if type(snap.get(k)) is int and snap[k]>=0}
    if "pdfDownloads" not in out:
        r=snap.get("release_totals");total=snap.get("downloads_all_releases")
        if isinstance(r,dict) and r and type(total) is int and total>=0:
            values=list(r.values())
            if all(isinstance(v,dict) and type(v.get("release_downloads")) is int and v["release_downloads"]>=0 and
                all(k=="release_downloads" or (k.startswith("release_") and k.endswith("_downloads") and type(n) is int and n>=0) for k,n in v.items()) and
                sum(n for k,n in v.items() if k!="release_downloads")==v["release_downloads"] for v in values) and sum(v["release_downloads"] for v in values)==total:
                out["pdfDownloads"]=sum(v.get("release_pdf_downloads",0) for v in values)
    return out

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--render",type=Path,required=True);ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--ui",type=Path,default=ROOT/"apps/owner-analytics-ui")
    ap.add_argument("--google-export",type=Path,help="explicit Google-only export from Star app; never a full archive")
    ap.add_argument("--extra",action="append",default=[],metavar="KEY=AGGREGATE_JSON")
    ap.add_argument("--owner-local-import",action="store_true");ap.add_argument("--star-archive",type=Path);ap.add_argument("--fork-archive",type=Path)
    a=ap.parse_args()
    pairs=[s.split("=",1) for s in a.extra]
    if any(len(p)!=2 for p in pairs) or len(dict(pairs))!=len(pairs): ap.error("invalid or duplicate --extra")
    charts=[ROOT/"apps/star-roster"/(name+".js") for name in ["MetricsForecast","MetricsCharts","MetricsAtlasCharts"]]
    index=assemble(a.render,a.ui,ROOT/"scripts/project_metrics_dashboard.html",charts,a.output,dict(pairs),a.google_export,a.owner_local_import,a.star_archive,a.fork_archive)
    print(f"Prepared {len(index['available'])} private objects, data as of {index['generatedAt']}; not published.")
if __name__=="__main__": main()
