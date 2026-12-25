"""Build owner dashboard tables from existing producer *counts*, never account rows.

No provider calls, credentials or disk scanning; caller passes verified ordinary data.
The private source archive itself is never copied as a cloud object.
"""
from __future__ import annotations
from .bundle import clean_extra, day, timestamp

LABELS={"day":"日期（UTC）","site":"站点","total":"当前 Fork","added":"新增","removed":"移除","net":"净增",
        "observed":"仓库总数变化","difference":"差异","commits":"默认分支提交",
        "requests":"边缘请求","visits":"访问","pageViews":"HTML 浏览","uniqueVisitors":"独立访客"}
def table(key,stamp,columns,rows):
    return clean_extra(key,dict(version=1,generatedAt=timestamp(stamp),
              columns=[{"key":k,"label":LABELS[k]} for k in columns],rows=rows))
def n(v):
    return type(v) is int and v>=0

def from_snapshot(s):
    stamp=timestamp(s["collected_at"]);out={}
    date=stamp[:10]
    commits=s.get("commit_days")
    if isinstance(commits,dict) and commits:
        out["git"]=table("git",stamp,["day","commits"],[{"day":day(k),"commits":v} for k,v in sorted(commits.items()) if n(v)])
    if n(s.get("forks")):
        out["forks"]=table("forks",stamp,["day","total"],[{"day":date,"total":s["forks"]}])
    cmp=s.get("star_roster_comparison",{})
    if cmp.get("status")=="compared" and all(n(cmp.get(k)) for k in ["current_count","previous_count","added","removed"]):
        stamp=timestamp(cmp["collected_at"]); net=cmp["added"]-cmp["removed"]; observed=cmp["current_count"]-cmp["previous_count"]
        out["reconciliation"]=table("reconciliation",stamp,["day","added","removed","net","observed","difference"],
                                [dict(day=stamp[:10],added=cmp["added"],removed=cmp["removed"],net=net,observed=observed,difference=net-observed)])
    return out

def from_cloudflare(s):
    if s.get("schema_version")!=1 or s.get("timezone")!="UTC": raise ValueError("unsupported Cloudflare archive")
    # Daily host-scoped aggregates only. Zone-wide UV must NOT be presented as a per-host metric.
    uv={(r.get("date"),r.get("scope")):r.get("visitors") for r in s.get("uv_days",[]) if r.get("scope") in {"kaoyan.dad.ac.cn","yanxishi.dad.ac.cn"}}
    rows=[]
    for r in s["days"]:
        if r.get("host") not in {"kaoyan.dad.ac.cn","yanxishi.dad.ac.cn"}: raise ValueError("unreviewed host")
        d=day(r["date"]); host=r["host"]
        v={"requests":r.get("requests"),"visits":r.get("visits"),"pageViews":r.get("views"),"uniqueVisitors":uv.get((d,host))}
        if any(x is not None and not n(x) for x in v.values()): raise ValueError("invalid host aggregate")
        rows.append(dict(day=d,site=host,**v))
    return table("cloudflare",s["collected_at"],["day","site","requests","visits","pageViews","uniqueVisitors"],rows)

def from_google_export(export):
    """Accept only the App's explicit Google-only export. Drop query/page/slot labels.

    Do not read keychains, local project files, Google OAuth settings or arbitrary
    exports. GA4 event counts are summed from the producer's disjoint groups; GSC
    comes only from per-property daily totals and not its incomplete query rows.
    """
    if export.get("schema_version")!=1 or export.get("repository")!="CHNragdoll/anki-pipeline":
        raise ValueError("unsupported Star app Google export")
    stamp=timestamp(export["exported_at"]); datasets=export["datasets"]
    allowed={"search_console","ga4_download_clicks"}
    if not isinstance(datasets,list) or not datasets or len(datasets)>2 or any(d.get("id") not in allowed for d in datasets):
        raise ValueError("export only the Google Search Console / GA4 datasets, not a full App archive")
    out={}
    for ds in datasets:
        if ds.get("status")!="ok":continue
        data=ds["data"]
        if ds["id"]=="search_console":
            rows=[]
            for raw in data["days"]:
                dims=raw["keys"]
                if not isinstance(dims,list) or len(dims)!=1:raise ValueError("expected provider daily totals")
                row={"day":day(dims[0]),"site":"chnragdoll.github.io"}
                for k in ("clicks","impressions","ctr","position"):
                    val=raw.get(k)
                    if val is not None and (type(val) not in (int,float) or val<0):raise ValueError("invalid GSC count")
                    row[k]=val
                rows.append(row)
            cols=[{"key":k,"label":v} for k,v in zip(("day","site","clicks","impressions","ctr","position"),("日期（太平洋时间）","站点","点击","展示","点击率（0–1）","平均位置"))]
            key="search-console"
        else:
            totals={}
            for raw in data["rows"]:
                d=day(raw["day"]);val=raw["count"]
                if not n(val):raise ValueError("invalid event count")
                totals[d]=totals.get(d,0)+val
            zone=data.get("timezone")
            # Label only validated IANA timezone identifiers, never arbitrary notes.
            if zone:
                from zoneinfo import ZoneInfo
                ZoneInfo(zone)
            label=f"日期（{zone}）" if zone else "日期（GA4 属性时区）"
            cols=[{"key":"day","label":label},{"key":"site","label":"站点"},{"key":"downloadClicks","label":"下载按钮点击"}]
            rows=[dict(day=k,site="chnragdoll.github.io",downloadClicks=v) for k,v in sorted(totals.items())]
            key="ga4"
        if key in out:raise ValueError("duplicate Google series")
        out[key]=clean_extra(key,dict(version=1,generatedAt=stamp,columns=cols,rows=rows))
    return out
