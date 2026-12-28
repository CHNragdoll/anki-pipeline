"""Load immutable encrypted owner imports and preserve historical report continuity."""
from __future__ import annotations
import gzip,hashlib,json,os,re,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from urllib.parse import urlsplit
from .bundle import packed_json
from .bootstrap import crypt
from .history_tables import table,v2,validate_table_v2,validate_chart_context
from .collect_history import metrics_rows,roster_rows,cloud_rows,git_tree,entry as archived_entry,iso,dt,day
from .publish import CURRENT
MANIFEST="owner/v1/local-import/manifest-v1.json"
KINDS={"google","operational","historical"}
REPO="CHNragdoll/anki-pipeline"
KEYS={k:"owner/v1/local-import/"+k+"-v1.gpg" for k in KINDS}
def digest(b):return hashlib.sha256(b).hexdigest()
def load_imports(store):
    raw=store.get(MANIFEST)
    if not raw or len(raw)>16384:raise ValueError("missing verified encrypted history import manifest; preserve previous report")
    m=json.loads(raw)
    if not isinstance(m,dict) or set(m)!={"version","items"} or m["version"]!=1 or not isinstance(m["items"],dict) or set(m["items"])!=KINDS:raise ValueError("invalid import manifest")
    out={}
    for kind,expected in m["items"].items():
        if (not isinstance(expected,dict) or set(expected)!={"key","sha256","bytes"} or expected["key"]!=KEYS[kind] or
            type(expected["bytes"]) is not int or not 0<expected["bytes"]<=24*1024**2 or not re.fullmatch(r"[a-f0-9]{64}",expected["sha256"])):
            raise ValueError("invalid sealed history item descriptor")
        cipher=store.get(expected["key"])
        if cipher is None or len(cipher)!=expected["bytes"] or digest(cipher)!=expected["sha256"]:raise ValueError("encrypted import missing or checksum mismatch; preserve previous")
        value=crypt(cipher,True)
        if len(value)>64*1024**2:raise ValueError("decrypted import exceeds safe processing budget")
        x=json.loads(value)
        if not isinstance(x,dict) or x.get("version")!=1 or x.get("repository")!=REPO:raise ValueError("wrong encrypted import source")
        out[kind]=x
    return out
def stat(v):
    if not isinstance(v,dict):raise ValueError("invalid Search Console total")
    return {k:v[k] for k in ("clicks","impressions","ctr","position") if k in v}
def site(v):
    if not isinstance(v,str):raise ValueError("invalid site")
    p=urlsplit(v); host=p.hostname if p.scheme else None
    if host in ("chnragdoll.github.io","kaoyan.dad.ac.cn","yanxishi.dad.ac.cn"):return host
    return "GA4 项目属性（未分站）"
def safe_page(v):
    if not isinstance(v,str) or "?" in v or "#" in v:raise ValueError("landing query or fragment not removed")
    p=urlsplit(v)
    if p.username or p.password:raise ValueError("page includes credentials")
    return v
