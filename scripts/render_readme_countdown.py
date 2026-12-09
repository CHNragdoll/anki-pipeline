"""Render the homepage countdown as a GitHub-compatible image."""

import argparse
from datetime import datetime, timedelta, timezone
from math import ceil
from pathlib import Path


BEIJING = timezone(timedelta(hours=8))
DEADLINE = datetime(2026, 12, 19, 8, 30, tzinfo=BEIJING)
ASSET = Path(__file__).resolve().parents[1] / "assets/exam-countdown/2027.svg"


def render(now: datetime) -> str:
    seconds = max(0, ceil((DEADLINE - now).total_seconds()))
    days, seconds = divmod(seconds, 86_400)
    hours, seconds = divmod(seconds, 3_600)
    minutes, seconds = divmod(seconds, 60)
    title = "2027 考研初试倒计时"
    remaining = f"{days} 天 {hours:02} 小时 {minutes:02} 分 {seconds:02} 秒"
    tiles = []
    if now < DEADLINE:
        for index, (value, label) in enumerate(
            ((days, "天"), (hours, "小时"), (minutes, "分"), (seconds, "秒"))
        ):
            x = 390 + 128 * index
            center = x + 60
            tiles.append(f"""<g>
    <rect class="tile" x="{x}" y="24" width="120" height="76" rx="9"/>
    <text x="{center}" y="71" text-anchor="middle"><tspan class="number" font-size="28" font-weight="700">{value:02}</tspan><tspan class="muted" dx="6" font-size="14">{label}</tspan></text>
  </g>""")
    else:
        title = "2027 考研初试已开考"
        remaining = "已开考"
    deadline_label = f"北京时间 {DEADLINE.year} 年 {DEADLINE.month} 月 {DEADLINE.day} 日 {DEADLINE:%H:%M}"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="924" height="124" viewBox="0 0 924 124"
     role="img" aria-labelledby="title desc">
  <title id="title">{title}</title>
  <desc id="desc">{deadline_label}，{remaining}</desc>
  <style>
    .panel {{ fill: #f6f8fa; stroke: #d0d7de; }}
    .tile {{ fill: #fff; stroke: #d0d7de; }}
    .label {{ fill: #1f2328; }}
    .muted {{ fill: #59636e; }}
    .accent {{ fill: #0969da; }}
    .number {{ fill: #0969da; font-family: SFMono-Regular, Consolas, monospace; }}
    @media (prefers-color-scheme: dark) {{
      .panel {{ fill: #151b23; stroke: #3d444d; }}
      .tile {{ fill: #0d1117; stroke: #3d444d; }}
      .label {{ fill: #e6edf3; }}
      .muted {{ fill: #9198a1; }}
      .accent, .number {{ fill: #58a6ff; }}
    }}
  </style>
  <rect class="panel" x=".5" y=".5" width="923" height="123" rx="14"/>
  <rect class="accent" x="24" y="31" width="4" height="61" rx="2"/>
  <g font-family="system-ui, -apple-system, PingFang SC, Microsoft YaHei, sans-serif">
    <text class="label" x="42" y="56" font-size="24" font-weight="700">{title}</text>
    <text class="muted" x="42" y="81" font-size="14">{deadline_label}</text>
    {"".join(tiles)}
  </g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ASSET)
    parser.add_argument("--now", type=datetime.fromisoformat, help="Preview time with UTC offset.")
    args = parser.parse_args()
    if args.now and args.now.utcoffset() is None:
        parser.error("--now requires a UTC offset")
    args.output.write_text(render(args.now or datetime.now(BEIJING)), encoding="utf-8")


if __name__ == "__main__":
    main()
