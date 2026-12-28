#!/usr/bin/env python3
"""Offline regression for generated resource pages, run separately from the unit suite.

Install Playwright and its Chromium, then:
  python tests/mobile_resource_motion_browser.py --site /path/to/staged/pages
An existing Chromium can be selected with --chromium /path/to/chromium.
No external or write requests are allowed, and no release file is downloaded.
Touch input is sent to the browser, not dispatched as synthetic DOM events.
"""
import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import sys
from threading import Thread
from urllib.parse import urlsplit

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sys.exit("This optional browser test requires Playwright and Chromium.")


ROUTES = {
    "zip": ("resources/annual2027.core/", ".zip-row", ".pull"),
    "pdf": ("catalog/math/", ".resource-row:has(.book-cover)", ".book-cover img"),
    "anki": ("resources/math1.anki/", ".deck-row", ".deck-top"),
}
PDF_DETAIL = "resources/math1.questions/"


class LocalHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@contextmanager
def serve(folder):
    handler = partial(LocalHandler, directory=str(folder))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield "http://127.0.0.1:%d/" % server.server_port
        finally:
            server.shutdown()
            thread.join()


class Suite:
    def __init__(self, origin, browser):
        self.origin, self.browser = origin, browser
        self.failed = []
        self.count = 0
        self.blocked = set()

    def check(self, label, condition, observed=""):
        self.count += 1
        print(("PASS" if condition else "FAIL"), label, observed, flush=True)
        if not condition:
            self.failed.append(label)

    def route(self, route):
        url = urlsplit(route.request.url)
        if (not route.request.url.startswith(self.origin)
                or route.request.method not in {"GET", "HEAD"}
                or url.path.startswith(("/api/", "/dl/", "/go/"))
                or url.path.lower().endswith((".pdf", ".zip", ".apkg"))):
            self.blocked.add((route.request.method, url.hostname, url.path))
            route.abort()
        else:
            route.continue_()

    @contextmanager
    def page(self, width, *, mobile=False, reduced=False):
        context = self.browser.new_context(
            viewport={"width": width, "height": 844}, is_mobile=mobile, has_touch=mobile,
            device_scale_factor=2 if mobile else 1, accept_downloads=False,
            service_workers="block", reduced_motion="reduce" if reduced else "no-preference",
        )
        context.route("**/*", self.route)
        try:
            page = context.new_page()
            page.set_default_timeout(10000)
            yield page, context.new_cdp_session(page)
        finally:
            context.close()

    def visit(self, page, path):
        response = page.goto(self.origin + path, wait_until="domcontentloaded")
        assert response and response.ok, path

    def fits(self, page, label):
        self.check(label + " no horizontal overflow", page.evaluate(
            "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"
        ))

    def touch_art(self, page, cdp, kind, label):
        path, selector, artwork = ROUTES[kind]
        self.visit(page, path)
        row = page.locator(selector).first
        target = row.locator(artwork).first
        x, y = point(target)
        page.wait_for_timeout(450)
        state = (lambda: row.evaluate(
            """(r,kind) => {
                if(kind === 'zip') return r.querySelector('.pull').transform.baseVal.getItem(0).matrix.f;
                if(kind === 'pdf') return getComputedStyle(r.querySelector('.book-cover img')).transform;
                return [...r.querySelectorAll('.deck-back,.deck-mid,.deck-top,.deck-star,.glint')]
                    .map(el=>getComputedStyle(el).transform).join('|');
            }""", kind
        ))
        initial, top = state(), page.evaluate("scrollY")
        counts = count_labels(row)
        finger(cdp, "touchStart", x, y)
        page.wait_for_timeout(90)
        early = state()
        page.wait_for_timeout(230)
        held = state()
        # An actual swipe, starting from the same held artwork. This intentionally never clicks it.
        for i in range(1, 6):
            finger(cdp, "touchMove", x, y - i * 19)
            page.wait_for_timeout(30)
        finger(cdp, "touchEnd")
        page.wait_for_timeout(550)
        final = state()
        expected = 8 if kind == "zip" else "none" if kind == "pdf" else initial
        self.check(label + " art static on hold + after scroll",
                   all(v == expected for v in (initial, early, held, final)),
                   f"{initial} → {early} → {held} → {final}" if kind != "anki" else "")
        self.check(label + " scroll not swallowed", page.evaluate("scrollY") > top + 10)
        self.check(label + " no navigation or counter change",
                   page.url == self.origin + path and count_labels(row) == counts)
        self.fits(page, label)

    def actionable_touch(self, page, cdp, kind, label):
        # The catalog uses stretched links. Hit the visual itself, not a CSS pseudo-state.
        path, control, art = {
            "pdf": (PDF_DETAIL, ".book-cover", "img"),
            "zip": ("catalog/annual2027/", ".zip-row .zip-icon", "svg"),
            "anki": (ROUTES["anki"][0], ".trial button", None),
        }[kind]
        self.visit(page, path)
        el = page.locator(control).first
        visual = el.locator(art) if art else el
        x, y = point(el)
        unchanged = page.url
        initial = visual.evaluate("e=>[getComputedStyle(e).transform,getComputedStyle(e).filter]")
        finger(cdp, "touchStart", x, y)
        marker = page.locator("[data-touch-pressed]")
        now = visual.evaluate("e=>[getComputedStyle(e).transform,getComputedStyle(e).filter]")
        self.check(label + " immediate non-geometric press", marker.count() == 1
                   and now[0] == initial[0] and now[1] != initial[1], f"{initial} → {now}")
        self.check(label + " down does not activate", page.url == unchanged
                   and not page.locator("dialog.viewer[open]").count())
        # The mark must clear as soon as drag intent is visible, not only on release.
        for i in (1, 2, 3):
            finger(cdp, "touchMove", x, y - i * 17)
        self.check(label + " move cancels press before lift", marker.count() == 0)
        finger(cdp, "touchEnd")
        page.wait_for_timeout(500)
        self.check(label + " feedback never latches or opens a link after swipe",
                   not marker.count() and page.url == unchanged
                   and not page.locator("dialog.viewer[open]").count()
                   and visual.evaluate("e=>getComputedStyle(e).filter") == initial[1])

    def cover(self, page, mobile):
        self.visit(page, PDF_DETAIL)
        cover = page.locator(".book-cover")
        original = cover.evaluate("a=>a.href")
        if not mobile:
            cover.click()
            expect(page).to_have_url(original)
            self.check("desktop PDF cover still opens original image",
                       page.url == original and page.locator("img").count() == 1)
            return
        cover.tap()
        viewer = page.locator("dialog.viewer[open]")
        shown = viewer.count() == 1
        self.check("touch cover opens in viewer, not standalone image", shown)
        if shown:
            expect(viewer.locator(".paging span")).to_contain_text("封面")
            self.check("touch cover is original image", viewer.locator(".canvas img").evaluate("img=>img.src") == original)
            viewer.get_by_role("button", name="下一页").tap()
            expect(viewer.locator(".paging span")).to_contain_text("原页")
            viewer.get_by_role("button", name="关闭预览").tap()
            expect(viewer).to_have_count(0)

    def gallery(self, page, cdp, label):
        self.visit(page, PDF_DETAIL)
        first = page.locator(".leaves a").first
        first.tap()
        viewer = page.locator("dialog.viewer[open]")
        expect(viewer.locator(".paging span")).to_contain_text("1 /")
        self.check(label + " preview has rendered page image", viewer.locator(".canvas img").evaluate(
            "async img => { await img.decode(); return img.naturalWidth > 0; }"))
        size = viewer.locator("button").evaluate_all(
            "(bs) => bs.map(b=>[b.offsetWidth,b.offsetHeight])"
        )
        self.check(label + " all preview tap targets >=44px",
                   all(min(rect) >= 44 for rect in size), size)
        box = viewer.locator(".canvas").bounding_box()
        start_x, y = box["x"] + box["width"] * .76, box["y"] + box["height"] * .5
        finger(cdp, "touchStart", start_x, y)
        for i in range(1, 7):
            finger(cdp, "touchMove", start_x - i * 22, y)
            page.wait_for_timeout(24)
        finger(cdp, "touchEnd")
        expect(viewer.locator(".paging span")).to_contain_text("2 /")
        # Chromium suppresses taps during native kinetic scroll after a swipe.
        page.wait_for_timeout(400)
        viewer.get_by_role("button", name="放大", exact=True).tap()
        reset = viewer.get_by_role("button", name="恢复大小")
        expect(reset).to_have_text("150%")
        reset.tap()
        expect(reset).to_have_text("100%")
        viewer.get_by_role("button", name="关闭预览").tap()
        expect(viewer).to_have_count(0)
        self.check(label + " preview swipe 1→2 / zoom 150% / reset / close", True)
        self.fits(page, label)

    def zip_members(self, page, label):
        self.visit(page, ROUTES["zip"][0])
        package = page.locator("section.package").first
        members = package.locator(".members")
        original = members.locator("a").evaluate_all("as=>as.map(a=>a.href)")
        assert len(original) > 1
        for mode in ("grid", "list"):
            select = package.locator(f".view-switch button[data-mode={mode}]")
            select.tap()
            expect(select).to_have_attribute("aria-pressed", "true")
            # Inspect the CSS name (not a timeout): even short animations must not be enabled.
            self.check(label + " ZIP members " + mode + " switches without re-entry motion",
                       members.evaluate("e=>getComputedStyle(e).animationName") == "none"
                       and members.locator("a").evaluate_all("as=>as.map(a=>a.href)") == original)
        members.locator("a").first.tap()
        expect(page).to_have_url(original[0])
        expect(page.locator(".book-cover")).to_be_visible()
        self.check(label + " ZIP member opens local detail not a release download",
                   page.url == original[0] and page.locator(".book-cover").count() == 1)

    def trial(self, page, label):
        self.visit(page, ROUTES["anki"][0])
        trial = page.locator(".trial")
        before = count_labels(page.locator(".deck-row").first)
        trial.get_by_role("button", name="显示答案", exact=True).tap()
        expect(trial.locator("iframe")).to_have_count(1)
        expect(trial.get_by_role("button", name="返回正面")).to_be_enabled()
        expect(trial.locator("iframe")).to_have_attribute("src", re.compile(r"/back\.html"))
        trial.get_by_role("button", name="返回正面").tap()
        expect(trial.get_by_role("button", name="显示答案")).to_be_enabled()
        expect(trial.locator("iframe")).to_have_attribute("src", re.compile(r"/front\.html"))
        self.check(label + " Anki rendered back then front / no counter change",
                   count_labels(page.locator(".deck-row").first) == before)
        self.fits(page, label)

    def desktop(self, reduced):
        with self.page(1280, reduced=reduced) as (page, _):
            for kind, (path, selector, artwork) in ROUTES.items():
                self.visit(page, path)
                target = page.locator(selector).first.locator(artwork).first
                point(target)
                page.mouse.move(0, 0)
                page.wait_for_timeout(550)
                style = lambda: target.evaluate(
                    "el => el.matches('.pull') ? el.transform.baseVal.getItem(0).matrix.f : getComputedStyle(el).transform")
                start = style()
                x, y = point(target)
                page.mouse.move(x, y)
                page.wait_for_timeout(650)
                hovered = style()
                page.mouse.move(0, 0)
                page.wait_for_timeout(550)
                end = style()
                self.check(f"desktop {kind} reduced={reduced}: hover and leave",
                           (hovered == start if reduced else hovered != start) and end == start,
                           f"{start} → {hovered} → {end}")

    def run(self):
        for width in (360, 390, 430):
            label = f"touch {width}px"
            with self.page(width, mobile=True) as (page, cdp):
                self.check(label + " coarse/non-hovering", page.evaluate(
                    "matchMedia('(pointer:coarse) and (hover:none)').matches"))
                for kind in ROUTES:
                    self.touch_art(page, cdp, kind, f"{label} {kind}")
                self.gallery(page, cdp, label)
                self.zip_members(page, label)
                self.trial(page, label)
                for kind in ROUTES:
                    self.actionable_touch(page, cdp, kind, f"{label} actionable {kind}")
                self.cover(page, True)
        self.desktop(False)
        self.desktop(True)
        with self.page(1280) as (page, _):
            self.cover(page, False)
        with self.page(390, mobile=True, reduced=True) as (page, cdp):
            for kind in ROUTES:
                self.touch_art(page, cdp, kind, f"touch 390px reduced-motion {kind}")
                self.actionable_touch(page, cdp, kind, f"touch 390px reduced-motion actionable {kind}")


