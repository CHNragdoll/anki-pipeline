#!/usr/bin/env python3
"""Collect public repository metrics and authorized Traffic; render portable SVGs.

No third-party dependencies. Credentials stay in gh/environment, never in outputs.
README's current release rows are the single source for book/card scope.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone, timedelta, date
from html import escape
import json
import os
from pathlib import Path
import re
import subprocess
from statistics import fmean, pstdev
from urllib.request import urlopen

if not __package__:
    from project_download_slots import (
        AUDITED_RELEASE, AUDITED_ZIP, TRACKED_ZIPS, DOWNLOAD_RELEASES, asset_slot, build_download_slots, offline_slot_assets, readme_slots, record_slot_assets,
    )
else:
    from scripts.project_download_slots import (
        AUDITED_RELEASE, AUDITED_ZIP, TRACKED_ZIPS, DOWNLOAD_RELEASES, asset_slot, build_download_slots, offline_slot_assets, readme_slots, record_slot_assets,
    )

BEIJING = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parents[1]
REPO = "CHNragdoll/anki-pipeline"
BLUE, TEAL, INK, MUTED, LINE = "#215fbb", "#087e80", "#202b3c", "#596779", "#dce4ef"


def api(endpoint: str, *, paginate: bool = False, star: bool = False, token: str | None = None):
    command = ["gh", "api", endpoint]
    if paginate:
        command += ["--paginate", "--slurp"]
    if star:
        command += ["-H", "Accept: application/vnd.github.star+json"]
    env = dict(os.environ, GH_TOKEN=token) if token else None
    result = subprocess.run(command, capture_output=True, text=True, timeout=90, env=env)
    if result.returncode:
        # Do not persist stderr: authentication diagnostics can include private context.
        raise RuntimeError(f"GitHub request failed: {endpoint.split('?')[0]}")
    data = json.loads(result.stdout)
    return [item for page in data for item in page] if paginate else data


def book_rows() -> list[dict]:
    """Load the current package metadata used for the project statistics."""
    return json.loads((ROOT / "assets/project-metrics/current-anki.json").read_text())


def apkg_assets(releases: list[dict]) -> list[dict]:
    return [dict(asset, tag=release["tag_name"]) for release in releases
            if not release.get("draft") for asset in release.get("assets", [])
            if asset["name"].lower().endswith(".apkg")]



def download_assets(releases: list[dict]) -> list[dict]:
    """Count downloadable study packages/documents, excluding drafts and metadata."""
    return [dict(asset, tag=release["tag_name"]) for release in releases
            if not release.get("draft") for asset in release.get("assets", [])
            if asset["name"].lower().endswith((".apkg", ".pdf"))
            or (release["tag_name"], asset["name"]) in TRACKED_ZIPS]


def current_download_rows(readme: str) -> list[dict]:
    """Exact current attachment links; repeated mentions never multiply counts."""
    pattern = r'https://github\.com/([^/]+/[^/]+)/releases/download/([^/]+)/([^\s)"<>]+\.(?:apkg|pdf|zip))'
    rows = {}
    section = readme.split("## 项目概述", 1)[-1].split("<!-- pinned-entrypoints:end -->", 1)[0]
    for match in re.finditer(pattern, section, re.IGNORECASE):
        if match[1] == REPO and (not match[3].lower().endswith(".zip")
                               or (match[2], match[3]) in TRACKED_ZIPS):
            rows[(match[2], match[3])] = {"tag": match[2], "name": match[3]}
    return list(rows.values())


def count_label(value):
    return "未采集" if value is None else f"{value:,}"

def merge_traffic(old: dict, snapshot: dict, fetched_at: str) -> dict:
    """Replace reported dates (including downward corrections); never invent zeros."""
    history = json.loads(json.dumps(old))
    for kind, key in (("views", "views"), ("clones", "clones")):
        incoming = snapshot.get(kind)
        if incoming is None:
            continue
        days = history.setdefault(kind, {})
        for row in incoming[key]:
            day = date.fromisoformat(row["timestamp"][:10]).isoformat()
            count, uniques = row["count"], row["uniques"]
            if not isinstance(count, int) or not isinstance(uniques, int) or not 0 <= uniques <= count:
                raise ValueError("Invalid Traffic count")
            days[day] = {"count": count, "uniques": uniques}
        # A window UV is authoritative; it is not a sum of daily uniques.
        history[kind + "_window"] = {"count": incoming["count"], "uniques": incoming["uniques"],
                                     "fetched_at": fetched_at,
                                     "start": None if not incoming[key] else incoming[key][0]["timestamp"][:10],
                                     "end": None if not incoming[key] else incoming[key][-1]["timestamp"][:10]}
    return history


def record_popular(history, kind, rows, fetched_at):
    """Retain changes within a day and one sample on each UTC day."""
    label = {"referrers": "referrer", "paths": "path"}[kind]
    if not isinstance(rows, list) or any(
        not isinstance(row, dict) or not isinstance(row.get(label), str)
        or type(row.get("count")) is not int or type(row.get("uniques")) is not int
        or not 0 <= row["uniques"] <= row["count"] for row in rows
    ):
        raise ValueError("Invalid popular traffic response")
    snapshots = history.setdefault("popular_traffic", {}).setdefault(kind, {})
    latest = max(snapshots, default="")
    if latest[:10] != fetched_at[:10] or snapshots.get(latest) != rows:
        snapshots.setdefault(fetched_at, rows)


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def record_downloads(history, releases, study_assets, release_totals, fetched_at):
    archive = history.setdefault("downloads", {"assets": {}, "samples": {}, "legacy": {}})
    if not archive["legacy"]:
        seed = json.loads((ROOT / "assets/project-metrics/download-seed.json").read_text())
        archive["legacy"].update(seed["legacy"])
        for key in ("assets", "samples"):
            for identity, value in seed[key].items():
                archive[key].setdefault(identity, value)

    counts = {}
    renamed_assets = archive.setdefault("renamed_assets", {})
    for release in releases:
        if release.get("draft"):
            continue
        for asset in release.get("assets", []):
            if "id" not in asset:
                continue
            identity = str(asset["id"])
            original = archive["assets"].setdefault(identity, [
                release["tag_name"], asset["name"], asset.get("created_at"), asset.get("digest")
            ])
            if asset["name"] != original[1]:
                renamed_assets[identity] = asset["name"]
            else:
                renamed_assets.pop(identity, None)
            counts[identity] = asset["download_count"]
    archive["samples"][fetched_at] = {
        "counts": counts,
        "total": sum(asset["download_count"] for asset in study_assets),
        "apkg": sum(asset["download_count"] for asset in study_assets if asset["name"].lower().endswith(".apkg")),
        "releases": release_totals,
    }


def cumulative_download_samples(archive):
    """Add last observed counts for absent study assets to the display snapshots.

    GitHub reports active assets only. Asset IDs survive renames but change on
    replacement. Tracked ZIPs retain their study classification by original ID
    even if renamed outside the current filename allowlist. Keep raw reports
    intact and count each observed or retired attachment only once.
    """
    assets = {}
    for identity, (tag, name, *_) in archive.get("assets", {}).items():
        extension = Path(name).suffix.lower()[1:]
        # A release upload can be observed before promotion from .apkg.pending.
        # Count it after retirement only if this ID actually became a linked deck.
        if (name.lower().endswith(".apkg.pending")
                and archive.get("slot_assets", {}).get(identity, "").endswith(".anki")):
            extension = "apkg"
        if extension in ("pdf", "apkg") or (tag, name) in TRACKED_ZIPS:
            assets[identity] = (tag, extension)

    latest = {}
    samples = {}
    for stamp, row in sorted(archive.get("samples", {}).items(),
                             key=lambda item: datetime.fromisoformat(item[0])):
        counts = row.get("counts")
        if counts is not None:
            latest.update((identity, count) for identity, count in counts.items()
                          if identity in assets)
        if (counts is None or row.get("total") is None or row.get("apkg") is None
                or row.get("releases") is None):
            samples[stamp] = row
            continue

        missing = latest.keys() - counts.keys()
        reported = row.get("reported", row)
        total, apkg = reported["total"], reported["apkg"]
        releases = {tag: totals.copy() for tag, totals in reported["releases"].items()}

        # Raw collection counts ZIPs by their current allowlisted filenames.
        # An already tracked ID may still be present under a retired filename,
        # so it is neither counted in that aggregate nor considered missing.
        # Reconcile only the ZIP deficit, not the entire observed ZIP sum:
        # the raw report can already include some or all of these same IDs.
        observed_zips = {}
        for identity, count in counts.items():
            if identity in assets and assets[identity][1] == "zip":
                tag = assets[identity][0]
                observed_zips[tag] = observed_zips.get(tag, 0) + count
        for tag, observed in observed_zips.items():
            totals = releases.get(tag, {})
            included = totals.get("release_zip_downloads", 0)
            # Only repair a coherent per-release breakdown. An incomplete or
            # legacy aggregate without typed totals cannot prove a ZIP deficit.
            if totals.get("release_downloads", 0) != sum(
                totals.get(f"release_{extension}_downloads", 0)
                for extension in ("pdf", "apkg", "zip")
            ):
                continue
            delta = max(0, observed - included)
            if delta:
                totals = releases.setdefault(tag, {})
                total += delta
                totals["release_downloads"] = totals.get("release_downloads", 0) + delta
                totals["release_zip_downloads"] = included + delta

        if not missing and total == reported["total"]:
            samples[stamp] = row
            continue
        for identity in sorted(missing):
            tag, extension = assets[identity]
            count = latest[identity]
            total += count
            if extension == "apkg":
                apkg += count
            release = releases.setdefault(tag, {})
            for key in ("release_downloads", f"release_{extension}_downloads"):
                release[key] = release.get(key, 0) + count
        samples[stamp] = dict(row, total=total, apkg=apkg, releases=releases,
                              reported={key: reported[key] for key in ("total", "apkg", "releases")})
    return samples


def forecast_star_change(rows):
    """Fit a ridge model and predict using the last three complete input days."""
    inputs, targets = zip(*rows)
    columns = list(zip(*inputs))
    means = [fmean(column) for column in columns]
    scales = [pstdev(column) or 1 for column in columns]
    baseline = fmean(targets)
    standardized = [
        [(value - mean) / scale for value in column]
        for column, mean, scale in zip(columns, means, scales)
    ]

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))

    centered = [value - baseline for value in targets]
    system = [
        [dot(column, other) + (i == j) for j, other in enumerate(standardized)]
        + [dot(column, centered)]
        for i, column in enumerate(standardized)
    ]
    for i, row in enumerate(system):
        pivot = row[i]
        row[:] = [value / pivot for value in row]
        for j, other in enumerate(system):
            if j != i:
                factor = other[i]
                other[:] = [value - factor * term for value, term in zip(other, row)]
    estimated_inputs = [fmean(column[-3:]) for column in columns]
    prediction = baseline + dot(
        [row[-1] for row in system],
        [(value - mean) / scale for value, mean, scale in zip(estimated_inputs, means, scales)],
    )
    return round(prediction, 2), [round(value, 2) for value in estimated_inputs]


def beijing_day(timestamp):
    return datetime.fromisoformat(timestamp).astimezone(BEIJING).date().isoformat()


def record_beijing_stars(history, collected_at, count):
    daily = history.get("stars_beijing")
    if daily is None:
        daily = json.loads((ROOT / "assets/project-metrics/star-beijing-seed.json").read_text())
        history["stars_beijing"] = daily
    today = beijing_day(collected_at)
    previous = daily.get(today)
    if previous is None or datetime.fromisoformat(collected_at) >= datetime.fromisoformat(previous["collected_at"]):
        daily[today] = {"collected_at": collected_at, "count": count}


def record_star_forecast(history, collected_at):
    today = beijing_day(collected_at)
    forecasts = history.setdefault("star_forecasts", {})
    if today in forecasts:
        return
    stars = {day: row["count"] for day, row in history.get("stars_beijing", {}).items()}
    download_history = history.get("downloads", {})
    downloads = {}
    for timestamp, row in sorted((download_history.get("legacy", {}) | cumulative_download_samples(download_history)).items()):
        if row.get("total") is not None:
            downloads[beijing_day(timestamp)] = row["total"]
    start = (date.fromisoformat(today) - timedelta(days=30)).isoformat()
    traffic = history.get("views", {})
    cutoff = min(today, history.get("views_window", {}).get("fetched_at", collected_at)[:10])
    rows = []
    for day in sorted(day for day in traffic if start <= day < cutoff):
        previous = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        if all(d in stars and d in downloads for d in (previous, day)):
            row = traffic[day]
            rows.append(((row["count"], row["uniques"], downloads[day] - downloads[previous]),
                         stars[day] - stars[previous]))
    if len(rows) >= 5:
        predicted, estimated_inputs = forecast_star_change(rows)
        forecasts[today] = {"issued_at": collected_at, "predicted_change": predicted,
                            "training_days": len(rows), "estimated_inputs": estimated_inputs}


def collect_stargazers(expected_count):
    endpoint = f"repos/{REPO}/stargazers?per_page=100"
    for attempt in range(2):
        try:
            if attempt:
                expected_count = api(f"repos/{REPO}")["stargazers_count"]
            rows = api(endpoint, paginate=True, star=True)
            users = [{"id": row["user"]["id"], "login": row["user"]["login"],
                      "starred_at": row["starred_at"]} for row in rows]
            if (len(users) == expected_count == len({user["id"] for user in users})
                    and all(type(user["id"]) is int and user["id"] > 0
                            and re.fullmatch(r"[A-Za-z0-9_-]+", user["login"])
                            and datetime.fromisoformat(user["starred_at"]).utcoffset() is not None
                            for user in users)):
                return sorted(users, key=lambda user: user["id"])
        except (RuntimeError, subprocess.TimeoutExpired, KeyError, TypeError, ValueError):
            continue
    return None


def compare_stargazers(previous, current):
    old = {user["id"]: user for user in previous["users"]}
    new = {user["id"]: user for user in current["users"]}
    return {
        "previous_at": previous["collected_at"],
        "previous_count": len(old),
        "added": [new[user_id] for user_id in sorted(new.keys() - old.keys())],
        "removed": [old[user_id] for user_id in sorted(old.keys() - new.keys())],
    }


def record_stargazers(users, previous):
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sample = {"collected_at": timestamp, "users": users}
    comparison = {"collected_at": timestamp}
    if users is None:
        comparison["status"] = "unavailable"
    elif previous is None:
        comparison.update(status="baseline", current_count=len(users))
    else:
        changes = compare_stargazers(previous, sample)
        sample["changes"] = changes
        comparison.update(status="compared", current_count=len(users),
                          previous_at=changes["previous_at"], previous_count=changes["previous_count"],
                          added=len(changes["added"]), removed=len(changes["removed"]))
    return sample, comparison


def collect(readme: str, previous: dict, *, star_archive=None, previous_roster=None) -> tuple[dict, dict]:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    repository = api(f"repos/{REPO}")
    releases = api(f"repos/{REPO}/releases?per_page=100", paginate=True)
    assets = download_assets(releases)
    published = {(asset["tag"], asset["name"]): asset for asset in assets}
    current_assets = []
    for row in current_download_rows(readme):
        asset = published.get((row["tag"], row["name"]))
        current_assets.append(dict(row, downloads=asset["download_count"] if asset else 0,
                                   published=asset is not None,
                                   asset_id=asset.get("id") if asset else None))
    release_totals = {}
    for asset in assets:
        totals = release_totals.setdefault(asset["tag"], {"release_downloads": 0})
        totals["release_downloads"] += asset["download_count"]
        extension = Path(asset["name"]).suffix.lower()[1:]
        key = f"release_{extension}_downloads"
        totals[key] = totals.get(key, 0) + asset["download_count"]
    books = book_rows()
    for book in books:
        current = published.get((book["tag"], book["asset"]))
        book.update(downloads=current["download_count"] if current else 0,
                    bytes=current["size"] if current else None, published=current is not None,
                    **release_totals.get(book["tag"], {}))
    traffic, unavailable = {}, []
    for kind in ("views", "clones"):
        try:
            traffic[kind] = api(f"repos/{REPO}/traffic/{kind}?per=day", token=os.environ.get("PROJECT_METRICS_TOKEN"))
        except (RuntimeError, subprocess.TimeoutExpired):
            traffic[kind] = None
            unavailable.append(kind)
    history = merge_traffic(previous, traffic, now)
    record_downloads(history, releases, assets, release_totals, now)
    record_slot_assets(history["downloads"], readme, releases)
    seed = json.loads((ROOT/"assets/project-metrics/traffic-seed.json").read_text())
    popular_traffic = {}
    for kind, snapshots in seed.items():
        for timestamp, rows in snapshots.items():
            record_popular(history, kind, rows, timestamp)
        try:
            rows = api(f"repos/{REPO}/traffic/popular/{kind}", token=os.environ.get("PROJECT_METRICS_TOKEN"))
            record_popular(history, kind, rows, now)
            popular_traffic[kind] = rows
        except (RuntimeError, subprocess.TimeoutExpired, ValueError):
            unavailable.append(kind)
            popular_traffic[kind] = None
    stargazers = collect_stargazers(repository["stargazers_count"])
    sample, star_comparison = record_stargazers(stargazers, previous_roster)
    if star_archive is not None:
        write_json(star_archive, sample)
    star_count = len(stargazers) if stargazers is not None else repository["stargazers_count"]
    history.setdefault("stars", {})[now[:10]] = star_count
    record_beijing_stars(history, now, star_count)
    record_star_forecast(history, now)
    languages = api(f"repos/{REPO}/languages")
    since = (datetime.now(timezone.utc) - timedelta(days=366)).isoformat()
    commits = api(f"repos/{REPO}/commits?since={since}&per_page=100", paginate=True)
    commit_days = {}
    for commit in commits:
        day = commit['commit']['committer']['date'][:10]
        commit_days[day] = commit_days.get(day, 0)+1
    cutoff = (datetime.now(timezone.utc)-timedelta(days=30)).isoformat()
    data = {"schema": "project-metrics.v1", "repository": REPO, "collected_at": now,
            "stars": star_count, "forks": repository["forks_count"],
            "open_issues_and_prs": repository["open_issues_count"],
            "license": (repository.get("license") or {}).get("spdx_id", "NOASSERTION"),
            "apkg_downloads_all_releases": sum(asset["download_count"] for asset in assets if asset["name"].lower().endswith(".apkg")),
            "downloads_all_releases": sum(asset["download_count"] for asset in assets),
            "current_assets": current_assets, "release_totals": release_totals,
            "books": books, "languages": languages,
            "commits_30_days": sum(c['commit']['committer']['date'] >= cutoff for c in commits),
            "commit_days": commit_days, "default_branch": repository.get('default_branch', 'main'),
            "commit_coverage_start": (datetime.fromisoformat(now)-timedelta(days=365)).date().isoformat(),
            "commit_coverage_end": now[:10],
            "current_stargazer_dates": [row["starred_at"][:10] for row in stargazers or []],
            "star_roster_comparison": star_comparison,
            "traffic_sample": {**traffic, **popular_traffic},
            "traffic_unavailable": unavailable, "history": history}
    return data, history


def text(x, y, value, size=14, fill=INK, weight=400, anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>'


def svg(title, width, height, parts):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title, quote=True)}">'
            f'<title>{escape(title)}</title><style>text{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}}</style>'
            f'<rect width="{width}" height="{height}" rx="12" fill="white" stroke="{LINE}"/>' + "".join(parts) + '</svg>\n')


def timestamp_label(data):
    return data["collected_at"].replace("T", " ").replace("+00:00", " UTC")


def overview(data):
    books = data["books"]
    parts = [text(28, 35, "项目内容概览", 21, weight=650), text(28, 59, "按当前正式卡包统计 · 含说明与查阅卡，不等于去重知识点数", 13, MUTED)]
    totals = [("学科", len({b["subject"] for b in books})), ("完整卡包", len(books)),
              ("卡片合计", sum(b["cards"] for b in books)), ("政治＋408＋数学试题", sum(b["questions"] for b in books))]
    for i, (label, value) in enumerate(totals):
        x = 28 + i * 225
        parts += [text(x, 102, label, 14, MUTED), text(x, 140, f"{value:,}", 29, BLUE, 650)]
    labels = {"math-exams": "考研数学历年真题", "cs408-exams": "考研408历年真题", "politics-exams": "考研政治历年真题",
              "redbook-2027.10.06": "2027 红宝书", "redbook-2026.10.06": "2026 红宝书", "v3.0.1": "2027 刘晓艳"}
    parts += [text(28, 181, '卡包与年份', 12, MUTED), text(430, 181, '卡片', 12, MUTED, anchor='end'),
              text(600, 181, '有卡分组', 12, MUTED, anchor='end'), text(695, 181, '当前包下载', 12, MUTED, anchor='end'),
              text(805, 181, 'Anki 全部版本', 12, MUTED, anchor='end'),
              text(912, 181, 'PDF 全部版本', 12, MUTED, anchor='end'), f'<path d="M28 194H912" stroke="{LINE}"/>']
    for i, book in enumerate(books):
        y = 221 + i * 30
        parts += ['<a href="https://github.com/CHNragdoll/anki-pipeline/releases/tag/'+escape(book['tag'], quote=True)+'">'+text(28, y, book["name"] if book["tag"] in ("math-exams", "redbook-2028") else labels.get(book["tag"], book["tag"]), 15, BLUE)+'</a>' ,
                  text(430, y, f'{book["cards"]:,} 张卡', 15, anchor="end"),
                  text(600, y, book['groups'] if book['groups'] is not None else "—", 14, MUTED, anchor="end"),
                  text(695, y, f'{book["downloads"]:,} 次', 14, BLUE, anchor="end"),
                  text(805, y, count_label(book.get('release_apkg_downloads')) + ' 次', 14, TEAL, anchor="end"),
                  text(912, y, count_label(book.get('release_pdf_downloads')) + ' 次', 14, TEAL, anchor="end")]
    footer = 241 + len(books) * 30
    parts += [text(28, footer, "各年份、各书之间可能存在重复内容；Anki 与 PDF 的全部版本下载量分别累计。", 12, MUTED),
              text(28, footer + 25, "更新：" + timestamp_label(data), 12, MUTED)]
    return svg("项目内容概览", 940, footer + 49, parts)


def chart(title, subtitle, days, series, note, collected_at, mobile=False):
    width, height = (400, 360) if mobile else (600, 330)
    left, right, top, bottom = 44, width-24, 112, 240
    values = [mapping[day] for _, mapping, _ in series for day in days if day in mapping]
    maximum = max(values + [1])
    parts = [text(24, 33, title, 20, weight=650), text(24, 57, subtitle, 12, MUTED)]
    for i, (name, _, color) in enumerate(series):
        x = 24 + i * (180 if mobile else 225)
        parts += [f'<path d="M{x} 80h20" stroke="{color}" stroke-width="3"/>', text(x+28, 84, name, 13, color)]
    for n in range(3):
        y = bottom - n * (bottom-top)/2
        parts += [f'<path d="M{left} {y}H{right}" stroke="{LINE}"/>', text(left-10, y+4, f"{maximum*n/2:g}", 11, MUTED, anchor="end")]
    if days:
        positions = {day: left+i*(right-left)/max(1, len(days)-1) for i, day in enumerate(days)}
        for series_index, (_, mapping, color) in enumerate(series):
            segment = []
            for day in days + [None]:
                if day not in mapping:
                    if segment:
                        parts.append(f'<polyline points="{" ".join(segment)}" fill="none" stroke="{color}" stroke-width="2.5"/>')
                    segment = []
                    continue
                x, y = positions[day], bottom-mapping[day]*(bottom-top)/maximum
                segment.append(f"{x:.2f},{y:.2f}")
                parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{color}"><title>{escape(day)}: {mapping[day]}</title></circle>')
                if not mobile or len(days) <= 16:
                    # Every point is readable as a static README image; interactive page adds tooltips.
                    offset = -9 if series_index == 0 else 16
                    parts.append(text(round(x, 2), round(y+offset, 2), mapping[day], 10, color, anchor='middle'))
        for index in sorted({0, len(days)//2, len(days)-1}):
            parts.append(text(positions[days[index]], 282, days[index][5:], 11, MUTED, anchor="middle"))
    else:
        parts.append(text(300, 190, "暂无已采集数据", 16, MUTED, anchor="middle"))
    if mobile:
        # Source SVG stays readable at phone width; no tiny desktop graphic scaled down.
        parts += [text(24, 299, note[:29], 12, MUTED), text(24, 318, note[29:], 12, MUTED),
                  text(24, 343, "采集：" + collected_at[:19].replace("T", " ") + " UTC", 11, MUTED)]
    else:
        parts += [text(24, 299, note, 11, MUTED), text(24, 318, "采集：" + collected_at, 10, MUTED)]
    return svg(title, width, height, parts)


def traffic_chart(data, kind, mobile=False):
    mapping = data["history"].get(kind, {})
    # Daily records use GitHub's UTC date; do not reinterpret them as Beijing days.
    if mapping:
        end = date.fromisoformat(max(mapping))
        start = max(date.fromisoformat(min(mapping)), end-timedelta(days=29))
        days = [(start+timedelta(days=i)).isoformat() for i in range((end-start).days+1)]
    else:
        days = []
    window = data["history"].get(kind+"_window", {})
    names = ("每日浏览量 PV", "每日独立访客 UV") if kind == "views" else ("每日克隆次数", "每日独立克隆者")
    series = [(names[0], {d: row["count"] for d, row in mapping.items()}, BLUE),
              (names[1], {d: row["uniques"] for d, row in mapping.items()}, TEAL)]
    end_label = max(mapping) if mapping else "暂无数据"
    stale = " · 本次无权限，保留历史" if kind in data["traffic_unavailable"] else ""
    return chart("每日访客趋势" if kind == "views" else "每日克隆趋势",
                 f"UTC 日界 · 截至 {end_label}{stale}", days, series,
                 "缺失日期不补零；每日独立人数不可直接相加。", window.get("fetched_at", data["collected_at"]).replace("T", " "), mobile)


def stars_chart(data, mobile=False):
    dates = sorted(data["current_stargazer_dates"])
    if dates:
        start, end = date.fromisoformat(dates[0]), date.fromisoformat(max(dates[-1], data["collected_at"][:10]))
        days = [(start+timedelta(days=i)).isoformat() for i in range((end-start).days+1)]
        mapping = {day: sum(d <= day for d in dates) for day in days}
    else:
        days, mapping = [], {}
    return chart("Star 时间分布", f'当前 {data["stars"]} 个 Star · GitHub stargazers API', days,
                 [("当前仍保留的 Star 累计", mapping, BLUE)],
                 "由现存 Star 的时间重建，不含已取消 Star；不是完整净增长历史。", timestamp_label(data), mobile)


def overview_mobile(data):
    books = data['books']
    parts = [text(22, 34, '项目内容概览', 21, weight=650), text(22, 58, '当前正式包 · 含说明卡及查阅卡', 13, MUTED)]
    totals = [('学科', len({b['subject'] for b in books})), ('完整卡包', len(books)),
              ('卡片合计', sum(b['cards'] for b in books)), ('政治＋408＋数学试题', sum(b['questions'] for b in books))]
    for i, (label, value) in enumerate(totals):
        x, y = 22+(i%2)*184, 95+(i//2)*82
        parts += [text(x, y, label, 14, MUTED), text(x, y+34, f'{value:,}', 28, BLUE, 650)]
    labels = {'math-exams': '考研数学历年真题', 'cs408-exams': '考研408历年真题', 'politics-exams': '考研政治历年真题', 'redbook-2027.10.06': '2027 红宝书', 'redbook-2026.10.06': '2026 红宝书', 'v3.0.1': '2027 刘晓艳'}
    for i, book in enumerate(books):
        y = 272+i*62
        parts += ['<a href="https://github.com/CHNragdoll/anki-pipeline/releases/tag/'+escape(book['tag'], quote=True)+'">'+text(22, y, book["name"] if book["tag"] in ("math-exams", "redbook-2028") else labels.get(book["tag"], book["tag"]), 15, BLUE)+'</a>' , text(378, y, f'{book["cards"]:,} 张', 15, BLUE, anchor='end'),
                  text(22, y+19, f'{book["groups"] if book["groups"] is not None else "—"} 个有卡分组 · 当前包 {book["downloads"]:,} 次下载', 12, MUTED),
                  text(22, y+37, '全部版本 · Anki ' + count_label(book.get('release_apkg_downloads')) +
                       ' 次 · PDF ' + count_label(book.get('release_pdf_downloads')) + ' 次', 12, TEAL)]
    footer = 289 + len(books) * 62
    parts += [text(22, footer, '跨书、跨年份可能重复，不等于去重知识点数。', 12, MUTED),
              text(22, footer+22, '2028 红宝书含 2000—2027 年真题例句。', 12, MUTED),
              text(22, footer+47, '更新：'+timestamp_label(data), 11, MUTED)]
    return svg('项目内容概览（手机）', 400, footer+67, parts)


def combined_traffic(data, mobile=False):
    a, b = traffic_chart(data, 'views', mobile), traffic_chart(data, 'clones', mobile)
    width, height, bx, by = (400, 732, 0, 372) if mobile else (1216, 330, 616, 0)
    b = b.replace('<svg ', f'<svg x="{bx}" y="{by}" ', 1)
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="每日访客及克隆趋势"><title>每日访客及克隆趋势</title>{a}{b}</svg>\n'


def activity(data):
    languages = data["languages"]
    total = sum(languages.values()) or 1
    parts = [text(28, 35, "仓库活动与技术组成", 21, weight=650),
             text(28, 61, "项目级统计 · 不混入作者其他仓库的个人贡献", 13, MUTED)]
    items = [("Star", data["stars"]), ("Fork", data["forks"]),
             ("开放 Issue＋PR", data["open_issues_and_prs"]), ("近30天提交", data["commits_30_days"])]
    for i, (label, value) in enumerate(items):
        x = 28+i*225
        parts += [text(x, 100, label, 14, MUTED), text(x, 138, str(value), 28, BLUE, 650)]
    x = 28
    colors = [BLUE, TEAL, "#97651b", "#6634a3", "#75849b", "#bf5a40"]
    selected = sorted(languages.items(), key=lambda item: -item[1])[:5]
    rest = total-sum(value for _, value in selected)
    if rest:
        selected.append(("其他", rest))
    for i, (name, value) in enumerate(selected):
        w = value/total*884
        parts.append(f'<rect x="{x:.3f}" y="166" width="{w:.3f}" height="12" fill="{colors[i]}"/>')
        x += w
        parts.append(text(28+(i%3)*300, 210+(i//3)*27, f"{name}  {value/total:.1%}", 14, colors[i]))
    parts += [text(28, 280, "语言占比按 GitHub 识别的源代码字节，不是卡包内容占比。", 12, MUTED),
              text(28, 304, "更新："+timestamp_label(data), 12, MUTED)]
    return svg("仓库活动与技术组成", 940, 326, parts)


def activity_mobile(data):
    parts = [text(22, 34, '仓库活动与技术组成', 21, weight=650), text(22, 58, '仅当前仓库 · GitHub 官方数据', 13, MUTED)]
    items = [('Star', data['stars']), ('Fork', data['forks']),
             ('开放 Issue＋PR', data['open_issues_and_prs']), ('近30天提交', data['commits_30_days'])]
    for i, (label, value) in enumerate(items):
        x, y = 22+(i%2)*184, 94+(i//2)*75
        parts += [text(x, y, label, 14, MUTED), text(x, y+32, value, 26, BLUE, 650)]
    total = sum(data['languages'].values()) or 1
    selected = sorted(data['languages'].items(), key=lambda item: -item[1])[:5]
    for i, (name, value) in enumerate(selected):
        y = 252+i*28
        parts += [text(22, y, name, 15), text(378, y, f'{value/total:.1%}', 15, TEAL, anchor='end')]
    parts += [text(22, 408, '语言按源代码字节统计，不是卡包内容占比。', 12, MUTED),
              text(22, 432, '更新：'+timestamp_label(data), 11, MUTED)]
    return svg('仓库活动与技术组成（手机）', 400, 452, parts)


def maintenance_heatmap(data):
    if 'commit_days' not in data:
        return svg('仓库维护热力图', 940, 130, [text(24, 35, '仓库维护热力图', 21, weight=650), text(24, 77, '该快照尚无提交历史，请重新采集；不以零代替未知。', 14, MUTED)])
    end = date.fromisoformat(data['collected_at'][:10])
    first = end-timedelta(days=364)
    start = first-timedelta(days=(first.weekday()+1)%7)
    days = data.get('commit_days', {})
    parts = [text(24, 32, '仓库维护热力图', 21, weight=650),
             text(24, 56, '默认分支提交 · 提交者日期 / UTC · 不含其他仓库贡献', 13, MUTED)]
    previous_month = None
    colors = ['#edf2f8', '#c9dcf5', '#8db5e8', '#4c88d5', BLUE]
    for i in range((end-start).days+1):
        day = start+timedelta(days=i)
        x, y = 53+(i//7)*16, 92+(i%7)*17
        if day < first:
            continue
        value = days.get(day.isoformat(), 0)
        level = 0 if not value else min(4, 1+(value>2)+(value>5)+(value>12))
        if day.month != previous_month and day.day <= 7:
            parts.append(text(x, 81, f'{day.month}月', 11, MUTED))
            previous_month = day.month
        parts.append(f'<rect x="{x}" y="{y}" width="12" height="13" rx="2" fill="{colors[level]}"><title>{day}: {value} 次提交</title></rect>')
    parts += [text(22, 103, '日', 11, MUTED), text(22, 137, '二', 11, MUTED), text(22, 171, '四', 11, MUTED), text(22, 205, '六', 11, MUTED),
              text(24, 244, f'近一年 {sum(v for d,v in days.items() if first.isoformat() <= d <= end.isoformat()):,} 次提交 · {sum(v>0 for d,v in days.items() if first.isoformat() <= d <= end.isoformat())} 个活跃日', 14),
              text(24, 271, '点击首页的交互统计入口，可悬停或点按日期查看每日提交数。', 12, MUTED),
              text(24, 294, '更新：'+timestamp_label(data), 11, MUTED)]
    return svg('仓库维护热力图', 940, 316, parts)


def dashboard(data):
    template = Path(__file__).with_name('project_metrics_dashboard.html').read_text()
    # Prevent public metadata or future book titles from closing the inert JSON script.
    payload = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    return template.replace('__METRICS_JSON__', payload)


def activate_remote_links(readme_path: Path):
    """Run only during authorized publication, after data assets are publicly live."""
    content = readme_path.read_text()
    prefix = f'https://raw.githubusercontent.com/{REPO}/project-metrics/'
    paths = sorted(set(re.findall(r'assets/project-metrics/([\w.-]+\.(?:svg|json))', content)))
    for name in paths:
        with urlopen(prefix+name, timeout=20) as response:
            body = response.read()
        if name.endswith('.svg'):
            if not body.lstrip().startswith(b'<svg'):
                raise ValueError(f'Not a valid published SVG: {name}')
        elif json.loads(body).get('repository') != REPO:
            raise ValueError('Published snapshot repository mismatch')
    # No mutation until every asset passed. A 404 never creates broken README links.
    if paths:
        readme_path.write_text(content.replace('assets/project-metrics/', prefix))
    return len(paths)


def badge(label, value, color=BLUE):
    left = max(56, len(label)*7+18)
    right = max(42, len(str(value))*8+18)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{left+right}" height="22" viewBox="0 0 {left+right} 22" role="img" aria-label="{escape(label)}: {escape(str(value))}">'
            f'<title>{escape(label)}: {escape(str(value))}</title><rect width="{left+right}" height="22" rx="4" fill="{color}"/>'
            f'<path fill="#47566c" d="M4 0h{left-4}v22H4q-4 0-4-4V4q0-4 4-4"/>'
            f'<g font-family="Verdana,sans-serif" font-size="11" fill="white" text-anchor="middle"><text x="{left/2}" y="15">{escape(label)}</text>'
            f'<text x="{left+right/2}" y="15">{escape(str(value))}</text></g></svg>\n')


def render(data, out: Path):
    archive = data["history"].get("downloads", {})
    linked_slots = readme_slots((ROOT / "README.md").read_text())
    aliases = offline_slot_assets(archive, linked_slots, data.get("current_assets", ()), data["collected_at"])
    data = dict(data, download_slots=build_download_slots(archive, data["collected_at"],
                                                         linked_slots.values(), aliases),
                download_slot_releases=DOWNLOAD_RELEASES)
    raw_history = data["history"]
    if archive:
        raw_samples = dict(archive.get("samples", {}))
        for stamp, row in raw_samples.items():
            if "reported" in row:
                raw_samples[stamp] = {key: value for key, value in row.items() if key != "reported"} | row["reported"]
        raw_history = dict(raw_history, downloads=dict(archive, samples=raw_samples))
        samples = cumulative_download_samples(raw_history["downloads"])
        data["history"] = dict(raw_history, downloads=dict(archive, samples=samples))
        latest = samples.get(data["collected_at"], {})
        if all(latest.get(key) is not None for key in ("total", "apkg", "releases")):
            data.update(downloads_all_releases=latest["total"],
                        apkg_downloads_all_releases=latest["apkg"],
                        release_totals=latest["releases"])
            data["books"] = [book | latest["releases"].get(book["tag"], {})
                             for book in data["books"]]
    out.mkdir(parents=True, exist_ok=True)
    for name, content in {"overview.svg": overview(data), "visitors.svg": traffic_chart(data, "views"),
                          "clones.svg": traffic_chart(data, "clones"), "stars.svg": stars_chart(data),
                          "overview-mobile.svg": overview_mobile(data), "stars-mobile.svg": stars_chart(data, True),
                          "traffic.svg": combined_traffic(data), "traffic-mobile.svg": combined_traffic(data, True),
                          "activity.svg": activity(data), "activity-mobile.svg": activity_mobile(data),
                          "maintenance.svg": maintenance_heatmap(data),
                          "downloads.svg": badge("Downloads", count_label(data.get("downloads_all_releases"))),
                          "apkg-downloads.svg": badge("APKG downloads", f'{data["apkg_downloads_all_releases"]:,}')}.items():
        (out/name).write_text(content)
    current_assets = data.get("current_assets", [])
    release_totals = data.get("release_totals", {book["tag"]: book for book in data["books"]})
    for tag in dict.fromkeys([*release_totals, *(asset["tag"] for asset in current_assets)]):
        totals = release_totals.get(tag, {})
        current = [asset for asset in current_assets if asset["tag"] == tag and asset.get("published", True)]
        current_total = sum(asset["downloads"] for asset in current) if current else None
        for suffix, label, value in (
            ("downloads", "Downloads", totals.get("release_downloads")),
            ("apkg-downloads", "Anki", totals.get("release_apkg_downloads")),
            ("pdf-downloads", "PDF", totals.get("release_pdf_downloads")),
            ("current-downloads", "current Downloads", current_total),
        ):
            (out / f"{tag}-{suffix}.svg").write_text(badge(label, "/" if value is None else count_label(value)))
    slot_totals = {slot["id"]: slot["points"][-1]["total"]
                   for slot in data["download_slots"] if slot["points"]}
    for asset in current_assets:
        slug = Path(asset["name"]).stem
        if not re.fullmatch(r"[\w.-]+", slug):
            raise ValueError("Unsafe download badge filename")
        link = (asset["tag"], asset["name"])
        slot = linked_slots.get(link) or asset_slot(*link)
        total = slot_totals.get(slot)
        if total is None and asset.get("published", True):
            total = asset["downloads"]
        value = "/" if total is None else count_label(total)
        (out/(slug+"-downloads.svg")).write_text(badge("Downloads", value))
    write_json(out/"snapshot.json", data)
    write_json(out/"history.json", raw_history)
    (out/'index.html').write_text(dashboard(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"assets/project-metrics")
    parser.add_argument("--history", type=Path)
    parser.add_argument("--star-archive", type=Path, help="Write the roster to a private staging path for encryption")
    parser.add_argument("--previous-star-roster", type=Path, help="Last successful complete roster")
    parser.add_argument("--snapshot", type=Path, help="Render an existing snapshot without network calls")
    parser.add_argument("--activate-remote-links", action='store_true', help='Verify public data-branch assets, then switch README links; only for authorized publication')
    args = parser.parse_args()
    if args.activate_remote_links:
        print(json.dumps({'verified_links': activate_remote_links(ROOT/'README.md')}))
        return
    if args.snapshot:
        data = json.loads(args.snapshot.read_text())
    else:
        history_path = args.history or args.output/"history.json"
        previous = json.loads(history_path.read_text()) if history_path.exists() else {}
        roster_path = args.previous_star_roster
        previous_roster = json.loads(roster_path.read_text()) if roster_path and roster_path.exists() else None
        data, _ = collect((ROOT/"README.md").read_text(), previous,
                          star_archive=args.star_archive, previous_roster=previous_roster)
    render(data, args.output)
    print(json.dumps({"output": str(args.output), "collected_at": data["collected_at"],
                      "books": len(data["books"]), "traffic_unavailable": data["traffic_unavailable"]}))


if __name__ == "__main__":
    main()
