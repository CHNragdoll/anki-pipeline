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
from time import monotonic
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
TAP_ROUTES = {
    "zip": ("catalog/annual2027/", ".resource-row.zip-row", ".zip-icon"),
    "pdf": ("catalog/math/", ".resource-row:has(.book-cover)", ".book-cover"),
    "anki": ("catalog/anki/", ".resource-row.deck-row", ".deck-icon"),
}
TRACE = r'''(config) => {
  const row=document.querySelector(config.selector);
  const art=row.querySelector(config.artwork);
  const read=el=>getComputedStyle(el);
  const matrix=el=>{const transform=read(el).transform;return Array.from(new DOMMatrix(transform==='none'?undefined:transform).toFloat64Array(),v=>Math.round(v*10000)/10000)};
  const state=()=> {
    const out={mark:row.hasAttribute('data-touch-motion')||art.hasAttribute('data-touch-motion'), connected:row.isConnected, scroll:scrollY, viewer:!!document.querySelector('dialog.viewer[open]')};
    if(config.kind==='zip'){
      out.y=row.querySelector('.pull').transform.baseVal.getItem(0).matrix.f;
      out.rails=[...row.querySelectorAll('.rail,.opening,.teeth path')].map(el=>el.getAttribute('d')).join('|');
      out.handle=row.querySelector('.handle').getAttribute('transform');
    }else if(config.kind==='pdf'){
      const img=art.matches('img')?art:art.querySelector('img');
      out.matrix=matrix(img);out.shadow=read(img).boxShadow;
      const shadow=img.getAnimations().find(animation=>animation.transitionProperty==='box-shadow');
      out.shadowGoal=shadow?.effect?.getKeyframes().at(-1)?.boxShadow||'';
    }else {
      out.back=matrix(row.querySelector('.deck-back'));
      out.mid=matrix(row.querySelector('.deck-mid'));
      out.top=matrix(row.querySelector('.deck-top'));
      out.star=matrix(row.querySelector('.deck-star'));
      out.glint=matrix(row.querySelector('.glint'));
      out.deck=matrix(row.querySelector('.deck-icon svg'));
    }
    return out;
  }
  const trace={baseline:state(), frames:[], click:0, elapsed:0, clicks:0};
  window.__resourceMotion=trace;
  sessionStorage.removeItem('test.resource.motion');
  let started=0;
  function snapshot(now){
    if(!started)return;
    trace.elapsed=now-started;
    trace.frames.push({t:trace.elapsed,...state()});
    if(trace.elapsed<1600)requestAnimationFrame(snapshot);
  }
  document.addEventListener('click',e=>{
    if(!row.contains(e.target))return;
    trace.clicks++;
    if(started)return;
    trace.click=e.detail;
    started=performance.now();snapshot(started);
  },true);
  addEventListener('pagehide',()=>{
    if(started){
      trace.elapsed=performance.now()-started;
      trace.frames.push({t:trace.elapsed,...state()});
    }
    sessionStorage.setItem('test.resource.motion',JSON.stringify(trace));
  },{once:true});
}'''


def distinct_intermediate(frames, key, start, goal):
    return {round(f[key], 2) for f in frames if start+.35 < f[key] < goal-.35}


def matrix_near(a, b, tol=.035):
    return all(abs(x-y)<tol for x,y in zip(a,b))


def scale(matrix):
    return (matrix[0]**2 + matrix[1]**2) ** .5



class LocalHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError):
            # Ordinary navigation may abort lazy image responses.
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
        self.mock_asset = None
        self.mock_requests = []


    def check(self, label, condition, observed=""):
        self.count += 1
        print(("PASS" if condition else "FAIL"), label, observed, flush=True)
        if not condition:
            self.failed.append(label)

    def route(self, route):
        if self.mock_asset == route.request.url:
            # Exactly one real browser navigation can be tested without requesting the real asset.
            self.mock_requests.append((route.request.method, monotonic()))
            return route.fulfill(status=204)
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
    def page(self, width, *, mobile=False, reduced=False, hybrid=False):
        context = self.browser.new_context(
            viewport={"width": width, "height": 844}, is_mobile=mobile, has_touch=mobile or hybrid,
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
        computed = "e=>{const s=getComputedStyle(e); return [s.transform,s.filter,s.outlineStyle,s.outlineWidth,s.outlineColor,s.borderColor]}"
        initial = visual.evaluate(computed)
        finger(cdp, "touchStart", x, y)
        marker = page.locator("[data-touch-pressed]")
        now = visual.evaluate(computed)
        self.check(label + " immediate non-geometric press", marker.count() == 1
                   and now[0] == initial[0] and now[1:] != initial[1:], f"{initial} → {now}")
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
                   and visual.evaluate(computed)[1:] == initial[1:]
                   and not page.locator("[data-touch-motion]").count())

    def cover(self, page, keyboard=False):
        self.visit(page, PDF_DETAIL)
        cover = page.locator(".book-cover")
        original = cover.evaluate("a=>a.href")
        if keyboard:
            cover.focus()
            page.keyboard.press("Enter")
        else:
            cover.click()
        expect(page).to_have_url(original)
        self.check(f"{'keyboard' if keyboard else 'desktop mouse'} PDF cover still opens original image",
                   page.url == original and page.locator("img").count() == 1)

    def assert_trajectory(self, trace, kind, label, reduced=False, restore=False):
        frames = trace["frames"]
        baseline = trace["baseline"]
        self.check(label + " exactly one genuine click", trace["clicks"] == 1 and trace["click"] >= 1)
        if reduced:
            same = (all(abs(fr["y"] - baseline["y"]) < .01 for fr in frames) if kind == "zip"
                    else all(fr["matrix"] == baseline["matrix"] for fr in frames) if kind == "pdf"
                    else all(fr[k] == baseline[k] for fr in frames
                             for k in ("top", "mid", "back", "star", "glint", "deck")))
            self.check(label + " reduced-motion has no decorative trajectory", same)
            self.check(label + " reduced-motion has no animation marker", not any(f["mark"] for f in frames))
            return
        self.check(label + " confirmed tap plays actual artwork", any(f["mark"] for f in frames))
        if kind == "zip":
            ys=[f["y"] for f in frames]
            self.check(label + " starts fully closed", abs(baseline["y"] - 8) < .01)
            self.check(label + " complete zipper travel with intermediate frames",
                       max(ys) >= 30.5 and len(distinct_intermediate(frames, "y",8,31)) >= 3,
                       f"{min(ys):.2f} → {max(ys):.2f} ({len(ys)} frames)")
            self.check(label + " moving handle and rail/tooth geometry",
                       len(set(f["rails"] for f in frames)) >= 4 and len(set(f["handle"] for f in frames)) >= 4)
            if restore:
                self.check(label + " zipper returns fully closed", abs(ys[-1]-8) < .05
                           and frames[-1]["rails"] == baseline["rails"])
        elif kind == "pdf":
            goal=next((f for f in frames
                       if abs(f["matrix"][0]-.9848) < .02 and abs(f["matrix"][1]) < .01
                       and abs(f["matrix"][2]-.17365)<.025 and abs(f["matrix"][13]+3)<.25), None)
            self.check(label + " reaches desktop 3D rotateY(-10deg) / translateY(-3px)",
                       goal is not None, goal["matrix"] if goal else "")
            # Computed CSS pixels are fractional between raf ticks; compare against
            # the original desktop shadow with a small frame-sampling tolerance.
            shadows = [[float(v) for v in re.findall(r"(-?\d+(?:\.\d+)?)px", f["shadow"])]
                       for f in frames]
            self.check(label + " 3D transition (not instant) and desktop raised shadow",
                       len({tuple(f["matrix"]) for f in frames}) >= 4
                       and any("4px 7px 15px" in f["shadowGoal"] or "4px 7px 15px" in f["shadow"] for f in frames)
                       and any(len(v)>=3 and v[0]>=3.5 and v[1]>=6.3 and v[2]>=13.7 for v in shadows),
                       "max blur "+str(max((v[2] for v in shadows if len(v)>=3),default=0)))
            if restore:
                self.check(label + " PDF cover returns to initial transform",
                           matrix_near(frames[-1]["matrix"], baseline["matrix"]))
        else:
            self.check(label + " all three card layers fan open in distinct frames",
                       all(len({tuple(f[k]) for f in frames}) >= 4 for k in ("back","mid","top"))
                       and any(abs(f["top"][12]-3)<.35 and abs(f["top"][13]+5)<.35 for f in frames))
            self.check(label + " star completes real flip, with clipped-scale midframe and recovery",
                       min(scale(f["star"]) for f in frames) <= .23
                       and any(scale(f["star"])>1.025 for f in frames)
                       and abs(scale(frames[-1]["star"]) - scale(baseline["star"])) < .05,
                       "min star X scale " + str(round(min(scale(f["star"]) for f in frames),3)))
            glints=[scale(f["glint"]) for f in frames]
            self.check(label + " full star glint pulse (not just flash)",
                       max(glints) >= .9 and len({round(v,2) for v in glints if .08<v<.85}) >= 3
                       and glints[-1] < .1,
                       "peak glint " + str(round(max(glints),3)))
            if restore:
                self.check(label + " cards restack and star resets",
                           all(matrix_near(frames[-1][k], baseline[k]) for k in
                               ("back","mid","top","star","glint","deck")))

    def stay_after_tap(self, page, cdp, kind, label, path, selector, art, reduced=False, visit=True):
        if visit:
            self.visit(page,path)
        row=page.locator(selector).first
        control=row.locator(art).first
        x,y=point(control)
        counts=row.locator("[data-download-count]").all_text_contents()
        original=control.evaluate("el=>el.closest('a')?.href || ''")
        source=page.url
        history=page.evaluate("history.length")
        nav=[]
        page.on("framenavigated", lambda frame: nav.append(frame.url) if frame==page.main_frame else None)
        page.wait_for_timeout(380)
        page.evaluate(TRACE,{"kind":kind,"selector":selector,"artwork":art})
        finger(cdp,"touchStart",x,y)
        page.wait_for_timeout(50)
        self.check(label+" touch down leaves URL and counters unchanged",
                   page.url==source and row.locator("[data-download-count]").all_text_contents()==counts
                   and page.locator("[data-touch-motion]").count()==0)
        finger(cdp,"touchEnd")
        # Give the longest Anki full animation (890+380ms) time to complete.
        # Check actual navigation events as well as current URL; reopening the
        # old page must not hide an inadvertent detail/image navigation.
        page.wait_for_timeout(1680)
        stayed = page.url == source and not nav and page.evaluate("history.length")==history
        trace=page.evaluate("window.__resourceMotion") if stayed else None
        self.check(label+" artwork did not navigate or open an image viewer",
                   stayed and not page.locator("dialog.viewer").count(), nav)
        if not trace or not trace["frames"]:
            self.check(label+" complete local trajectory available",False)
            return
        self.assert_trajectory(trace,kind,label,reduced=reduced,restore=True)
        self.check(label+" all markers and counters restored at same original route",
                   page.locator("[data-touch-motion],[data-touch-pressed]").count()==0
                   and row.locator("[data-download-count]").all_text_contents()==counts
                   and control.evaluate("el=>el.closest('a')?.href || ''")==original
                   and not any(f["viewer"] for f in trace["frames"]))

    def motion_tap(self,page,cdp,kind,label,reduced=False,featured=False):
        path,selector,art=("",".features a.deck-row",".deck-icon") if featured else TAP_ROUTES[kind]
        self.stay_after_tap(page,cdp,kind,label,path,selector,art,reduced)

    def featured_pdf(self,page,cdp,reduced=False,path="",index=1,visit=True,explicit=True):
        if visit:
            self.visit(page,path)
        selector=f".features a:nth-child({index})"
        row=page.locator(selector)
        art=row.locator("img")
        source=page.url
        destination=row.evaluate("a=>a.href")
        x,y=point(art)
        page.wait_for_timeout(350)
        page.evaluate(TRACE,{"kind":"pdf","selector":selector,"artwork":"img"})
        finger(cdp,"touchStart",x,y); page.wait_for_timeout(50); finger(cdp,"touchEnd")
        page.wait_for_timeout(1680)
        trace=page.evaluate("window.__resourceMotion")
        self.check("featured PDF stayed on current page with original destination",
                   page.url==source and row.evaluate("a=>a.href")==destination
                   and not page.locator("dialog.viewer").count())
        if not trace or not trace["frames"]:
            self.check("featured PDF complete trajectory present",False)
            return
        frames=trace["frames"]
        self.check("featured PDF exact one real click",trace["clicks"]==1)
        if reduced:
            self.check("featured PDF no reduced-motion decoration",
                       all(f["matrix"]==trace["baseline"]["matrix"] and not f["mark"] for f in frames))
        else:
            self.check("featured PDF lifts and rotates by original desktop trajectory",
                       any(f["mark"] and abs(f["matrix"][13]+7)<.45 and abs(f["matrix"][1]-.08716)<.015 for f in frames)
                       and len({tuple(f["matrix"]) for f in frames})>=4,
                       f"minimum actual Y = {min(f['matrix'][13] for f in frames):.2f}")
            self.check("featured PDF returns to original 9-degree cover",
                       matrix_near(frames[-1]["matrix"],trace["baseline"]["matrix"]))
        self.check("featured tap leaves no sticky animation or preview",
                   page.locator("[data-touch-motion],[data-touch-pressed],dialog.viewer").count()==0)
        if explicit:
            self.explicit_link(page,row.locator("i"),destination,"featured explicit download/study text",cdp)

    def sequential_art(self,page,cdp,label):
        # Neither reload nor use Back between taps. An anchor may still own
        # focus from the previous touch. A new artwork tap must not be
        # swallowed by that anchor's focusout/blur.
        self.visit(page,"")
        for i in (1,2,3):
            self.featured_pdf(page,cdp,index=i,visit=False,explicit=False)
        path="catalog/all/"
        self.visit(page,path)
        choices=(
            ("pdf",".resource-row:has(.book-cover)",".book-cover"),
            ("zip",".resource-row.zip-row",".zip-icon"),
            ("anki",".resource-row.deck-row",".deck-icon"),
        )
        for kind,selector,art in choices:
            self.stay_after_tap(page,cdp,kind,label+" same-page "+kind,path,selector,art,visit=False)

    def detail_motion(self,page,cdp,kind,label,reduced=False):
        if kind=="pdf":
            path,selector,art=PDF_DETAIL,"#results > div:has(.book-cover)",".book-cover"
        elif kind=="zip":
            path,selector,art=ROUTES["zip"][0],".zip-row",".zip-icon"
        else:
            path,selector,art=ROUTES["anki"][0],".deck-row",".deck-icon"
        if reduced and kind!="pdf":
            self.visit(page,path)
            self.check(label+" reduced-motion decorative button is disabled",page.locator(selector).first.locator(art).is_disabled())
            return
        self.stay_after_tap(page,cdp,kind,label,path,selector,art,reduced)

    def package_member(self,page,cdp,label,reduced=False):
        path=ROUTES["zip"][0]
        selector=".members a"
        self.stay_after_tap(page,cdp,"pdf",label,path,selector,"img",reduced)
        member=page.locator(selector).first
        self.explicit_link(page,member.locator(".preview-action"),member.evaluate("a=>a.href"),label+" explicit preview text",cdp)

    def explicit_link(self,page,target,destination,label,cdp):
        x,y=point(target)
        page.wait_for_timeout(200)
        source=page.url;nav=[];requests=[]
        page.on("framenavigated",lambda frame:nav.append(frame.url) if frame==page.main_frame else None)
        page.on("request",lambda request: requests.append(request.url) if request.url==destination and request.is_navigation_request() else None)
        page.evaluate("""() => {
          sessionStorage.removeItem('test.explicit.link');
          document.addEventListener('click', event=>{
            const at=performance.timeOrigin+performance.now();
            queueMicrotask(()=>sessionStorage.setItem('test.explicit.link',
              JSON.stringify({at,prevented:event.defaultPrevented})));
          },{capture:true,once:true});
        }""")
        finger(cdp,"touchStart",x,y);finger(cdp,"touchEnd")
        expect(page).to_have_url(destination)
        metric=page.evaluate("()=>{const m=JSON.parse(sessionStorage.getItem('test.explicit.link'));return m?{...m,elapsed:performance.timeOrigin-m.at}:null}")
        # Compare the browser's actual navigationStart to the captured click,
        # not automation latency or lazy content loading.
        self.check(label+" immediately opens original URL once",
                   metric and not metric["prevented"] and -10<=metric["elapsed"]<150
                   and len(requests)==1 and nav==[destination],metric)
        page.go_back(wait_until="domcontentloaded")
        self.check(label+" single Back preserves source history",page.url==source)

    def catalog_titles(self,page,cdp,label):
        for kind,(path,selector,art) in TAP_ROUTES.items():
            self.visit(page,path)
            link=page.locator(selector).first.locator(".resource-link")
            self.explicit_link(page,link,link.evaluate("a=>a.href"),label+" explicit "+kind+" title",cdp)

    def interrupt_pending(self,page,cdp,label,mode):
        path,selector,art=TAP_ROUTES["zip"]
        self.visit(page,path)
        row=page.locator(selector).first
        icon=row.locator(art)
        x,y=point(icon)
        page.wait_for_timeout(450)
        before=page.url
        finger(cdp,"touchStart",x,y);finger(cdp,"touchEnd")
        expect(row).to_have_attribute("data-touch-motion","")
        page.wait_for_timeout(45)
        if mode=="repeat":
            finger(cdp,"touchStart",x,y);finger(cdp,"touchEnd")
            page.wait_for_timeout(280)
            self.check(label+" repeat tap plays artwork again without navigation",
                       page.url==before and row.locator(".pull").evaluate("el=>el.transform.baseVal.getItem(0).matrix.f")>12)
        elif mode=="scroll":
            finger(cdp,"touchStart",x,y)
            for j in range(1,7):
                finger(cdp,"touchMove",x,y-j*19);page.wait_for_timeout(20)
            finger(cdp,"touchEnd")
        else:
            finger(cdp,"touchStart",x,y)
            cdp.send("Input.dispatchTouchEvent",{"type":"touchCancel","touchPoints":[]})
        page.wait_for_timeout(1550)
        self.check(label+" "+mode+" leaves same page and full rest pose",page.url==before
                   and row.locator(".pull").evaluate("el=>el.transform.baseVal.getItem(0).matrix.f")==8
                   and page.locator("[data-touch-motion],[data-touch-pressed]").count()==0)

    def pinch(self,page,cdp,label):
        path,selector,art=TAP_ROUTES["anki"]
        self.visit(page,path)
        row=page.locator(selector).first
        x,y=point(row.locator(art))
        before=page.url
        page.wait_for_timeout(350)
        cdp.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":x,"y":y,"id":1}]})
        cdp.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":x,"y":y,"id":1},{"x":x+45,"y":y,"id":2}]})
        for j in range(1,5):
            cdp.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":x-j*5,"y":y,"id":1},{"x":x+45+j*5,"y":y,"id":2}]})
            page.wait_for_timeout(20)
        cdp.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
        page.wait_for_timeout(1000)
        self.check(label+" pinch never launches art or navigation", page.url==before
                   and page.locator("[data-touch-motion],[data-touch-pressed]").count()==0)

    def keyboard_art(self,page,kind):
        path,selector,_=ROUTES[kind]
        self.visit(page,path)
        button=page.locator(selector).first.locator("button."+("zip-icon" if kind=="zip" else "deck-icon"))
        self.check("desktop " + kind + " detail icon is accessible button", button.count()==1 and bool(button.get_attribute("aria-label")))
        if button.count()!=1:return
        button.focus()
        button.press("Enter")
        expect(button).to_have_attribute("data-touch-motion","")
        self.check("keyboard " + kind + " detail plays without navigation",page.url==self.origin+path)
        page.wait_for_timeout(1000)
        page.mouse.move(0,0)
        button.evaluate("el=>el.blur()")
        page.wait_for_timeout(450)
        self.check("keyboard " + kind + " released preview restores marker",button.get_attribute("data-touch-motion") is None)
        button.click()
        self.check("mouse " + kind + " detail remains usable without navigation",page.url==self.origin+path)

    def direct_download(self,page,cdp,label):
        self.visit(page,PDF_DETAIL)
        anchor=page.locator("#results a[data-download-slot]").first
        href=anchor.evaluate("a=>a.href")
        self.mock_asset=href
        self.mock_requests.clear()
        x,y=point(anchor)
        try:
            finger(cdp,"touchStart",x,y)
            started=monotonic()
            finger(cdp,"touchEnd")
            page.wait_for_timeout(1150)
            self.check(label+" exactly one original download GET without waiting for decoration",
                       len(self.mock_requests)==1 and self.mock_requests[0][0]=="GET"
                       and self.mock_requests[0][1]-started<.35,
                       [(m,round((t-started)*1000)) for m,t in self.mock_requests])
        finally:
            self.mock_asset=None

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
        # Listen before the gesture so browser automation latency does not
        # miss a legitimate 220ms animation that already completed.
        members.evaluate("""e=>{
            window.__viewAnimations=[];
            window.__viewKeyframes=[];
            e.addEventListener('animationstart',event=>{if(event.target===e)window.__viewAnimations.push(event.animationName)});
            const pane=e.parentElement;
            new MutationObserver(()=>{
                if(pane.dataset.viewMotion!=='on')return;
                const name=getComputedStyle(e).animationName;
                const frames=e.getAnimations().find(a=>a.animationName===name)?.effect?.getKeyframes();
                if(frames && !window.__viewKeyframes.some(x=>x.name===name))
                    window.__viewKeyframes.push({name,frames});
            }).observe(pane,{attributes:true,attributeFilter:['data-view-motion','data-mode']});
        }""")
        for mode in ("grid", "list"):
            select = package.locator(f".view-switch button[data-mode={mode}]")
            select.tap()
            expect(select).to_have_attribute("aria-pressed", "true")
            page.wait_for_timeout(350)
            self.check(label + " ZIP members " + mode + " uses desktop switch animation exactly once",
                       members.evaluate("(e,name)=>window.__viewKeyframes.some(x=>x.name===name&&x.frames.length>=2)&&window.__viewAnimations.filter(n=>n===name).length<=1","show-"+mode)
                       and members.locator("a").evaluate_all("as=>as.map(a=>a.href)") == original,
                       page.evaluate("window.__viewAnimations"))
            self.check(label + " ZIP layout does not replay after switch",
                       members.evaluate("e=>getComputedStyle(e).animationName") == "none")
        members.locator("a .preview-action").first.tap()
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

    def normal_art_links(self,page,keyboard=False):
        for kind,(path,selector,art) in TAP_ROUTES.items():
            self.visit(page,path)
            anchor=page.locator(selector).first.locator(art)
            target=anchor.evaluate("el=>el.closest('a').href")
            if keyboard:
                anchor.focus();page.keyboard.press("Enter")
            else:
                anchor.click()
            expect(page).to_have_url(target)
            self.check(f"{'keyboard' if keyboard else 'mouse'} {kind} artwork original anchor navigation preserved",page.url==target)

    def run(self):
        for width in (360,390,430):
            label=f"touch {width}px"
            with self.page(width,mobile=True) as (page,cdp):
                self.check(label+" coarse/non-hovering",page.evaluate("matchMedia('(pointer:coarse) and (hover:none)').matches"))
                for kind in ROUTES:
                    self.touch_art(page,cdp,kind,f"{label} {kind}")
                    self.actionable_touch(page,cdp,kind,f"{label} actionable {kind}")
                    self.motion_tap(page,cdp,kind,f"{label} confirmed {kind}")
                    self.detail_motion(page,cdp,kind,f"{label} detail {kind}")
                self.gallery(page,cdp,label);self.zip_members(page,label);self.trial(page,label)
                self.catalog_titles(page,cdp,label)
                self.package_member(page,cdp,label+" ZIP child PDF")
                if width==390:
                    self.direct_download(page,cdp,label)
                    self.motion_tap(page,cdp,"anki",label+" homepage featured Anki",featured=True)
                    for path in ("","catalog/featured/"):
                        for i in (1,2,3):self.featured_pdf(page,cdp,path=path,index=i)
                    self.sequential_art(page,cdp,label)
                    self.pinch(page,cdp,label)
                    for interruption in ("scroll","cancel","repeat"):
                        self.interrupt_pending(page,cdp,label+" ZIP",interruption)
        self.desktop(False);self.desktop(True)
        with self.page(1280) as (page,_):
            self.cover(page)
            self.cover(page,keyboard=True)
            self.keyboard_art(page,"zip");self.keyboard_art(page,"anki")
            self.normal_art_links(page);self.normal_art_links(page,keyboard=True)
        with self.page(1024,hybrid=True) as (page,cdp):
            for kind in ROUTES:self.motion_tap(page,cdp,kind,f"touchscreen desktop {kind}")
            self.cover(page)
            self.normal_art_links(page)
        with self.page(390,mobile=True,reduced=True) as (page,cdp):
            self.featured_pdf(page,cdp,reduced=True)
            self.motion_tap(page,cdp,"anki","reduced featured Anki",reduced=True,featured=True)
            for kind in ROUTES:
                self.touch_art(page,cdp,kind,f"touch 390px reduced-motion {kind}")
                self.actionable_touch(page,cdp,kind,f"touch 390px reduced-motion actionable {kind}")
                self.motion_tap(page,cdp,kind,f"touch reduced {kind}",reduced=True)
                self.detail_motion(page,cdp,kind,f"touch reduced detail {kind}",reduced=True)
            self.package_member(page,cdp,"reduced ZIP child PDF",reduced=True)
            self.catalog_titles(page,cdp,"reduced")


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
