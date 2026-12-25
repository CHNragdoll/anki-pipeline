"""Inactive-by-default cutover gate and allowlisted data-branch staging."""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from .public_stage import private_link
from .publish import NoRedirect
from .archive import compact, gpg
from .bundle import packed_json
MARKER="owner-dashboard-private-v1.json"
PRIVATE_SVG={"activity.svg","activity-mobile.svg","clones.svg","maintenance.svg","overview.svg","overview-mobile.svg","stars.svg","stars-mobile.svg","traffic.svg","traffic-mobile.svg","visitors.svg"}
BLANK_SVG='<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="统计图仅维护者可见" viewBox="0 0 440 44"><title>统计图仅维护者可见</title><text x="16" y="28" font-size="16">项目统计仅限维护者登录后查看</text></svg>\n'
REF="refs/remotes/origin/project-metrics"

def host_url(s):
    p=urlsplit(s);private_link(s)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,50}\.dad\.ac\.cn",p.hostname or "") or p.hostname in {"kaoyan.dad.ac.cn","yanxishi.dad.ac.cn","www.dad.ac.cn"}: raise ValueError("expected dedicated owner host in the project zone")
    if p.hostname!=os.environ.get("OWNER_ALLOWED_DASHBOARD_HOST","").lower() or p.path not in {"","/","/analystic/"}:raise ValueError("owner host is not the explicit reviewed allowlist entry")
    return "https://"+p.hostname

def mode(requested,latched,web=False,app=False,backup=False,prev=False):
    m=requested or "legacy"
    if m not in {"legacy","stage","private"}:raise ValueError("unknown mode; no public fallback")
    if latched and m!="private":raise ValueError("privacy already active; refusing public downgrade")
    if m=="stage" and not web:raise ValueError("verify the owner and unrelated identities on the synthetic private site first")
    if m=="private" and not (web and app and backup and prev):raise ValueError("owner login, real App validation, backup and staged artifact must be confirmed before cutover")
    return m

AUTH_ENTRY={"/","/analystic","/analystic/"}
AUTH_DATA=("/ui/owner-dashboard.css","/ui/owner-dashboard.js","/report/",
           "/report/history.json","/report/snapshot.json","/api/v1/manifest",
           "/api/v1/snapshot","/api/v1/history","/api/v1/download-sources",
           "/api/v1/cloudflare","/api/v1/search-console","/api/v1/ga4",
           "/api/v1/reconciliation","/api/v1/forks","/api/v1/git","/api/v1/chart-context","/api/v1/activity")

# Only this exact data-free checked-in login HTML may be anonymous 200.
GITHUB_LOGIN_SHA256="fe2e0feac29971f041de043c7c0543dc1f8527ee6f12ff8ede015bc644d71b4a"
def checked_denial(provider,path,method,response):
    status=getattr(response,"status",getattr(response,"code",None))
    if provider=="github":
        entry=path in AUTH_ENTRY
        expected=200 if entry else 403
        if status!=expected or not {"no-store","no-transform"}.issubset({d.strip().lower() for d in response.headers.get("Cache-Control","").split(",")}):
            raise ValueError("expected data-free owner-only GitHub login/denial, not another provider or stale public page")
        data=response.read(8193)
        if entry:
            if response.headers.get("X-Owner-Login")!="github-identity-only-v1" or "text/html" not in response.headers.get("Content-Type","").lower():
                raise ValueError("anonymous entry is not the reviewed data-free login")
            if method=="GET" and (len(data)>8192 or hashlib.sha256(data).hexdigest()!=GITHUB_LOGIN_SHA256):
                raise ValueError("anonymous entry HTML was not the exact reviewed data-free login")
            if method=="HEAD" and data:raise ValueError("anonymous HEAD response must be empty")
        elif data:raise ValueError("anonymous report/data response must be empty")
        return
    if provider!="access":raise ValueError("unreviewed owner identity provider")
    if status in {401,403}:return
    p=urlsplit(response.headers.get("Location",""))
    if status not in {302,303,307} or p.scheme!="https" or not (p.hostname or "").endswith(".cloudflareaccess.com") or not p.path.startswith("/cdn-cgi/access/login/"):
        raise ValueError("anonymous route did not return the expected Access gate")

