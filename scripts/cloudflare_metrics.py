#!/usr/bin/env python3
"""Collect owner-only Cloudflare edge aggregates (never write to Pages output)."""
from __future__ import annotations

import argparse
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


def collect(token: str, zone: str, previous: dict | None, now: dt.datetime | None = None, fetcher=fetch) -> dict:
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
    return merge(previous, fresh, collected_at)


def main() -> int:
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
