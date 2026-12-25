const {test}=require("node:test");
const assert=require("node:assert/strict");
const {DatabaseSync}=require("node:sqlite");
const fs=require("node:fs");
const path=require("node:path");
const root=path.join(__dirname,"..");
const base="https://kaoyan.dad.ac.cn/api/download-source/";
const asset="https://github.com/CHNragdoll/anki-pipeline/releases/download/math-exams/test.pdf";
test("three entry points, separate owner report, native redirects, privacy exclusions and fail-open",async t=>{
  const {default:worker}=await import("../deploy/kaoyan/worker.mjs");
  const sql=new DatabaseSync(":memory:");
  t.after(()=>sql.close());
  sql.exec(fs.readFileSync(path.join(root,"deploy/kaoyan/download-sources.sql"),"utf8"));
  const db={prepare(text){const statement=sql.prepare(text);return {
    all:async()=>({results:statement.all()}),
    bind(...args){return {run:async()=>statement.run(...args),all:async()=>({results:statement.all(...args)})}}
  }}};
  const env={DOWNLOAD_SOURCES_DB:db,DOWNLOAD_ATTRIBUTION_ENABLED:"1",DOWNLOAD_SOURCE_REPORT_TOKEN:"local-only"};
  t.mock.method(globalThis,"fetch",async url=>{
    assert.equal(String(url),"https://chnragdoll.github.io/anki-pipeline/download-source-catalog.json");
    return Response.json({version:1,assets:["math-exams/test.pdf"]});
  });
  const pending=[], ctx={waitUntil:p=>pending.push(p)};
  const probe=(route,init,config=env)=>worker.fetch(new Request(base+route,init),config,ctx);
  const link="readme?asset="+asset, click="click?asset="+encodeURIComponent(asset);
  for(const origin of ["https://kaoyan.dad.ac.cn","https://chnragdoll.github.io"]){
    const r=await probe(click,{method:"POST",headers:{Origin:origin}});
    assert.equal(r.status,204); assert.equal(r.headers.get("Access-Control-Allow-Origin"),origin);
  }
  for(const [init,why] of [[{method:"HEAD"},"head"],[{headers:{Purpose:"prefetch"}},"preview"],
    [{headers:{"User-Agent":"Googlebot"}},"bot"],[{headers:{"Sec-GPC":"1"}},"gpc"],
    [{headers:{DNT:"1"}},"dnt"],[{},"plain GET"]]){
    const r=await probe(link,init);assert.equal(r.status,302,why);assert.equal(r.headers.get("Location"),asset);
    assert.match(r.headers.get("Cache-Control"),/no-store/);
  }
  assert.equal((await probe(link,{},{})).headers.get("Location"),asset);
  assert.equal((await probe("readme?asset=https://example.org/sample.pdf")).status,400);
  assert.equal((await probe("readme?asset="+encodeURIComponent(asset+"?mirror=1"))).status,400);
  assert.equal((await probe(click,{method:"POST",headers:{Origin:"https://example.org"}})).status,403);
  assert.equal((await probe("readme?asset="+asset.replace("test.pdf","unknown.pdf"))).status,302);
  assert.equal((await probe("report")).status,401);
  assert.equal((await probe("health",{method:"HEAD"})).headers.get("X-Download-Source-Version"),"1");
  await Promise.all(pending);
  const report=await (await probe("report",{headers:{Authorization:"Bearer local-only"}})).json();
  assert.equal(report.zone,"Asia/Shanghai");
  assert.deepEqual(Object.fromEntries(report.rows.map(r=>[r.source,r.requests])),{website:1,legacy:1,readme:1});
  assert.ok(report.rows.every(r=>r.asset==="test.pdf"&&r.release==="math-exams"&&r.day===report.end));
  const broken={...env,DOWNLOAD_SOURCES_DB:{prepare(){throw Error("storage offline")}}};
  assert.equal((await probe(link,{},broken)).headers.get("Location"),asset);
  await Promise.all(pending);
  assert.equal((await probe("report",{headers:{Authorization:"Bearer local-only"}},broken)).status,503);
});
