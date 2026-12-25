import test from "node:test";
import assert from "node:assert/strict";
import {gzipSync} from "node:zlib";
import {createHash} from "node:crypto";
import worker,{files} from "./worker.mjs";
const origin="https://fixture-auth.dad.ac.cn", origin2="https://fixture-alias.dad.ac.cn";
const env={OWNER_AUTH_MODE:"github",OWNER_ORIGIN:origin,OWNER_GITHUB_ID:"123456",OWNER_GITHUB_CLIENT_ID:"fixture-client-id",OWNER_GITHUB_CLIENT_SECRET:"fixture-only-not-secret-000",OWNER_SESSION_KEY:"1a".repeat(32)};
const stateName="__Host-owner_oauth",sessionName="__Host-owner_session";
const routes=["/","/analystic/","/analystic","/ui/owner-dashboard.css","/ui/owner-dashboard.js","/report/","/report/snapshot.json","/report/history.json","/api/v1/manifest",...Object.keys(files).map(k=>"/api/v1/"+k),"/other"];
function setup(t){
 const s={reads:0,calls:[],userId:123456,scope:"",scopeHeader:"",opts:{},consumed:new Set()};
 const local={...env,OWNER_EMAIL:"owner@example.invalid",OWNER_ACCESS_AUD:"fake-aud",OWNER_REPORTS:{get:async()=>{s.reads++;return {version:1,slot:"a",release:"a".repeat(32),generatedAt:"2000-01-02T12:00:00Z",available:Object.keys(files),reportScriptHashes:["sha256-"+"A".repeat(43)+"="],summary:{stars:17}};},getWithMetadata:async()=>{s.reads++;return {value:new Response(gzipSync("SYNTHETIC")).body,metadata:{release:"a".repeat(32)}};}}};
 const clock=t.mock.method(Date,"now",()=>946814400000);
 t.mock.method(globalThis,"fetch",async(url,o)=>{
  s.calls.push([url,o]);assert.equal(o.redirect,"manual");assert(o.signal instanceof AbortSignal);
  if(s.opts.throwFetch)throw Error("synthetic error");
  if(url==="https://github.com/login/oauth/access_token"){
   assert.equal(o.method,"POST");assert.equal(o.headers["User-Agent"],"Anki-Pipeline-Owner-Identity");assert(o.body instanceof URLSearchParams);assert.equal(o.body.get("redirect_uri"),origin+"/auth/callback");assert.equal(o.body.get("client_id"),env.OWNER_GITHUB_CLIENT_ID);assert.equal(o.body.get("client_secret"),env.OWNER_GITHUB_CLIENT_SECRET);assert.equal(o.body.get("code_verifier").length,43);
   if(s.opts.providerResponse)return s.opts.providerResponse;
   const code=o.body.get("code");if(s.consumed.has(code))return Response.json({error:"bad_verification_code"});
   s.consumed.add(code);return Response.json({token_type:"bearer",access_token:"fixture-token-not-real-001".replace(/-/g,"_"),scope:s.scope,refresh_token:"fixture-refresh-discard",...s.opts.token});
  }
  assert.equal(url,"https://api.github.com/user");assert.equal(o.method,"GET");assert.match(o.headers.Authorization,/^Bearer /);return Response.json({id:s.userId,type:"User",login:s.opts.login||"fixture-login",...s.opts.user},{headers:s.opts.omitScope?{}:{"X-OAuth-Scopes":s.scopeHeader}});
 });
 async function req(path,{method="GET",at=origin,headers={},cookie,settings=local}={}){
  if(cookie)headers={...headers,Cookie:cookie};
  const r=await worker.fetch(new Request(at+path,{method,headers}),settings,{access:{aud:"fake-aud",getIdentity:async()=>({email:"owner@example.invalid"})}});
  assert.match(r.headers.get("Cache-Control"),/no-store/);assert.match(r.headers.get("Cache-Control"),/no-transform/);assert.equal(r.headers.get("Referrer-Policy"),r.headers.get("X-Owner-Login")==="github-identity-only-v1"?"same-origin":"no-referrer");
  assert.equal(r.headers.get("Access-Control-Allow-Origin"),null);return r;
 }
 async function begin(){
  const res=await req("/auth/login",{method:"POST",headers:{Origin:origin}});
  assert.equal(res.status,303);const href=new URL(res.headers.get("Location"));assert.equal(href.origin,"https://github.com");assert.equal(href.pathname,"/login/oauth/authorize");assert.equal(href.searchParams.get("redirect_uri"),origin+"/auth/callback");assert.equal(href.searchParams.get("scope"),"offline_access");assert.equal(href.searchParams.get("code_challenge_method"),"S256");
  // Cookie flags and fixed redirect; no sensitive contents in response HTML.
  const cookie=res.headers.getSetCookie()[0];assert.match(cookie,/^__Host-owner_oauth=v1\./);assert.match(cookie,/Path=\/; Secure; HttpOnly; SameSite=Lax; Max-Age=300$/);assert(!cookie.includes("Domain="));
  const nameval=cookie.split(";")[0],state=href.searchParams.get("state");
  const flow=JSON.parse(Buffer.from(nameval.split(".")[1],"base64url").toString());
  assert.equal(flow.state,state);assert.equal(href.searchParams.get("code_challenge"),createHash("sha256").update(flow.verifier).digest("base64url"));
  assert(!href.href.includes(flow.verifier));assert.equal(s.reads,0);
  return {cookie:nameval,state,flow,callback:"/auth/callback?code=fixture_code_"+state.slice(0,8)+"&state="+state};
 }
 async function complete(flow,cookie=flow.cookie){
  const res=await req(flow.callback,{cookie});const out=res.headers.getSetCookie();
  return {res,out,session:out.find(x=>x.startsWith(sessionName+"=v1."))?.split(";")[0]};
 }
 return {s,local,req,begin,complete,clock};
}
test("anonymous direct GET/HEAD, alternate hosts, invalid configuration, forged Access, cookies and provider headers never touch storage",async t=>{
 const {s,local,req}=setup(t);
 for(const path of routes)for(const method of ["GET","HEAD"]){
  const r=await req(path,{method,headers:{"Cf-Access-Authenticated-User-Email":"owner@example.invalid","X-User-ID":"123456",Authorization:"Bearer fake",Cookie:sessionName+"=fake"}});
  assert.equal(r.status,path==="/"||path.startsWith("/analystic")?200:403);if(method==="HEAD"||r.status===403)assert.equal(await r.text(),"");else assert.match(await r.text(),/使用 GitHub 登录/);
  assert.equal(s.reads,0);assert.equal(s.calls.length,0);
 }
 for(const settings of [{...local,OWNER_AUTH_MODE:""},{...local,OWNER_AUTH_MODE:"unexpected"},{...local,OWNER_GITHUB_ID:123456},{...local,OWNER_SESSION_KEY:"too-short"},{...local,OWNER_ORIGIN:"https://kaoyan.dad.ac.cn"},{...local,OWNER_GITHUB_CLIENT_SECRET:""}])assert.equal((await req("/",{settings})).status,403);
 assert.equal((await req("/",{at:origin2})).status,403);assert.equal((await req("/auth/login",{at:origin2,method:"POST",headers:{Origin:origin2}})).status,403);
 assert.equal((await req("/auth/login",{method:"GET"})).status,405);
 for(const Origin of ["","https://evil.example.invalid",origin2])assert.equal((await req("/auth/login",{method:"POST",headers:{Origin}})).status,403);
 assert.equal(s.reads,0);assert.equal(s.calls.length,0);
});
test("positive fixed flow, no wider scopes, secret/state isolation, signed session, expiry, logout and code replay",async t=>{
 const {s,local,req,begin,complete,clock}=setup(t);
 const flow=await begin();s.opts.login="changed_mutable_login";const {res,session,out}=await complete(flow);
 assert.equal(res.status,303);assert.equal(res.headers.get("Location"),"/");assert.equal(await res.text(),"");assert(session);assert.match(out.find(x=>x.startsWith(sessionName+"=")),/Path=\/; Secure; HttpOnly; SameSite=Lax; Max-Age=3600$/);assert(out.some(x=>x.startsWith(stateName+"=;")&&x.endsWith("Max-Age=0")));
 assert.equal(s.calls.length,2);assert.equal(s.reads,0);assert(!session.includes("fixture_token"));assert(!session.includes("fixture-refresh-discard"));
 const manifest=await (await req("/api/v1/manifest",{cookie:session})).json();assert.equal(manifest.authentication,"github");assert.equal(manifest.sessionExpiresAt,946814400000+3600000);assert.equal(manifest.summary.stars,17);
 for(const path of ["/report/","/api/v1/history","/ui/owner-dashboard.css","/report/snapshot.json"]){assert.equal(await (await req(path,{cookie:session})).text(),"SYNTHETIC");assert.equal(await (await req(path,{cookie:session,method:"HEAD"})).text(),"");}
 const reads=s.reads,attempt=(session.slice(0,-4)+"aaaa");
 for(const cookie of [attempt,session+"; "+session,stateName+"="+session.split("=")[1],sessionName+"="+flow.cookie.split("=")[1]])assert.equal((await req("/report/",{cookie})).status,403);
 for(const settings of [{...local,OWNER_GITHUB_ID:"999999"},{...local,OWNER_SESSION_KEY:"33".repeat(32)},{...local,OWNER_GITHUB_CLIENT_ID:"changed-client-id"}])assert.equal((await req("/report/",{cookie:session,settings})).status,403);
 assert.equal((await req("/report/",{cookie:session,at:origin2})).status,403);assert.equal((await req("/report/")).status,403);
 assert.equal(s.reads,reads);
 assert.equal((await complete(flow)).res.status,403,"GitHub single-use code");
 assert.equal((await complete(flow,"")).res.status,403,"state cookie required");
 assert.equal((await req("/auth/logout",{method:"GET",cookie:session})).status,405);
 assert.equal((await req("/auth/logout",{method:"POST",headers:{Origin:origin2},cookie:session})).status,403);
 const loggedOut=await req("/auth/logout",{method:"POST",headers:{Origin:origin},cookie:session});assert.equal(loggedOut.status,204);assert(loggedOut.headers.getSetCookie().some(x=>x.startsWith(sessionName+"=;")&&x.endsWith("Max-Age=0")));assert.equal((await req("/report/")).status,403);
 clock.mock.mockImplementation(()=>946814400000+3600*1000);assert.equal((await req("/report/",{cookie:session})).status,403);assert.equal(s.reads,reads);
});
test("invalid flow parameters, callback code/state replay/mismatch, identity errors and non-owner rejection never read report data",async t=>{
 const {s,req,begin,complete,clock}=setup(t);
 const flow=await begin();
 const badCallbacks=[flow.callback+"&x=1",flow.callback+"&code=duplicate",flow.callback+"&state=duplicate",flow.callback.replace(flow.state,"forged"),flow.callback.replace(/code=[^&]+/,"code=short"),"/auth/callback?error=access_denied&state="+flow.state];
 for(const path of badCallbacks){const r=await req(path,{cookie:flow.cookie});assert.equal(r.status,403);assert(r.headers.getSetCookie().some(x=>x.startsWith(stateName+"=;")));assert.equal(s.calls.length,0);}
 for(const cookie of [flow.cookie+"; "+flow.cookie, flow.cookie.slice(0,-5)+"__aaa",sessionName+"="+flow.cookie.split("=")[1]])assert.equal((await complete(flow,cookie)).res.status,403);
 clock.mock.mockImplementation(()=>946814400000+300*1000);assert.equal((await complete(flow)).res.status,403);clock.mock.mockImplementation(()=>946814400000);
 assert.equal(s.calls.length,0);assert.equal(s.reads,0);
 for(const variant of [{userId:999999},{userId:"123456"},{scope:"repo"},{scope:"read:user"},{scopeHeader:"user:email"},{opts:{omitScope:true}},{opts:{user:{type:"Organization"}}},{opts:{token:{token_type:"NotBearer"}}}]){
   Object.assign(s,{userId:123456,scope:"",scopeHeader:"",opts:{}},variant);const a=await begin(),d=await complete(a);
   assert.equal(d.res.status,403);assert(!d.session);assert.equal(s.reads,0);
 }
 s.opts={throwFetch:true};const failed=await complete(await begin());assert.equal(failed.res.status,503);assert(!failed.session);
 assert.equal((await req("/api/v1/snapshot")).status,403);assert.equal(s.reads,0);
});