def google_reports(g):
    if g.get("landingURLQueryAndFragmentRemoved") is not True:raise ValueError("Google history privacy projection missing")
    r=g["reports"];at=iso(g["collectedAt"]);start,end=g["requestedRange"]["start"],g["requestedRange"]["end"]
    if set(r)!={"acquisition","gsc_old","gsc_new","gsc_yanxishi","ga4_kaoyan","ga4_yanxishi"}:raise ValueError("incomplete approved Google datasets")
    a=r["acquisition"];s=a["search"]
    daily=[];pages=[];queries=[];totals=[]
    for raw in s["days"]:
        if len(raw["keys"])!=1:raise ValueError("unreviewed GSC day row")
        daily.append(dict(day=raw["keys"][0],site="chnragdoll.github.io/anki-pipeline/",**stat(raw)))
    for raw in s["pages"]:
        if len(raw["keys"])!=2:raise ValueError("unreviewed GSC page row")
        d,page=raw["keys"];pages.append(dict(day=d,site="chnragdoll.github.io/anki-pipeline/",page=safe_page(page),**stat(raw)))
    for raw in s["queries"]:
        if len(raw["keys"])!=3:raise ValueError("unreviewed GSC query row")
        d,page,q=raw["keys"];queries.append(dict(day=d,site="chnragdoll.github.io/anki-pipeline/",page=safe_page(page),query=q,**stat(raw)))
    gsc_properties={"gsc_old":("chnragdoll.github.io","/anki-pipeline/"),"gsc_new":("kaoyan.dad.ac.cn","/"),"gsc_yanxishi":("chnragdoll.github.io","/yanxishi/")}
    for key,(host,path) in gsc_properties.items():
        d=r[key]["siteSearch"];p=urlsplit(d["site"])
        if p.scheme!="https" or p.hostname!=host or p.path!=path or p.query or p.fragment or p.username or p.password:raise ValueError("GSC property host/path not reviewed")
        label=host+path if path!="/" else host
        x=dict(day=d["end"],site=label,start=d["start"],end=d["end"])
        if d.get("total") is not None:totals.append(dict(**x,**stat(d["total"])))
        for q in d["queries"]:
            if len(q["keys"])!=1:raise ValueError("unreviewed range search query")
            queries.append(dict(**x,query=q["keys"][0],**stat(q)))
    note=f"本机授权 Google 历史捕获截至 {at}（UTC）；此表不是实时刷新。实际查询区间 {start}—{end}；Google 只返回可见词/已取得日期，不可把零可见查询误作零点击。范围汇总不得与逐日行相加。"
    gsc=v2("search-console",at,[table("search-console","daily","每日搜索统计",daily,"America/Los_Angeles",False,note),
        table("search-console","pages","每日页面表现",pages,"America/Los_Angeles",False,note),table("search-console","queries","实际可见搜索词／页面",queries,"America/Los_Angeles",False,note),table("search-console","site-total","三站官方区间汇总",totals,"America/Los_Angeles",False,note)])
    dl=[];days=[];pages=[];sources=[];hosts=[];totals=[]
    ga=a["analytics"];zone=ga["timezone"]
    for raw in ga["rows"]:
        page=safe_page(raw["page"])
        dl.append(dict(day=raw["day"],site=site(page),page=page,slot=raw["slot"],downloadClicks=raw["count"]))
    for key,host in (("ga4_kaoyan","kaoyan.dad.ac.cn"),("ga4_yanxishi","yanxishi.dad.ac.cn")):
        d=r[key]["website"]
        if d["timezone"]!=zone:raise ValueError("GA4 property timezones differ")
        span=dict(day=end,start=start,end=end,site=host)
        totals.append(dict(**span,views=d["views"],visitors=d["users"],downloadClicks=d["clicks"],converted=d["converted"]))
        for raw in d["daily"]:
            label=raw["label"];date=f"{label[:4]}-{label[4:6]}-{label[6:]}" if re.fullmatch(r"\d{8}",label) else label
            days.append(dict(day=date,site=host,views=raw["count"],visitors=raw["users"]))
        for field,output in (("pages",pages),("sources",sources),("hosts",hosts)):
            for raw in d[field]:
                label=raw["label"];row=dict(**span,count=raw["count"],visitors=raw["users"])
                row["page" if field=="pages" else "label"]=safe_page(label) if field=="pages" else label
                output.append(row)
    note=f"本机授权 GA4 历史捕获截至 {at}（UTC）；此表不是实时刷新。GA4 属性时区 {zone}；实际返回 {start}—{end} 区间的已取得记录。每日UV不可相加为区间UV；页面和来源为范围汇总。"
    ga4=v2("ga4",at,[table("ga4","downloads","下载按钮点击（实际页面及栏目）",dl,zone,False,note),
        table("ga4","daily","网站访问日统计",days,zone,False,note),table("ga4","pages","网页区间统计",pages,zone,False,note),table("ga4","sources","来源区间统计",sources,zone,False,note),table("ga4","hosts","访问主机区间统计",hosts,zone,False,note),table("ga4","site-total","网站区间统计总数",totals,zone,False,note)])
    return {"search-console":gsc,"ga4":ga4}
def operational_report(x):
    if x.get("rawLogMessagesExcluded") is not True:raise ValueError("operational raw log privacy guard missing")
    at=iso(x["collectedAt"]);tabs=[]
    for source,key,label in (("app","app-log","本机操作日志"),("backgroundEvents","background-log","后台采集日志"),("schedulerAttempts","scheduler-attempts","采集调度尝试")):
        arr=x[source]
        if x["coverage"][source]["records"]!=len(arr):raise ValueError("operational coverage mismatch")
        rows=[]
        for r in arr:
            stamp=iso(r["timestamp"]);row={"day":day(stamp),"at":stamp}
            for k in (("phase","origin","runId","confirmedCreatedAt") if source=="schedulerAttempts" else ("category","status","runId")):
                if k in r and r[k] is not None:row[k]=iso(r[k]) if k=="confirmedCreatedAt" else r[k]
            rows.append(row)
        tabs.append(table("activity",key,label,rows,complete=True,note=f"本机实际持久化记录，捕获截至 {at}（UTC）；非实时日志。原始日志消息、文件路径、个人配置均未导入。"))
    return v2("activity",at,tabs)
