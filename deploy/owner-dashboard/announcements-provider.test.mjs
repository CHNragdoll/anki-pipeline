import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash,createHmac,generateKeyPairSync } from 'node:crypto';
import worker from './worker.mjs';
const owner='https://qa-owner.dad.ac.cn',base='https://api.github.com/repos/CHNragdoll/anki-pipeline', path='scripts/library/announcements.json',news='https://kaoyan.dad.ac.cn/library/news.json';
const baseSha='a'.repeat(40),treeSha='b'.repeat(40),nextTree='c'.repeat(40),nextCommit='d'.repeat(40),newBase='e'.repeat(40);
const token='fixture_only_installation_token';
const hash=raw=>createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex');
const snapshot={version:1,manual:[],carousel:[]};
const raw=Buffer.from(JSON.stringify(snapshot,null,2)+'\n'), sha=hash(raw);
const testTime=Date.now(), created=new Date(testTime).toISOString();
const event={id:'qa-notice',category:'公告',expires_at:null,title:'今晚更新 2028 红宝书（预告）',summary:'仅预告，尚未正式上线',href:'/catalog/annual2027/',created_at:created,discussion:null,hidden:false};
const next={version:1,manual:[event],carousel:['site:qa-notice','discussion:12','discussion:13']};
const rows=[{number:12,title:'Fixture old',created_at:'2026-12-01T00:00:00Z'},{number:13,title:'Fixture new',created_at:'2026-12-16T12:24:14Z'}];
const key=Buffer.from('1a'.repeat(32),'hex');
const {privateKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const pem=privateKey.export({type:'pkcs1',format:'pem'});
const env={
 OWNER_AUTH_MODE:'github',OWNER_ORIGIN:owner,OWNER_GITHUB_ID:'114509813',
 OWNER_GITHUB_CLIENT_ID:'qa-fixture-client',OWNER_GITHUB_CLIENT_SECRET:'qa-fixture-never-production-secret',
 OWNER_SESSION_KEY:key.toString('hex'),ANNOUNCEMENTS_ENABLED:'1',ANNOUNCEMENTS_CREATE_PR:'1',
 ANNOUNCEMENTS_GITHUB_APP_ID:'123',ANNOUNCEMENTS_GITHUB_INSTALLATION_ID:'456',
 ANNOUNCEMENTS_GITHUB_PRIVATE_KEY:pem,
 OWNER_REPORTS:{get:()=>{throw Error('Do not read owner analytics');},getWithMetadata:()=>{throw Error('Do not read owner analytics');}}
};
function session(sid='A'.repeat(43)){
 const now=Math.floor(Date.now()/1000),x={v:1,purpose:'session',origin:owner,client:env.OWNER_GITHUB_CLIENT_ID,sub:env.OWNER_GITHUB_ID,iat:now,exp:now+3600,sid};
 const payload=Buffer.from(JSON.stringify(x)).toString('base64url'),sig=createHmac('sha256',key).update('owner-github-v1.'+payload).digest('base64url');
 return '__Host-owner_session=v1.'+payload+'.'+sig;
}
function setup(t,opts={}){
 const cookie=session(),calls=[];let headCount=0,desired,branch,revoked=false;
 t.mock.method(globalThis,'fetch',async(url,o)=>{
  const method=o.method||'GET',body=o.body?JSON.parse(o.body):undefined, auth=o.headers.Authorization||null;
  calls.push({url,method,body,auth});assert.equal(o.redirect,'manual');assert(o.signal instanceof AbortSignal);
  assert(url.startsWith(base)||url===news||url==='https://api.github.com/app/installations/456/access_tokens'||url==='https://api.github.com/installation/token','Unknown network target '+url);
  if(url===news){assert.equal(auth,null);return opts.unsynced?Response.json({announcementVersion:1,discussionSyncAvailable:false}):Response.json({announcementVersion:1,discussionSyncAvailable:true,discussions:rows,announcementConfigSha:sha});}
  if(url===base+'/git/ref/heads/main'){
   headCount++; return Response.json({ref:'refs/heads/main',object:{type:'commit',sha:opts.stale&&headCount>=3?newBase:baseSha}});
  }
  if(url===base+'/contents/'+path+'?ref='+baseSha){
   return Response.json({type:'file',path,content:raw.toString('base64'),encoding:'base64',sha:opts.badHash?'0'.repeat(40):sha,size:raw.length});
  }
  if(url===base+'/pulls?state=open&base=main&sort=created&direction=desc&per_page=25'){
   return Response.json([{number:77,base:{ref:'main'},head:{repo:{full_name:'CHNragdoll/anki-pipeline'},ref:'announcement-publish/'+'0'.repeat(24)}},{number:78,base:{ref:'main'},head:{repo:{full_name:'other/repo'},ref:'announcement-publish/'+'0'.repeat(24)}}])
  }
  if(url==='https://api.github.com/app/installations/456/access_tokens'){
   assert.equal(method,'POST'); assert(auth.startsWith('Bearer '));assert.deepEqual(body,{repository_ids:[1388968708],permissions:{contents:'write',pull_requests:'write'}});
   const jwt=auth.slice(7).split('.');assert.equal(jwt.length,3);
   assert.equal(JSON.parse(Buffer.from(jwt[1],'base64url')).iss,'123');
   return Response.json({token,permissions:opts.broad?{contents:'write',pull_requests:'write',administration:'write'}:{contents:'write',pull_requests:'write',metadata:'read'},repositories:[{id:1388968708,owner:{id:114509813},full_name:'CHNragdoll/anki-pipeline'}],expires_at:new Date(Date.now()+3600000).toISOString()})
  }
  assert.equal(auth,'Bearer '+token);
  if(url.startsWith(base+'/git/ref/heads/announcement-publish/')){
   assert.equal(method,'GET');
   branch=url.slice((base+'/git/ref/heads/').length);
   if(!opts.existing)return new Response(null,{status:404});
   return Response.json({ref:'refs/heads/'+branch,object:{type:'commit',sha:nextCommit}});
  }
  if(url===base+'/git/commits/'+nextCommit)return Response.json({sha:nextCommit,tree:{sha:nextTree},parents:[{sha:baseSha}]});
  if(url.startsWith(base+'/pulls?state=open&base=main&head=')){
   assert.equal(method,'GET');
   assert(branch);
   return Response.json(opts.existing?[{number:99,base:{ref:'main'},head:{ref:branch,sha:nextCommit}}]:[]);
  }
  if(url===base+'/git/commits/'+baseSha)return Response.json({sha:baseSha,tree:{sha:treeSha}});
  if(url===base+'/git/blobs'){assert.equal(method,'POST');const buf=Buffer.from(body.content,'base64');desired=hash(buf);assert.deepEqual(JSON.parse(buf),next);return Response.json({sha:desired});}
  if(url===base+'/git/trees'){assert.equal(method,'POST');assert.deepEqual(body,{base_tree:treeSha,tree:[{path,mode:'100644',type:'blob',sha:desired}]});return Response.json({sha:nextTree})}
  if(url===base+'/git/commits'){assert.deepEqual(body.parents,[baseSha]);assert.equal(body.tree,nextTree);return Response.json({sha:nextCommit,tree:{sha:nextTree},parents:[{sha:baseSha}]});}
  if(url===base+'/git/refs'){assert.equal(method,'POST');assert.match(body.ref,/^refs\/heads\/announcement-publish\/[a-f0-9]{24}$/);assert.equal(body.sha,nextCommit);branch=body.ref.replace('refs/heads/','');return Response.json({ref:body.ref,object:{sha:nextCommit}});}
  if(url===base+'/pulls'){assert.equal(method,'POST');assert.equal(body.head,branch);assert.equal(body.base,'main');return opts.prFailure?new Response(null,{status:422}):Response.json({number:99,base:{ref:'main'},head:{ref:branch,sha:nextCommit}});}
  if(url==='https://api.github.com/installation/token'){assert.equal(method,'DELETE');revoked=true;return new Response(null,{status:204});}
  throw Error('Unexpected route '+url);
 });
 const req=async(method='GET',settings=env,headers={},payload,where=owner+'/api/v1/announcements')=>{
   const r=await worker.fetch(new Request(where,{method,headers:{Cookie:cookie,...headers},body:payload===undefined?undefined:typeof payload==='string'?payload:JSON.stringify(payload)}),settings,{});
   assert.match(r.headers.get('Cache-Control'),/no-store/);assert.equal(r.headers.get('Access-Control-Allow-Origin'),null);return r;
 }
 const get=async(settings=env)=>{const r=await req('GET',settings);assert.equal(r.status,200);return r.json()};
 const post=async(settings=env,over={},payload={baseSha,fileSha:sha,config:next})=>{
   const r=await get(settings);return req('POST',settings,{Origin:owner,'X-Announcement-CSRF':r.csrf,'Content-Type':'application/json',...over},payload);
 };
 return {calls,req,get,post,isRevoked:()=>revoked};
}
test('GET exposes typed public config and synchronization only; HEAD/anonymous access do not call upstream',async t=>{
 const {req,get,calls}=setup(t);assert.equal((await req('GET',env,{Cookie:'bad'})).status,403);assert.equal(calls.length,0);
 assert.equal((await req('HEAD')).status,200);assert.equal(calls.length,0);
 const value=await get();assert.equal(value.fileSha,sha);assert.equal(value.baseSha,baseSha);assert.deepEqual(value.config,snapshot);assert.deepEqual(value.pending,[{number:77}]);assert.equal(value.synced,true);assert.equal(value.liveSha,sha);assert.equal(value.publishingEnabled,true);assert(value.csrf);assert(calls.every(c=>c.auth===null));
});
test('wrong origin, cross-site, wrong CSRF, body MIME, query, disabled app, other owner routes fail closed',async t=>{
 const {req,post,calls}=setup(t);
 assert.equal((await post(env,{Origin:'https://evil.invalid'})).status,403);
 assert.equal((await post(env,{'Sec-Fetch-Site':'cross-site'})).status,403);
 assert.equal((await post(env,{'X-Announcement-CSRF':'bad'})).status,403);
 assert.equal((await post(env,{'Content-Type':'text/plain'})).status,415);
 assert.equal((await post({...env,ANNOUNCEMENTS_ENABLED:'0'})).status,503);
 assert.equal((await req('GET',env,{},undefined,owner+'/api/v1/announcements?a=1')).status,403);
 assert.equal((await req('POST',env,{},'{}',owner+'/api/v1/history')).status,405);
 assert(calls.every(c=>c.method==='GET'));
});
test('successful publication mock performs exact one-file candidate and never modifies main',async t=>{
 const {post,calls,isRevoked}=setup(t);
 const r=await post();assert.equal(r.status,202);const result=await r.json();assert.equal(result.state,'awaiting_review');assert.equal(result.pullRequestUrl,'https://github.com/CHNragdoll/anki-pipeline/pull/99');assert.equal(isRevoked(),true);
 const writes=calls.filter(x=>x.method==='POST').map(x=>x.url);
 assert.deepEqual(writes,['https://api.github.com/app/installations/456/access_tokens',base+'/git/blobs',base+'/git/trees',base+'/git/commits',base+'/git/refs',base+'/pulls']);
 assert(!calls.some(c=>c.method==='PATCH'||c.url.includes('/merge')));
});
test('stale version rejects before any token',async t=>{
 const {post,calls}=setup(t);const r=await post(env,{}, {baseSha:newBase,fileSha:sha,config:next});assert.equal(r.status,409);assert.equal((await r.json()).error,'version_conflict');assert(calls.every(x=>x.method==='GET'));
});
test('unsynchronized pin rejects before token',async t=>{
 const {post,calls}=setup(t,{unsynced:true});const r=await post();assert.equal(r.status,400);assert.equal((await r.json()).error,'discussion_not_synchronized');assert(calls.every(x=>x.method==='GET'));
});
test('malformed candidate config rejects before token',async t=>{
 const {post,calls}=setup(t);const r=await post(env,{}, {baseSha,fileSha:sha,config:{...next,carousel:['site:qa-notice','discussion:12','discussion:12']}});assert.equal(r.status,400);assert.equal((await r.json()).error,'invalid_announcement');assert(calls.every(x=>x.method==='GET'));
});
test('bad GitHub blob hash blocks read',async t=>{
 const {req,calls}=setup(t,{badHash:true});assert.equal((await req()).status,503);assert(calls.every(x=>x.method==='GET'));
});
test('PR creation failure returns recovery compare URL and revokes token without blind retry',async t=>{
 const {post,calls,isRevoked}=setup(t,{prFailure:true});const r=await post();assert.equal(r.status,202);const result=await r.json();assert.equal(result.state,'candidate_created');assert.match(result.compareUrl,/\/compare\/main\.\.\.announcement-publish\/[a-f0-9]{24}\?expand=1$/);assert.equal(isRevoked(),true);assert.equal(calls.filter(x=>x.url===base+'/pulls').length,1);
});
test('concurrent change to main rejects reference creation and revokes token',async t=>{
 const {post,calls,isRevoked}=setup(t,{stale:true});const r=await post();assert.equal(r.status,409);assert.equal((await r.json()).error,'version_conflict');assert.equal(isRevoked(),true);assert(!calls.some(x=>x.url===base+'/git/refs'));
});
test('token with broader grants fails before any git mutation',async t=>{
 const {post,calls}=setup(t,{broad:true});const r=await post();assert.equal(r.status,503);assert.equal((await r.json()).error,'publication_unavailable');assert.deepEqual(calls.filter(x=>x.method==='POST').map(x=>x.url),['https://api.github.com/app/installations/456/access_tokens']);
});

test('an exact previously-created branch and PR are reused, no duplicate writes',async t=>{
 const {post,calls,isRevoked}=setup(t,{existing:true});
 const r=await post();assert.equal(r.status,202);
 const result=await r.json();assert.equal(result.pullRequestUrl,'https://github.com/CHNragdoll/anki-pipeline/pull/99');
 assert(!calls.some(x=>x.method==='POST'&&(x.url===base+'/git/refs'||x.url===base+'/pulls'||x.url===base+'/git/commits')));
 assert.equal(isRevoked(),true);
});
test('unchanged canonical config shortcircuits before token',async t=>{
 const {post,calls}=setup(t);const r=await post(env,{}, {baseSha,fileSha:sha,config:snapshot});assert.equal(r.status,200);assert.equal((await r.json()).state,'unchanged');assert(calls.every(x=>x.method==='GET'));
});
