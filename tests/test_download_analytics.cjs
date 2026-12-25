const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const script = fs.readFileSync(path.join(__dirname, "../scripts/exam_download_analytics.js"), "utf8");
const key = "anki-pipeline-analytics-v2";

function browser({ allowed = false, privacy = false, stored = null, gpc = false, dnt = false,
  inaccessibleStorage = false, source = false, origin = "https://kaoyan.dad.ac.cn", path = "/catalog/math/", ga = true } = {}) {
  const hooks = {};
  const tail = {};
  const controls = {};
  for (const suffix of ["enabled", "limited", "reject", "reject-top", "state", "notice"]) {
    const name = "download-analytics-" + suffix;
    controls[suffix] = {
      checked: false, disabled: false, hidden: false,
      addEventListener: (event, fn) => { hooks[name + "." + event] = fn; }
    };
  }
  let loaded = [];
  const window = {
    addEventListener: (event, fn) => { tail[event] = fn; },
  };
  const document = {
    currentScript: { dataset: {
      measurementId: ga ? "G-TEST" : "", sourceTracking: source ? "1" : "",
      limitedAnalytics: allowed ? "allowed" : "",
      analyticsPrivacyBlock: privacy ? "true" : ""
    }},
    referrer: "https://example.org/search?q=not-public",
    getElementById: name => controls[name.replace("download-analytics-", "")],
    createElement: name => ({ name }),
    head: { append: tag => loaded.push(tag) },
    addEventListener: (event, fn) => { hooks[event] = fn; }
  };
  const storage = new Map(stored === null ? [] : [[key, stored]]);
  const localStorage = {
    getItem: key => { if (inaccessibleStorage) throw Error("blocked"); return storage.get(key) ?? null; },
    setItem: (key, value) => { if (inaccessibleStorage) throw Error("blocked"); storage.set(key, value); }
  };
  const navigator = { globalPrivacyControl: gpc, doNotTrack: dnt ? "1" : null };
  const pings=[];
  const fetch=(url,options)=>{pings.push([url,options]);return Promise.resolve()};
  vm.runInNewContext(script, {fetch, document, window, localStorage, navigator, URL,
    location: { origin, pathname: path }});
  const events = () => Array.from(window.dataLayer || [], a => Array.from(a));
  const downloads = () => events().filter(a => a[0] === "event").map(a => a[1]);
  const click = (event = "click", options = {}) => hooks[event]({
    type: event, button: event === "auxclick" ? 1 : 0,
    target: { closest: () => ({dataset:{downloadSlot:"math1.questions"}, pathname:"/asset.pdf"}) },
    ...options
  });
  const setFull = checked => {
    controls.enabled.checked = checked;
    hooks["download-analytics-enabled.change"]();
  };
  const chooseLimited = () => hooks["download-analytics-limited.click"]();
  const reject = () => hooks["download-analytics-reject.click"]();
  const rejectTop = () => hooks["download-analytics-reject-top.click"]();
  const storageEvent = newValue => {
    if (newValue === null) storage.delete(key);
    else storage.set(key, newValue);
    tail.storage({key, newValue});
  };
  return {pings, window, controls, navigator, loaded, storage, events, downloads, click, setFull,
    chooseLimited, reject, rejectTop, storageEvent, pageShow: (persisted = false) => tail.pageshow({persisted})};
}
function adsDenied(consent) {
  assert.equal(consent.ad_storage, "denied");
  assert.equal(consent.ad_user_data, "denied");
  assert.equal(consent.ad_personalization, "denied");
}
test("unknown region/legacy Pages is fully off by default, no GA script or events", () => {
  const b = browser();
  b.click();
  assert.equal(b.loaded.length, 0);
  assert.equal(b.window["ga-disable-G-TEST"], true);
  assert.deepEqual(b.downloads(), []);
});
test("edge-approved visitor gets denied-consent limited events by default, never granted analytics or ads", () => {
  const b = browser({allowed:true});
  assert.equal(b.loaded.length, 1);
  assert.equal(b.window["ga-disable-G-TEST"], false);
  assert.equal(b.controls.enabled.checked, false);
  assert.equal(b.controls.notice.hidden, false);
  assert.deepEqual(b.downloads(), ["site_page_view"]);
  const calls = b.events();
  assert.equal(calls[0][0], "consent");
  assert.equal(calls[0][1], "default");
  assert.equal(calls[0][2].analytics_storage, "denied");
  adsDenied(calls[0][2]);
  const config = calls.find(x => x[0] === "config");
  assert.equal(config[2].page_location, "https://kaoyan.dad.ac.cn/catalog/math/");
  assert.equal(config[2].page_referrer, "https://example.org");
  assert.equal(config[2].send_page_view, false);
  assert.equal(config[2].allow_google_signals, false);
  assert.equal(config[2].allow_ad_personalization_signals, false);
  b.pageShow();
  b.click(); b.click("auxclick"); b.click("auxclick", {button:2});
  b.click("click",{defaultPrevented:true});
  assert.deepEqual(b.downloads(), ["site_page_view","site_download_page","release_download_click","release_download_click"]);
});
test("old no survives allowlist; old yes remains explicit full with consent defaults first", () => {
  const no = browser({allowed:true,stored:"no"});
  assert.equal(no.loaded.length, 0); assert.equal(no.window["ga-disable-G-TEST"], true);
  const yes = browser({stored:"yes"});
  assert.equal(yes.loaded.length, 1); assert.equal(yes.controls.enabled.checked,true);
  assert.equal(yes.events()[0][2].analytics_storage,"denied");
  assert.equal(yes.events()[1][0],"consent");
  assert.equal(yes.events()[1][2].analytics_storage,"granted");
  adsDenied(yes.events()[1][2]);
});
test("rejection, cross-tab refusal and bfcache stop all later download events", () => {
  const b = browser({allowed:true}); b.click();
  const before = b.downloads().length;
  b.rejectTop(); b.click(); b.pageShow(); b.click();
  assert.equal(b.storage.get(key), "no");
  assert.equal(b.window["ga-disable-G-TEST"], true);
  assert.equal(b.downloads().length, before);
  assert.equal(b.controls.notice.hidden,true);
  const c = browser({stored:"yes"});
  c.storageEvent("no"); c.click();
  assert.equal(c.window["ga-disable-G-TEST"],true);
  assert.deepEqual(c.downloads(),["site_page_view"]);
});
test("bfcache restoration never reuses stale geographic eligibility", () => {
  const b = browser({allowed:true});
  b.pageShow(true);
  assert.equal(b.window["ga-disable-G-TEST"],true);
  b.click(); assert.deepEqual(b.downloads(), ["site_page_view"]);
});
test("switch limited/full/off without duplicate page or conversion events", () => {
  const b = browser({allowed:true});
  b.click(); b.setFull(true); b.click();
  assert.equal(b.loaded.length, 1);
  let update = b.events().filter(a=>a[0]==="consent" && a[1]==="update");
  assert.equal(update[0][2].analytics_storage, "granted"); adsDenied(update[0][2]);
  b.setFull(false);
  assert.equal(b.window["ga-disable-G-TEST"],true);
  b.chooseLimited(); b.click();
  assert.equal(b.storage.get(key),"limited");
  assert.equal(b.loaded.length,1);
  assert.deepEqual(b.downloads(), ["site_page_view","site_download_page","release_download_click",
    "release_download_click","release_download_click"]);
  b.reject(); assert.equal(b.window["ga-disable-G-TEST"],true);
});
test("unknown region may explicitly choose limited measurement without consent to cookies", () => {
  const b = browser();
  b.chooseLimited();
  assert.equal(b.storage.get(key),"limited");
  assert.equal(b.events()[0][2].analytics_storage,"denied");
  assert.equal(b.controls.notice.hidden,true);
  b.click(); b.reject();
  const n = b.downloads().length;
  b.click(); assert.equal(b.downloads().length,n);
});
test("GPC, DNT, server privacy signal override previous permission; unreadable preferences fail closed", () => {
  for (const settings of [{gpc:true},{dnt:true},{privacy:true}]) {
    const b = browser({allowed:true,stored:"yes",...settings});
    b.setFull(true); b.chooseLimited(); b.click();
    assert.equal(b.controls.enabled.disabled,true);
    assert.equal(b.loaded.length,0);
  }
  const b = browser({allowed:true,inaccessibleStorage:true});
  assert.equal(b.loaded.length,0);
  const c = browser({allowed:true}); c.navigator.globalPrivacyControl=true; c.click();
  assert.equal(c.window["ga-disable-G-TEST"], true);
  assert.equal(c.downloads().length,1);
});

