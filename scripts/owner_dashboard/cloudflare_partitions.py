"""Lossless private Cloudflare history partitions with content-addressed gzip objects.

Only the Cloudflare v2 report can use this transport. Published manifests are
small, immutable parts are reused across generations, and prior reads verify
the exact content address and all schema/row counts before merging.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from .history_tables import validate_table_v2

PART_PREFIX = "owner/v1/cloudflare-parts/"
PART_ROWS = 25_000
MAX_PACKED = 24 * 1024**2
MAX_CLEAR = 64 * 1024**2


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def valid_id(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def partition(report):
    validate_table_v2("cloudflare", report)
    manifest = {"version": 3, "generatedAt": report["generatedAt"], "tables": []}
    parts = {}
    for table in report["tables"]:
        # Small series stay in the existing manifest object. This avoids three
        # extra KV writes per collection, particularly on the free plan.
        if table["id"]!="dimensions" and len(table["rows"])<=PART_ROWS and len(wire(table))<=8*1024**2:
            manifest["tables"].append(table)
            continue
        descriptor = {k: v for k, v in table.items() if k != "rows"}
        descriptor["parts"] = []
        groups = defaultdict(list)
        for row in table["rows"]:
            date = row.get("day") or row["at"][:10]
            # Dense dimensions roll by day; sparse time series roll by month.
            bucket = date if table["id"] == "dimensions" else date[:7]
            groups[bucket].append(row)
        def add(rows):
            raw = wire({"version": 1, "table": table["id"], "rows": rows})
            packed = gzip.compress(raw, compresslevel=6, mtime=0)
            if len(packed) > MAX_PACKED or len(raw) > MAX_CLEAR:
                if len(rows) == 1:
                    raise ValueError("individual Cloudflare observation exceeds partition budget")
                middle = len(rows) // 2
                add(rows[:middle]); add(rows[middle:])
                return
            key = sha(packed)
            if key in parts:
                raise ValueError("duplicate Cloudflare partition; do not silently drop observations")
            parts[key] = packed
            descriptor["parts"].append({"sha256": key, "rows": len(rows)})
        for _, rows in sorted(groups.items()):
            rows.sort(key=lambda r: (r.get("at") or r.get("day") or "", wire(r)))
            for start in range(0, len(rows), PART_ROWS):
                add(rows[start:start + PART_ROWS])
        manifest["tables"].append(descriptor)
    return manifest, parts


def part_descriptors(manifest):
    if not isinstance(manifest, dict) or set(manifest) != {"version", "generatedAt", "tables"} or manifest["version"] != 3:
        raise ValueError("invalid partitioned Cloudflare manifest")
    if not isinstance(manifest["tables"], list):
        raise ValueError("invalid Cloudflare partition tables")
    skeleton = {"version": 2, "generatedAt": manifest["generatedAt"], "tables": []}
    found = {}
    for t in manifest["tables"]:
        if not isinstance(t, dict):
            raise ValueError("invalid Cloudflare partition table")
        common={"id", "label", "columns", "timeZone", "coverage"}
        if set(t)==common|{"rows"}:
            if t["id"]=="dimensions" or not isinstance(t["rows"],list) or len(t["rows"])>PART_ROWS or len(wire(t))>8*1024**2:
                raise ValueError("invalid inline Cloudflare table")
            skeleton["tables"].append(t)
            continue
        if set(t)!=common|{"parts"} or not isinstance(t["parts"], list):
            raise ValueError("invalid Cloudflare partition table")
        skeleton["tables"].append({**{k: v for k, v in t.items() if k != "parts"}, "rows": []})
        for p in t["parts"]:
            if (not isinstance(p, dict) or set(p) != {"sha256", "rows"} or not valid_id(p["sha256"])
                    or type(p["rows"]) is not int or not 0 < p["rows"] <= PART_ROWS or p["sha256"] in found):
                raise ValueError("invalid or duplicate Cloudflare partition descriptor")
            found[p["sha256"]] = (t["id"], p["rows"])
    validate_table_v2("cloudflare", skeleton)
    return found


def unpack(manifest, get_part, *, workers=4):
    descriptors = part_descriptors(manifest)
    def read(item):
        digest, (table, count) = item
        packed = get_part(digest)
        if packed is None or len(packed) > MAX_PACKED or sha(packed) != digest:
            raise ValueError("Cloudflare partition missing or digest mismatch; preserve previous generation")
        # Bound decompression even if a malformed object has a matching descriptor.
        import io
        with gzip.GzipFile(fileobj=io.BytesIO(packed)) as f:
            clear = f.read(MAX_CLEAR + 1)
        if len(clear) > MAX_CLEAR:
            raise ValueError("Cloudflare partition exceeds cleartext safety budget")
        obj = json.loads(clear)
        if (not isinstance(obj, dict) or set(obj) != {"version", "table", "rows"} or obj["version"] != 1
                or obj["table"] != table or not isinstance(obj["rows"], list) or len(obj["rows"]) != count):
            raise ValueError("Cloudflare partition identity or row count mismatch")
        return digest, obj["rows"]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        records = dict(pool.map(read, descriptors.items()))
    tables = []
    for t in manifest["tables"]:
        if "rows" in t:
            tables.append(t)
            continue
        rows = []
        for p in t["parts"]:
            rows.extend(records.pop(p["sha256"]))
        tables.append({**{k: v for k, v in t.items() if k != "parts"}, "rows": rows})
    return validate_table_v2("cloudflare", {"version": 2, "generatedAt": manifest["generatedAt"], "tables": tables})
