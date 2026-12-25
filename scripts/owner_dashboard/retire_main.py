"""Generate a small *sanitized overlay* for a separately reviewed final cutover PR.

Writes to a new directory outside the checkout. Never writes Git, deploys,
rewrites history, changes source materials or removes a live route on its own.
"""
from __future__ import annotations
import argparse,json,re
from pathlib import Path
from .bundle import ROOT
from .cutover import BLANK_SVG,PRIVATE_SVG,host_url
from .public_stage import private_link
def overlay(root,out,url):
    root=Path(root).resolve();out=Path(out).resolve()
    if out.exists() or out.is_relative_to(root):raise ValueError("need a new directory outside the checkout")
    src=root/"assets/project-metrics";dst=out/"assets/project-metrics"
    old=json.loads((src/"snapshot.json").read_bytes())
    # Only already-public package metadata remains here for the existing overview
    # rendering regression; never a real timestamped project performance series.
    book_keys={"tag","name","subject","cards","questions","groups","downloads","release_apkg_downloads","release_pdf_downloads"}
    books=[{k:v for k,v in b.items() if k in book_keys} for b in old["books"]]
    dst.mkdir(parents=True,mode=0o700)
    replacement={"snapshot.json":{"schema":"catalog-fixture.v1","collected_at":old["collected_at"],"books":books},
                 "history.json":{},"star-beijing-seed.json":{},"traffic-seed.json":{"referrers":{},"paths":{}}}
    # Keep only published Release attachment identities for the collector;
    # the old seed also contained timestamped detailed download history.
    download_seed=json.loads((src/"download-seed.json").read_bytes())
    replacement["download-seed.json"]={"assets":download_seed.get("assets",{}),"legacy":{},"samples":{}}
    for name,data in replacement.items():(dst/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    for name in PRIVATE_SVG:
        if (src/name).is_file():(dst/name).write_text(BLANK_SVG)
    (dst/"index.html").write_text(private_link(host_url(url)))
    before=(root/"README.md").read_text()
    start='### 每日访客与克隆';end='## 考研数学历年真题：PDF 与 Anki'
    if before.count(start)!=1 or before.count(end)!=1 or before.index(start)>before.index(end):raise ValueError("README boundary changed; review manually")
    after=before[:before.index(start)]+('### 项目统计\n\n发行附件下载次数继续公开。详细访客、克隆、趋势和采集历史仅维护者可见。'
        '[维护者统计登录入口](https://chnragdoll.github.io/anki-pipeline/analystic/)\n\n')+before[before.index(end):]
    (out/"README.md").write_text(after)
    print("Prepared reviewed overlay only; no live or Git files changed.")
def validate(root):
    src=Path(root)/"assets/project-metrics"
    try:
        snap=json.loads((src/"snapshot.json").read_bytes())
        if set(snap)!={"schema","collected_at","books"} or snap.get("schema")!="catalog-fixture.v1" or json.loads((src/"history.json").read_bytes()) or json.loads((src/"star-beijing-seed.json").read_bytes()) or json.loads((src/"traffic-seed.json").read_bytes())!={"referrers":{},"paths":{}}:return False
        ds=json.loads((src/"download-seed.json").read_bytes())
        if set(ds)!={"assets","legacy","samples"} or ds["legacy"] or ds["samples"]:return False
        if any((src/name).exists() and (src/name).read_text()!=BLANK_SVG for name in PRIVATE_SVG):return False
        if 'id="metrics-data"' in (src/"index.html").read_text() or 'project-metrics/snapshot.json' in (Path(root)/"README.md").read_text():return False
        return True
    except (OSError,ValueError,TypeError):return False
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--owner-url",required=True);a=p.parse_args()
    overlay(ROOT,a.output,a.owner_url)
if __name__=="__main__":main()