test("source telemetry is optional, trusted, origin-scoped, consent-aware, and never replaces the actual href", () => {
  const href="https://github.com/CHNragdoll/anki-pipeline/releases/download/math-exams/test.pdf";
  const a={href,dataset:{downloadSlot:"math1.questions"},pathname:new URL(href).pathname};
  const event={isTrusted:true,target:{closest:()=>a},preventDefault(){throw Error("intercepted navigation")}};
  for(const options of [{}, {origin:"https://chnragdoll.github.io",path:"/anki-pipeline/math/"}]) {
    const b=browser({source:true,stored:"yes",ga:false,...options});
    b.click("click",event); b.click("click",event);
    assert.equal(b.pings.length,1); assert.equal(a.href,href);
    assert.equal(new URL(b.pings[0][0]).searchParams.get("asset"),href);
    assert.equal(b.pings[0][1].credentials,"omit"); assert.equal(b.pings[0][1].keepalive,true);
    assert.equal(b.loaded.length,0); // Source-only configuration does not load Google.
  }
  for (const options of [{dnt:true},{gpc:true},{source:false},{stored:"no"},{stored:null},
    {origin:"https://chnragdoll.github.io",path:"/another-project/"}]) {
    const b=browser({source:true,stored:"yes",...options});b.click("click",event);assert.equal(b.pings.length,0);
  }
});
