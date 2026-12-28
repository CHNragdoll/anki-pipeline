"""Reviewed history tables for the private site. No arbitrary fields or raw credentials."""
from __future__ import annotations
import math,re
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit

# Type declarations are per table. All dimensions are explicitly reviewed.
D,N,T,S,B="day","number","timestamp","text","bool"
SCHEMAS={
 "forks":{
 "observations":{"day":D,"at":T,"runId":N,"attempt":N,"total":N,"status":S},
 "current":{"day":D,"at":T,"accountId":N,"ownerId":N,"fullName":S,"createdAt":T},
 "changes":{"day":D,"at":T,"runId":N,"attempt":N,"action":S,"accountId":N,"ownerId":N,"fullName":S,"createdAt":T,"previousAt":T}},
 "reconciliation":{
 "observations":{"day":D,"at":T,"previousAt":T,"runId":N,"attempt":N,"status":S,"added":N,"removed":N,"net":N,"observed":N,"difference":N,"total":N},
 "current":{"day":D,"at":T,"accountId":N,"login":S,"starredAt":T},
 "changes":{"day":D,"at":T,"runId":N,"attempt":N,"action":S,"accountId":N,"login":S,"starredAt":T,"previousAt":T}},
 "git":{"daily":{"day":D,"commits":N},"commits":{"day":D,"at":T,"hash":S,"branch":S,"subject":S,"bot":B}},
 "cloudflare":{
 "daily":{"day":D,"site":S,"at":T,"requests":N,"visits":N,"pageViews":N,"uniqueVisitors":N,"sampleInterval":N},
 "hourly":{"day":D,"at":T,"site":S,"requests":N,"visits":N,"pageViews":N,"sampleInterval":N},
 "uv":{"day":D,"at":T,"site":S,"uniqueVisitors":N},
 "dimensions":{"day":D,"at":T,"site":S,"kind":S,"window":S,"start":T,"end":T,"label":S,"count":N,"visits":N,"status":S}},
 "search-console":{
 "daily":{"day":D,"site":S,"clicks":N,"impressions":N,"ctr":N,"position":N},
 "pages":{"day":D,"start":D,"end":D,"site":S,"page":S,"clicks":N,"impressions":N,"ctr":N,"position":N},
 "queries":{"day":D,"start":D,"end":D,"site":S,"page":S,"query":S,"clicks":N,"impressions":N,"ctr":N,"position":N},
 "site-total":{"day":D,"start":D,"end":D,"site":S,"clicks":N,"impressions":N,"ctr":N,"position":N}},
 "ga4":{
 "downloads":{"day":D,"site":S,"page":S,"slot":S,"downloadClicks":N},
 "daily":{"day":D,"site":S,"views":N,"visitors":N,"downloadClicks":N},
 "pages":{"day":D,"start":D,"end":D,"site":S,"page":S,"count":N,"visitors":N},
 "sources":{"day":D,"start":D,"end":D,"site":S,"label":S,"count":N,"visitors":N},
 "hosts":{"day":D,"start":D,"end":D,"site":S,"label":S,"count":N,"visitors":N},
 "site-total":{"day":D,"start":D,"end":D,"site":S,"views":N,"visitors":N,"downloadClicks":N,"converted":N}},
 "activity":{
 "app-log":{"day":D,"at":T,"category":S,"status":S,"runId":N},
 "background-log":{"day":D,"at":T,"category":S,"status":S,"runId":N},
 "scheduler-attempts":{"day":D,"at":T,"phase":S,"origin":S,"runId":N,"confirmedCreatedAt":T}}
}
LABELS={"day":"日期","at":"采集／提交时间","runId":"运行编号","attempt":"尝试","total":"观察总数","status":"状态","accountId":"GitHub 数字ID","ownerId":"所有者 ID","fullName":"公开仓库名称","createdAt":"创建时间","action":"变化分类","previousAt":"前一次采集","added":"新增","removed":"移除","net":"名单净增","observed":"仓库数值净增","difference":"差异","login":"GitHub 公开账号","starredAt":"Star时间","commits":"提交数","hash":"提交 SHA","branch":"官方分支","subject":"提交标题","bot":"机器人","site":"站点/范围","requests":"边缘请求","visits":"访问","pageViews":"HTML 浏览","uniqueVisitors":"独立访客","sampleInterval":"采样间隔","kind":"维度","window":"区间","start":"起始","end":"结束","label":"名称","count":"计数","clicks":"点击","impressions":"展示","ctr":"点击率（0–1）","position":"平均位置","page":"公开页面","query":"可见搜索词","slot":"下载栏目","downloadClicks":"下载点击","views":"浏览","visitors":"用户","converted":"转化","category":"分类","phase":"阶段","origin":"发起方式","confirmedCreatedAt":"确认创建时间"}
SECRET_PATTERN=re.compile(r"(?:gh[pousr]_[A-Za-z0-9_]{16,}|github_pat_[A-Za-z0-9_]{16,}|Bearer\s+[A-Za-z0-9_.-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)",re.I)
def _day(x):
    if not isinstance(x,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",x):raise ValueError("invalid history day")
    datetime.strptime(x,"%Y-%m-%d");return x
def _stamp(x):
    if not isinstance(x,str) or len(x)>45:raise ValueError("invalid history time")
    d=datetime.fromisoformat(x.replace("Z","+00:00"))
    if "T" not in x or d.tzinfo is None:raise ValueError("history needs explicit timezone")
    return x
def _text(x,limit=2048):
    if not isinstance(x,str) or len(x)>limit or any(ord(c)<32 for c in x) or SECRET_PATTERN.search(x):raise ValueError("unreviewed history text")
    return x
def table(report,table_id,label,rows,zone="UTC",complete=False,note="",columns=None):
    schema=SCHEMAS[report][table_id]; keys=columns or list(schema)
    times=sorted((r.get("at") or r.get("day")) for r in rows if r.get("at") or r.get("day"))
    result={"id":table_id,"label":label,"columns":[{"key":k,"label":LABELS[k]} for k in keys],"rows":rows,"timeZone":zone,
            "coverage":{"start":times[0],"end":times[-1],"complete":complete,"note":note} if times else None}
    return result
def v2(report,generated,tables):
    return validate_table_v2(report,{"version":2,"generatedAt":generated,"tables":tables})
def validate_table_v2(report,obj):
    if report not in SCHEMAS or not isinstance(obj,dict) or set(obj)!={"version","generatedAt","tables"} or obj["version"]!=2:raise ValueError("invalid v2 history envelope")
    _stamp(obj["generatedAt"]);tables=obj["tables"]
    if not isinstance(tables,list) or not 1<=len(tables)<=len(SCHEMAS[report]):raise ValueError("invalid history tables")
    names=set();total=0
    for t in tables:
        if not isinstance(t,dict) or set(t)!={"id","label","columns","rows","timeZone","coverage"} or t["id"] not in SCHEMAS[report] or t["id"] in names:raise ValueError("unknown duplicate history table")
        names.add(t["id"]);schema=SCHEMAS[report][t["id"]];_text(t["label"],80)
        ZoneInfo(t["timeZone"])
        coverage=t["coverage"]
        if coverage is not None:
            if not isinstance(coverage,dict) or set(coverage)!={"start","end","complete","note"} or type(coverage["complete"]) is not bool:raise ValueError("invalid coverage")
            for x in ("start","end"):
                if "T" in coverage[x]:_stamp(coverage[x])
                else:_day(coverage[x])
            _text(coverage["note"],500)
        cols=t["columns"]
        if not isinstance(cols,list) or not cols or len(cols)>len(schema):raise ValueError("invalid history columns")
        ids=set()
        for c in cols:
            if not isinstance(c,dict) or set(c)!={"key","label"} or c["key"] not in schema or c["key"] in ids:raise ValueError("unreviewed history column")
            ids.add(c["key"]);_text(c["label"],50)
        rows=t["rows"]
        if not isinstance(rows,list):raise ValueError("invalid history rows")
        total+=len(rows)
        # Cloudflare has a lossless, independently bounded partition transport.
        # Other reports retain the original total-row guard.
        if report!="cloudflare" and total>200000:raise ValueError("history report exceeds row budget; no silent truncation")
        for r in rows:
            if not isinstance(r,dict) or not set(r)<=ids:raise ValueError("unexpected history field")
            for k,v in r.items():
                if v is None:continue
                ty=schema[k]
                if ty==D:_day(v)
                elif ty==T:_stamp(v)
                elif ty==S:
                    _text(v)
                    if k=="page" and ("?" in v or "#" in v or urlsplit(v).username or urlsplit(v).password):raise ValueError("private page query/fragment")
                elif ty==N:
                    if type(v) not in (int,float) or not math.isfinite(v):raise ValueError("invalid history numeric value")
                elif ty==B and type(v) is not bool:raise ValueError("invalid boolean")
    return obj
def validate_chart_context(obj):
    if not isinstance(obj,dict) or obj.get("version")!=1 or set(obj)-{"version","generatedAt","atlas","starRoster"}:raise ValueError("invalid chart context")
    _stamp(obj["generatedAt"])
    def number(v):return type(v) in (int,float) and math.isfinite(v) and v>=0
    def arr(x):
        if not isinstance(x,list) or len(x)>200000:raise ValueError("chart context row budget exceeded")
        return x
    if "atlas" in obj:
        a=obj["atlas"]
        if not isinstance(a,dict) or set(a)-{"events","runs","commits"}:raise ValueError("unknown atlas field")
        if "events" in a and not all(number(v) for v in arr(a["events"])):raise ValueError("invalid event timestamp")
        for r in arr(a.get("runs",[])):
            if not isinstance(r,dict) or set(r)!={"time","event","outcome","duration"} or not number(r["time"]) or not number(r["duration"]):raise ValueError("invalid run context")
            _text(r["event"],40);_text(r["outcome"],40)
        for r in arr(a.get("commits",[])):
            if not isinstance(r,dict) or set(r)!={"time","bot"} or not number(r["time"]) or type(r["bot"]) is not bool:raise ValueError("invalid commit context")
    if "starRoster" in obj:
        sr=obj["starRoster"]
        if not isinstance(sr,dict) or set(sr)-{"counts","starSamples"}:raise ValueError("invalid roster context")
        for k,v in sr.get("counts",{}).items():
            _day(k)
            if not isinstance(v,dict) or set(v)!={"sampleTime","sampleCount","settledCount"} or not number(v["sampleTime"]) or any(type(v[x]) is not int or v[x]<0 for x in ("sampleCount","settledCount")) or v["settledCount"]<v["sampleCount"]:raise ValueError("invalid actual boundary")
        for r in arr(sr.get("starSamples",[])):
            if not isinstance(r,dict) or set(r)!={"time","count"} or not number(r["time"]) or type(r["count"]) is not int or r["count"]<0:raise ValueError("invalid actual roster sample")
    return obj
