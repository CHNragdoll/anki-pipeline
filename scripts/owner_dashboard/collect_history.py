"""One-time owner-authorized historical projection, GPG output only.

Reads explicit immutable data branch blobs; no raw identity secrets, no local file
search, no plaintext output or network write. Public GitHub account/commit labels
are part of the user's existing Star app records and remain private on delivery.
"""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from .bootstrap import crypt,inventory,verify_receipt,save,compact_path
from .bundle import packed_json
from .history_tables import table,v2,validate_chart_context
PAT=re.compile(r"runs/([1-9]\d*)/([1-9]\d*)/(snapshot\.json|owner-snapshot\.json\.gpg|stargazers\.json\.gpg|forks\.json\.gpg|cloudflare\.json\.gpg)$")
BJ=ZoneInfo("Asia/Shanghai")
def dt(v):
    d=datetime.fromisoformat(v.replace("Z","+00:00"))
    if d.tzinfo is None:raise ValueError("missing source timezone")
    return d.astimezone(timezone.utc)
def iso(v):return dt(v).isoformat().replace("+00:00","Z")
def now():return datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
def day(v):return dt(v).date().isoformat()
def bjday(v):return dt(v).astimezone(BJ).date().isoformat()
def git(repo,*args):return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL)
def git_tree(repo,rev):
    rows=defaultdict(dict)
    for raw in git(repo,"ls-tree","-rz",rev,"--","runs").split(b"\0"):
        if not raw:continue
        meta,path=raw.split(b"\t",1);m=PAT.fullmatch(path.decode())
        if not m:continue
        mode,kind,obj=meta.decode().split()
        if (mode,kind)!=("100644","blob"):raise ValueError("unreviewed source archive type")
        r,a,k=m.groups();rows[(int(r),int(a))][k]=obj
    return rows
def entry(repo,backup,rows,k):
    run,attempt=k;out={"runId":run,"attempt":attempt}
    for kind,oid in rows[k].items():
        if kind in {"snapshot.json","owner-snapshot.json.gpg"}:
            if kind=="snapshot.json" and "owner-snapshot.json.gpg" in rows[k]:continue
            p=compact_path(backup,f"runs/{run}/{attempt}/snapshot.json") if backup is not None else None
            if p is not None and p.is_file():
                x=json.loads(crypt(p.read_bytes(),True))
            elif kind=="owner-snapshot.json.gpg":x=json.loads(crypt(git(repo,"cat-file","blob",oid),True))
            else:x=json.loads(git(repo,"cat-file","blob",oid))
            if x.get("repository")!="CHNragdoll/anki-pipeline" or x.get("schema")!="project-metrics.v1":raise ValueError("unreviewed metrics source")
            out["snapshot"]={n:x[n] for n in ("collected_at","stars","forks","star_roster_comparison") if n in x}
        else:
            x=json.loads(crypt(git(repo,"cat-file","blob",oid),True))
            if not isinstance(x,dict):raise ValueError("unreviewed archive envelope")
            out[kind.split(".")[0]]=x
    return out
def metrics_rows(entries):
    fork=[];rec=[]
    def n(v):return type(v) is int and v>=0
    for e in entries:
        x=e.get("snapshot")
        if not x:continue
        at=iso(x["collected_at"]);base=dict(day=day(at),at=at,runId=e["runId"],attempt=e["attempt"])
        if n(x.get("forks")):fork.append(dict(**base,total=x["forks"],status="采集值"))
        c=x.get("star_roster_comparison") or {};r=dict(**base,status=str(c.get("status") or "unknown"))
        if n(x.get("stars")):r["total"]=x["stars"]
        if c.get("previous_at"):r["previousAt"]=iso(c["previous_at"])
        if n(c.get("added")):r["added"]=c["added"]
        if n(c.get("removed")):r["removed"]=c["removed"]
        if "added" in r and "removed" in r:r["net"]=r["added"]-r["removed"]
        if n(c.get("current_count")) and n(c.get("previous_count")):r["observed"]=c["current_count"]-c["previous_count"]
        if "net" in r and "observed" in r:r["difference"]=r["net"]-r["observed"]
        rec.append(r)
    return fork,rec
