"""Build the public deck outline from names and direct card counts, never note bodies."""
from html import escape
import json
import hashlib
import re
from urllib.parse import unquote, urlsplit


def read_outlines(source):
    if not source.is_file():
        return {}
    doc = json.loads(source.read_text(encoding="utf-8"))
    if doc.get("schema") != 1 or not isinstance(doc.get("assets"), dict):
        raise ValueError("Unsupported deck outline manifest")
    return doc["assets"]


def digest(value):
    if not isinstance(value, str):
        return ""
    value = value.removeprefix("sha256:").lower()
    return value if re.fullmatch(r"[a-f0-9]{64}", value) else ""


def read_previews(source, released, media):
    """Only these checked sample faces may represent a not-yet-released revision."""
    doc = json.loads(source.read_text(encoding="utf-8"))
    if doc.get("schema") != 1 or not isinstance(doc.get("slots"), dict):
        raise ValueError("Unsupported deck preview manifest")
    known = {digest(entry["sha256"]) for entry in released.values()}
    for slot, entry in doc["slots"].items():
        if not re.fullmatch(r"[a-z0-9]+\.anki", slot):
            raise ValueError("Invalid preview slot")
        if (set(entry) != {"release_sha256", "sha256", "decks", "faces"} or
                digest(entry["release_sha256"]) not in known or
                not digest(entry["sha256"]) or entry["sha256"] == entry["release_sha256"]):
            raise ValueError("Invalid preview revision")
        tree(entry["decks"])
        if set(entry["faces"]) != {"front.html", "back.html"}:
            raise ValueError("Missing preview faces")
        folder = media / slot.removesuffix(".anki")
        for name, expected in entry["faces"].items():
            path = folder / name
            if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Preview face checksum mismatch: {slot}/{name}")
    return doc["slots"]


def select_outline(item, outlines, previews=None):
    """Return (outline, candidate sample, pending), only for a known attachment SHA.

    Match by resource slot and digest, not the filename alone, for a future
    candidate that is released under a different filename.
    """
    live = digest(item.get("file", {}).get("digest"))
    if not live:
        return None, None, False
    candidate = (previews or {}).get(item.get("id"))
    if candidate and live in (candidate["release_sha256"], candidate["sha256"]):
        return candidate, candidate, live != candidate["sha256"]
    asset = unquote(urlsplit(item["url"]).path.rsplit("/", 1)[-1])
    meta = outlines.get(asset)
    if meta and live == digest(meta["sha256"]):
        return meta, None, False
    return None, None, False


def trial_revision(meta):
    # Immutable asset directory: package plus both adapted sample faces.
    return meta["sha256"][:16] + "-" + meta["faces"]["front.html"][:6] + meta["faces"]["back.html"][:6]


def order(text):
    return tuple((1, int(part)) if part.isdigit() else (0, part.casefold())
                 for part in re.split(r"(\d+)", text))


def tree(rows):
    root = {"children": {}, "own": 0}
    seen = set()
    for row in rows:
        path, count = row["path"], row["cards"]
        if not isinstance(path, str) or not all(path.split("::")) or path in seen:
            raise ValueError("Invalid or duplicate deck path")
        if type(count) is not int or count < 0:
            raise ValueError("Invalid direct card count")
        seen.add(path)
        node = root
        for part in path.split("::"):
            node = node["children"].setdefault(part, {"children": {}, "own": 0})
        node["own"] = count

    def total(node):
        node["total"] = node["own"] + sum(total(c) for c in node["children"].values())
        return node["total"]
    total(root)
    return root


CHEVRON = '<svg viewBox="0 0 16 16" class="dt-chevron" aria-hidden="true"><path d="m6 4 4 4-4 4"/></svg>'
ICON = ('<svg viewBox="0 0 24 24" class="dt-icon" aria-hidden="true">'
        '<path d="M4 5h6l2 2h8v12H4z"/><path d="M8 11h8m-8 4h5"/></svg>')
SEARCH = '<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5"/><path d="m13 13 4 4"/></svg>'


def render_directory(item, outlines, previews=None):
    meta, _, pending = select_outline(item, outlines, previews)
    rows = meta["decks"] if meta else None
    root = tree(rows or [])
    def render_level(node, path=()):
        output = []
        for label, child in sorted(node["children"].items(), key=lambda entry: order(entry[0])):
            parts = (*path, label)
            name = escape(label)
            key = escape("::".join(parts), quote=True)
            count = f'<span class="dt-count" aria-label="{child["total"]} 张卡片">{child["total"]:,}</span>'
            if child["children"]:
                opened = " open" if len(parts) == 1 and len(root["children"]) == 1 else ""
                row = (f'<details{opened}><summary class="dt-row">{CHEVRON}<span>{name}</span>{count}</summary>'
                       f'{render_level(child, parts)}</details>')
            else:
                row = f'<div class="dt-row"><i aria-hidden="true"></i><span>{name}</span>{count}</div>'
            output.append(f'<li data-deck-path="{key}" title="{key}">{row}</li>')
        return '<ul class="dt-list">' + "".join(output) + '</ul>'

    body = '<p class="dt-empty">当前附件尚未提供牌组目录。</p>'
    count = ''
    if rows:
        count = f'<span class="dt-total">{root["total"]:,} 张卡片</span>'
        search = (f'<label class="dt-search" hidden>{SEARCH}<input type="search" aria-label="搜索牌组" '
                  'autocomplete="off" placeholder="搜索单元或牌组" /></label>') if len(rows) > 8 else ''
        body = (search + '<div class="dt-scroll">' + render_level(root) + '</div>'
                '<p class="dt-empty dt-no-match" hidden role="status">没有匹配的牌组。</p>')
    badge = '<span class="dt-preview-label">新版预览 · 待发布</span>' if pending else ""
    note = ('<p class="dt-preview-note">目录与试学来自待发布新版；下载仍为当前公开版。</p>' if pending else "")
    return (f'<details class="deck-directory" id="deck-directory" open><summary class="dt-head">'
            f'<h2>{ICON}<span>牌组目录</span>{count}{CHEVRON}</h2>{badge}</summary><div class="dt-body">{note}{body}</div></details>')
