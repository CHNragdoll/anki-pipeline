const { test } = require("node:test");
const assert = require("node:assert/strict");
const load = import("../deploy/kaoyan/worker.mjs");
function req(country, region, headers={}, pathname="/catalog/math/") {
  const request = new Request("https://kaoyan.dad.ac.cn"+pathname,{headers});
  if (country) request.cf = {country, regionCode:region};
  return request;
}
test("geographic activation requires reviewed and known region; never EEA, UK, CH, CN", async() => {
  const {limitedAnalyticsAllowed: allows} = await load;
  assert.equal(allows(req("JP"),""),false);
  assert.equal(allows(req("JP")," jp "),true);
  assert.equal(allows(req(undefined),"JP"),false);
  assert.equal(allows(req("XX"),"XX"),false);
  for(const country of ["DE","GB","CH","CN","NO","FR"])
    assert.equal(allows(req(country),country),false);
  assert.equal(allows(req("US","CA"),"US"),false);
  assert.equal(allows(req("US","CA"),"US-CA"),true);
  assert.equal(allows(req("US"),"US-CA"),false);
  assert.equal(allows(req("US","CA",{"Sec-GPC":"1"}),"US-CA"),false);
  assert.equal(allows(req("JP",undefined,{"DNT":"1"}),"JP"),false);
});
test("worker response varies by request, never shared-caches eligibility, leaves non-HTML intact", async(t) => {
  const {default: worker} = await load;
  const oldFetch = global.fetch, oldRewriter = global.HTMLRewriter;
  const validators = [];
  const source = '<html><script src="./download-analytics.js?v=3" data-measurement-id="G-TEST"></script></html>';
  global.fetch = async(url, options) => {
    validators.push(options.headers.get("If-None-Match"));
    if (url.pathname.endsWith(".png"))
      return new Response("static",{headers:{"Content-Type":"image/png","ETag":"still-valid","Cache-Control":"public"}});
    return new Response(source,{headers:{"Content-Type":"text/html; charset=utf-8","ETag":"shared",
      "Last-Modified":"yesterday","Cache-Control":"public, max-age=60"}});
  };
  // Mock the HTMLRewriter interface; assert the actual mutation handler's decisions.
  global.HTMLRewriter = class {
    on(selector, handler) { assert.equal(selector,"script[data-measurement-id]"); this.handler=handler; return this; }
    transform(response) {
      const attributes = new Map([["src","./download-analytics.js?v=3"],["data-measurement-id","G-TEST"]]);
      this.handler.element({getAttribute:n=>attributes.get(n),setAttribute:(n,v)=>attributes.set(n,v),
        removeAttribute:n=>attributes.delete(n)});
      return new Response("<script "+[...attributes].map(([n,v])=>n+'="'+v+'"').join(" ")+"></script>",{
        status:response.status,headers:response.headers});
    }
  };
  t.after(()=>{global.fetch=oldFetch;global.HTMLRewriter=oldRewriter});
  const env={GA4_LIMITED_REGIONS:"JP"};
  let res = await worker.fetch(req("JP",undefined,{"If-None-Match":"shared"}), env);
  assert.match(await res.text(),/data-limited-analytics="allowed"/);
  assert.equal(res.headers.get("Cache-Control"),"private, no-store");
  assert.equal(res.headers.get("ETag"),null); assert.equal(validators.at(-1),null);
  res = await worker.fetch(req("DE",undefined,{"If-None-Match":"shared"}), env);
  assert.doesNotMatch(await res.text(),/data-limited-analytics/);
  assert.equal(res.headers.get("Cache-Control"),"private, no-store");
  res = await worker.fetch(req("JP",undefined,{"Sec-GPC":"1"}),env);
  let html=await res.text();
  assert.match(html,/data-analytics-privacy-block="true"/);
  assert.doesNotMatch(html,/data-limited-analytics/);
  res = await worker.fetch(req("JP",undefined,{"If-None-Match":"still-valid"},"/library/icon.png"),env);
  assert.equal(await res.text(),"static");
  assert.equal(res.headers.get("ETag"),"still-valid");
  assert.equal(validators.at(-1),"still-valid");
  res = await worker.fetch(req("JP"),{GA4_LIMITED_REGIONS:""});
  assert.equal(await res.text(), source);
  assert.equal(res.headers.get("Cache-Control"),"public, max-age=60");
});