def from_imports(inputs):
    h=inputs["historical"]
    if h.get("schema")!="owner-historical-projection.v1" or set(h["reports"])-{"forks","reconciliation","git","cloudflare","chart-context"} or not {"forks","reconciliation","git","chart-context"}<=set(h["reports"]):raise ValueError("verified historical projection schema changed")
    out={}
    for k,v in h["reports"].items():out[k]=validate_chart_context(v) if k=="chart-context" else validate_table_v2(k,v)
    out.update(google_reports(inputs["google"]));out["activity"]=operational_report(inputs["operational"])
    return out
def read_prior(store):
    raw=store.get(CURRENT)
    if not raw:return {}
    m=json.loads(raw)
    if m.get("slot") not in ("a","b") or not re.fullmatch(r"[a-f0-9]{32}",str(m.get("release",""))):raise ValueError("invalid prior active generation")
    out={}
    for k in ("forks","reconciliation","git","cloudflare","search-console","ga4","activity","chart-context"):
        if k not in m["available"]:continue
        key=f"owner/v1/slot-{m['slot']}/{k}";data=store.get(key)
        if data is None or store.metadata(key)!={"release":m["release"]}:raise ValueError("prior history changed or missing; do not reset")
        value=json.loads(gzip.decompress(data))
        if k=="chart-context":out[k]=validate_chart_context(value)
        elif k=="cloudflare" and value.get("version")==3:
            from .cloudflare_partitions import PART_PREFIX, part_descriptors, unpack
            descriptors=part_descriptors(value)
            if sorted(descriptors)!=m.get("cloudflareParts"):
                raise ValueError("Cloudflare partition manifest mismatch; do not reset")
            def read_part(digest):
                key=PART_PREFIX+digest
                packed=store.get(key)
                if packed is None or store.metadata(key)!={"sha256":digest}:
                    raise ValueError("prior Cloudflare partition missing or invalid")
                return packed
            out[k]=unpack(value,read_part)
        elif k=="cloudflare" and "cloudflareParts" in m:
            raise ValueError("prior partitioned Cloudflare history has unexpected format")
        elif value.get("version")==2:out[k]=validate_table_v2(k,value)
    return out
def merged_tables(kind,at,*sources):
    """Merge full observed tables; never sum overlapping ranges or fabricate rows."""
    grouped={}
    for source in sources:
        if not source:continue
        for t in source["tables"]:
            k=t["id"]
            # Current roster is a complete latest list, never append superseded membership.
            if k=="current":
                if k not in grouped or (t.get("coverage") or {}).get("end","")>=(grouped[k].get("coverage") or {}).get("end",""):grouped[k]=t
                continue
            if k not in grouped:grouped[k]=t;continue
            old=grouped[k];keys={c["key"] for c in old["columns"]}
            cols=old["columns"]+[c for c in t["columns"] if c["key"] not in keys]
            # Natural-key replacement for definitive daily/hourly observations; windowed counts and events may overlap and never add.
            if kind=="cloudflare" and k in {"daily","uv","hourly"}:
                ids=("site","at") if k=="hourly" else ("site","day")
                by={}
                for row in old["rows"]+t["rows"]:
                    key=tuple(row.get(x) for x in ids);prev=by.get(key)
                    if prev is None or row.get("at","")>=prev.get("at",""):by[key]=row
                rows=list(by.values())
            elif kind in {"forks","reconciliation"} and k=="observations":
                by={(r.get("runId"),r.get("attempt")):r for r in old["rows"]+t["rows"]};rows=list(by.values())
            elif kind=="git" and k=="commits":
                by={}
                for row in old["rows"]+t["rows"]:
                    prev=by.get(row["hash"]);by[row["hash"]]=dict(row)
                    if prev and prev["branch"]!=row["branch"]:by[row["hash"]]["branch"]="main + project-metrics"
                rows=list(by.values())
            elif kind=="git" and k=="daily":
                by={r["day"]:r for r in old["rows"]+t["rows"]};rows=list(by.values())
            else:
                # JSON field order is not observation identity. Partitions use
                # canonical serialization, so a re-read must deduplicate the
                # same historical row even if the input dict order differs.
                rows=list({json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False):r
                           for r in old["rows"]+t["rows"]}.values())
            rows.sort(key=lambda r:r.get("at") or r.get("day") or "")
            note="；".join(dict.fromkeys((r.get("coverage") or {}).get("note","") for r in (old,t) if (r.get("coverage") or {}).get("note")))[:500]
            grouped[k]=table(kind,k,t["label"],rows,t["timeZone"],all((r.get("coverage") or {}).get("complete",False) for r in (old,t)),note,columns=[c["key"] for c in cols])
    return v2(kind,at,list(grouped.values()))
