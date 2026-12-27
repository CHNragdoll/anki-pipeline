"""Build the public engagement allowlist from the current library download slots.

Nested ZIP members inherit their parent's interaction ID. No filesystem,
database, remote or credential access occurs here.
"""
import re
from urllib.parse import unquote, urlsplit

_SLOT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}")
_BAD_FILE = re.compile(r"[/\\\x00-\x1f\x7f]")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_PREFIX = "/CHNragdoll/anki-pipeline/releases/download/"


def _checksum_map(text):
    rows = {}
    if not text:
        return rows
    for url, digest in re.findall(
            r"^\| \[[^\]]+\]\((https://github\.com/CHNragdoll/anki-pipeline/releases/download/[^)]+)\) \| \d+ \| `([0-9a-f]{64})` \|\s*$",
            text, re.MULTILINE):
        path = urlsplit(url).path
        tag_file = tuple(unquote(part) for part in path[len(_PREFIX):].split("/"))
        if len(tag_file) != 2 or any(not part or _BAD_FILE.search(part) for part in tag_file):
            continue
        if tag_file in rows and rows[tag_file] != digest:
            raise ValueError("Conflicting published checksums")
        rows[tag_file] = digest
    return rows


def build(items, files, checksum_text=None):
    checksums = _checksum_map(checksum_text)
    slots = {}
    for item in items:
        slot = item["id"]
        url = urlsplit(item["url"])
        label = item["label"]
        if (item.get("parent") or not _SLOT.fullmatch(slot) or slot in slots
                or not isinstance(label, str) or not label.strip() or len(label) > 300
                or url.scheme != "https" or url.netloc != "github.com"
                or not url.path.startswith(_PREFIX) or url.query or url.fragment):
            raise ValueError(f"Invalid interaction slot: {slot}")
        tail = url.path[len(_PREFIX):].split("/")
        filename = unquote(tail[-1])
        if (len(tail) != 2 or not tail[0] or not filename.strip()
                or len(filename) > 240 or _BAD_FILE.search(filename)):
            raise ValueError(f"Invalid interaction version: {slot}")
        live = files.get(slot, {})
        if live.get("name") and live["name"] != filename:
            raise ValueError(f"Inconsistent interaction version: {slot}")
        row = {"label": label, "version": filename, "file": filename}
        digest = live.get("digest")
        date = live.get("date")
        asset_id = live.get("assetId")
        if isinstance(digest, str) and _DIGEST.fullmatch(digest):
            row["digest"] = digest
            row["digestSource"] = "release-metadata"
        elif (fallback := checksums.get((unquote(tail[0]), filename))):
            # The committed checksum documents this exact release path, not a
            # fresh remote verification. Preserve its source for version badges.
            row["digest"] = fallback
            row["digestSource"] = "published-checksum"
        if isinstance(date, str) and _DATE.fullmatch(date):
            row["date"] = date
        if type(asset_id) is int and 0 < asset_id <= 2**53-1:
            row["assetId"] = asset_id
        slots[slot] = row
    if not slots or len(slots) > 1000:
        raise ValueError("Invalid size of interaction catalog")
    return {"version": 1, "slots": slots}
