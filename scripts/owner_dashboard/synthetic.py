"""Prepare a clearly marked test-only generation; refuses any input data paths."""
from __future__ import annotations
import argparse,json,tempfile,shutil,os
from pathlib import Path
from .bundle import ROOT,assemble,packed_json
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--output",required=True,type=Path);a=ap.parse_args()
    day="2000-01-02";at=day+"T12:00:00Z"
    h={"stars":{day:17},"stars_beijing":{day:{"count":17,"collected_at":at}},
       "views":{day:{"count":9,"uniques":2}},"clones":{day:{"count":3,"uniques":1}},"downloads":{"assets":{},"samples":{}}}
    d={"schema":"project-metrics.v1","repository":"CHNragdoll/anki-pipeline","default_branch":"main","collected_at":at,
       "stars":17,"forks":2,"apkg_downloads_all_releases":5,"pdf_downloads_all_releases":3,"books":[],"current_assets":[],
       "commit_days":{day:1},"commit_coverage_start":day,"commit_coverage_end":day,"open_issues_and_prs":0,"commits_30_days":1,
       "languages":{"Python":1},"current_stargazer_dates":[],"star_roster_comparison":{"status":"baseline","collected_at":at,"current_count":17},
       "history":h,"traffic_unavailable":[],"license":"MIT"}
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t); source=tmp/"fixture";ui=tmp/"ui";source.mkdir();ui.mkdir()
        for name,doc in (("snapshot",d),("history",h)):(source/(name+".json")).write_bytes(packed_json(doc))
        for n in ("owner-dashboard.html","owner-dashboard.css","owner-dashboard.js"):
            shutil.copyfile(ROOT/"apps/owner-analytics-ui"/n,ui/n)
        shell=ui/"owner-dashboard.html";text=shell.read_text();marker="<body>"
        if text.count(marker)!=1:raise ValueError("fixture banner insertion changed")
        shell.write_text(text.replace(marker,marker+'<p role="status"><strong>权限联调样例：本页面全部数字为虚构测试数据，不是真实统计。</strong></p>'))
        ch=[ROOT/"apps/star-roster"/(k+".js") for k in ("MetricsForecast","MetricsCharts","MetricsAtlasCharts")]
        assemble(source,ui,ROOT/"scripts/project_metrics_dashboard.html",ch,a.output)
    print("Synthetic year-2000 fixture prepared; no real data, no network, no deployment.")
if __name__=="__main__":main()
