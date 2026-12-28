/* Loopback-only synthetic partition fixtures; never connects to production. */
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs/promises'),path=require('node:path'),os=require('node:os');
const {launch,until,pause,CHROME,APP}=require('./browser.cjs');
test('partitioned Cloudflare report preserves >200,000 rows and rejects missing parts',{skip:!CHROME?'Chromium unavailable':false,timeout:120000},async()=>{
 const day='2026-12-28',at=day+'T02:00:00Z',parts=new Map(),descriptors=[];
 for(let i=0;i<9;i++){
  const hash=(i+1).toString(16).padStart(64,'0'),n=i===8?1:25000;
  parts.set(hash,{version:1,table:'dimensions',rows:Array.from({length:n},(_,j)=>({day,at,kind:'fixture',label:'fixture-'+(i*25000+j),count:i*25000+j}))});
  descriptors.push({sha256:hash,rows:n});
 }
 const table={id:'dimensions',label:'历史维度测试',columns:['day','at','kind','label','count'].map(key=>({key,label:key})),timeZone:'UTC',coverage:{start:at,end:at,complete:false,note:'Synthetic partition coverage'},parts:descriptors};
 let missing=false,reads=0;
 const server=http.createServer(async(req,res)=>{
  const route=new URL(req.url,'http://127.0.0.1').pathname,j=x=>{res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(x));};
  if(route==='/'||route==='/analystic/'){res.writeHead(200,{'Content-Type':'text/html'});return res.end(await fs.readFile(path.join(APP,'owner-dashboard.html')));}
  if(route.startsWith('/ui/')){res.writeHead(200,{'Content-Type':route.endsWith('.css')?'text/css':'text/javascript'});return res.end(await fs.readFile(path.join(APP,path.basename(route))));}
  if(route==='/api/v1/manifest')return j({version:1,generatedAt:at,available:['cloudflare'],summary:{stars:17}});
  if(route==='/api/v1/cloudflare')return j({version:3,generatedAt:at,tables:[table]});
  const key=route.split('/').at(-1);
  if(route.startsWith('/api/v1/cloudflare-part/')&&parts.has(key)&&!(missing&&key===descriptors[8].sha256)){reads++;return j(parts.get(key));}
  res.writeHead(404);res.end();
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const scratch=await fs.mkdtemp(path.join(os.tmpdir(),'owner-partitions-chrome-')),{p,send,errors}=launch(scratch);
 try{
  const {targetId}=await send('Target.createTarget',{url:'about:blank'}),{sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});await send('Runtime.enable',{},sessionId);await send('Page.enable',{},sessionId);
  const ev=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true},sessionId);if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
  const ck=(expr,msg,ms=30000)=>until(()=>ev(expr),msg,ms),text='document.getElementById("content").innerText';
  await send('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/#websites'},sessionId);
  await ck(text+'.includes("200,001")','all 200001 rows are presented');assert.equal(reads,9);
  assert.equal(await ev('document.querySelectorAll("tbody tr").length'),50);
  await ev('const f=document.querySelector(".history-controls ~ div input[type=search]")||document.querySelector("input[type=search]");f.value="fixture-200000";f.dispatchEvent(new Event("input"));');
  await ck('document.querySelector("tbody")?.innerText.includes("fixture-200000")&&document.querySelectorAll("tbody tr").length===1','last row accessible by filtering');
  missing=true;await ev('document.getElementById("refresh").click()');
  await ck('document.getElementById("status").innerText.includes("没有此项归档")','missing partition fails closed');
  assert.equal(await ev('document.querySelectorAll("tbody tr").length'),0);assert.deepEqual(errors,[]);
 }finally{const closed=new Promise(r=>p.once('exit',r));p.kill('SIGTERM');await Promise.race([closed,pause(3000)]);server.closeAllConnections();await new Promise(r=>server.close(r));await fs.rm(scratch,{recursive:true,force:true,maxRetries:3,retryDelay:100});}
});