def roster_rows(entries,kind):
    name="users" if kind=="stargazers" else "forks";dates="starred_at" if kind=="stargazers" else "created_at"
    ls=[(iso(e[kind]["collected_at"]),e,e[kind]) for e in entries if kind in e]
    ls.sort(key=lambda r:dt(r[0]))
    complete=[a for a in ls if isinstance(a[2].get(name),list)]
    events=[];before=None;counts={};samples=[]
    def member(x):
        if not isinstance(x,dict) or type(x.get("id")) is not int:raise ValueError("unreviewed roster row")
        row={"accountId":x["id"]}
        if kind=="stargazers":
            if not isinstance(x.get("login"),str):raise ValueError("invalid public GitHub account label")
            row["login"]=x["login"]
        else:
            if not isinstance(x.get("full_name"),str) or type(x.get("owner_id")) is not int:raise ValueError("invalid public fork row")
            row.update(fullName=x["full_name"],ownerId=x["owner_id"])
        if x.get(dates):row["starredAt" if kind=="stargazers" else "createdAt"]=iso(x[dates])
        return row
    for idx,(at,e,x) in enumerate(complete):
        users=x[name];ch=x.get("changes") or {};base=dict(day=day(at),at=at,runId=e["runId"],attempt=e["attempt"])
        if idx==0:
            for u in users:events.append(dict(**base,action="基线名单",**member(u)))
        if ch.get("previous_at"):
            prev=iso(ch["previous_at"])
            for key,label in (("added","增加（采集确认）"),("removed","取消（检测时间）")):
                for u in ch.get(key,[]):events.append(dict(**base,action=label,previousAt=prev,**member(u)))
        if kind=="stargazers":
            samples.append({"time":round(dt(at).timestamp()*1000),"count":len(users)})
            if before:
                p_at,p_users=before
                if ch.get("previous_at") and dt(ch["previous_at"])==dt(p_at) and not ch.get("removed") and ch.get("added") and len(users)==len(p_users)+len(ch["added"]) and (dt(at).astimezone(BJ).date()-dt(p_at).astimezone(BJ).date()).days==1:
                    times=[u.get("starred_at") for u in ch["added"]]
                    if all(t is not None and dt(p_at)<dt(t)<=dt(at) for t in times):
                        late=sum(bjday(t)==bjday(p_at) for t in times)
                        if late:counts[bjday(p_at)]={"sampleTime":dt(p_at).timestamp(),"sampleCount":len(p_users),"settledCount":len(p_users)+late}
            before=(at,users)
    current=[];exact=[]
    if complete:
        at,_,x=complete[-1]
        current=[dict(day=day(at),at=at,**member(u)) for u in x[name]]
        if kind=="stargazers":
            exact=[dt(u["starred_at"]).timestamp() for u in x[name] if u.get("starred_at")]
            cutoff=dt(at)-timedelta(days=32)
            samples=[r for r in samples if r["time"]>=cutoff.timestamp()*1000]
    return current,events,counts,samples,exact,len(complete),len(ls)
