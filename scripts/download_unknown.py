"""Private, display-only reconciliation. Never produces a fourth observed source."""
from __future__ import annotations

from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__:
    from .project_download_slots import TRACKED_ZIPS
else:
    from project_download_slots import TRACKED_ZIPS

BJ = timezone(timedelta(hours=8))
UTC = timezone.utc
SOURCES = {"website", "legacy", "readme"}


def instant(s):
    if not isinstance(s, str):
        raise ValueError("expected timestamp")
    value = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("time zone required")
    return value.astimezone(UTC)


def stamp(t):
    return t.isoformat().replace("+00:00", "Z")


def natural(n):
    return type(n) is int and n >= 0


def reconcile(history, report, coverage_since=None, catalog=None):
    """Match adjacent raw observations (s,e], never use carried-forward display totals.
    Scope matches project_metrics.download_assets: PDF, APKG and registered study ZIPs.
    No verified opening watermark, closed full report or comparable intervals => no estimate.
    """
    as_of = instant(report.get("asOf") or report["collectedAt"])
    since = instant(coverage_since) if coverage_since else None
    result = {"version": 1, "method": "release_delta_minus_requests",
              "asOf": stamp(as_of), "coverageSince": stamp(since) if since else None,
              "assets": {}, "intervals": []}
    if not since or since >= as_of or report.get("eventsTruncated") is not False or not isinstance(report.get("events"), list):
        return result

    archive = history.get("downloads", {})
    dates = []
    start = instant(report["start"] + "T00:00:00+08:00")
    for iso, row in archive.get("samples", {}).items():
        when = instant(iso)
        if start <= when <= as_of:
            dates.append((when, row.get("counts")))
    dates.sort(key=lambda p:p[0])
    if any(dates[n][0] == dates[n-1][0] for n in range(1,len(dates))):
        raise ValueError("ambiguous duplicate raw sample time")
    if len(dates)<2:
        return result

    names = {}
    renamed = archive.get("renamed_assets", {})
    for identity, value in archive.get("assets", {}).items():
        if not isinstance(identity,str) or not identity.isascii() or not identity.isdigit() or not isinstance(value,list) or len(value)<2:
            continue
        tag, name = value[:2]
        if isinstance(tag,str) and isinstance(name,str) and (name.lower().endswith((".pdf",".apkg")) or (tag,name) in TRACKED_ZIPS):
            names[identity]=(tag,name)

    # Known public file metadata, not a guess from a person, filename, or visitor.
    metadata={}
    for k,v in (catalog or {}).items():
        if isinstance(k,str) and "/" in k and isinstance(v,dict):
            metadata[tuple(k.split("/",1))]=(v.get("subject") or "未标注",v.get("coverage") or "未标注")
    totals=Counter(); precise=Counter(); perfile=defaultdict(Counter)
    for r in report["rows"]:
        k=(r["release"],r["asset"])
        if r["source"] not in SOURCES or not natural(r["requests"]): raise ValueError("invalid daily source count")
        totals[(k,r["day"])]+=r["requests"]
        metadata[k]=(r["subject"],r["coverage"])
    for r in report["events"]:
        k=(r["release"],r["asset"]); t=instant(r["occurredAt"])
        if t.microsecond or r["source"] not in SOURCES or not natural(r["requests"]): raise ValueError("invalid second bucket")
        precise[(k,t.astimezone(BJ).date().isoformat())]+=r["requests"]
        perfile[k][t]+=r["requests"]
    if any(n>totals.get(k,0) for k,n in precise.items()) or sum(precise.values())!=report.get("timedRequests"):
        raise ValueError("daily and precise totals inconsistent")
    date_only=defaultdict(list)
    for (k,d),n in totals.items():
        if n>precise[(k,d)]: date_only[k].append(d)
    lookup={}
    for k,c in perfile.items():
        times=sorted(c); prefix=[0]
        for t in times: prefix.append(prefix[-1]+c[t])
        lookup[k]=(times,prefix)

    def source_count(k,lo,hi):
        ts,sum_at=lookup.get(k,([], [0]))
        # Both the GitHub observation and source timestamp can be quantized to a
        # whole second. The ordering inside a shared boundary second is unknown.
        for edge in (lo,hi):
            if edge.replace(microsecond=0) in perfile.get(k,{}):
                return None,"boundary_time_unknown"
        if any(lo.astimezone(BJ).date().isoformat()<=d<=hi.astimezone(BJ).date().isoformat() for d in date_only.get(k,())):
            return None,"legacy_time_unknown"
        return sum_at[bisect_right(ts,hi)]-sum_at[bisect_right(ts,lo)],None

    for (lo,left),(hi,right) in zip(dates,dates[1:]):
        if hi<=since: continue
        # An absent raw counts map is not a map of zeroes.
        left=left if isinstance(left,dict) else {};right=right if isinstance(right,dict) else {}
        if any(i not in archive.get("assets",{}) for i in (left.keys()|right.keys())):
            # An unidentified attachment cannot be pronounced out of study scope.
            # Preserve the interval as unavailable rather than suggesting a complete zero.
            result["intervals"].append({"start":stamp(lo),"end":stamp(hi),"rows":[]})
            continue
        ids=sorted((left.keys()|right.keys()) & names.keys())
        multiplicity=Counter(names[i] for i in ids)
        window={"start":stamp(lo),"end":stamp(hi),"rows":[]}
        for i in ids:
            k=names[i];subject,coverage=metadata.get(k,("未标注","未标注"))
            result["assets"][i]={"release":k[0],"asset":k[1],"subject":subject,"coverage":coverage}
            before,after=left.get(i),right.get(i)
            raw=after-before if natural(before) and natural(after) and after>=before else None
            tracked=None;unknown=None
            if lo<since: status="coverage_unknown"
            elif i in renamed or multiplicity[k]!=1: status="asset_changed"
            elif not natural(before) or not natural(after): status="missing_baseline"
            elif raw is None: status="counter_reset"
            else:
                tracked,status=source_count(k,lo,hi)
                if status is None:
                    if tracked>raw: status="attribution_exceeds_raw"
                    else: status="estimated";unknown=raw-tracked
            if status=="estimated" and raw==0 and tracked==0:
                # Lossless: every listed ID was actually present, stable and checked.
                # An unlisted ID is never interpreted as a verified zero.
                window.setdefault("zeroAssetIds",[]).append(i)
            else:
                window["rows"].append({"assetId":i,"status":status,"rawDelta":raw,"tracked":tracked,"unknown":unknown})
        result["intervals"].append(window)
    return result