def recent_engineering(at):
    """Small rolling refresh of official commit/run metadata, excluding uncommitted and agent refs."""
    rows={}
    for ref in ("main","project-metrics"):
        raw=subprocess.check_output(["gh","api",f"repos/{REPO}/commits?sha={ref}&per_page=100","--jq",'.[]|{sha,date:.commit.committer.date,subject:(.commit.message|split("\\n")[0]),author:.commit.author.name}'],stderr=subprocess.DEVNULL)
        for line in raw.splitlines():
            r=json.loads(line);stamp=iso(r["date"]);h=r["sha"]
            if h in rows:rows[h]["branch"]="main + project-metrics"
            else:rows[h]=dict(day=day(stamp),at=stamp,hash=h,branch=ref,subject=r["subject"],bot=r["author"].casefold().endswith("[bot]"))
    raw=subprocess.check_output(["gh","api",f"repos/{REPO}/actions/workflows/project-metrics.yml/runs?per_page=100","--jq",'.workflow_runs[]|{run_started_at,updated_at,event,conclusion}'],stderr=subprocess.DEVNULL)
    rr=[]
    for line in raw.splitlines():
        r=json.loads(line)
        if all(r.get(k) for k in ("run_started_at","updated_at","event","conclusion")):
            a,b=dt(r["run_started_at"]),dt(r["updated_at"])
            if b>=a:rr.append(dict(time=a.timestamp(),event=r["event"],outcome=r["conclusion"],duration=(b-a).total_seconds()))
    return v2("git",at,[table("git","commits","官方 Git 已提交记录",list(rows.values()),complete=False,note="追加最新官方分支元数据；既有历史完整保留。")]),rr
