#!/usr/bin/env python3
"""Collect owner-only Cloudflare edge aggregates (never write to Pages output)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.request
from pathlib import Path

HOSTS = ("kaoyan.dad.ac.cn", "yanxishi.dad.ac.cn")
ENDPOINT = "https://api.cloudflare.com/client/v4/graphql"


def iso(when: dt.datetime) -> str:
    return when.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def midnight(day: dt.date) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(), tzinfo=dt.timezone.utc)


def query(zone: str, start: dt.datetime, end: dt.datetime) -> str:
    if not re.fullmatch(r"[a-fA-F0-9]{32}", zone):
        raise ValueError("invalid Cloudflare zone identifier")
    # Only allowlisted host names and aggregate fields; no IP, URLs or UA data.
    common = f'datetime_geq: {json.dumps(iso(start))}, datetime_lt: {json.dumps(iso(end))}, requestSource: "eyeball", clientRequestHTTPHost_in: {json.dumps(HOSTS)}'
    return f'''{{ viewer {{ zones(filter: {{ zoneTag: "{zone}" }}) {{
      traffic: httpRequestsAdaptiveGroups(limit: 100, orderBy: [date_ASC], filter: {{{common}}}) {{
        count sum {{ visits }} dimensions {{ date clientRequestHTTPHost }} avg {{ sampleInterval }}
      }}
      pages: httpRequestsAdaptiveGroups(limit: 100, orderBy: [date_ASC], filter: {{{common}, edgeResponseContentTypeName: "html", edgeResponseStatus_geq: 200, edgeResponseStatus_lt: 300}}) {{
        count dimensions {{ date clientRequestHTTPHost }}
      }}
    }} }} }}'''


def fetch(token: str, document: str) -> dict:
    request = urllib.request.Request(ENDPOINT, data=json.dumps({"query": document}).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=18) as response:
        return json.load(response)


def number(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("invalid Cloudflare aggregate")
    return round(value)


def rows_from_response(payload: dict, start: dt.datetime, end: dt.datetime, collected_at: str) -> list[dict]:
    if payload.get("errors"):
        raise ValueError("Cloudflare GraphQL rejected aggregate query")
    zones = payload["data"]["viewer"]["zones"]
    if len(zones) != 1:
        raise ValueError("Cloudflare zone unavailable")
    first, last = start.date(), (end - dt.timedelta(microseconds=1)).date()
    result: dict[tuple[str, str], dict] = {}
    for field in ("traffic", "pages"):
        records = zones[0][field]
        if not isinstance(records, list) or len(records) >= 100:
            raise ValueError("Cloudflare aggregate missing or potentially truncated")
        seen = set()
        for record in records:
            dims = record["dimensions"]
            host, day = dims["clientRequestHTTPHost"], dims["date"]
            key = (host, day)
            if host not in HOSTS or not first <= dt.date.fromisoformat(day) <= last or key in seen:
                raise ValueError("unexpected Cloudflare aggregate dimension")
            seen.add(key)
            row = result.setdefault(key, {"host": host, "date": day, "requests": None, "views": None, "visits": None, "sample_interval": None, "collected_at": collected_at})
            if field == "traffic":
                row["requests"] = number(record["count"])
                row["visits"] = number(record["sum"]["visits"])
                sample = record.get("avg", {}).get("sampleInterval")
                row["sample_interval"] = number(sample) if sample is not None else None
            else:
                # Adaptive count is already estimated; do not multiply by sampleInterval.
                row["views"] = number(record["count"])
    return list(result.values())


ZONE_SCOPE = "dad.ac.cn"


def uv_query(zone: str, start: dt.date, end: dt.date, scope: str) -> str:
    """Provider-computed daily uniques only, never individual identifiers."""
    if not re.fullmatch(r"[a-fA-F0-9]{32}", zone) or scope not in (ZONE_SCOPE, *HOSTS):
        raise ValueError("invalid unique visitor scope")
    filters = f'date_geq: "{start.isoformat()}", date_lt: "{end.isoformat()}"'
    dims = "date"
    if scope != ZONE_SCOPE:
        # Legacy aggregates may not expose a hostname dimension. In that case
        # the query must fail rather than silently treating zone UV as host UV.
        filters += f', clientRequestHTTPHost: "{scope}"'
        dims += " clientRequestHTTPHost"
    return f'''{{ viewer {{ zones(filter: {{ zoneTag: "{zone}" }}) {{
        uniques: httpRequests1dGroups(limit: 100, orderBy: [date_ASC], filter: {{{filters}}}) {{
            uniq {{ uniques }} dimensions {{ {dims} }}
        }}
    }} }} }}'''


def uv_rows(payload: dict, start: dt.date, end: dt.date, scope: str, stamp: str) -> list[dict]:
    if payload.get("errors"):
        raise ValueError("Cloudflare unique visitor query unavailable")
    zones = payload["data"]["viewer"]["zones"]
    if len(zones) != 1:
        raise ValueError("Cloudflare zone unavailable")
    records = zones[0]["uniques"]
    if not isinstance(records, list) or len(records) >= 100:
        raise ValueError("invalid unique visitor groups")
    result = {}
    for record in records:
        dims = record["dimensions"]
        day = dims["date"]
        if not start <= dt.date.fromisoformat(day) < end or day in result:
            raise ValueError("invalid unique visitor day")
        if scope != ZONE_SCOPE and dims.get("clientRequestHTTPHost") != scope:
            raise ValueError("unverified hostname scope")
        result[day] = {"scope": scope, "date": day, "visitors": number(record["uniq"]["uniques"]), "collected_at": stamp}
    return list(result.values())


def collect_uv(token: str, zone: str, previous: dict | None, now: dt.datetime, fetcher=fetch) -> tuple[list[dict], dict]:
    """Refresh complete UTC days independently; retain older valid records on failures."""
    stamp, end = iso(now), now.date()
    start = end - dt.timedelta(days=29)
    saved = {}
    for row in (previous or {}).get("uv_days", []):
        if row.get("scope") in (ZONE_SCOPE, *HOSTS):
            dt.date.fromisoformat(row["date"])
            number(row["visitors"])
            saved[(row["scope"], row["date"])] = row
    status = {}
    for scope in (ZONE_SCOPE, *HOSTS):
        try:
            # All days from the provider's rollup, not a sum or inferred UV.
            rows = uv_rows(fetcher(token, uv_query(zone, start, end, scope)), start, end, scope, stamp)
            for row in rows:
                saved[(scope, row["date"])] = row
            status[scope] = "available" if rows else "no_data"
        except Exception:
            # No raw response errors, token, counts, or personal data in logs.
            status[scope] = "unavailable"
        print(f"Cloudflare daily unique visitor aggregate {scope}: {status[scope]}.", file=sys.stderr)
    return sorted(saved.values(), key=lambda r: (r["date"], r["scope"])), status


# Only low-cardinality provider categories or approved public path/domain labels
# are retained. No raw visitor identity fields appear in any query.
DETAIL_FIELDS = {
    "country": ("clientCountryName",),
    "device": ("clientDeviceType",),
    "browser": ("userAgentBrowser",),
    "os": ("userAgentOs", "userAgentOS"),
    "referer": ("clientRefererHost",),
    "path": ("clientRequestPath",),
    "status": ("edgeResponseStatus",),
    "crawler": ("verifiedBotCategory",),
}
BASE_PUBLIC_PATHS = ("/", "/math/", "/politics/", "/english/", "/cs408/", "/management199/",
    "/economics396/", "/answer-sheets/", "/workbooks/", "/annual2027/", "/analystic/",
    "/catalog/all/", "/catalog/", "/resources/redbook2027.anki/", "/trial/", "/guide/",
    "/study/", "/download/", "/login/", "/register/", "/index.html", "/yanxishi/app/")
# Checked-in exact paths from the publicly published sitemap (no user input).
def public_paths() -> tuple[str,...]:
    try:
        entries = json.loads(Path(__file__).with_name("cloudflare_public_paths.json").read_text())
        if not isinstance(entries,list) or len(entries)>500 or not all(isinstance(x,str) and re.fullmatch(r"/[a-zA-Z0-9._/-]*",x) for x in entries):
            raise ValueError("invalid public path allowlist")
        return tuple(sorted(set(BASE_PUBLIC_PATHS) | set(entries)))
    except (OSError,ValueError):
        return BASE_PUBLIC_PATHS


PUBLIC_PATHS = public_paths()
PUBLIC_REFERERS = frozenset(("google.com", "www.google.com", "google.com.hk", "www.google.com.hk",
    "bing.com", "www.bing.com", "baidu.com", "www.baidu.com", "github.com", "chatgpt.com",
    "l.meta.ai", "meta.ai", "kimi.com", "kimi.moonshot.cn", "yyz.ok.kimi.link", "yandex.com",
    "perplexity.ai", "www.perplexity.ai", "duckduckgo.com", "doubao.com", "www.doubao.com",
    "chnragdoll.github.io", *HOSTS, "zhihu.com", "www.zhihu.com", "bilibili.com", "www.bilibili.com",
    "ankiweb.net", "search.yahoo.com", "search.brave.com"))
DETAIL_LIMIT = 1000


def detail_windows(now: dt.datetime) -> dict[str, tuple[dt.datetime, dt.datetime]]:
    return {"24h": (now - dt.timedelta(hours=24), now),
            **{str(n): (midnight(now.date()-dt.timedelta(days=n-1)), now) for n in (7,28,30)}}


def detail_query(zone: str, start: dt.datetime, end: dt.datetime, kind: str, field: str, paths: tuple[str,...] | None = None) -> str:
    if not re.fullmatch(r"[a-fA-F0-9]{32}", zone) or field not in DETAIL_FIELDS.get(kind, ()):
        raise ValueError("invalid detail scope")
    filters = f'datetime_geq: {json.dumps(iso(start))}, datetime_lt: {json.dumps(iso(end))}, requestSource: "eyeball", clientRequestHTTPHost_in: {json.dumps(HOSTS)}'
    if kind == "path":
        safe = paths if paths is not None else PUBLIC_PATHS
        if not safe or not set(safe) <= set(PUBLIC_PATHS):
            raise ValueError("path not public")
        filters += f", clientRequestPath_in: {json.dumps(safe)}"
    # Status and crawler categories cover all requests. Visitor panels use
    # successful HTML only, count=pageviews, sum.visits=entry visits.
    if kind not in ("status", "crawler"):
        filters += ', edgeResponseContentTypeName: "html", edgeResponseStatus_geq: 200, edgeResponseStatus_lt: 300'
    return f'''{{ viewer {{ zones(filter: {{ zoneTag: "{zone}" }}) {{
        detail: httpRequestsAdaptiveGroups(limit: {DETAIL_LIMIT}, orderBy: [count_DESC], filter: {{{filters}}}) {{
            count sum {{ visits }} dimensions {{ clientRequestHTTPHost {field} }}
        }}
    }} }} }}'''


def detail_label(kind: str, value) -> str:
    if kind == "path":
        if value not in PUBLIC_PATHS:
            raise ValueError("non-public route in result")
        return value
    if kind == "referer":
        if not value:
            return "（无来源）"
        return str(value).lower() if str(value).lower() in PUBLIC_REFERERS else "其他来源（已归并）"
    if kind == "country":
        return value if isinstance(value, str) and re.fullmatch(r"[A-Z]{2}", value) else "未知"
    if kind == "status":
        status = number(value)
        if not 100 <= status <= 599:
            return "其他"
        return str(status)
    if kind == "device":
        value = str(value).lower()
        return value if value in {"desktop", "mobile", "tablet", "bot", "other"} else "其他"
    if kind == "crawler" and not value:
        return "未验证 / 未知"
    # Parsed browser and OS families / provider bot category only, never UA.
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9 _./+-]{1,56}", value):
        return "其他"
    # Plain category, but don't archive identifiers or strings that look like
    # a versioned fingerprint rather than a family label.
    if any(len(part) > 20 for part in value.split()) or value.count(".") > 1:
        return "其他"
    return value


def detail_rows(payload: dict, kind: str, field: str) -> tuple[list[dict], bool]:
    if payload.get("errors"):
        raise ValueError("detail unavailable")
    zones = payload["data"]["viewer"]["zones"]
    if len(zones) != 1:
        raise ValueError("invalid zone")
    records = zones[0]["detail"]
    if not isinstance(records, list) or len(records) > DETAIL_LIMIT:
        raise ValueError("invalid detail response")
    result = {}
    seen = set()
    for row in records:
        dims = row["dimensions"]
        host, raw = dims["clientRequestHTTPHost"], dims[field]
        if host not in HOSTS or (host, str(raw)) in seen:
            raise ValueError("unexpected detail dimension")
        seen.add((host, str(raw)))
        label = detail_label(kind, raw)
        target = result.setdefault((host,label), {"host": host,"label":label,"count":0,"visits":0})
        target["count"] += number(row["count"])
        target["visits"] += number(row["sum"]["visits"])
    return sorted(result.values(), key=lambda r: (r["host"], -r["count"], r["label"])), len(records) == DETAIL_LIMIT


def hourly_query(zone: str, start: dt.datetime, end: dt.datetime) -> str:
    # Same aggregation as daily collection, only time bucket changes.
    return query(zone, start, end).replace("date_ASC", "datetimeHour_ASC").replace("dimensions { date ", "dimensions { datetimeHour ").replace("limit: 100", "limit: 500")


def hourly_rows(payload: dict, start: dt.datetime, end: dt.datetime, stamp: str) -> list[dict]:
    if payload.get("errors"):
        raise ValueError("hourly unavailable")
    zones = payload["data"]["viewer"]["zones"]
    if len(zones) != 1:
        raise ValueError("invalid zone")
    result = {}
    for kind in ("traffic", "pages"):
        records = zones[0][kind]
        if not isinstance(records,list) or len(records)>=500:
            raise ValueError("hourly groups missing or truncated")
        seen = set()
        for item in records:
            dim = item["dimensions"]
            host, when = dim["clientRequestHTTPHost"], dim["datetimeHour"]
            time = dt.datetime.fromisoformat(when.replace("Z","+00:00"))
            if host not in HOSTS or not start.replace(minute=0,second=0,microsecond=0) <= time < end or (host,when) in seen:
                raise ValueError("invalid hourly dimension")
            seen.add((host,when))
            row = result.setdefault((host,when),{"host":host,"date":when,"views":None,"visits":None,"requests":None,"sample_interval":None,"collected_at":stamp})
            if kind == "traffic":
                row["requests"] = number(item["count"])
                row["visits"] = number(item["sum"]["visits"])
            else:
                row["views"] = number(item["count"])
    return sorted(result.values(), key=lambda r:(r["date"],r["host"]))


def collect_details(token: str, zone: str, previous: dict | None, now: dt.datetime, fetcher=fetch, selected_window: str | None = None) -> dict:
    windows = detail_windows(now)
    if selected_window is not None:
        windows = {k:v for k,v in windows.items() if k==selected_window}
    prior = {(x["kind"],x["window"]): x for x in (previous or {}).get("detail_sets", [])}
    stamp = iso(now)
    def collect_one(kind):
        collected = []
        field = None
        for window, (start,end) in windows.items():
            # Candidate schema alternatives where providers name parsed families
            # differently. Try each on the first window only.
            candidates = (field,) if field else DETAIL_FIELDS[kind]
            item = None
            for candidate in candidates:
                try:
                    if kind == "path":
                        # Disjoint exact public paths, small filter batches.
                        rows=[]; truncated=False
                        for offset in range(0,len(PUBLIC_PATHS),50):
                            paths = PUBLIC_PATHS[offset:offset+50]
                            subset, cut = detail_rows(fetcher(token,detail_query(zone,start,end,kind,candidate,paths)),kind,candidate)
                            if any(r["label"] not in paths for r in subset):
                                raise ValueError("unverified path batch")
                            rows.extend(subset); truncated |= cut
                    else:
                        rows, truncated = detail_rows(fetcher(token,detail_query(zone,start,end,kind,candidate)),kind,candidate)
                    field = candidate
                    item = {"kind":kind,"window":window,"start":iso(start),"end":iso(end),
                            "collected_at":stamp,"status":"truncated" if truncated else ("available" if rows else "no_data"),"rows":rows}
                    break
                except Exception:
                    continue
            if item is None:
                # A failing field does not prevent the remaining dimensions.
                old = prior.get((kind,window))
                item = {**old,"status":"stale"} if old and old.get("rows") else {"kind":kind,"window":window,"start":iso(start),"end":iso(end),"collected_at":stamp,"status":"unavailable","rows":[]}
            collected.append(item)
            if field is None:
                # First window unavailable: skip further attempts within this run.
                for other,(os_,oe) in windows.items():
                    if other != window:
                        old = prior.get((kind,other))
                        collected.append({**old,"status":"stale"} if old and old.get("rows") else {"kind":kind,"window":other,"start":iso(os_),"end":iso(oe),"collected_at":stamp,"status":"unavailable","rows":[]})
                break
        print(f"Cloudflare visitor dimension {kind}: {'available' if field else 'unavailable'}.",file=sys.stderr)
        return collected
    # Bound concurrency and query count below the documented 300/5min rate.
    with ThreadPoolExecutor(max_workers=4) as pool:
        details = [x for items in pool.map(collect_one, DETAIL_FIELDS) for x in items]
    # Local manual refresh queries only the currently selected visitor window.
    # Other valid encrypted/cloud values remain usable but explicitly stale.
    if selected_window is not None:
        details.extend({**item, "status": "stale"} for key,item in prior.items() if key[1] not in windows and item.get("rows"))
    if "24h" in windows:
        hs, he = windows["24h"]
        try:
            hourly = hourly_rows(fetcher(token, hourly_query(zone, hs, he)),hs,he,stamp)
            hourly_status = "available" if hourly else "no_data"
        except Exception:
            hourly = (previous or {}).get("hourly",[])
            hourly_status = "stale" if hourly else "unavailable"
    else:
        hourly = (previous or {}).get("hourly",[])
        hourly_status = "stale" if hourly else "unavailable"
    print(f"Cloudflare hourly aggregate: {hourly_status}.",file=sys.stderr)
    return {"detail_sets": details, "hourly":hourly,"hourly_status":hourly_status}


def merge(previous: dict | None, fresh: list[dict], collected_at: str) -> dict:
    if not fresh:
        raise ValueError("empty collection; preserving the previous encrypted report")
    result = {}
    if previous:
        if previous.get("schema_version") != 1 or previous.get("timezone") != "UTC":
            raise ValueError("unsupported Cloudflare archive")
        for row in previous["days"]:
            if row["host"] not in HOSTS:
                raise ValueError("unexpected previous host")
            dt.date.fromisoformat(row["date"])
            result[(row["host"], row["date"])] = row
    for row in fresh:
        result[(row["host"], row["date"])] = row
    return {"schema_version": 1, "timezone": "UTC", "collected_at": collected_at,
            "days": sorted(result.values(), key=lambda r: (r["date"], r["host"]))}


def collect(token: str, zone: str, previous: dict | None, now: dt.datetime | None = None, fetcher=fetch, selected_window: str | None = None) -> dict:
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    collected_at = iso(now)
    # 30 UTC days, within 31-day retention. Small 7-day chunks reduce sampling;
    # refresh old observations from the source so late corrections replace old values.
    start = midnight(now.date() - dt.timedelta(days=29))
    fresh = []
    while start < now:
        end = min(start + dt.timedelta(days=7), now)
        fresh.extend(rows_from_response(fetcher(token, query(zone, start, end)), start, end, collected_at))
        start = end
    report = merge(previous, fresh, collected_at)
    try:
        report["uv_days"], report["uv_status"] = collect_uv(token, zone, previous, now, fetcher)
    except Exception:
        # Optional UV must not block existing edge traffic collections.
        report["uv_days"] = (previous or {}).get("uv_days", [])
        report["uv_status"] = {scope: "unavailable" for scope in (ZONE_SCOPE, *HOSTS)}
    try:
        report.update(collect_details(token, zone, previous, now, fetcher, selected_window))
    except Exception:
        # Rich detail must never block PV/Visits/Requests/UV archive.
        for key in ("detail_sets", "hourly", "hourly_status"):
            if key in (previous or {}):
                report[key] = previous[key]
    return report


def local_main() -> int:
    """Authenticated host-only IPC. Token in stdin, report in stdout; no files."""
    try:
        request = json.loads(sys.stdin.read(20_000_000))
        token, zone, window = request["token"], request["zone"], request["window"]
        if not isinstance(token,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{10,512}",token):
            raise ValueError("invalid token")
        if not re.fullmatch(r"[a-fA-F0-9]{32}",zone) or window not in ("24h","7","28","30","90"):
            raise ValueError("invalid local request")
        previous = request.get("previous")
        if previous is not None and not isinstance(previous,dict):
            raise ValueError("invalid previous report")
        report = collect(token,zone,previous,selected_window=window)
        json.dump(report,sys.stdout,ensure_ascii=False,separators=(",",":"))
        return 0
    except Exception:
        # No raw errors or token in stdout/stderr. Caller keeps last good report.
        print("Cloudflare live refresh unsuccessful.",file=sys.stderr)
        return 1


def main() -> int:
    if sys.argv[1:] == ["--local-json"]:
        return local_main()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    token, zone = os.environ.get("CLOUDFLARE_ANALYTICS_TOKEN", ""), os.environ.get("CLOUDFLARE_ANALYTICS_ZONE_ID", "")
    if not token or not zone:
        print("Cloudflare statistics not configured; keeping prior encrypted report.", file=sys.stderr)
        return 2
    try:
        previous = json.loads(args.previous.read_text()) if args.previous.exists() else None
        report = collect(token, zone, previous)
        # No partial archive on errors. Caller chooses protected RUNNER_TEMP only.
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            json.dump(report, target, ensure_ascii=False, separators=(",", ":"))
        return 0
    except Exception as exc:
        # Never print provider error bodies, query, token, response, or private counts.
        print(f"Cloudflare aggregate collection unsuccessful ({type(exc).__name__}); previous archive retained.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
