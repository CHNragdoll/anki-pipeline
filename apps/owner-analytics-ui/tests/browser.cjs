/* Loopback-only browser checks; starts a clean Chromium profile, never reads the user's profile, never contacts production. */
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs'),fsp=fs.promises,path=require('node:path'),os=require('node:os'),{spawn}=require('node:child_process');
const APP=path.resolve(__dirname,'..'),ROOT=process.env.OWNER_TEST_SOURCE_ROOT||path.resolve(APP,'../..');
const CHROME=process.env.CHROME_PATH||(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].find(x=>fs.existsSync(x)));
const pause=ms=>new Promise(r=>setTimeout(r,ms));
async function until(fn,reason,ms=15000){const t=Date.now();let last;while(Date.now()-t<ms){try{if(await fn())return;}catch(e){last=e;}await pause(60);}throw Error('Timed out: '+reason+(last?' ('+last+')':''));}
function launch(profile){
 const p=spawn(CHROME,['--headless=new','--no-first-run','--disable-background-networking','--no-proxy-server','--disable-sync','--disable-component-update','--disable-default-apps','--disable-extensions','--no-default-browser-check','--disable-gpu','--remote-debugging-pipe','--user-data-dir='+profile,'--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','about:blank'],{stdio:['ignore','ignore','ignore','pipe','pipe']});
 let id=0,buffer='';const pending=new Map(),errors=[],securityErrors=[];p.stdio[4].on('data',data=>{buffer+=data.toString();let i;while((i=buffer.indexOf('\0'))>=0){const raw=buffer.slice(0,i);buffer=buffer.slice(i+1);if(!raw)continue;const msg=JSON.parse(raw);if(msg.id&&pending.has(msg.id)){const [ok,fail]=pending.get(msg.id);pending.delete(msg.id);msg.error?fail(Error(msg.error.message)):ok(msg.result);}else if(msg.method==='Runtime.exceptionThrown'){errors.push(msg.params.exceptionDetails.exception?.description||msg.params.exceptionDetails.text);}else if(msg.method==='Log.entryAdded'&&msg.params.entry.source==='security'&&msg.params.entry.level==='error'){securityErrors.push(msg.params.entry.text);}}});
 p.once('exit',()=>{for(const [,fail] of pending.values())fail(Error('Chromium exited'));pending.clear();});
 function send(method,params={},sessionId){return new Promise((ok,fail)=>{const i=++id;pending.set(i,[ok,fail]);p.stdio[3].write(JSON.stringify({id:i,method,params,...(sessionId?{sessionId}:{})})+'\0',e=>{if(e){pending.delete(i);fail(e);}});});}
 return {p,send,errors,securityErrors};
}
const selectors=['project-summary','overview','activity','desktop-operations-atlas','star-impact','desktop-intraday-downloads','trend-models','traffic','popular-traffic','download-history','download-comparison','download-files','download-slots','stars','star-roster','maintenance'];
function mockReport(){return '<!doctype html><main>'+selectors.map(s=>'<section id="'+s+'">'+s+'</section>').join('')+'</main><script>window.setMetricsTimeZone=()=>{};window.setOperationsAtlasData=()=>{};<\/script>';}
function packagedReport(){
 const dir=path.join(ROOT,'scripts'),native=path.join(ROOT,'apps/star-roster');
 // Only deterministic, synthetic records. Do not copy a local metrics archive here.
 const day='2026-11-01',at=day+'T10:00:00+00:00';
 const payload={repository:'example/synthetic',default_branch:'main',collected_at:at,stars:12,forks:2,apkg_downloads_all_releases:5,books:[],current_assets:[],commit_days:{[day]:1},commit_coverage_start:day,commit_coverage_end:day,open_issues_and_prs:0,commits_30_days:1,languages:{Python:7},current_stargazer_dates:{},history:{stars:{[day]:12},stars_beijing:{[day]:{count:12,collected_at:at}},views:{[day]:{count:4,uniques:2}},clones:{[day]:{count:3,uniques:1}},downloads:{assets:{'10':['exam','a.pdf']},samples:{[at]:{total:3,counts:{'10':3}}}}},traffic_unavailable:[],license:'MIT'};
 let html=fs.readFileSync(path.join(dir,'project_metrics_dashboard.html'),'utf8').replace('__METRICS_JSON__',JSON.stringify(payload));
 const scripts=['MetricsForecast','MetricsCharts','MetricsAtlasCharts'].map(n=>'<script>'+fs.readFileSync(path.join(native,n+'.js'),'utf8')+'<\/script>').join('\n');
 return html.replace('</body>',()=>scripts+'</body>');
}
if(require.main===module)test('private dashboard works through actual Chromium with synthetic archives',{skip:!CHROME?'No Chromium executable':false,timeout:75000},async()=>{
 const d='2026-12-25',at=d+'T13:00:00Z';let locked=false,hits=0,sourceBad=false;const requests=[];const real=fs.existsSync(path.join(ROOT,'scripts/project_metrics_dashboard.html'));const report=real?packagedReport():mockReport();
 const server=http.createServer(async(req,res)=>{const key=new URL(req.url,'http://127.0.0.1').pathname;requests.push(key);const reply=(status,type,body)=>{res.writeHead(status,{'Content-Type':type,'Cache-Control':'no-store','Referrer-Policy':'no-referrer'});res.end(body);};
  try{
   if(key==='/'||key==='/analystic/')return reply(200,'text/html; charset=utf-8',await fsp.readFile(path.join(APP,'owner-dashboard.html')));
   if(key==='/ui/owner-dashboard.css'||key==='/ui/owner-dashboard.js')return reply(200,key.endsWith('css')?'text/css':'text/javascript',await fsp.readFile(path.join(APP,path.basename(key))));
   if(locked)return reply(401,'application/json','{}');
   if(key==='/report/'){hits++;return reply(200,'text/html; charset=utf-8',report);}
   if(key==='/api/v1/manifest')return reply(200,'application/json',JSON.stringify({version:1,generatedAt:at,available:['report','download-sources','cloudflare','git','forks','reconciliation','search-console','ga4'],summary:{stars:17,ankiDownloads:50},reportBytes:report.length}));
   if(key==='/api/v1/download-sources')return reply(200,'application/json',JSON.stringify({version:1,start:'2026-11-26',end:d,zone:'Asia/Shanghai',collectedAt:at,rows:[['2026-12-24','website','a.pdf',7],['2026-12-25','legacy','a.apkg',2],['2026-12-25','readme','b.pdf',3],['2026-12-02','website','c.pdf',20]].map(([day,source,asset,requests])=>({day,source,asset,release:'a',subject:'英语',coverage:'2027',requests:sourceBad?-1:requests}))}));
   if(key.startsWith('/api/v1/'))return reply(200,'application/json',JSON.stringify({version:1,generatedAt:at,columns:[{key:'label',label:'日期'},{key:'count',label:'数量'}],rows:Array.from({length:62},(_,i)=>({label:i===0?'<b>合成测试</b>':'合成行 '+i,count:i}))}));
   return reply(404,'text/plain','not found');
  }catch{reply(500,'text/plain','fixture error');}
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const url='http://127.0.0.1:'+server.address().port, profile=await fsp.mkdtemp(path.join(os.tmpdir(),'owner-ui-chrome-'));const {p,send,errors}=launch(profile);
 try{
  const {targetId}=await send('Target.createTarget',{url:'about:blank'}),{sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});await send('Runtime.enable',{},sessionId);await send('Page.enable',{},sessionId);
  const ev=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true},sessionId);if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
  const check=(expr,msg)=>until(()=>ev(expr),msg);
  const goto=async id=>{await ev('location.hash='+JSON.stringify(id));await check('document.querySelector("#modules [aria-current=page]")?.dataset.module==='+JSON.stringify(id),'navigate '+id);};
  const txt=id=>'document.getElementById('+JSON.stringify(id)+').innerText';
  await send('Page.navigate',{url:url+'/analystic/'},sessionId);await check(txt('content')+'.includes("17")','first paint with summary');
  assert.equal(await ev('document.querySelectorAll("#modules a").length'),15);assert.equal(hits,0,'no heavy chart download on first paint');assert(!requests.includes('/api/v1/snapshot'));assert(!requests.includes('/api/v1/history'));
  await goto('downloadSources');await check(txt('content')+'.includes("已归因 12 次")','source 7 days');await ev("document.querySelector('#content select').value='1';document.querySelector('#content select').dispatchEvent(new Event('change'))");await check(txt('content')+'.includes("已归因 5 次")','source 1 day');
  await ev("const formatSelect=[...document.querySelectorAll('#content label')].find(l=>l.textContent.includes('格式')).querySelector('select');formatSelect.value='PDF';formatSelect.dispatchEvent(new Event('change'))");await check(txt('content')+'.includes("已归因 3 次")','format filter');
  await goto('websites');await check(txt('content')+'.includes("共 62 条")','paginated table');assert.equal(await ev("document.querySelector('#content tbody tr td').textContent"),'<b>合成测试</b>');assert.equal(await ev('document.querySelectorAll("#content tbody tr").length'),50);await ev('document.querySelector("#content .paginator button:last-child").click()');assert.equal(await ev('document.querySelectorAll("#content tbody tr").length'),12);await ev("document.querySelector('#content input[type=search]').value='合成行 50';document.querySelector('#content input[type=search]').dispatchEvent(new Event('input'))");assert.equal(await ev('document.querySelectorAll("#content tbody tr").length'),1);
  for(const id of ['acquisition','git','reconciliation','forks']){await goto(id);await check(txt('content')+'.includes("共 62 条")','private '+id);}
  for(const [id,section] of [['atlas','desktop-operations-atlas'],['models','trend-models'],['traffic','traffic'],['downloads','download-history'],['downloadSlots','download-slots'],['stars','stars'],['calendar','maintenance']]){
   await goto(id);await check('!document.getElementById("report-host").hidden&&document.querySelector("iframe")?.contentDocument?.getElementById('+JSON.stringify(section)+')?.getClientRects().length>0','real visible '+id);
   if(id==='atlas'&&real)assert.equal(await ev('document.querySelector("iframe").contentDocument.querySelectorAll(".atlas-card").length'),47);
  }
  await goto('summary');await ev('document.querySelector("#content .primary").click()');await check('!document.getElementById("report-host").hidden','summary chart');assert.equal(hits,1,'reused same chart document');await ev("document.getElementById('zone').value='UTC';document.getElementById('zone').dispatchEvent(new Event('change'))");assert((await ev(txt('asof'))).includes('UTC'));
  sourceBad=true;await goto('downloadSources');await check(txt('status')+'.includes("读取未完成")','invalid negative value fails closed');
  locked=true;await ev('document.getElementById("refresh").click()');await check(txt('status')+'.includes("需要维护者身份验证")','expired session');assert.equal(await ev(txt('content')),'');assert.equal(await ev('document.querySelector("iframe")'),null);
  assert.deepEqual(errors,[]);console.log('Validated analytics tabs plus announcement navigation; report fetches: '+hits+'; native 47-chart template: '+real);
 }finally{
  const closed=new Promise(r=>p.once('exit',r));p.kill('SIGTERM');await Promise.race([closed,pause(3000)]);server.closeAllConnections();await new Promise(r=>server.close(r));await fsp.rm(profile,{recursive:true,force:true,maxRetries:3,retryDelay:100});
 }
});
module.exports={launch,until,pause,CHROME,APP,ROOT,packagedReport,mockReport};