def cloud_rows(entries):
    daily={};hourly={};uv={};details={}
    for e in entries:
        x=e.get("cloudflare")
        if not x:continue
        if x.get("schema_version")!=1 or x.get("timezone")!="UTC":raise ValueError("unreviewed Cloudflare archive")
        at=iso(x["collected_at"])
        for raw in x.get("days",[]):
            d=raw["date"];t=iso(raw.get("collected_at") or at);k=(raw["host"],d)
            row=dict(day=d,site=raw["host"],at=t,requests=raw.get("requests"),visits=raw.get("visits"),pageViews=raw.get("views"),sampleInterval=raw.get("sample_interval"))
            if k not in daily or dt(t)>dt(daily[k]["at"]):daily[k]=row
        for raw in x.get("uv_days",[]):
            d=raw["date"];t=iso(raw.get("collected_at") or at);k=(raw["scope"],d)
            row=dict(day=d,site=raw["scope"],at=t,uniqueVisitors=raw.get("visitors"))
            if k not in uv or dt(t)>dt(uv[k]["at"]):uv[k]=row
        for raw in x.get("hourly",[]):
            h=iso(raw["date"]);t=iso(raw.get("collected_at") or at);k=(raw["host"],h)
            row=dict(day=day(h),at=h,site=raw["host"],requests=raw.get("requests"),visits=raw.get("visits"),pageViews=raw.get("views"),sampleInterval=raw.get("sample_interval"))
            if k not in hourly or dt(t)>dt(hourly[k][0]):hourly[k]=(t,row)
        for raw in x.get("detail_sets",[]):
            t=iso(raw.get("collected_at") or at)
            def span(v):return iso(v) if "T" in v else v+"T00:00:00Z"
            start,end=span(raw["start"]),span(raw["end"])
            data=raw.get("rows") or []
            if not data:data=[{}]
            for r in data:
                # Source collector has already restricted paths and referrers. Reject raw query/fragment rather than guessing.
                label=r.get("label")
                if raw["kind"]=="path" and label and ("?" in label or "#" in label):raise ValueError("unreviewed CF path")
                row=dict(day=day(t),at=t,kind=raw["kind"],window=raw["window"],start=start,end=end,status=raw["status"])
                for k,v in (("site",r.get("host")),("label",label),("count",r.get("count")),("visits",r.get("visits"))):
                    if v is not None:row[k]=v
                details[packed_json(row)]=row
    for (site,d),r in daily.items():
        if (site,d) in uv:r["uniqueVisitors"]=uv[(site,d)]["uniqueVisitors"]
    return list(daily.values()),[p[1] for p in hourly.values()],list(uv.values()),list(details.values())
def commits(repo,main,rev):
    records={}
    for ref,branch in ((main,"main"),(rev,"project-metrics")):
        raw=git(repo,"log",ref,"--format=%H%x00%cI%x00%an%x00%s%x00").decode("utf-8","replace").split("\0")
        for i in range(0,len(raw)-1,4):
            if i+3>=len(raw):break
            h=raw[i].strip();stamp,author,subject=raw[i+1:i+4]
            if not re.fullmatch(r"[0-9a-f]{40}",h):raise ValueError("unexpected commit record")
            at=iso(stamp)
            if h in records:records[h]["branch"]="main + project-metrics"
            else:records[h]=dict(day=day(at),at=at,hash=h,branch=branch,subject=subject,bot=author.casefold().endswith("[bot]"))
    return sorted(records.values(),key=lambda x:dt(x["at"]))
def runs(repo):
    # Read only minimal engineering metrics already shown in the app. GitHub CLI
    # uses its existing authorization; no credential is read by this program.
    cmd=['gh','api','--paginate','repos/CHNragdoll/anki-pipeline/actions/workflows/project-metrics.yml/runs?per_page=100','--jq','.workflow_runs[] | {run_started_at,updated_at,event,conclusion}']
    raw=subprocess.check_output(cmd,stderr=subprocess.DEVNULL)
    cutoff=datetime.now(timezone.utc)-timedelta(days=90);out=[]
    for line in raw.splitlines():
        r=json.loads(line)
        if not all(r.get(k) for k in ("run_started_at","updated_at","event","conclusion")):continue
        a,b=dt(r["run_started_at"]),dt(r["updated_at"])
        if a>=cutoff and b>=a:out.append(dict(time=a.timestamp(),event=r["event"],outcome=r["conclusion"],duration=(b-a).total_seconds()))
    return out
