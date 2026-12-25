"""Build the public catalog *from scratch*, never by copying a full metrics render.

Provides an offline-only staging entry point; it does not update any production
workflow, existing data branch, README, or App paths.
"""
from __future__ import annotations
import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[2]

def nint(v):
    return v if type(v) is int and v>=0 else None

def label(v):
    if not isinstance(v,str) or len(v)>300 or any(ord(c)<32 for c in v):
        raise ValueError("invalid catalog text field")
    return v

def public_snapshot(full):
    """Only known identity/count/version fields; never rolling traffic, rosters, or private reports."""
    from .bundle import timestamp
    result={"collected_at":timestamp(full["collected_at"]),"current_assets":[],"download_slots":[],
            "history":{"downloads":{"assets":{}}}}
    for r in full.get("current_assets",[]):
        result["current_assets"].append({"tag":label(r["tag"]),"name":label(r["name"]),
            "downloads":nint(r.get("downloads")),"published":r.get("published") is not False})
    used=set()
    for r in full.get("download_slots",[]):
        ids=[]
        for v in r.get("asset_ids",[]):
            s=str(v)
            if not re.fullmatch(r"[0-9]+",s): continue
            used.add(s); ids.append(v)
        points=r.get("points",[])
        result["download_slots"].append({"id":label(r["id"]),"label":label(r["label"]),
            "asset_ids":ids,"points":[{"total":nint(points[-1].get("total"))}] if points else []})
    values=full.get("history",{}).get("downloads",{}).get("assets",{})
    for k in used:
        row=values.get(k)
        if isinstance(row,list) and len(row)>=3:
            result["history"]["downloads"]["assets"][k]=[label(row[0]),label(row[1]),label(row[2])]
    return result

def private_link(owner_url):
    url=urlsplit(owner_url)
    if url.scheme!="https" or not url.hostname or url.username or url.password or url.query or url.fragment or url.port or url.path not in {"","/","/analystic/"} or url.hostname.endswith((".github.io",".workers.dev")):
        raise ValueError("expected dedicated HTTPS owner login host")
    target=html.escape(owner_url,quote=True)
    return (f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="robots" content="noindex,nofollow">'
            f'<meta name="referrer" content="no-referrer"><meta http-equiv="refresh" content="0; url={target}">'
            f'<title>项目数据 · 仅维护者可见</title><p>项目数据仅维护者登录后可见。<a href="{target}" rel="noreferrer">进入私有数据页</a></p></html>')
def stage(full,out,owner_url,renderer,measurement_id=""):
    stub=private_link(owner_url)
    out=Path(out)
    if out.exists(): raise FileExistsError("public staging target must be new")
    projected=public_snapshot(full)
    out.mkdir(mode=0o700)
    snap=out/"snapshot.json"
    snap.write_text(json.dumps(projected,ensure_ascii=False),encoding="utf-8")
    try: renderer(out,measurement_id)
    finally: snap.unlink(missing_ok=True)
    # Empty input directory + projected-only renderer; never copy a full render tree.
    if any((out/x).exists() for x in ("history.json","snapshot.json","runs","latest-stargazers.json.gpg","traffic.svg")):
        raise ValueError("unexpected metrics output; do not publish")
    allowed={"index.html","favicon.ico","favicon.png","apple-touch-icon.png","sitemap.txt","sitemap.xml","download-source-catalog.json","analystic","stats.html","answer-sheets","catalog","cs408","economics396","english","library","management199","math","politics","resources","samples","workbooks"}
    for f in out.rglob("*"):
        first=f.relative_to(out).parts[0]
        if first=="download-analytics.js":
            # The reviewed public GA4/source-tracking renderer copies this
            # static script verbatim only when the corresponding feature is on.
            # Do not admit arbitrary root JavaScript, directories, or reports.
            source=ROOT/"scripts"/"exam_download_analytics.js"
            if f!=out/"download-analytics.js" or f.is_symlink() or not f.is_file() or f.read_bytes()!=source.read_bytes():
                raise ValueError("unreviewed public download-tracking script; do not publish")
            continue
        if f.is_symlink() or (first not in allowed and not re.fullmatch("google[0-9a-f]+[.]html",first)):
            raise ValueError("unreviewed public output path; do not publish")
        if f.name in {"snapshot.json","history.json"} or f.suffix.lower()==".gpg":
            raise ValueError("private archive in public output; do not publish")
    if not (out/"index.html").is_file(): raise ValueError("catalog build incomplete")
    if 'id="metrics-data"' in (out/"index.html").read_text(): raise ValueError("dashboard leaked into root")
    (out/"analystic").mkdir(exist_ok=True);(out/"analystic"/"index.html").write_text(stub)
    (out/"stats.html").write_text(stub)
    return out

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--snapshot",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--owner-url",required=True)
    ap.add_argument("--measurement-id",default="")
    a=ap.parse_args()
    sys.path.insert(0,str(ROOT/"scripts"));sys.path.insert(0,str(ROOT))
    from scripts.render_exam_pages import render
    stage(json.loads(a.snapshot.read_bytes()),a.output,a.owner_url,render,a.measurement_id)
    print("Prepared public catalog without full metrics; inspect before manually enabling cutover.")
if __name__=="__main__": main()
