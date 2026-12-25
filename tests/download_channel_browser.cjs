// Local-only: serve rendered project pages under their real origins using intercepts.
// Requests, redirects, catalogs and Release files are fulfilled locally; no production clicks.
const assert=require("node:assert/strict"), fs=require("node:fs"), path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE_PATH||"playwright-core");
const site=path.resolve(process.argv[2]), gh="https://github.com/CHNragdoll/anki-pipeline/releases/download/";
const channels=[["https://kaoyan.dad.ac.cn/math/","website"],["https://chnragdoll.github.io/anki-pipeline/math/","legacy"]];
(async()=>{
 const browser=await chromium.launch({headless:true,args:["--host-resolver-rules=MAP * 127.0.0.1","--no-proxy-server","--disable-background-networking"],executablePath:process.env.CHROMIUM_PATH||undefined});
 try{
  const {downloadSourceRoute}=await import("../deploy/kaoyan/download-sources.mjs");
  for(const [url,channel] of channels) {
   const ctx=await browser.newContext({serviceWorkers:"block"});
   ctx.setDefaultTimeout(5000);let counts=0,google=0;
   await ctx.route("**/*",async r=>{
    const u=new URL(r.request().url());
    if(u.hostname==="kaoyan.dad.ac.cn" && u.pathname.startsWith("/api/download-source/")) {
     const req=new Request(u,{method:r.request().method(),headers:await r.request().allHeaders()});
     const out=await downloadSourceRoute(req,{},{}); // No D1 or external calls.
     assert.equal(out.status,302);assert.equal(u.pathname,"/api/download-source/"+channel);
     assert.equal(out.headers.get("Location"),u.searchParams.get("asset"));assert.equal(u.searchParams.get("page"),"/math/");counts++;
     // Do not follow a real Release Location in browser QA. The exact 302 was just verified.
     return r.fulfill({status:200,contentType:"text/html",body:"<p>Offline verified redirect</p>"});
    }
    if(u.href.startsWith(gh)) return r.fulfill({status:200,contentType:"text/plain",body:"local release fixture"});
    if(!["kaoyan.dad.ac.cn","chnragdoll.github.io"].includes(u.host)) {if(u.hostname.includes("google")) google++;return r.abort();}
    let file=path.join(site,u.pathname.replace(/^\/anki-pipeline\//,"/"));if(file.endsWith("/"))file+="index.html";
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return r.fulfill({status:404,body:""});
    return r.fulfill({path:file});
   });
   const page=await ctx.newPage();await page.goto(url);
   const a=page.locator('a[data-channel-original]').first(), d=await a.getAttribute("data-channel-original");
   assert.ok(d.startsWith(gh));assert.equal(new URL(await a.getAttribute("href")).pathname,"/api/download-source/"+channel);
   assert.equal(new URL(await a.getAttribute("href")).searchParams.get("page"),"/math/");
   assert.equal(await page.locator("#download-analytics-enabled").isChecked(),false);
   // Clicks, keyboard navigation, and dynamically created cards all use real native hrefs.
   const injected=await page.evaluate(d=>{let a=document.createElement("a");a.href=d;a.id="late-download";document.body.append(a);return true;},d);
   assert.ok(injected);await page.waitForFunction(()=>document.querySelector("#late-download").href.includes("/api/download-source/"));
   await page.locator("#download-source-allowed").uncheck();
   assert.equal(await page.locator("#late-download").getAttribute("href"),d);
   await page.reload();assert.equal(await page.locator("a[data-download-slot]").first().getAttribute("href"),d);
   await page.locator("#download-source-allowed").check();await a.focus();await page.keyboard.press("Enter");
   await page.waitForURL(u=>u.pathname==="/api/download-source/"+channel);assert.equal(counts,1);assert.equal(google,0);await ctx.close();
   console.log(channel+": rendered initially without GA4, opt-out and reloading restored direct href; keyboard generated exactly 1 gateway GET");
  }
  for(const [url,channel] of channels) {
   const ctx=await browser.newContext({javaScriptEnabled:false,serviceWorkers:"block"});
   await ctx.route("**/*",r=>r.request().resourceType()==="document"?r.fulfill({path:path.join(site,"math/index.html")}):r.abort());
   const p=await ctx.newPage();await p.goto(url);assert.ok((await p.locator("a[data-download-slot]").first().getAttribute("href")).startsWith(gh));await ctx.close();
   console.log(channel+": JS disabled retains true original link, never mislabeled");
  }
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