test("temporary fixed callback diagnostics and exact public HTML, default off",async t=>{
 const {s,local,req,begin}=setup(t);
 const publicEntry=await req("/");assert.equal(publicEntry.status,200);assert.equal(publicEntry.headers.get("X-Owner-Login"),"github-identity-only-v1");
 assert.equal(createHash("sha256").update(await publicEntry.text()).digest("hex"),"fe2e0feac29971f041de043c7c0543dc1f8527ee6f12ff8ede015bc644d71b4a");
 let f=await begin();
 const def=await req(f.callback.replace(f.state,"bad"),{cookie:f.cookie});
 assert.equal(def.status,403);assert.equal(def.headers.get("X-Owner-Auth-Error"),null);assert(!((await def.text()).includes("callback-state")));
 const debug={...local,OWNER_AUTH_DIAGNOSTICS:"1"};
 for(const [variant,category] of [[{scope:"repo"},"exchange-scope-mismatch"],[{opts:{omitScope:true}},"identity-scope-header-missing"],[{scopeHeader:"user:email"},"identity-scope-mismatch"],[{userId:55555},"identity-not-owner"],[{opts:{throwFetch:true}},"exchange-network"]]){
   Object.assign(s,{userId:123456,scope:"",scopeHeader:"",opts:{}},variant);f=await begin();
   const r=await req(f.callback,{cookie:f.cookie,settings:debug});assert(r.status===403||r.status===503);assert.equal(r.headers.get("X-Owner-Auth-Error"),category);
   const body=await r.text();assert(body.includes(category));for(const sensitive of [f.state,f.flow.verifier,env.OWNER_GITHUB_CLIENT_SECRET,"fixture_token_not_real_001","55555","user:email"])assert(!body.includes(sensitive));
   assert.equal(s.reads,0);
 }
 f=await begin();const invalid=await req(f.callback,{settings:debug});assert.equal(invalid.headers.get("X-Owner-Auth-Error"),"callback-cookie");
 assert.equal((await req("/report/",{settings:debug})).headers.get("X-Owner-Auth-Error"),null);
});

