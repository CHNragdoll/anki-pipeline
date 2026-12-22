"""Build static samples from verified public PDFs. Requires PyMuPDF and Pillow."""
import hashlib
import json
import random
import re
import sys
import zipfile
from pathlib import Path

import fitz
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "assets/library-samples"


def checksums():
    text = (ROOT / "docs/EXAM_DOWNLOAD_CHECKSUMS.md").read_text()
    return dict(re.findall(r'\[([^\]]+\.pdf)\]\(.*?\| \d+ \| `(\w+)`', text))


def generate(name, data, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(name)
    doc = fitz.open(stream=data, filetype="pdf")
    folder = OUTPUT / digest[:16]
    folder.mkdir(parents=True, exist_ok=True)
    toc = doc.get_toc()
    annual = [page for level, title, page in toc
              if level == 1 and re.search(r'(19|20)\d{2}\s*年', title) and "大纲" not in title and page > 0]
    start = min(annual, default=min(2,len(doc)))
    if "study-notes" in name:
        start = next(p for _, t, p in toc if t == "马克思主义基本原理")
    if name.startswith("2027年") or "answer-sheet" in name or "syllabus" in name or "errata" in name:
        start = 1
    candidates = list(range(start, len(doc)+1))
    random.Random(digest).shuffle(candidates)
    pages = []
    for number in candidates:
        page = doc[number-1]
        text = re.sub(r'\s+', '', page.get_text())
        if '考生注意事项' in text or '考生须知' in text or '绝密★启用前' in text:
            continue
        if not text and not page.get_images() and not page.get_contents():
            continue
        pages.append(number)
        if len(pages) == 16:
            break
    for number in sorted(set(pages+[1])):
        page = doc[number-1]
        pix = page.get_pixmap(matrix=fitz.Matrix(1200 / page.rect.width, 1200 / page.rect.width))
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if number in pages:
            image.save(folder / f"{number}.webp", quality=82, method=2)
        if number == 1:
            image.thumbnail((420, 580))
            image.save(folder / "cover.webp", quality=86)
    if not pages:
        raise ValueError(name)
    sample = dict(digest=digest, total=len(doc), pages=sorted(pages))
    years = re.search(r'((?:19|20)\d\d)\s*[—–~−-]\s*((?:19|20)\d\d)', doc[0].get_text())
    if years and annual:
        sample["years"] = "—".join(years.groups())
    return sample


def build_archives(paths, expected=None):
    text = (ROOT / "docs/EXAM_DOWNLOAD_CHECKSUMS.md").read_text()
    expected = expected or dict(re.findall(r'\[([^\]]+\.zip)\]\(.*?\| \d+ \| `(\w+)`', text))
    archives = {}
    for path in paths:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if expected.get(path.name) != digest:
            raise ValueError(path.name)
        members = []
        with zipfile.ZipFile(path) as archive:
            for entry in archive.infolist():
                if not entry.filename.lower().endswith(".pdf"):
                    continue
                data = archive.read(entry)
                label = Path(entry.filename).stem
                sample = generate(label, data, hashlib.sha256(data).hexdigest())
                members.append(dict(label=label, **sample))
        archives[path.name] = dict(digest=digest, members=members)
    (OUTPUT / "archives.json").write_text(json.dumps(archives, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "--archives":
        build_archives([Path(name) for name in sys.argv[2:]])
        sys.exit(0)
    samples = {name: generate(name, (Path(sys.argv[1])/name).read_bytes(), digest)
               for name, digest in checksums().items()}
    (OUTPUT / "index.json").write_text(json.dumps(samples, indent=2))
