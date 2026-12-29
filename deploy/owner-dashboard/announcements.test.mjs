import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash,createHmac,generateKeyPairSync,randomBytes,verify} from "node:crypto";
import worker from "./worker.mjs";
import {announcementCsrf} from "./github-auth.mjs";
import {validateConfig,validURL} from "./announcements.mjs";
const origin="https://stats.dad.ac.cn", endpoint="/api/v1/announcements", key="aa".repeat(32);
const fixture={OWNER_AUTH_MODE:"github",OWNER_ORIGIN:origin,OWNER_GITHUB_ID:"114509813",OWNER_GITHUB_CLIENT_ID:"fixture-client-id",
 OWNER_GITHUB_CLIENT_SECRET:"fixture-secret-not-real",OWNER_SESSION_KEY:key,ANNOUNCEMENTS_ENABLED:"1",ANNOUNCEMENTS_CREATE_PR:"1",
 ANNOUNCEMENTS_GITHUB_APP_ID:"100",ANNOUNCEMENTS_GITHUB_INSTALLATION_ID:"200",ANNOUNCEMENTS_GITHUB_PRIVATE_KEY:"-----BEGIN FAKE"};
const repo="CHNragdoll/anki-pipeline", github="https://api.github.com", base=github+"/repos/"+repo;
const file="scripts/library/announcements.json", main="a".repeat(40), oldTree="b".repeat(40), newTree="c".repeat(40), newCommit="d".repeat(40);
function cookie(env=fixture,extend={}){
 const now=Math.floor(Date.now()/1000),payload=Buffer.from(JSON.stringify({v:1,purpose:"session",origin:env.OWNER_ORIGIN,client:env.OWNER_GITHUB_CLIENT_ID,sub:env.OWNER_GITHUB_ID,iat:now,exp:now+3600,sid:randomBytes(32).toString("base64url"),...extend})).toString("base64url");
 return "__Host-owner_session=v1."+payload+"."+createHmac("sha256",Buffer.from(key,"hex")).update("owner-github-v1."+payload).digest("base64url");
}
function req(env,session,method="GET",body,headers={},route=endpoint,at=origin){
 return worker.fetch(new Request(at+route,{method,headers:{Cookie:session,...headers},...(body===undefined?{}:{body:JSON.stringify(body)})}),env,{});
}
const hash=raw=>createHash("sha1").update("blob "+raw.length+"\0").update(raw).digest("hex");
const empty={version:1,manual:[],carousel:[]};
const makeRow=(id,more={})=>({id,category:"公告",title:id,summary:"plain <b>text</b>",href:"",created_at:new Date().toISOString(),expires_at:null,discussion:null,hidden:false,...more});
const body={version:1,manual:[makeRow("fixture")],carousel:["site:fixture"]};
const successPayload={version:1,manual:[...body.manual],carousel:[...body.carousel]};
test("JS schema bounds, unsafe URL and dedup validation",()=>{
 for(const x of ["https://stats.dad.ac.cn./","https://STATS.dad.ac.cn","https://127.0.0.1/","https://example.invalid:0443/","https://example.invalid:","javascript:alert(1)","//evil.example","/\\evil.example"])assert.equal(validURL(x),false,x);
 for(const x of ["","/catalog/annual2027/","https://github.com/CHNragdoll/anki-pipeline/","https://example.invalid:443/"])assert.equal(validURL(x),true,x);
 assert.doesNotThrow(()=>validateConfig(body));
 for(const bad of [{...empty,extra:1},{...body,manual:[makeRow("fixture"),makeRow("fixture")]},{...body,carousel:["site:no"]},
   {...body,manual:[makeRow("fixture",{title:"\ufeff"})]},{...body,manual:[makeRow("fixture",{hidden:true})]},
   {...body,manual:[makeRow("fixture",{discussion:7})],carousel:["discussion:7"]}])assert.throws(()=>validateConfig(bad));
});
test("announcement write denial precedes all public GitHub or private report storage requests",async t=>{
 let fetches=0,reads=0;t.mock.method(globalThis,"fetch",async()=>{fetches++;throw Error("unexpected");});
 const env={...fixture,OWNER_REPORTS:{get(){reads++;throw Error("private");}}},session=cookie(env),csrf=await announcementCsrf(new Request(origin+endpoint,{headers:{Cookie:session}}),env);
 const headers={Origin:origin,"Content-Type":"application/json","X-Announcement-CSRF":csrf};
 const payload={baseSha:main,fileSha:"e".repeat(40),config:empty};
 async function denied(status,{method="POST",at=origin,route=endpoint,head=headers,value=payload,settings=env,sessionValue=session}={}){
  const r=await req(settings,sessionValue,method,["GET","HEAD"].includes(method)?undefined:value,head,route,at);
  assert.equal(r.status,status);assert.match(r.headers.get("Cache-Control"),/no-store/);assert.equal(r.headers.get("Access-Control-Allow-Origin"),null);
  assert.equal(fetches,0);assert.equal(reads,0);
 }
 await denied(403,{sessionValue:""});await denied(403,{sessionValue:session+"x"});await denied(403,{sessionValue:cookie(env,{iat:0,exp:3600})});
 await denied(403,{at:"https://evil.dad.ac.cn"});await denied(403,{head:{...headers,Origin:"https://kaoyan.dad.ac.cn"}});await denied(403,{head:{...headers,Origin:"null"}});
 await denied(403,{head:{"Content-Type":"application/json","X-Announcement-CSRF":csrf}});await denied(403,{sessionValue:cookie(env)});await denied(403,{head:{...headers,"Sec-Fetch-Site":"same-site"}});
 await denied(403,{route:endpoint+"?path=anything"});await denied(405,{method:"OPTIONS"});
 await denied(405,{route:"/report/"});await denied(405,{route:"/ui/owner-dashboard.js"});await denied(405,{route:"/api/v1/generic"});await denied(405,{route:"/api/v1%2Fannouncements"});
 await denied(415,{head:{...headers,"Content-Type":"application/x-www-form-urlencoded"}});await denied(413,{head:{...headers,"Content-Length":"1000000"}});
 await denied(400,{value:{...payload,baseSha:"bad"}});await denied(400,{value:{...payload,repo:"outside"}});await denied(400,{value:{...payload,config:{...empty,private:1}}});
 await denied(400,{value:{...payload,config:{...empty,manual:[makeRow("fixture",{summary:"x".repeat(100000)})]}}});
 await denied(503,{settings:{...env,ANNOUNCEMENTS_ENABLED:"0"}});await denied(503,{settings:{...env,ANNOUNCEMENTS_CREATE_PR:"0"}});
 await denied(403,{settings:{...env,OWNER_GITHUB_ID:"123"}});
});
async function setup(t,{modern=true,broad=false,badRepo=false,badOwner=false,prFails=false}={}){
 const {privateKey,publicKey}=generateKeyPairSync("rsa",{modulusLength:2048});
 const env={...fixture,ANNOUNCEMENTS_GITHUB_PRIVATE_KEY:privateKey.export({type:modern?"pkcs1":"pkcs8",format:"pem"}),OWNER_REPORTS:{get(){assert.fail("private report read")}}};
 const session=cookie(env),csrf=await announcementCsrf(new Request(origin+endpoint,{headers:{Cookie:session}}),env);
 const headers={Origin:origin,"Content-Type":"application/json","X-Announcement-CSRF":csrf};
 const raw=Buffer.from(JSON.stringify(empty,null,2)+"\n"),fileSha=hash(raw),token=modern?"ghs_100_"+("x".repeat(900))+".eyJhbGciOiJSUzI1NiJ9."+("z".repeat(1000)):"ghs_"+("q".repeat(40));
 const readToken="ghs_100_read_"+"r".repeat(40),calls=[];let desired,branch,prNumber,refWrites=0,prWrites=0,revokes=0,mint=0,readRevokes=0,readMint=0;
 t.mock.method(globalThis,"fetch",async (url,opt={})=>{
  const method=opt.method||"GET",payload=opt.body?JSON.parse(opt.body):null;
  calls.push({url,method,payload});assert.equal(opt.redirect,"manual");const json=(v,s=200)=>Response.json(v,{status:s});
  if(url===base+"/git/ref/heads/main"){assert([readToken,token].some(x=>opt.headers.Authorization==="Bearer "+x));return json({ref:"refs/heads/main",object:{type:"commit",sha:main}});}
  if(url===base+"/contents/"+file+"?ref="+main){assert.equal(opt.headers.Authorization,"Bearer "+readToken);return json({path:file,type:"file",sha:fileSha,size:raw.length,encoding:"base64",content:raw.toString("base64")});}
  if(url==="https://kaoyan.dad.ac.cn/library/news.json"){assert.equal(opt.headers.Authorization,undefined);return json({announcementVersion:1,discussionSyncAvailable:true,announcementConfigSha:fileSha,discussions:[{number:7,title:"GitHub",created_at:"2026-01-01T00:00:00Z"}]});}
  if(url.startsWith(base+"/pulls?")&&!url.includes("&head=")){assert.equal(opt.headers.Authorization,"Bearer "+readToken);return json([]);}
  if(url===github+"/app/installations/200/access_tokens"){
   const mode=payload?.permissions?.contents,read=mode==="read";assert(["read","write"].includes(mode));if(read)readMint++;else mint++;
   assert.deepEqual(payload,{repository_ids:[1388968708],permissions:{contents:mode,pull_requests:mode}});
   const jwt=opt.headers.Authorization.slice(7).split(".");assert.equal(jwt.length,3);assert(verify("RSA-SHA256",Buffer.from(jwt[0]+"."+jwt[1]),publicKey,Buffer.from(jwt[2],"base64url")));
   assert.equal(JSON.parse(Buffer.from(jwt[1],"base64url")).iss,"100");
   return json({token:read?readToken:token,expires_at:new Date(Date.now()+1800000).toISOString(),
    repositories:[{id:!read&&badRepo?1:1388968708,owner:{id:!read&&badOwner?1:114509813},full_name:repo}],permissions:{contents:mode,pull_requests:mode,metadata:"read",...(!read&&broad?{administration:"write"}:{})}});
  }
  if(url===github+"/installation/token"&&method==="DELETE"){if(opt.headers.Authorization==="Bearer "+readToken)readRevokes++;else {assert.equal(opt.headers.Authorization,"Bearer "+token);revokes++;}return new Response(null,{status:204});}
  assert.equal(opt.headers.Authorization,"Bearer "+token);
  if(url===base+"/git/commits/"+main)return json({sha:main,tree:{sha:oldTree}});
  if(url===base+"/git/blobs"){desired=hash(Buffer.from(payload.content,"base64"));assert.equal(JSON.parse(Buffer.from(payload.content,"base64")).manual[0].title,"fixture");return json({sha:desired},201);}
  if(url===base+"/git/trees"){assert.deepEqual(payload,{base_tree:oldTree,tree:[{path:file,mode:"100644",type:"blob",sha:desired}]});return json({sha:newTree},201);}
  if(url.startsWith(base+"/git/ref/heads/announcement-publish/"))return branch?json({ref:"refs/heads/"+branch,object:{type:"commit",sha:newCommit}}):json({},404);
  if(url===base+"/git/commits/"+newCommit)return json({sha:newCommit,tree:{sha:newTree},parents:[{sha:main}]});
  if(url===base+"/git/commits"&&method==="POST"){assert.equal(payload.tree,newTree);assert.deepEqual(payload.parents,[main]);return json({sha:newCommit,tree:{sha:newTree},parents:[{sha:main}]},201);}
  if(url===base+"/git/refs"&&method==="POST"){assert.match(payload.ref,/^refs\/heads\/announcement-publish\/[a-f0-9]{24}$/);branch=payload.ref.slice(11);assert.equal(payload.sha,newCommit);refWrites++;return json({ref:payload.ref,object:{sha:newCommit}},201);}
  const pr=()=>({number:42,base:{ref:"main"},head:{ref:branch,sha:newCommit}});
  if(url.startsWith(base+"/pulls?")&&url.includes("&head="))return json(prNumber?[pr()]:[]);
  if(url===base+"/pulls"&&method==="POST"){assert.equal(payload.head,branch);assert.equal(payload.base,"main");prWrites++;if(prFails)return json({},503);prNumber=42;return json(pr(),201);}
  assert.fail("unexpected API request "+method+" "+url);
 });
 return {env,session,headers,payload:{baseSha:main,fileSha,config:successPayload},fileSha,calls,token,counts:()=>({refWrites,prWrites,revokes,mint,readRevokes,readMint})};
}
test("new GitHub installation token and deterministic one-file candidate with idempotent retry",async t=>{
 const f=await setup(t);
 const read=await req(f.env,f.session);assert.equal(read.status,200);
 const x=await read.json();assert.equal(x.fileSha,f.fileSha);assert.equal(x.liveSha,f.fileSha);assert.equal(x.publishingEnabled,true);assert(!JSON.stringify(x).includes(f.token));
 const stale=await req(f.env,f.session,"POST",{...f.payload,baseSha:"f".repeat(40)},f.headers);assert.equal(stale.status,409);assert.equal(f.counts().mint,0);
 const unchanged=await req(f.env,f.session,"POST",{...f.payload,config:empty},f.headers);assert.equal(unchanged.status,200);assert.equal((await unchanged.json()).state,"unchanged");assert.equal(f.counts().mint,0);
 for(let i=0;i<2;i++){
  const r=await req(f.env,f.session,"POST",f.payload,f.headers);assert.equal(r.status,202);
  const b=await r.json();assert.equal(b.state,"awaiting_review");assert.equal(b.pullRequestUrl,"https://github.com/"+repo+"/pull/42");assert(!JSON.stringify(b).includes(f.token));
 }
 assert.deepEqual(f.counts(),{refWrites:1,prWrites:1,revokes:2,mint:2,readRevokes:5,readMint:5});
 assert(!f.calls.some(c=>c.method==="PATCH"||c.url.endsWith("/merge")));
});
test("legacy GitHub token, PR failure returns recoverable compare, not false publication",async t=>{
 const f=await setup(t,{modern:false,prFails:true});
 const r=await req(f.env,f.session,"POST",f.payload,f.headers);assert.equal(r.status,202);
 const b=await r.json();assert.equal(b.state,"candidate_created");assert.match(b.compareUrl,/^https:\/\/github.com\/CHNragdoll\/anki-pipeline\/compare\/main\.\.\.announcement-publish\/[a-f0-9]{24}\?expand=1$/);
 assert.deepEqual(f.counts(),{refWrites:1,prWrites:1,revokes:1,mint:1,readRevokes:1,readMint:1});
});
for(const variant of [{broad:true},{badRepo:true},{badOwner:true}]){
 test("reject over-scoped or wrong installation "+JSON.stringify(variant),async t=>{
  const f=await setup(t,variant);
  const r=await req(f.env,f.session,"POST",f.payload,f.headers);assert.equal(r.status,503);assert.equal(f.counts().refWrites,0);assert.equal(f.counts().prWrites,0);
 });
}