test("RFC 9207 GitHub issuer accepted, duplicate or wrong issuer rejected before exchange",async t=>{
 const {s,req,begin}=setup(t);let f=await begin();
 const issuer=encodeURIComponent("https://github.com/login/oauth");
 for(const query of ["&iss="+issuer+"&iss="+issuer,"&iss=https%3A%2F%2Fexample.invalid","&iss=https%3A%2F%2Fgithub.com%2Flogin%2Foauth%2F","&iss=","&iss="+issuer+"&extra=1"]){
   const r=await req(f.callback+query,{cookie:f.cookie});assert.equal(r.status,403);assert.equal(s.calls.length,0);assert.equal(s.reads,0);
 }
 const r=await req(f.callback+"&iss="+issuer,{cookie:f.cookie});assert.equal(r.status,303);assert.equal(r.headers.get("Location"),"/");assert(r.headers.getSetCookie().some(x=>x.startsWith(sessionName+"=v1.")));assert.equal(s.calls.length,2);
});

test("manual redirect never follows; provider diagnostics fixed by status, content type or parse",async t=>{
 const {s,local,req,begin}=setup(t),debug={...local,OWNER_AUTH_DIAGNOSTICS:"1"};
 for(const [response,suffix] of [
   [new Response(null,{status:302,headers:{Location:"https://example.invalid/"}}),"redirect"],
   [new Response("not allowed",{status:403}),"http-403"],
   [new Response("rate limit",{status:429}),"http-429"],
   [new Response("service unavailable",{status:502}),"http-5xx"],
   [new Response("<html>not JSON</html>"),"content-type"],
   [new Response(new Uint8Array([1,2])),"content-type-missing"],
   [new Response("{",{headers:{"Content-Type":"application/json"}}),"json-parse"],
   [new Response("x".repeat(65537),{headers:{"Content-Type":"application/json"}}),"body-size"]
 ]){
   s.opts={providerResponse:response};const f=await begin(),n=s.calls.length;
   const r=await req(f.callback,{cookie:f.cookie,settings:debug});assert.equal(r.status,503);assert.equal(r.headers.get("X-Owner-Auth-Error"),"exchange-"+suffix);
   assert.equal(s.calls.length,n+1);assert.equal(s.reads,0);assert.equal(s.calls.at(-1)[0],"https://github.com/login/oauth/access_token");
 }
});