def collect(repo,backup,rev,main,workers):
    pinned,rows=inventory(repo,rev);plan=json.loads((backup/"plan.json").read_bytes())
    verify_receipt(json.loads(crypt((backup/"owner-legacy-backup-proof.gpg").read_bytes(),True)),repo,plan["revision"])
    _,old=inventory(repo,plan["revision"])
    if rows[:len(old)]!=old:raise ValueError("historical sample objects have changed")
    sources=git_tree(repo,pinned);keys=sorted(sources)
    entries=[];start=datetime.now()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for n,x in enumerate(pool.map(lambda k:entry(repo,backup,sources,k),keys),1):
            entries.append(x)
            if n%100==0:print(f"Verified/projected {n}/{len(keys)} historical collection slots",flush=True)
    generated=now();fork,rec=metrics_rows(entries)
    sc,se,bc,samples,star_times,svalid,sall=roster_rows(entries,"stargazers")
    fc,fe,_,_,_,fvalid,fall=roster_rows(entries,"forks")
    cf,hr,uv,details=cloud_rows(entries)
    cs=commits(repo,main,pinned);main_daily=defaultdict(int)
    for c in cs:
        if "main" in c["branch"]:main_daily[c["day"]]+=1
    rd=runs(repo)
    outs={}
    def put(name,tables):outs[name]=v2(name,generated,tables)
    put("forks",[table("forks","observations","逐轮 Fork 观察值",fork,complete=True,note=f"全部可用项目快照：{len(fork)}；采样不是连续事件。"),table("forks","changes","实际归档名单变动",fe,complete=fvalid==fall,note=f"完整归档 {fvalid}/{fall}，取消时间为检测时点。"),table("forks","current","最近完整 Fork 名单",fc,complete=True,note="按可用最近一次完整采集。")])
    put("reconciliation",[table("reconciliation","observations","逐轮 Star 净增核对",rec,complete=True,note="逐次报告现有字段；不可比或未记录值保留空缺。"),table("reconciliation","changes","实际归档 Star 名单变动",se,complete=svalid==sall,note=f"完整归档 {svalid}/{sall}；基线不是新增，取消时间仅为检测时间。"),table("reconciliation","current","最近完整 Star 名单",sc,complete=True,note="实际公开GitHub账号与已采集Star时间；仅本人可见。")])
    put("git",[table("git","daily","main 默认分支提交",[{ "day":k,"commits":v} for k,v in sorted(main_daily.items())],complete=True,note="仅官方默认分支。"),table("git","commits","官方 Git 已提交记录",cs,complete=True,note="官方main/project-metrics去重；排除未提交或agent临时分支。")])
    if cf or hr or uv or details:
        put("cloudflare",[table("cloudflare","daily","逐日网站边缘统计",cf,complete=False,note="合并所有可用Cloudflare每日归档；采样与缺失保留。"),table("cloudflare","hourly","历史逐小时记录",hr,complete=False,note="小时数据来自可用归档，不按零填缺。"),table("cloudflare","uv","独立访客（分别范围）",uv,complete=False,note="范围UV不可相加为跨期人数。"),table("cloudflare","dimensions","各区间维度历史",details,complete=False,note="设备/来源/页面/爬虫等分布；重叠区间不相加。无数据状态保留。")])
    outs["chart-context"]=validate_chart_context({"version":1,"generatedAt":generated,"atlas":{"events":star_times,"runs":rd,"commits":[{"time":dt(x["at"]).timestamp(),"bot":x["bot"]} for x in cs]},"starRoster":{"counts":bc,"starSamples":samples}})
    return {"version":1,"schema":"owner-historical-projection.v1","repository":"CHNragdoll/anki-pipeline","sourceRevision":pinned,"mainRevision":main,"collectedAt":generated,"coverage":{"snapshots":len(fork),"starArchives":sall,"starComplete":svalid,"forkArchives":fall,"forkComplete":fvalid,"gitCommits":len(cs),"workflowRuns":len(rd)},"reports":outs}
def main():
    p=argparse.ArgumentParser();p.add_argument("--repo",type=Path,default=Path.cwd());p.add_argument("--backup",required=True,type=Path);p.add_argument("--data-ref",required=True);p.add_argument("--main-ref",required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--workers",type=int,default=4);a=p.parse_args()
    if not 1<=a.workers<=6 or a.output.exists() or a.output.is_relative_to(a.repo):raise ValueError("require new private history output outside repository, bounded workers")
    mainsha=git(a.repo,"rev-parse",a.main_ref+"^{commit}").decode().strip()
    result=collect(a.repo,a.backup,a.data_ref,mainsha,a.workers)
    raw=packed_json(result);sealed=crypt(raw)
    if crypt(sealed,True)!=raw:raise ValueError("historical encryption round trip mismatch")
    save(a.output,sealed)
    import hashlib
    print("Encrypted historical source verified: rows",result["coverage"],"cipher bytes",len(sealed),"sha256",hashlib.sha256(sealed).hexdigest())
if __name__=="__main__":main()