def deny_check(url):
    base=host_url(url);provider=os.environ.get("OWNER_WEB_AUTH_PROVIDER","")
    if provider not in {"github","access"}:raise ValueError("explicit verified web authentication provider required")
    client=build_opener(NoRedirect())
    for path in (*sorted(AUTH_ENTRY),*AUTH_DATA):
        for method in ("GET","HEAD"):
            try:
                # Identify the maintenance probe honestly using the same UA as the live
                # download-gateway verifier; generic urllib is blocked by zone security.
                headers={"User-Agent":"Anki-Pipeline-Verification/1.0","DNT":"1","Accept":"text/html,application/json","Accept-Encoding":"identity"}
                with client.open(Request(base+path,method=method,headers=headers),timeout=10) as response:checked_denial(provider,path,method,response)
            except HTTPError as exc:
                with exc:checked_denial(provider,path,method,exc)

def git_ref(path):
    return subprocess.run(["git","cat-file","-e",REF+":"+path],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0

def stage_branch(target,rendered,private_url):
    # Only the isolated CI data worktree. Do not touch the source checkout,
    # historical commits, encrypted per-run copies or anonymous resource URLs.
    target=target.resolve(); runner=Path(os.environ["RUNNER_TEMP"]).resolve()
    if target!=runner/"project-metrics-publish" or not (target/".git").exists():raise ValueError("dedicated Actions data worktree required")
    stub=private_link(host_url(private_url));removed=0
    historical=list((target/"runs").glob("*/*/snapshot.json"))
    if any(not p.with_name("owner-snapshot.json.gpg").is_file() for p in historical):raise ValueError("legacy sample migration incomplete; keep existing public routes unchanged")
    for path in (target/"snapshot.json",target/"history.json",*(target/"runs").glob("*/*/snapshot.json")):
        if path.is_symlink():raise ValueError("unreviewed data branch symlink")
        if path.is_file():path.unlink();removed+=1
    for name in PRIVATE_SVG:
        if (target/name).is_file():(target/name).write_text(BLANK_SVG)
    (target/"index.html").write_text(stub)
    for f in rendered.iterdir():
        if f.is_file() and not f.is_symlink() and re.fullmatch(r"(?:[A-Za-z0-9_.+-]+-)?downloads\.svg",f.name):
            shutil.copyfile(f,target/f.name)
    (target/MARKER).write_text(json.dumps({"version":1,"mode":"private"},separators=(",",":")))
    # Never copy an unclassified JSON/SVG/HTML stale file into the current public HEAD.
    allowed={MARKER,"latest-owner-bundle.json","index.html"}|PRIVATE_SVG
    for f in target.iterdir():
        if f.is_file() and f.suffix.lower() in {".json",".svg",".html"} and f.name not in allowed and not re.fullmatch(r"(?:[A-Za-z0-9_.+-]+-)?downloads\.svg",f.name):raise ValueError("unreviewed public data-branch file; stop")
    print("Prepared current data-branch projection; previous commits unchanged. Plaintext snapshot paths removed:",removed)

def migrate(target,limit):
    target=target.resolve(); runner=Path(os.environ["RUNNER_TEMP"]).resolve()
    if target!=runner/"project-metrics-publish" or not (target/".git").exists() or not 1<=limit<=100:raise ValueError("unexpected migration scope")
    paths=sorted(p for p in (target/"runs").glob("*/*/snapshot.json") if not p.with_name("owner-snapshot.json.gpg").exists())
    for source in paths[:limit]:
        if source.is_symlink() or not re.fullmatch(r"runs/[1-9][0-9]*/[1-9][0-9]*/snapshot\.json",source.relative_to(target).as_posix()):raise ValueError("unreviewed old snapshot path")
        data=json.loads(source.read_bytes())
        if data.get("schema")!="project-metrics.v1" or data.get("repository")!="CHNragdoll/anki-pipeline" or not isinstance(data.get("history"),dict):raise ValueError("old schema needs manual review")
        dest=source.with_name("owner-snapshot.json.gpg")
        with tempfile.TemporaryDirectory(dir=runner) as t:
            p=Path(t);clear=p/"sample.json";clear.write_bytes(packed_json(compact(data)))
            gpg(clear,p/"sample.gpg");gpg(p/"sample.gpg",p/"roundtrip",True)
            if clear.read_bytes()!=(p/"roundtrip").read_bytes():raise ValueError("old sample migration verification failed")
            shutil.copyfile(p/"sample.gpg",dest)
        subprocess.run(["git","-C",str(target),"add","--",str(dest.relative_to(target))],check=True)
    print("Historical samples encrypted and round-trip verified:",min(limit,len(paths)),"remaining:",max(0,len(paths)-limit))

def audit_staged(target):
    changes=subprocess.check_output(["git","-C",str(target),"diff","--cached","--name-only","--diff-filter=ACMR","-z"]).decode().split("\0")
    for name in filter(None,changes):
        if name in {MARKER,"latest-owner-bundle.json","index.html"}|PRIVATE_SVG:continue
        if re.fullmatch(r"(?:[A-Za-z0-9_.+-]+-)?downloads\.svg",name):continue
        if re.fullmatch(r"latest-(stargazers|forks|cloudflare|download-sources)\.json\.gpg",name):continue
        if re.fullmatch(r"runs/[1-9][0-9]*/[1-9][0-9]*/(stargazers|forks|cloudflare|owner-snapshot)\.json\.gpg",name):continue
        raise ValueError("unapproved staged publication in private mode")

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="op",required=True)
    a=s.add_parser("gate");a.add_argument("outputs",type=Path)
    a=s.add_parser("branch");a.add_argument("target",type=Path);a.add_argument("render",type=Path)
    a=s.add_parser("migrate");a.add_argument("target",type=Path);a.add_argument("--limit",type=int,default=24)
    a=s.add_parser("audit");a.add_argument("target",type=Path)
    a=s.add_parser("probe");a.add_argument("url")
    a=p.parse_args();env=os.environ
    if a.op=="migrate":migrate(a.target,a.limit);return
    if a.op=="audit":audit_staged(a.target);return
    if a.op=="probe":deny_check(a.url);return
    if a.op=="branch":stage_branch(a.target,a.render,env["OWNER_DASHBOARD_URL"]);return
    latched=git_ref(MARKER)
    m=mode(env.get("OWNER_DASHBOARD_MODE"),latched,*(env.get(name)=="1" for name in ("OWNER_WEB_AUTH_VERIFIED","OWNER_APP_ARCHIVE_VERIFIED","OWNER_HISTORY_BACKUP_VERIFIED")),prev=git_ref("latest-owner-bundle.json"))
    if m=="private":
        from .retire_main import validate
        from .bundle import ROOT
        if not latched:
            from .bootstrap import PROOF,crypt,verify_receipt
            sealed=subprocess.check_output(["git","show",REF+":"+PROOF],stderr=subprocess.DEVNULL)
            verify_receipt(json.loads(crypt(sealed,True)),ROOT,REF)
        if not validate(ROOT):raise ValueError("main still serves known detailed samples; merge and verify the reviewed retirement overlay first")
    if m!="legacy":
        host_url(env["OWNER_DASHBOARD_URL"]);deny_check(env["OWNER_DASHBOARD_URL"])
    with a.outputs.open("a") as f:f.write("mode="+m+"\n")
if __name__=="__main__":main()
