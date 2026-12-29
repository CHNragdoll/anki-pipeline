/* Actual local bundle builder + Worker implementation + browser CSP.
 * No real Cloudflare deployment, identity session, token, metrics archive, or network call. */
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),fsp=fs.promises,os=require('node:os'),http=require('node:http'),{execFileSync}=require('node:child_process'),{pathToFileURL}=require('node:url');
const {launch,until,pause,CHROME,APP,ROOT}=require('./browser.cjs');
const BACKEND=process.env.OWNER_TEST_BACKEND_ROOT||ROOT;
const workerPath=path.join(BACKEND,'deploy/owner-dashboard/worker.mjs');
const exists=fs.existsSync(workerPath)&&fs.existsSync(path.join(BACKEND,'scripts/owner_dashboard/bundle.py'));
test('owner bundle and actual Worker enforce browser delivery, CSP, and analytics plus announcement navigation',{skip:!CHROME?'Chromium unavailable':!exists?'Set OWNER_TEST_BACKEND_ROOT to a checkout with the owner dashboard backend':false,timeout:100000},async()=>{
 const scratch=await fsp.mkdtemp(path.join(os.tmpdir(),'owner-ui-integrated-'));
 const input=path.join(scratch,'synthetic'),output=path.join(scratch,'bundle');await fsp.mkdir(input);
 const day='2026-12-25',at=day+'T13:00:00+00:00'; const d=(offset)=>new Date(Date.parse(day+'T00:00:00Z')-offset*86400000).toISOString().slice(0,10);
 const payload={schema:'project-metrics.v1',repository:'CHNragdoll/anki-pipeline',default_branch:'main',collected_at:at,stars:17,forks:2,apkg_downloads_all_releases:50,pdf_downloads_all_releases:25,books:[],current_assets:[],commit_days:{[day]:11,[d(1)]:7},commit_coverage_start:d(1),commit_coverage_end:day,open_issues_and_prs:0,commits_30_days:18,languages:{Python:7},current_stargazer_dates:{},star_roster_comparison:{status:'compared',collected_at:at,previous_at:d(1)+'T13:00:00+00:00',current_count:17,previous_count:13,added:5,removed:1},history:{stars:{[day]:17},stars_beijing:{[day]:{count:17,collected_at:at}},views:{[day]:{count:9,uniques:2}},clones:{[day]:{count:3,uniques:1}},downloads:{assets:{'10':['exam','a.pdf']},samples:{[at]:{total:3,counts:{'10':3}}}}},traffic_unavailable:[],license:'MIT'};
 const download={version:1,start:d(29),end:day,zone:'Asia/Shanghai',collectedAt:at,rows:[[d(1),'website','a.pdf',7],[day,'legacy','a.apkg',2],[day,'readme','b.pdf',3],[d(23),'website','c.pdf',20]].map(([day,source,asset,requests])=>({day,source,asset,release:'exam',subject:'英语',coverage:'2027',requests}))};
 const table=(cols,rows)=>({version:1,generatedAt:at,columns:cols.map(([key,label])=>({key,label})),rows});
 const cf=table([['day','日期（UTC）'],['site','站点'],['requests','边缘请求'],['pageViews','HTML 浏览'],['uniqueVisitors','独立访客']],Array.from({length:62},(_,i)=>({day:d(i),site:'kaoyan.dad.ac.cn',requests:i+10,pageViews:i+4,uniqueVisitors:i===0?null:i})));
 const gsc=table([['day','日期'],['site','站点'],['clicks','点击'],['impressions','展示']],[{day,site:'chnragdoll.github.io',clicks:3,impressions:40}]);
 const ga4=table([['day','日期'],['site','站点'],['downloadClicks','下载点击']],[{day,site:'chnragdoll.github.io',downloadClicks:9}]);
 const write=(file,data)=>fsp.writeFile(path.join(input,file+'.json'),JSON.stringify(data));
 await Promise.all([write('snapshot',payload),write('history',payload.history),write('download-sources',download),write('cloudflare',cf),write('search-console',gsc),write('ga4',ga4)]);
 // Real backend bundle builder computes script hashes and all bundled data; no fabricated CSP.
 execFileSync(process.env.PYTHON_PATH||'python3',['-m','scripts.owner_dashboard.bundle','--render',input,'--output',output,'--ui',APP,...['download-sources','cloudflare','search-console','ga4'].flatMap(k=>['--extra',k+'='+path.join(input,k+'.json')])],{cwd:BACKEND,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'},stdio:['ignore','pipe','pipe']});
 const index={...JSON.parse(await fsp.readFile(path.join(output,'current.json'),'utf8')),slot:'a'};
 const blobs=Object.fromEntries(await Promise.all(index.available.map(async k=>[k,await fsp.readFile(path.join(output,k+'.gz'))])));
 const {default:worker,files}=await import(pathToFileURL(workerPath).href);
 const ownerEmail='owner@example.invalid',aud='fixture-aud',slots={a:{release:index.release,blobs},b:{release:'0'.repeat(32),blobs}};
 let auth='owner',reads=0,requests=[],responses=[];
 const env={OWNER_AUTH_MODE:'access',OWNER_EMAIL:ownerEmail,OWNER_ACCESS_AUD:aud,OWNER_REPORTS:{get:async key=>{reads++;assert.equal(key,'owner/v1/current');return structuredClone(index);},getWithMetadata:async key=>{reads++;const [,slot,name]=/^owner\/v1\/slot-([ab])\/([^/]+)$/.exec(key);const entry=slots[slot];return {value:entry.blobs[name]?new Response(entry.blobs[name]).body:null,metadata:{release:entry.release}};}}};
 // The trusted context is controlled by the fixture outside the HTTP request. Client headers cannot unlock it.
 const context=()=>auth==='owner'?{access:{aud,getIdentity:async()=>({email:ownerEmail})}}:auth==='wrong-aud'?{access:{aud:'unrelated',getIdentity:async()=>({email:ownerEmail})}}:auth==='other'?{access:{aud,getIdentity:async()=>({email:'other@example.invalid'})}}:{};
 const server=http.createServer(async(req,res)=>{const route=new URL(req.url,'http://127.0.0.1').pathname;requests.push(route);try{
   const r=await worker.fetch(new Request('https://owner.example.invalid'+req.url,{method:req.method,headers:req.headers}),env,context());responses.push({route,status:r.status,csp:r.headers.get('Content-Security-Policy'),cache:r.headers.get('Cache-Control')});
   res.writeHead(r.status,Object.fromEntries(r.headers));if(r.body)res.end(Buffer.from(await r.arrayBuffer()));else res.end();
  }catch(e){res.writeHead(500,{'Content-Type':'text/plain'});res.end(String(e));}});
 let p;
 try{
  await new Promise(r=>server.listen(0,'127.0.0.1',r));const url='http://127.0.0.1:'+server.address().port;
  const paths=['/','/analystic/','/report/','/report/history.json','/report/snapshot.json','/ui/owner-dashboard.css','/ui/owner-dashboard.js','/api/v1/manifest',...Object.keys(files).filter(k=>files[k]==='application/json').map(k=>'/api/v1/'+k)];
  // Deny direct report, APIs, script and shell, on anonymous and wrong identity, before storage.
  for(auth of ['anonymous','wrong-aud','other'])for(const route of paths){const r=await fetch(url+route,{headers:{'Cf-Access-Authenticated-User-Email':ownerEmail}});assert.equal(r.status,403,`${auth} ${route}`);assert.equal(await r.text(),'');assert.match(r.headers.get('Cache-Control'),/private, no-store/);}assert.equal(reads,0);
  auth='owner';for(const route of paths){const r=await fetch(url+route,{method:'HEAD'});const key=route.startsWith('/api/v1/')?route.split('/').at(-1):null,expected=key&&key!=='manifest'&&!index.available.includes(key)?404:200;assert.equal(r.status,expected,route);assert.match(r.headers.get('Cache-Control'),/private, no-store/);assert.equal(await r.text(),'');}requests=[];responses=[];
  const browser=launch(path.join(scratch,'chrome'));p=browser.p;const {send,errors,securityErrors}=browser;
  const {targetId}=await send('Target.createTarget',{url:'about:blank'}),{sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});for(const m of ['Runtime.enable','Page.enable','Log.enable'])await send(m,{},sessionId);
  const ev=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true},sessionId);if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
  const check=(expression,msg)=>until(()=>ev(expression),msg);
  const goto=async id=>{await ev('location.hash='+JSON.stringify(id));await check('document.querySelector("#modules [aria-current=page]")?.dataset.module==='+JSON.stringify(id),'navigate '+id);};
  const txt=(id='content')=>'document.getElementById('+JSON.stringify(id)+').innerText';
  await send('Page.navigate',{url:url+'/analystic/'},sessionId);await check(txt()+'.includes("17")','owner first paint');assert.equal(await ev('document.querySelectorAll("#modules a").length'),15);assert.equal(requests.filter(r=>r==='/report/').length,0);
  for(const route of ['/analystic/','/ui/owner-dashboard.css','/ui/owner-dashboard.js','/api/v1/manifest']){const received=responses.find(x=>x.route===route);assert.equal(received?.status,200,route);assert.match(received.cache,/no-store/);assert.match(received.csp,/frame-ancestors 'self'/);}
  await goto('downloadSources');await check(txt()+'.includes("已归因 12 次")','real curated source 7 days');await ev("document.querySelector('#content select').value='1';document.querySelector('#content select').dispatchEvent(new Event('change'))");await check(txt()+'.includes("已归因 5 次")','real 1 day');
  await goto('websites');await check(txt()+'.includes("共 62 条")','Cloudflare curated rows');assert.equal(await ev('document.querySelectorAll("#content tbody tr").length'),50);assert.equal(await ev('document.querySelector("#content tbody tr td:last-child").textContent'),'—');await ev('document.querySelector("#content .paginator button:last-child").click()');assert.equal(await ev('document.querySelectorAll("#content tbody tr").length'),12);
  await goto('acquisition');await check(txt()+'.includes("共 1 条")&&'+txt()+'.includes("Google 搜索")','Google curated rows');await ev('[...document.querySelectorAll(".tabs button")].find(b=>b.textContent.includes("GA4")).click()');await check(txt()+'.includes("下载点击")','GA4 provider tab');
  for(const [id,needle] of [['git','默认分支提交'],['forks','当前 Fork'],['reconciliation','仓库总数变化']]){await goto(id);await check(txt()+'.includes('+JSON.stringify(needle)+')','derived actual bundle '+id);}
  for(const [id,section] of [['atlas','desktop-operations-atlas'],['models','trend-models'],['traffic','traffic'],['downloads','download-history'],['downloadSlots','download-slots'],['stars','stars'],['calendar','maintenance']]){
   await goto(id);await check('!document.getElementById("report-host").hidden&&document.querySelector("iframe")?.contentDocument?.getElementById('+JSON.stringify(section)+')?.getClientRects().length>0','CSP-safe real chart '+id);
   if(id==='atlas')assert.equal(await ev('document.querySelector("iframe").contentDocument.querySelectorAll(".atlas-card").length'),47);
  }
  await goto('summary');await ev('document.querySelector("#content .primary").click()');await check('!document.getElementById("report-host").hidden','summary charts');assert.equal(requests.filter(r=>r==='/report/').length,1);
  assert.equal(await ev('document.querySelector("iframe").contentDocument.querySelector(".summary-links").getClientRects().length'),0,'hide legacy navigation to hidden sections');
  const rr=responses.find(r=>r.route==='/report/');assert.equal(rr.status,200);assert.equal((rr.csp.match(/sha256-/g)||[]).length,4);assert.match(rr.csp,/frame-src 'self'/);assert.match(rr.csp,/frame-ancestors 'self'/);
  assert.deepEqual(errors,[]);assert.deepEqual(securityErrors.filter(x=>/content security policy|refused|violates/i.test(x)),[]);
  // Stale slot object generation must not show private data; ensure the app reports no valid archive instead.
  index.slot='b';await ev('document.getElementById("refresh").click()');await check(txt('status')+'.includes("图表没有准备好")||'+txt('status')+'.includes("本次读取未完成")||'+txt()+'.includes("打开详细图表")','stale slot recovery UI');
  await goto('downloadSources');await check(txt('status')+'.includes("本次读取未完成")','stale data API is denied');assert.equal(await ev('document.querySelector("iframe")'),null);
  // Valid generation activates, then a denied next API clears all loaded data.
  slots.b.release=index.release;await ev('document.getElementById("refresh").click()');await check(txt()+'.includes("已归因 12 次")','valid slot B');await goto('atlas');await check('!document.getElementById("report-host").hidden','slot B report');auth='anonymous';await goto('downloadSources');await check(txt('status')+'.includes("需要维护者身份验证")','owner session revoked');assert.equal(await ev(txt()),'');assert.equal(await ev('document.querySelector("iframe")'),null);assert.equal(await ev(txt('asof')),'');
  await send('Page.navigate',{url:url+'/report/'},sessionId);await check('!document.getElementById("metrics-data")','anonymous direct report no data');
  console.log('Integrated: actual Worker + real bundle builder, 14 modules, 47 atlas cards, 4 CSP hashes, anonymous/wrong audience/wrong owner denied, stale slot rejected, login expiry cleared.');
 }finally{
  if(p){const closed=new Promise(r=>p.once('exit',r));p.kill('SIGTERM');await Promise.race([closed,pause(3000)]);}server.closeAllConnections();await new Promise(r=>server.close(r));await fsp.rm(scratch,{recursive:true,force:true,maxRetries:3,retryDelay:100});
 }
});
