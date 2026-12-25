/* Real Chromium verifies browser form CSRF, CSP navigation, secure-cookie semantics and UI
 * logout around the real Worker. GitHub exchanges are synthetic, DNS forbidden except loopback. */
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),fsp=fs.promises,os=require('node:os'),http=require('node:http'),{gzipSync}=require('node:zlib'),{pathToFileURL}=require('node:url');
const {launch,until,pause,CHROME,APP,ROOT}=require('./browser.cjs');
const origin='https://fixture-browser.dad.ac.cn';
test('GitHub login form and logout through real browser, no real provider access',{skip:!CHROME?'Chromium unavailable':false,timeout:60000},async t=>{
 const temp=await fsp.mkdtemp(path.join(os.tmpdir(),'owner-oauth-browser-'));
 const worker=(await import(pathToFileURL(path.join(ROOT,'deploy/owner-dashboard/worker.mjs')).href)).default;
 const release='c'.repeat(32);
 const blobs={shell:'owner-dashboard.html',css:'owner-dashboard.css',js:'owner-dashboard.js'};
 let reads=0,provider=null,posts=0,logout=0,receivedQuery='',authCookies=[],serverErr=null;
 const manifest={version:1,slot:'a',release,generatedAt:'2000-01-02T12:00:00Z',available:['shell','css','js','report','snapshot','history'],reportScriptHashes:['sha256-'+'A'.repeat(43)+'='],summary:{stars:17}};
 const env={OWNER_AUTH_MODE:'github',OWNER_ORIGIN:origin,OWNER_GITHUB_ID:'777',OWNER_GITHUB_CLIENT_ID:'browser-fixture-id',OWNER_GITHUB_CLIENT_SECRET:'browser-fixture-not-secret',OWNER_SESSION_KEY:'4a'.repeat(32),OWNER_REPORTS:{
  get:async()=>{reads++;return {...manifest}},getWithMetadata:async key=>{reads++;const k=key.split('/').pop();return {metadata:{release},value:new Response(gzipSync(blobs[k]?fs.readFileSync(path.join(APP,blobs[k])):'{}')).body}}
 }};
 t.mock.method(globalThis,'fetch',async (url,opts)=>{
  assert.equal(opts.redirect,'manual');
  if(url==='https://github.com/login/oauth/access_token'){assert.equal(opts.body.get('redirect_uri'),origin+'/auth/callback');assert.equal(opts.body.get('code'),'fixture_browser_code');return Response.json({access_token:'synthetic_test_token_0000',scope:'',token_type:'bearer'});}
  assert.equal(url,'https://api.github.com/user');return Response.json({id:777,type:'User'},{headers:{'X-OAuth-Scopes':''}});
 });
 const s=http.createServer(async (req,res)=>{try{
   const headers=new Headers(req.headers);if(req.headers.origin===local)headers.set('Origin',origin);
   if(req.url==='/auth/login'){posts++;assert.equal(req.method,'POST');assert.equal(req.headers.origin,local);}
   if(req.url==='/auth/logout'){logout++;assert.equal(req.method,'POST');assert.equal(req.headers.origin,local);}
   if(req.url.startsWith('/auth/callback'))receivedQuery=req.url;
   const response=await worker.fetch(new Request(origin+req.url,{method:req.method,headers}),env,{});
   const outgoing={};for(const [key,value] of response.headers)if(key!=='set-cookie')outgoing[key]=value;
   const cookies=response.headers.getSetCookie();if(cookies.length){outgoing['set-cookie']=cookies;authCookies.push(...cookies);}
   if(req.url==='/auth/login'&&response.status===303)provider=new URL(outgoing.location);
   res.writeHead(response.status,outgoing);res.end(Buffer.from(await response.arrayBuffer()));
 }catch(e){serverErr=e;res.writeHead(500).end();}});
 await new Promise(r=>s.listen(0,'127.0.0.1',r));const local='http://127.0.0.1:'+s.address().port;
 let p;
 try{
   const b=launch(path.join(temp,'chrome'));p=b.p;const {send,securityErrors}=b;
   const {targetId}=await send('Target.createTarget',{url:'about:blank'}),{sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
   for(const k of ['Runtime.enable','Page.enable','Log.enable','Network.enable'])await send(k,{},sessionId);
   const ev=async expression=>{const v=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true},sessionId);if(v.exceptionDetails)throw Error(v.exceptionDetails.text);return v.result.value;};
   const ck=(x,n)=>until(()=>ev(x),n,12000);
   await send('Page.navigate',{url:local+'/'},sessionId);await ck('!!document.querySelector("form button")','data-free login screen');
   assert.equal(reads,0);await ev('document.querySelector("form button").click()');
   await until(()=>provider||serverErr,'same-origin form submitted');if(serverErr)throw serverErr;assert.equal(posts,1);assert.equal(provider.origin,'https://github.com');assert.equal(reads,0);
   // DNS intentionally prevents live GitHub. The browser must have attempted the
   // fixed authorize navigation and stored the HttpOnly state cookie anyway.
   await until(async()=>{const v=await send('Network.getCookies',{urls:[local+'/']},sessionId);return v.cookies.some(c=>c.name==='__Host-owner_oauth'&&c.httpOnly&&c.secure);},'browser stored secure oauth state');
   await until(async()=>{try{return !(await ev('location.href')).startsWith(local);}catch{return false;}},'browser left local form for fixed provider');
   assert.deepEqual(securityErrors.filter(x=>/form-action|Refused to send form/i.test(x)),[],'login redirect CSP');
   await send('Page.navigate',{url:local+'/auth/callback?code=fixture_browser_code&state='+provider.searchParams.get('state')+'&iss='+encodeURIComponent('https://github.com/login/oauth')},sessionId);await ck('document.getElementById("content")?.innerText.includes("17")','signed in and rendered real UI');
   if(serverErr)throw serverErr;assert.match(receivedQuery,/^\/auth\/callback\?/);assert.equal(await ev('location.search'),"");assert.equal(await ev('document.cookie'),"");
   const {cookies}=await send('Network.getCookies',{urls:[local+'/']},sessionId);assert(cookies.some(c=>c.name==='__Host-owner_session'&&c.httpOnly&&c.secure));assert(!cookies.some(c=>c.name==='__Host-owner_oauth'));
   await ck('!document.getElementById("owner-logout").hidden','logout visible only after GitHub auth');await ev('document.getElementById("owner-logout").click()');
   await ck('!!document.querySelector("form button")','logout returned to private login');assert.equal(logout,1);assert.equal((await send('Network.getCookies',{urls:[local+'/']},sessionId)).cookies.some(c=>c.name==='__Host-owner_session'),false);
   provider=null;await ev('document.querySelector("form button").click()');
   await until(()=>provider||serverErr,'second local mock sign-in');
   await until(async()=>{const v=await send('Network.getCookies',{urls:[local+'/']},sessionId);return v.cookies.some(c=>c.name==='__Host-owner_oauth');},'second state cookie');
   await send('Page.navigate',{url:local+'/auth/callback?code=fixture_browser_code&state='+provider.searchParams.get('state')+'&iss='+encodeURIComponent('https://github.com/login/oauth')},sessionId);
   await ck('document.getElementById("content")?.innerText.includes("17")','second identity check');
   // A sleeping/continuously open browser must discard already-loaded content on expiry.
   await ev('Date.now=(()=>{const old=Date.now;return ()=>old()+3601000})() ; document.dispatchEvent(new Event("visibilitychange"));');
   await ck('document.getElementById("status")?.innerText.includes("需要维护者身份验证") && document.getElementById("content")?.innerText==="" && document.getElementById("report-host")?.hidden','browser expiry clears prior data');
   // The simulated browser clock did not advance the server trial; remove its synthetic cookie for the next anonymous direct-route test.
   await send('Network.clearBrowserCookies',{},sessionId);
   const n=reads;await send('Page.navigate',{url:local+'/report/'},sessionId);await pause(500);assert.equal(reads,n);assert(authCookies.some(x=>x.startsWith('__Host-owner_session=;')));
   if(serverErr)throw serverErr;
   console.log('Browser: form submit, HttpOnly state and session cookies, fixed OAuth redirect, clean callback, private summary, same-origin logout, direct report denied.');
 }finally{
   if(p){const done=new Promise(r=>p.once('exit',r));p.kill('SIGTERM');await Promise.race([done,pause(3000)]);}s.closeAllConnections();await new Promise(r=>s.close(r));await fsp.rm(temp,{recursive:true,force:true,maxRetries:3,retryDelay:100});
 }
});
