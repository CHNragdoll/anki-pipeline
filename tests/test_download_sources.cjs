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
  const db={batch:async statements=>{sql.exec("BEGIN");try{for(const q of statements)q.run();sql.exec("COMMIT");}catch(e){sql.exec("ROLLBACK");throw e;}},prepare(text){const statement=sql.prepare(text);return {
    all:async()=>({results:statement.all()}),
    bind(...args){return {run:()=>statement.run(...args),all:async()=>({results:statement.all(...args)})}}
  }}};
  const env={DOWNLOAD_SOURCES_DB:db,DOWNLOAD_ATTRIBUTION_ENABLED:"1",DOWNLOAD_SOURCE_REPORT_TOKEN:"local-only"};
  t.mock.method(globalThis,"fetch",async url=>{
    assert.equal(String(url),"https://chnragdoll.github.io/anki-pipeline/download-source-catalog.json");
    return Response.json({version:1,assets:["math-exams/test.pdf"],pages:["/","/math/","/resources/math1.anki/"]});
  });
  const pending=[], ctx={waitUntil:p=>pending.push(p)};
  const probe=(route,init,config=env)=>worker.fetch(new Request(base+route,init),config,ctx);
  const link="readme?asset="+asset, click="click?asset="+encodeURIComponent(asset);
  for(const origin of ["https://kaoyan.dad.ac.cn","https://chnragdoll.github.io"]){
    const channel=origin.includes("github.io")?"legacy":"website";
    const moved=await probe(channel+"?asset="+encodeURIComponent(asset)+"&page=%2Fmath%2F",{headers:{Referer:origin+(channel==="legacy"?"/anki-pipeline/":"/")+"math/?utm_test=not-stored"}});assert.equal(moved.status,302);assert.equal(moved.headers.get("Location"),asset);
    const r=await probe(click,{method:"POST",headers:{Origin:origin,DNT:"1"}});
    assert.equal(r.status,204); assert.equal(r.headers.get("Access-Control-Allow-Origin"),origin);
  }
  for(const [init,why] of [[{method:"HEAD"},"head"],[{headers:{Purpose:"prefetch"}},"preview"],
    [{headers:{"User-Agent":"Googlebot"}},"bot"],[{headers:{"Sec-GPC":"1"}},"gpc"],
    [{headers:{DNT:"1"}},"dnt"],[{headers:{"Sec-Fetch-Dest":"iframe"}},"frame"],[{headers:{"Sec-Fetch-Mode":"no-cors","Sec-Fetch-Dest":"image"}},"embedded image"],[{},"plain GET"]]){
    const r=await probe(link,init);assert.equal(r.status,302,why);assert.equal(r.headers.get("Location"),asset);
    assert.match(r.headers.get("Cache-Control"),/no-store/);
  }
  // Real project attachments: all three routes preserve all 126 current GitHub destinations.
  const direct=fs.readFileSync(path.join(root,"docs","DIRECT_DOWNLOADS.md"),"utf8");
  const assets=[...new Set([...direct.matchAll(/\]\((https:\/\/github\.com\/CHNragdoll\/anki-pipeline\/releases\/download\/[^)]+)\)/g)].map(x=>x[1]))];
  assert.ok(assets.length>=126);
  for(const item of assets) for(const source of ["legacy","website","readme"]){
    const r=await probe(source+"?asset="+encodeURIComponent(item),{method:"HEAD",headers:{DNT:"1"}});
    assert.equal(r.status,302);assert.equal(r.headers.get("Location"),item);
  }
  assert.equal((await probe(link,{},{})).headers.get("Location"),asset);
  assert.equal((await probe("readme?asset=https://example.org/sample.pdf")).status,400);
  assert.equal((await probe("readme?asset="+encodeURIComponent(asset+"?mirror=1"))).status,400);
  assert.equal((await probe(click,{method:"POST",headers:{Origin:"https://example.org"}})).status,403);
  assert.equal((await probe("readme?asset="+asset.replace("test.pdf","unknown.pdf"))).status,302);
  assert.equal((await probe("report")).status,401);
  assert.equal((await probe("health",{method:"HEAD"})).headers.get("X-Download-Source-Version"),"1");
  await Promise.all(pending);
  // Close the ingestion second and verify the regular authenticated v1 response
  // remains unchanged. Legacy daily data is never given an invented timestamp.
  await new Promise(r=>setTimeout(r,1100));
  const report=await (await probe("report",{headers:{Authorization:"Bearer local-only"}})).json();
  assert.equal(report.zone,"Asia/Shanghai");
  assert.deepEqual(Object.fromEntries(report.rows.map(r=>[r.source,r.requests])),{website:1,legacy:1,readme:1});
  assert.ok(report.rows.every(r=>r.asset==="test.pdf"&&r.release==="math-exams"&&r.day===report.end));
  const auth={headers:{Authorization:"Bearer local-only"}};
  assert.deepEqual(Object.keys(report).sort(),["collectedAt","end","rows","start","version","zone"]);
  const full=await(await probe("report?detail=1",auth)).json();
  assert.equal(full.events.length,3);assert.equal(full.timedRequests,3);assert.equal(full.eventsNext,null);
  assert.ok(full.events.every(x=>/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(x.occurredAt)));
  assert.ok(full.events.every(x=>!('pages' in x))); // old readers unchanged
  const detailed=await(await probe("report?detail=2",auth)).json();
  assert.equal(detailed.timedRequests,3);
  assert.deepEqual(Object.fromEntries(detailed.events.map(e=>[e.source,e.pages])),{
    website:[{url:"https://kaoyan.dad.ac.cn/math/",evidence:"matching-referrer",requests:1}],
    legacy:[{url:"https://chnragdoll.github.io/anki-pipeline/math/",evidence:"matching-referrer",requests:1}],
    readme:[{url:"https://github.com/CHNragdoll/anki-pipeline",evidence:"readme-entry",requests:1}]
  });
  // Invalid/sensitive/third-party path tags preserve the underlying source count and native download;
  // copied/mismatching referrer cannot make an arbitrary origin into a stored page.
  const invalid=["/account/","/resources/missing/","/math/?x=secret","/math/#x","https://example.com/math/","/catalog/../","/%6dath/","//math/","/math/index.html"];
  for(const page of invalid){
    const r=await probe("website?asset="+encodeURIComponent(asset)+"&page="+encodeURIComponent(page));
    assert.equal(r.status,302);assert.equal(r.headers.get("Location"),asset);
  }
  const copied=await probe("website?asset="+encodeURIComponent(asset)+"&page=%2Fresources%2Fmath1.anki%2F",{headers:{Referer:"https://outside.example/a?q=secret"}});
  assert.equal(copied.status,302);
  const plus=await probe("website?asset="+asset.replace("test.pdf","test+plus.pdf")+"&page=%2Fmath%2F",{method:"HEAD"});
  assert.equal(plus.headers.get("Location"),asset.replace("test.pdf","test+plus.pdf"));
  await Promise.all(pending);
  assert.equal(sql.prepare("SELECT sum(requests) AS n FROM download_source_page_second").get().n,4);
  assert.equal(sql.prepare("SELECT page_path FROM download_source_page_second WHERE evidence='tagged'").get().page_path,"/resources/math1.anki/");
  const storage=JSON.stringify(sql.prepare("SELECT * FROM download_source_page_second").all());
  assert.ok(!/secret|outside\.example|missing|utm_test/.test(storage));
  // Exercise a historical partition larger than 5000; second groups are NOT a permanent cap.
  const DAY="2001-01-01", tag="math-exams", file="test.pdf";
  const row=sql.prepare("INSERT INTO download_source_second VALUES(?,?,?,?,?,?)");
  sql.prepare("INSERT INTO download_source_day VALUES(?,?,?,?,?,?,?)").run(DAY,"website",tag,file,"数学","2001",5610);
  for(let n=0;n<5600;n++){
    const ts=new Date(Date.parse(DAY+"T02:00:00Z")+n*1000).toISOString().replace(".000Z","Z");
    row.run(ts,"website",tag,file,"2001-01-02T00:00:00Z",1);
  }
  let pg=await(await probe("report?detail=1&day="+DAY,auth)).json();
  assert.equal(pg.rows[0].requests,5610);assert.equal(pg.timedRequests,5600);
  const seen=new Set(),cut=pg.asOf;
  let pages=0;
  for(;;) {
    pages++;assert.equal(pg.asOf,cut);
    pg.events.forEach(x=>{assert.ok(!seen.has(x.occurredAt));seen.add(x.occurredAt);});
    if(!pg.eventsNext)break;
    if(pages===1) { // Later commit for an earlier timestamp must not drift into page 2.
      row.run("2001-01-01T00:00:01Z","website",tag,file,"2100-01-02T00:00:00Z",1);
      sql.prepare("UPDATE download_source_day SET requests=requests+1 WHERE day=?").run(DAY);
    }
    pg=await(await probe("report?cursor="+pg.eventsNext,auth)).json();
  }
  assert.equal(seen.size,5600);assert.equal(pages,12);
  // 510 dense second groups, each with 9 exact path subrows and one unknown request.
  // A single response would exceed 4,000 child rows; whole-parent adaptive keyset pagination is lossless.
  const denseDay="2002-02-02", child=sql.prepare("INSERT INTO download_source_page_second VALUES(?,?,?,?,?,?,?,?)");
  sql.prepare("INSERT INTO download_source_day VALUES(?,?,?,?,?,?,?)").run(denseDay,"website",tag,file,"数学","2002",5100);
  for(let n=0;n<510;n++){
    const ts=new Date(Date.parse(denseDay+"T02:00:00Z")+n*1000).toISOString().replace(".000Z","Z");
    row.run(ts,"website",tag,file,"2002-02-03T00:00:00Z",10);
    for(let j=0;j<9;j++) child.run(ts,"website",tag,file,"2002-02-03T00:00:00Z",`/resources/mock-${j}/`,"tagged",1);
  }
  let wide=await(await probe("report?detail=2&day="+denseDay,auth)).json();
  assert.equal(wide.timedRequests,5100);assert.equal(wide.rows[0].requests,5100);
  assert.ok(wide.events.length<500);const keys=new Set();let childCount=0;
  while(true){
    for(const e of wide.events){assert.ok(!keys.has(e.occurredAt));keys.add(e.occurredAt);assert.equal(e.requests,10);assert.equal(e.pages.length,9);childCount+=e.pages.reduce((a,x)=>a+x.requests,0);}
    if(!wide.eventsNext)break;
    wide=await(await probe("report?cursor="+wide.eventsNext,auth)).json();
  }
  assert.equal(keys.size,510);assert.equal(childCount,4590);
  assert.equal((await probe("report?cursor=invalid",auth)).status,400);
  // Transaction rollback: force detail insert failure; daily total must NOT increment.
  sql.exec("CREATE TRIGGER reject_test BEFORE INSERT ON download_source_second BEGIN SELECT RAISE(ABORT,'synthetic'); END");
  await probe(link,{}); await Promise.all(pending);
  assert.equal(sql.prepare("SELECT sum(requests) AS n FROM download_source_day WHERE day<>? AND day<>?").get(DAY,denseDay).n,3+invalid.length+1);
  sql.exec("DROP TRIGGER reject_test; CREATE TRIGGER reject_page BEFORE INSERT ON download_source_page_second BEGIN SELECT RAISE(ABORT,'synthetic page write failure'); END");
  await probe("website?asset="+encodeURIComponent(asset)+"&page=%2Fmath%2F"); await Promise.all(pending);
  assert.equal(sql.prepare("SELECT sum(requests) AS n FROM download_source_day WHERE day<>? AND day<>?").get(DAY,denseDay).n,3+invalid.length+1);
  const broken={...env,DOWNLOAD_SOURCES_DB:{prepare(){throw Error("storage offline")}}};
  assert.equal((await probe(link,{},broken)).headers.get("Location"),asset);
  await Promise.all(pending);
  assert.equal((await probe("report",{headers:{Authorization:"Bearer local-only"}},broken)).status,503);
});