def integrate(store,snap,extra_paths,star_archive=None,fork_archive=None):
    imported=from_imports(load_imports(store));prior=read_prior(store);at=iso(snap["collected_at"])
    reports={}
    for k in ("forks","reconciliation","git","cloudflare","search-console","ga4","activity"):
        if k in imported or k in prior:reports[k]=merged_tables(k,at,imported.get(k),prior.get(k))
    run=int(os.environ["GITHUB_RUN_ID"]);attempt=int(os.environ["GITHUB_RUN_ATTEMPT"])
    entry={"runId":run,"attempt":attempt,"snapshot":snap}
    known=set()
    for k in ("forks","reconciliation"):
        observed=next((t["rows"] for t in reports[k]["tables"] if t["id"]=="observations"),[])
        have={(r.get("runId"),r.get("attempt")) for r in observed}
        known=have if not known else known&have
    # The exact source branch can advance while the initial import is prepared.
    # Recover every not-yet-projected snapshot from its immutable run path.
    repo=Path.cwd();source=git_tree(repo,"refs/remotes/origin/project-metrics")
    missing=[k for k in sorted(source) if k not in known and ("snapshot.json" in source[k] or "owner-snapshot.json.gpg" in source[k])]
    with ThreadPoolExecutor(max_workers=4) as pool:delta=list(pool.map(lambda k:archived_entry(repo,None,source,k),missing))
    fo,re=metrics_rows(delta+[entry])
    for k,rows in (("forks",fo),("reconciliation",re)):
        reports[k]=merged_tables(k,at,reports.get(k),v2(k,at,[table(k,"observations","逐轮实际观测",rows,complete=True,note="最新采集；不可比或未记录字段仍为空。")]))
    context=imported["chart-context"];old=prior.get("chart-context",{})
    atlas={**context.get("atlas",{}),**old.get("atlas",{})};star={**context.get("starRoster",{}),**old.get("starRoster",{})}
    # Append actual latest roster/fork events and complete list, and compute a
    # midnight correction only across actual consecutive comparable snapshots.
    for kind,key,path in (("stargazers","reconciliation",star_archive),("forks","forks",fork_archive)):
        members="users" if kind=="stargazers" else "forks"
        seq=[e for e in delta if kind in e]
        if path is not None:
            x=path if isinstance(path,dict) else json.loads(path.read_bytes())
            if isinstance(x.get(members),list):seq.append({"runId":run,"attempt":attempt,kind:x})
        seq.sort(key=lambda e:dt(e[kind]["collected_at"]))
        if not seq:continue
        pre=next((t for t in reports[key]["tables"] if t["id"]=="current"),None)
        if pre and pre["rows"]:
            a=pre["rows"][0]["at"]
            if dt(a)<dt(seq[0][kind]["collected_at"]):
                prior_members=[]
                for r in pre["rows"]:
                    v={"id":r["accountId"]}
                    if kind=="stargazers":
                        v["login"]=r["login"]
                        if r.get("starredAt"):v["starred_at"]=r["starredAt"]
                    else:
                        v.update(full_name=r["fullName"],owner_id=r["ownerId"])
                        if r.get("createdAt"):v["created_at"]=r["createdAt"]
                    prior_members.append(v)
                seq.insert(0,{"runId":0,"attempt":0,kind:{"collected_at":a,members:prior_members}})
        latest,events,counts,samples,exact,complete_count,_=roster_rows(seq,kind)
        events=[r for r in events if r["action"]!="基线名单"] if pre else events
        additions=[]
        if complete_count:
            cur=table(key,"current","最近完整名单",latest,complete=True,note="实际最近一次完整名单。")
            if not latest:
                last=iso(next(e[kind]["collected_at"] for e in reversed(seq) if isinstance(e[kind].get(members),list)))
                cur["coverage"]={"start":last,"end":last,"complete":True,"note":"实际最近一次完整名单为空。"}
            additions.append(cur)
        if events:additions.append(table(key,"changes","实际名单变动",events,complete=True,note="取消仅检测时间。"))
        if additions:reports[key]=merged_tables(key,at,reports.get(key),v2(key,at,additions))
        if kind=="stargazers" and complete_count:
            atlas["events"]=exact;star["counts"]={**star.get("counts",{}),**counts}
            recent={r["time"]:r for r in star.get("starSamples",[])+samples};cutoff=dt(at).timestamp()*1000-32*86400000
            star["starSamples"]=[r for t,r in sorted(recent.items()) if t>=cutoff]
    fresh_cf=[e for e in delta if "cloudflare" in e]
    if "cloudflare" in extra_paths:
        x=json.loads(extra_paths["cloudflare"].read_bytes())
        if x.get("schema_version")==1:fresh_cf.append({"cloudflare":x})
    if fresh_cf:
            d,h,u,z=cloud_rows(fresh_cf)
            fresh=v2("cloudflare",at,[table("cloudflare","daily","逐日网站边缘统计",d,complete=False,note="最新采集与既有历史合并。"),table("cloudflare","hourly","逐小时网站记录",h,complete=False,note="保留所有已知小时。"),table("cloudflare","uv","独立访客",u,complete=False,note="范围UV不可相加。"),table("cloudflare","dimensions","各区间维度",z,complete=False,note="区间重叠，不相加。")])
            reports["cloudflare"]=merged_tables("cloudflare",at,reports.get("cloudflare"),fresh)
    try:
        fresh,rr=recent_engineering(at)
        reports["git"]=merged_tables("git",at,reports.get("git"),fresh)
        commits=next(t["rows"] for t in reports["git"]["tables"] if t["id"]=="commits")
        atlas["commits"]=[{"time":dt(c["at"]).timestamp(),"bot":c["bot"]} for c in commits]
        atlas["runs"]=list({packed_json(r):r for r in atlas.get("runs",[])+rr}.values())
    except (subprocess.CalledProcessError,ValueError,KeyError):
        # Existing verified history stays available; explicitly mark no new engineering refresh.
        for t in reports.get("git",{}).get("tables",[]):
            if t["id"]=="commits" and t["coverage"]:t["coverage"]["note"]="保留上次完整已验证提交；本次工程元数据刷新未取得。"
    reports["chart-context"]=validate_chart_context({"version":1,"generatedAt":at,"atlas":atlas,"starRoster":star})
    return reports
