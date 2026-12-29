'use strict';
const {test}=require('node:test');
const {JSDOM}=require('jsdom'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const R=path.resolve(__dirname,".."),A=R+'/apps/owner-analytics-ui',L=R+'/scripts/library',read=(p)=>fs.readFileSync(p,'utf8');
const rows=[{id:'one',title:'Synthetic manual existing 1',summary:'Only synthetic',category:'公告',expires_at:null,href:'',created_at:'2026-12-22T00:00:00Z',discussion:null,hidden:false},{id:'two',title:'Synthetic manual linked 2',summary:'<img src=x onerror=alert(1)>',category:'资料更新',expires_at:null,href:'/catalog/all/',created_at:'2026-12-26T00:00:00Z',discussion:12,hidden:false},{id:'three',title:'Synthetic hidden 3',summary:'',category:'维护通知',expires_at:null,href:'',created_at:'2026-12-27T00:00:00Z',discussion:13,hidden:true}];
const ds=Array.from({length:8},(_,i)=>({number:i+10,title:'Synthetic upstream '+(i+10),created_at:'2026-12-'+(i+10)+'T00:00:00Z'}));
const owner={config:{version:1,manual:rows,carousel:['site:two','site:one','discussion:10']},discussions:ds,baseSha:'a'.repeat(40),fileSha:'b'.repeat(40),liveSha:'b'.repeat(40),csrf:'synthetic-only',synced:true,publishingEnabled:true,pending:[{number:9}]};
const feed=rows.filter(r=>!r.hidden).map(r=>({...r,key:'site:'+r.id,source:'site',date:r.created_at.slice(0,10)})).concat(ds.filter(d=>![12,13].includes(d.number)).map(d=>({...d,key:'discussion:'+d.number,summary:'',href:'https://github.com/example/synthetic/discussions/'+d.number,source:'discussion',date:d.created_at.slice(0,10)}))).sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at));
const news={announcementVersion:1,discussionSyncAvailable:true,announcements:feed,carousel:owner.config.carousel.map(k=>feed.find(x=>x.key===k)),issues:[],discussions:ds};
const flush=()=>new Promise(r=>setImmediate(r)), tick=async()=>{await flush();await flush()};let fails=[];
async function check(name,fn){try{let v=await fn();console.log('PASS',name,v??'')}catch(e){fails.push(name);console.log('FAIL',name,String(e).slice(0,400));}}
const dom=(html,url)=>new JSDOM(html,{url,pretendToBeVisual:true,runScripts:'outside-only'});
const find=(el,sel)=>el.querySelector(sel);
const getBtn=(el,name)=>[...el.querySelectorAll('button')].find(x=>x.textContent.trim()===name);
const set=(w,el,value,event='input')=>{el.value=value;el.dispatchEvent(new w.Event(event,{bubbles:true}))};
const respond=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{'content-type':'application/json'}});
test("public and owner announcement controls through synthetic DOM",async()=>{
 let D=dom(read(A+'/owner-dashboard.html'),'https://fixture.invalid/owner#announcements'),w=D.window,d=w.document,posts=[],postStatus=200,pending=null,postResult={state:'awaiting_review',pullRequestUrl:'https://github.com/CHNragdoll/anki-pipeline/pull/99'},defer=false;
 w.structuredClone=structuredClone;w.TextEncoder=TextEncoder;w.TextDecoder=TextDecoder;w.AbortSignal.timeout=AbortSignal.timeout.bind(AbortSignal);w.confirm=()=>true;
 w.fetch=async (url,o={})=>{if(url==='/api/v1/manifest')return respond({version:1,available:[],generatedAt:'2026-12-26T12:00:00Z'});if(url==='/api/v1/announcements'){if(o.method==='POST'){posts.push(o);if(defer)return new Promise(r=>pending=()=>r(respond(postResult,postStatus)));return respond(postResult,postStatus)}return respond(structuredClone(owner));}throw Error('unexpected URL '+url)};
 w.eval(read(A+'/owner-dashboard.js'));await tick();
 let c=d.getElementById('content'),s=()=>getBtn(c,'提交发布申请'),status=()=>find(c,'.announcement-admin-status')?.textContent,inp=(label)=>[...c.querySelectorAll('label')].find(x=>x.textContent.startsWith(label))?.querySelector('input,textarea,select'),click=name=>getBtn(c,name).click();
 await check('owner initial main/live version/pending/clean',()=>{assert.match(c.textContent,/当前主分支公告已同步至官网/);assert.match(c.textContent,/不会自动合并/);assert.match(c.textContent,/#9/);assert(s().disabled)});
 await check('owner chronological preview dedup + safe text',()=>{let prev=c.querySelector('.announcement-admin-preview');assert.equal(prev.querySelectorAll('.timeline-row').length,6);assert(!prev.textContent.includes('Synthetic upstream 12'));assert(!prev.textContent.includes('Synthetic hidden 3'));assert(prev.textContent.includes('<img src=x onerror=alert(1)>'));assert.equal(prev.querySelector('img'),null)});
 await check('owner new draft, dirty + URL validations',()=>{click('＋ 新建');assert(s().disabled);assert.equal(d.activeElement.tagName,'INPUT');set(w,inp('公告标题'),'Synthetic new');set(w,inp('正文 / 简介'),'Synthetic summary');assert(!s().disabled);set(w,inp('跳转链接'),'javascript:alert(1)');assert(s().disabled);set(w,inp('跳转链接'),'/catalog/all/');assert(!s().disabled)});
 await check('owner link canonicalizes carousel selection',()=>{set(w,inp('关联已同步 Discussion'),'10','change');assert(c.querySelector('.announcement-pin-rows').textContent.includes('Synthetic new'));assert(!c.querySelector('.announcement-admin-preview').textContent.includes('Synthetic upstream 10'))});
 await check('owner linked hidden label reflects added association',()=>{assert.match(c.querySelector('.inline-check').textContent,/及它关联的 GitHub 公告/)});
 await check('owner hide removes row from carousel and list; count validated',()=>{inp('隐藏此站内公告').click();assert(!c.querySelector('.announcement-admin-preview').textContent.includes('Synthetic new'));assert(!s().disabled);inp('隐藏此站内公告').click();const select=c.querySelector('.announcement-pin-controls select');set(w,select,select.options[1].value,'change');click('加入精选');assert(!s().disabled)});
 await check('owner reorder buttons reorder; retain focus',()=>{let pin=()=>[...c.querySelectorAll('.announcement-pin-row')],before=pin().map(x=>x.querySelector('span').textContent),btn=getBtn(pin()[1],'上移');btn.focus();btn.click();assert.deepEqual(pin().map(x=>x.querySelector('span').textContent).slice(0,2),before.slice(0,2).reverse());assert(d.activeElement.tagName==='BUTTON','focus lost after reorder ('+d.activeElement.tagName+')')});
 await check('owner valid POST sends session proof, config, and base/file SHA',async()=>{defer=true;s().click();await tick();assert(s().disabled);assert.equal(posts.length,1);assert.equal(posts[0].headers['X-Announcement-CSRF'],'synthetic-only');assert.equal(JSON.parse(posts[0].body).baseSha,'a'.repeat(40));assert.equal(JSON.parse(posts[0].body).fileSha,'b'.repeat(40));assert.match(status(),/正在提交/)});
 await check('owner submit freezes state-bearing controls',()=>{assert(inp('公告标题').disabled,'title remains editable on API request');assert(c.querySelector('.announcement-pin-controls select').disabled)});
 await check('owner success displays PR link, no double-submit',async()=>{pending();await tick();assert(s().disabled);assert.match(status(),/已创建待审 PR/);assert.equal(c.querySelector('.announcement-admin-status a').href,postResult.pullRequestUrl)});
 await check('owner reload then conflict prevents retry',async()=>{defer=false;postStatus=409;postResult={error:'conflict'};click('重新加载已发布配置');await tick();set(w,inp('公告标题'),'Synthetic conflict');s().click();await tick();assert(s().disabled);assert.match(status(),/主分支版本已变化/)});
 D.window.close();
 D=dom(read(L+'/home.html').replaceAll('__REPO__','https://github.com/example/synthetic').replaceAll('__CATALOG__','{}'),'https://fixture.invalid/');w=D.window;d=w.document;let tasks=new Map(),clock=0,reduce=false,onchange=null;
 w.matchMedia=q=>({get matches(){return q.includes('reduced-motion')&&reduce},addEventListener:(e,f)=>{if(q.includes('reduced-motion'))onchange=f}});
 w.setTimeout=(fn,ms)=>{let k=++clock;tasks.set(k,{fn,ms});return k};w.clearTimeout=k=>tasks.delete(k);const advance=()=>{const pair=[...tasks].find(([k,t])=>t.ms===6500);if(!pair)return false;tasks.delete(pair[0]);pair[1].fn();return true};
 w.fetch=async()=>respond(structuredClone(news));w.eval(read(L+'/features.js')+'\nwindow.__testLibrary=library;');await w.__testLibrary.news([],false,false,'https://github.com/example/synthetic');
 const box=d.querySelector('#announcement-carousel'),count=()=>box.querySelector('.announcement-count').textContent,slide=()=>box.querySelector('.announcement-slide').textContent,ctl=k=>box.querySelector('[data-slide='+k+']');
 await check('home curated initial chosen order / chronological list',()=>{assert(!box.hidden);assert.equal(slide(),feed.find(x=>x.key===owner.config.carousel[0]).title);assert.equal(count(),'1 / 3');assert.deepEqual([...d.querySelectorAll('.announcement-entry')].map(x=>x.dataset.announcement),feed.slice(0,6).map(x=>x.key));getBtn(d.getElementById('feed'),'显示更多').click();assert.deepEqual([...d.querySelectorAll('.announcement-entry')].map(x=>x.dataset.announcement),feed.map(x=>x.key))});
 await check('home timer, hover and focus pause, manual next/prev',()=>{assert(advance());assert.equal(count(),'2 / 3');box.dispatchEvent(new w.Event('mouseenter'));assert(!advance());box.dispatchEvent(new w.Event('mouseleave'));assert(advance());assert.equal(count(),'3 / 3');ctl('previous').focus();assert(!advance());ctl('previous').click();assert.equal(count(),'2 / 3');d.getElementById('theme').focus();assert(advance());assert.equal(count(),'3 / 3');ctl('pause').click();assert(!advance())});
 await check('home reduced motion stops auto yet controls usable',()=>{reduce=true;onchange({matches:true});assert(ctl('pause').disabled);assert(!advance());ctl('previous').click();assert.equal(count(),'2 / 3')});
 await check('home no URL links to matching full feed row',()=>{box.querySelector('.announcement-slide').click();assert.equal(d.activeElement.dataset.announcement,'site:one')});
 await check('home screen-reader manual update signal',()=>{ctl('next').click();let live=[...box.querySelectorAll('[role=status],[aria-live=polite],[aria-live=assertive]')];assert(live.some(n=>n.textContent.includes(slide())),'manual title not present in live region')});

 D.window.close();
 // New configuration edge cases and expiry while left open. Each fixture isolated.
 for (const pinCount of [0,1,2,5]) {
   D=dom(read(L+'/home.html').replaceAll('__REPO__','https://github.com/example/synthetic').replaceAll('__CATALOG__','{}'),'https://fixture.invalid/');w=D.window;d=w.document;
   w.matchMedia=()=>({matches:false,addEventListener:()=>{}});w.Date.now=()=>100000;
   let timers=new Map(), seq=0;w.setTimeout=(fn,ms)=>{let id=++seq;timers.set(id,{fn,ms});return id};w.clearTimeout=id=>timers.delete(id);
   let active=feed.slice(0,pinCount).map((r,i)=>i===0?{...r,expires_at:new Date(101000).toISOString()}:r),fdata={...news,carousel:active,announcements:feed.map(r=>r.key===active[0]?.key?active[0]:r)};
   w.fetch=async()=>respond(fdata);w.eval(read(L+'/features.js')+'\nwindow.__testLibrary=library;');await w.__testLibrary.news([],false,false,'https://github.com/example/synthetic');
   await check('home '+pinCount+' curated item(s) startup',()=>{let c=d.getElementById('announcement-carousel');assert.equal(c.hidden,!pinCount);if(pinCount)assert.equal(c.querySelector('.announcement-controls').hidden,pinCount===1);assert.equal([...timers.values()].some(t=>t.ms===6500),pinCount>=2)});
   await check('home '+pinCount+' expiry handles open page',()=>{if(!pinCount)return;w.Date.now=()=>102000;let timer=[...timers.values()].find(t=>t.ms===1100);assert(timer,'expiry timer absent');timer.fn();let c=d.getElementById('announcement-carousel');assert.equal(c.hidden,pinCount===1);assert.equal(c.querySelector('.announcement-controls').hidden,pinCount<=2);assert(![...d.querySelectorAll('.announcement-entry')].some(el=>el.dataset.announcement===active[0].key))});
   D.window.close();
 }
 assert.deepEqual(fails,[]);
});
