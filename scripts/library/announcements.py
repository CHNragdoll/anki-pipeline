"""Validate the only hand-authored public announcement input and project the feed.

No owner report, token, arbitrary file path or private data enters this module.
The stored manual record overrides a specifically linked Discussion, including
when hidden; carousel identifiers are explicit, independent of feed order.
"""
from __future__ import annotations
from datetime import datetime, timezone
import json
import re
from urllib.parse import urlsplit

REPO = "https://github.com/CHNragdoll/anki-pipeline"
MAX_BYTES = 96 * 1024
ID = re.compile(r"[a-z][a-z0-9-]{0,63}\Z")
REF = re.compile(r"(?:site:[a-z][a-z0-9-]{0,63}|discussion:[1-9][0-9]{0,9})\Z")
DATE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z\Z")


def text(value, limit, required=False, multiline=False):
    return (isinstance(value, str) and not any(0xD800 <= ord(ch) <= 0xDFFF for ch in value) and len(value.encode("utf-8")) <= limit
            and (not required or any(not ch.isspace() and ch != "\ufeff" for ch in value))
            and all((ord(ch) >= 32 or multiline and ch == "\n")
                    and not 127 <= ord(ch) <= 159 and not 0xD800 <= ord(ch) <= 0xDFFF for ch in value))


def stamp(value):
    if not isinstance(value, str) or not DATE.fullmatch(value):
        raise ValueError("invalid announcement timestamp")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(timezone.utc)
    except ValueError as exc:
        raise ValueError("invalid announcement timestamp") from exc


def url(value):
    if not isinstance(value, str) or not text(value, 2048) or any(ch.isspace() or ch == "\ufeff" for ch in value) or "\\" in value:
        return False
    if not value:
        return True
    if value.startswith("/") and not value.startswith("//"):
        return True
    try:
        parts = urlsplit(value)
        return (re.match(r"https://(?:[A-Za-z0-9-]+[.])+[A-Za-z]{2,63}(?::443)?(?:[/?#]|$)", value) is not None and parts.scheme == "https" and bool(parts.hostname)
                and parts.username is None and parts.password is None and parts.port in (None, 443)
                and re.fullmatch(r"(?:[A-Za-z0-9-]+[.])+[A-Za-z]{2,63}", parts.hostname) is not None
                and not parts.hostname.lower().endswith((".local", ".internal", ".localhost"))
                and parts.hostname.lower().rstrip(".") != "stats.dad.ac.cn")
    except ValueError:
        return False


def number(n):
    return type(n) is int and 1 <= n <= 9999999999


def validate(data):
    if type(data) is not dict or set(data) != {"version", "manual", "carousel"} or type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("invalid announcement file")
    if len((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8", errors="surrogatepass")) > MAX_BYTES:
        raise ValueError("announcement file too large")
    rows, carousel = data["manual"], data["carousel"]
    if not isinstance(rows, list) or len(rows) > 100 or not isinstance(carousel, list) or not 0 <= len(carousel) <= 5:
        raise ValueError("expected 0–5 selected items and at most 100 site announcements")
    ids, links, visible = set(), set(), set()
    for row in rows:
        if type(row) is not dict or set(row) != {"id", "category", "title", "summary", "href", "created_at", "expires_at", "discussion", "hidden"}:
            raise ValueError("invalid announcement fields")
        k, discussion = row["id"], row["discussion"]
        if not isinstance(k, str) or not ID.fullmatch(k) or k in ids or type(row["hidden"]) is not bool:
            raise ValueError("invalid or duplicate announcement id")
        if not text(row["title"], 600, True) or not text(row["summary"], 6000, multiline=True) or not url(row["href"]):
            raise ValueError("invalid announcement text or link")
        if row["category"] not in ("公告", "资料更新", "维护通知"):
            raise ValueError("invalid announcement category")
        created = stamp(row["created_at"])
        if row["expires_at"] is not None and stamp(row["expires_at"]) <= created:
            raise ValueError("expiry must be after creation")
        if discussion is not None:
            if not number(discussion) or discussion in links:
                raise ValueError("duplicate or invalid Discussion number")
            links.add(discussion)
        ids.add(k)
        if not row["hidden"]:
            visible.add("site:" + k)
    chosen = set()
    for ref in carousel:
        if not isinstance(ref, str) or not REF.fullmatch(ref) or ref in chosen:
            raise ValueError("invalid or duplicate carousel reference")
        if ref.startswith("site:") and ref not in visible:
            raise ValueError("carousel site reference is absent or hidden")
        if ref.startswith("discussion:") and int(ref.split(":")[1]) in links:
            raise ValueError("linked Discussion uses the site announcement reference")
        chosen.add(ref)
    return data


def read_config(path):
    raw = path.read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError("announcement file too large")
    return validate(json.loads(raw))


def public_discussions(discussions):
    """Whitelisted fields from already-synchronized public Announcements only."""
    out = []
    seen = set()
    for row in discussions:
        if not isinstance(row, dict) or not number(row.get("number")) or row["number"] in seen or not text(row.get("title"), 1200, True):
            continue
        try:
            date = stamp(row.get("created_at"))
        except ValueError:
            # Old offline fixtures without created_at have no reliable publication date.
            continue
        seen.add(row["number"])
        out.append({"number": row["number"], "title": row["title"], "created_at": row["created_at"], "date": date.date().isoformat()})
    return sorted(out, key=lambda r: (stamp(r["created_at"]), r["number"]), reverse=True)


def project(config, discussions, synced):
    config = validate(config)
    github = public_discussions(discussions)
    linked = {r["discussion"] for r in config["manual"] if r["discussion"] is not None}
    feed = []
    for row in config["manual"]:
        if row["hidden"] or (row["expires_at"] is not None and stamp(row["expires_at"]) <= datetime.now(timezone.utc)):
            continue
        discussion = row["discussion"]
        feed.append({"key": "site:" + row["id"], "source": "site", "category": row["category"], "title": row["title"],
                     "summary": row["summary"], "href": row["href"] or (f"{REPO}/discussions/{discussion}" if discussion else ""),
                     "created_at": row["created_at"], "date": stamp(row["created_at"]).date().isoformat(),
                     "expires_at": row["expires_at"], "discussion": discussion})
    for row in github:
        if row["number"] in linked:
            continue
        feed.append({"key": f"discussion:{row['number']}", "source": "github", "category": "公告", "title": row["title"],
                     "summary": "", "href": f"{REPO}/discussions/{row['number']}", "created_at": row["created_at"],
                     "date": row["date"], "expires_at": None, "discussion": row["number"]})
    feed.sort(key=lambda r: (stamp(r["created_at"]), r["key"]), reverse=True)
    lookup = {r["key"]: r for r in feed}
    pins = [lookup[k] for k in config["carousel"] if k in lookup]
    # Never auto-fill with unselected news. One visible selection stays static;
    # two or more may rotate. Missing or expired pins are not replaced.
    return {"announcementVersion": 1, "announcements": feed, "carousel": pins,
            "carouselConfigured": bool(config["carousel"]), "discussionSyncAvailable": bool(synced), "discussions": github}
