"""Opt-in README rollout; the default checkout keeps every original Release href."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import re
import urllib.error
import urllib.request
from pathlib import Path

SITE = "https://kaoyan.dad.ac.cn"
API = SITE + "/api/download-source/"
PREFIX = API + "readme?asset="
RELEASE = "https://github.com/CHNragdoll/anki-pipeline/releases/download/"
LINK = re.compile(re.escape(RELEASE) + r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}/[A-Za-z0-9][A-Za-z0-9._+\-]{0,200}\.(?:pdf|apkg|zip|txt)(?=[)\s\"<>]|$)", re.I)
NOTICE = ("\n下载按钮按 README 入口匿名计数（不是文件传输完成量）；"
          "[逐文件 GitHub 原始直链，不经统计](docs/DIRECT_DOWNLOADS.md)。\n")
MARKER = "## 考研资料\n"
def original(text):
    return text.replace(PREFIX+RELEASE, RELEASE).replace(NOTICE, "")
def assets(text):
    return sorted(set(LINK.findall(original(text))))
def instrument(text):
    direct = original(text)
    if MARKER not in direct or not assets(direct):
        raise ValueError("README download section not found")
    return LINK.sub(lambda m: PREFIX+m[0], direct).replace(MARKER, MARKER+NOTICE, 1)
def manifest(text, live=()):
    urls=set(assets(text)) | {x for x in live if LINK.fullmatch(x)}
    return {"version":1, "assets":sorted(x[len(RELEASE):] for x in urls)}
def fallback(text):
    return "# GitHub Release 原始直链\n\n直接下载，不经来源统计。\n\n" + "".join(
        f"- [{url[len(RELEASE):]}]({url})\n" for url in assets(text))
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        return None
def verify_live(urls):
    # HEAD never counts, never follow a redirect and never fetch the release payload.
    # Identify this maintenance probe honestly; generic Python user agents can
    # be rejected by the gateway. Every request is explicitly opted out.
    headers={"User-Agent":"Anki-Pipeline-Verification/1.0","DNT":"1"}
    def probe(url):
        return urllib.request.build_opener(NoRedirect).open(
            urllib.request.Request(url,method="HEAD",headers=headers),timeout=15)
    with probe(API+"health") as r:
        if r.status!=200 or r.headers.get("X-Download-Source-Version")!="1":
            raise ValueError("attribution backend not ready")
    def verify(url):
        try:
            with probe(PREFIX+url):
                pass
        except urllib.error.HTTPError as e:
            try:
                if e.code==302 and e.headers.get("Location")==url:
                    return
            finally:
                e.close()
        raise ValueError("gateway does not preserve: "+url)
    # Small bounded fanout; verify all distinct destinations before writing.
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(verify, urls))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["preview","activate","rollback"])
    parser.add_argument("--readme",type=Path,default=Path("README.md"))
    args=parser.parse_args()
    text=args.readme.read_text()
    if args.mode=="preview":
        print(instrument(text),end="")
        return
    if args.mode=="activate":
        verify_live(assets(text))
        (args.readme.parent/"docs"/"DIRECT_DOWNLOADS.md").write_text(fallback(text))
        args.readme.write_text(instrument(text))
    else:
        args.readme.write_text(original(text))
if __name__=="__main__":
    main()