def checkout_catalog(root: Path):
    """Read versioned public metadata locally; do not guess coverage for unlabelled files."""
    import json
    if __package__:
        from . import download_sources
        from .project_download_slots import readme_slots
    else:
        import download_sources
        from project_download_slots import readme_slots
    slots=readme_slots(download_sources.original((root/"README.md").read_text()))
    path=root/"assets/library-samples/index.json"
    samples=json.loads(path.read_text()) if path.is_file() else {}
    subjects={"math1":"数学一","math2":"数学二","math3":"数学三","english1":"英语一","english2":"英语二",
              "politics":"思想政治理论","cs408":"计算机 408","management199":"管理类综合 199","economics396":"经济类综合 396",
              "core":"数学／政治／英语合编","englishErrata":"英语一",
              "redbook2026":"英语词汇","redbook2027":"英语词汇",
              "redbook2028":"英语词汇","redbook2028shuffle":"英语词汇","liuxiaoyan2027":"英语词汇"}
    meta={}
    for (tag,name),slot in slots.items():
        group,_,kind=slot.partition(".")
        section=kind if group=="annual2027" else group
        coverage=(samples.get(name) or {}).get("years")
        if not coverage and group=="annual2027":
            coverage="2027"
        if not coverage and section in {"redbook2028", "redbook2028shuffle"}:
            coverage="2028 版"
        meta[tag+"/"+name]={"subject":subjects.get(section,"未标注"),"coverage":coverage or "未标注"}
    return meta


def attach_reconciliation(source, history_path, coverage_since, root):
    """Optional reporting must never replace or suppress a valid measured-source archive."""
    import json
    try:
        if coverage_since and source.get("eventsTruncated") is False:
            history=json.loads(history_path.read_text())
            catalog=checkout_catalog(root)
        else:
            history,catalog={},{}
        result=reconcile(history,source,coverage_since,catalog)
    except (OSError,KeyError,TypeError,ValueError,IndexError):
        return False
    # Publish the measured sources even if the optional projection cannot fit
    # the current strict owner envelope. Do not truncate or present a partial
    # estimate as complete: the raw samples remain available for partitioning.
    if (sum(len(w["rows"]) for w in result["intervals"])>200_000 or
            sum(len(w.get("zeroAssetIds",())) for w in result["intervals"])>2_000_000):
        return False
    source["reconciliation"]=result
    return True
