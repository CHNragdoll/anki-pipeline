import test from 'node:test';import assert from 'node:assert/strict';import {gzipSync} from 'node:zlib';import worker,{files} from './worker.mjs';
const release="a".repeat(32), addr="me@example.invalid", ctx={access:{aud:"fixture-aud",getIdentity:async()=>({email:addr})}};
function fixture(){const state={reads:0,tag:release,slot:"a"};return [state,{OWNER_AUTH_MODE:'access',OWNER_EMAIL:addr,OWNER_ACCESS_AUD:"fixture-aud",OWNER_REPORTS:{
  get:async id=>{state.reads++;assert.equal(id,"owner/v1/current");return {version:1,slot:state.slot,release,generatedAt:"2026-01-02T03:04:05Z",available:Object.keys(files).filter(x=>x!=="ga4"),reportScriptHashes:["sha256-"+"A".repeat(43)+"="],summary:{stars:42,arbitrary:1},reportBytes:356};},
  getWithMetadata:async id=>{state.reads++;assert.match(id,/^owner\/v1\/slot-a\/[^/]+$/);return {value:new Response(gzipSync("sample")).body,metadata:{release:state.tag}}}
}}]}
function req(path,method="GET"){return new Request("https://owner.example.invalid"+path,{method});}
test("owner gate applies before storage for every route, no cross-user cache",async()=>{
 const [s,env]=fixture();
 for(const path of ["/","/analystic/","/report/","/report/history.json","/ui/owner-dashboard.js","/api/v1/manifest",...Object.keys(files).map(x=>"/api/v1/"+x),"/unknown"]){
   for(const method of ["GET","HEAD"]){for(const notOwner of [{},{access:{...ctx.access,aud:"different"}},{access:{...ctx.access,getIdentity:async()=>({email:"other@example.invalid"})}}]){
   const r=await worker.fetch(req(path,method),env,notOwner);assert.equal(r.status,403);assert.equal(await r.text(),"");assert.match(r.headers.get("Cache-Control"),/no-store/);assert.equal(s.reads,0);}
 }}
 const ok=await worker.fetch(req("/report/"),env,ctx);assert.equal(await ok.text(),"sample");assert.match(ok.headers.get("Content-Security-Policy"),/script-src 'sha256-/);
 const before=s.reads;const denied=await worker.fetch(req("/report/"),env,{});assert.equal(denied.status,403);assert.equal(s.reads,before);
});
test("missing, stale generation, invalid path and method, metadata exposure",async()=>{
 const [s,env]=fixture();
 assert.equal((await worker.fetch(req("/api/v1/ga4"),env,ctx)).status,404);
 assert.equal((await worker.fetch(req("/api/v1/typo"),env,ctx)).status,404);
 assert.equal((await worker.fetch(req("/report/","POST"),env,ctx)).status,405);
 const m=await (await worker.fetch(req("/api/v1/manifest"),env,ctx)).json();assert(!m.release&&!m.reportScriptHashes&&!m.slot);assert.deepEqual(m.summary,{stars:42});
 assert.equal(await (await worker.fetch(req("/ui/owner-dashboard.js","HEAD"),env,ctx)).text(),"");
 s.tag="b".repeat(32);const mismatch=await worker.fetch(req("/report/"),env,ctx);assert.equal(mismatch.status,503);assert.equal(await mismatch.text(),"");
 s.slot="other";assert.equal((await worker.fetch(req("/"),env,ctx)).status,503);
});

test("partition routes require owner, exact active hash and verified metadata",async()=>{
 const hash="c".repeat(64),path="/api/v1/cloudflare-part/"+hash,[s,env]=fixture(),original=env.OWNER_REPORTS.get;
 env.OWNER_REPORTS.get=async id=>({...await original(id),cloudflareParts:[hash]});
 env.OWNER_REPORTS.getWithMetadata=async id=>{s.reads++;assert.equal(id,"owner/v1/cloudflare-parts/"+hash);return {value:new Response(gzipSync('{"version":1,"table":"dimensions","rows":[]}')).body,metadata:{sha256:s.tag}};};
 assert.equal((await worker.fetch(req(path),env,{})).status,403);assert.equal(s.reads,0);
 assert.equal((await worker.fetch(req(path,"POST"),env,ctx)).status,405);
 assert.equal((await worker.fetch(req("/api/v1/cloudflare-part/"+"d".repeat(64)),env,ctx)).status,404);
 assert.equal((await worker.fetch(req(path),env,ctx)).status,503);
 s.tag=hash;const result=await worker.fetch(req(path),env,ctx);
 assert.equal(result.status,200);assert.equal((await result.json()).table,"dimensions");assert.match(result.headers.get("Cache-Control"),/no-store/);
 assert.equal((await worker.fetch(req(path,"HEAD"),env,ctx)).status,200);
 assert.equal((await worker.fetch(req("/api/v1/cloudflare-part/../x"),env,ctx)).status,404);
});