def count_labels(row):
    labels = row.locator("[data-download-count]").all_text_contents()
    assert labels, "test page unexpectedly has no download counter"
    return labels


def point(target):
    target.evaluate("el=>el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})")
    box = target.bounding_box()
    assert box, "missing artwork or interactive control"
    return (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def finger(cdp, event, x=None, y=None):
    cdp.send("Input.dispatchTouchEvent", {"type": event, "touchPoints":
             [] if event == "touchEnd" else [{"x": x, "y": y}]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True, type=Path, help="already-generated local site root")
    parser.add_argument("--chromium", help="optional Chromium executable")
    args = parser.parse_args()
    if not (args.site / PDF_DETAIL / "index.html").is_file():
        parser.error("--site must be a staged site directory with generated resource pages")
    with serve(args.site) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium,
                                     args=["--no-sandbox", "--disable-dev-shm-usage"])
        try:
            suite = Suite(origin, browser)
            suite.run()
            unintended = sorted((method, host or "", path) for method, host, path in suite.blocked
                                if method not in {"GET", "HEAD"}
                                or path.lower().endswith((".pdf", ".zip", ".apkg"))
                                or "/releases/download/" in path
                                or "/api/download-source/" in path)
            suite.check("No preview or gesture attempted a mutation or download", not unintended, unintended)
            print(f"{suite.count - len(suite.failed)}/{suite.count} checks passed; all non-local requests blocked.")
            return bool(suite.failed)
        finally:
            browser.close()


if __name__ == "__main__":
    sys.exit(main())
