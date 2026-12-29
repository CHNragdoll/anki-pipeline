// Private owner announcement publication. This module never reads OWNER_REPORTS.
// The browser cannot select a repository, base ref, commit author, path or API URL.
import {announcementCsrf} from "./github-auth.mjs";
const repositoryId=1388968708, ownerId=114509813;
const repo = "CHNragdoll/anki-pipeline", api = "https://api.github.com", base = api+"/repos/"+repo;
const path = "scripts/library/announcements.json", main = "main";
const publicNews = "https://kaoyan.dad.ac.cn/library/news.json";
const maxBytes = 96*1024, encoder = new TextEncoder(), decoder = new TextDecoder("utf-8",{fatal:true});
const sha = /^[a-f0-9]{40}$/, id = /^[a-z][a-z0-9-]{0,63}$/, ref = /^(?:site:[a-z][a-z0-9-]{0,63}|discussion:[1-9][0-9]{0,9})$/;
const nums = x=>Number.isSafeInteger(x)&&x>0&&x<=9999999999;
const plain = x=>x!==null&&typeof x==="object"&&!Array.isArray(x)&&Object.getPrototypeOf(x)===Object.prototype;
const keys=(x,list)=>plain(x)&&Object.keys(x).length===list.length&&list.every(k=>Object.hasOwn(x,k));
const bytes = x=>encoder.encode(x);
function validText(x,limit,required=false,multiline=false){
  return typeof x==="string"&&bytes(x).length<=limit&&(!required||/[^\p{White_Space}\uFEFF]/u.test(x))&&
    !/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(x)&&
    !(multiline?/[\x00-\x09\x0b-\x1f\x7f-\x9f]/:/[\x00-\x1f\x7f-\x9f]/).test(x);
}
function timestamp(x){
  if(typeof x!=="string"||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z$/.test(x)||x.startsWith("0000"))return false;
  const d=new Date(x);
  return Number.isFinite(+d)&&(x===d.toISOString()||x===d.toISOString().replace(".000Z","Z"));
}
export function validURL(x){
  if(!validText(x,2048)||/[\s\\]/.test(x))return false;
  if(!x||x.startsWith("/")&&!x.startsWith("//"))return true;
  if(!/^https:\/\/[A-Za-z0-9.-]+(?::443)?(?:[/?#]|$)/.test(x))return false;
  try{const url=new URL(x);return url.protocol==="https:"&&!url.username&&!url.password&&(!url.port||url.port==="443")&&/^(?:[a-z0-9-]+[.])+[a-z]{2,63}$/i.test(url.hostname)&&!/(?:[.]local|[.]internal|[.]localhost)$/i.test(url.hostname)&&url.hostname.toLowerCase()!=="stats.dad.ac.cn";}catch{return false;}
}
export function validateConfig(x){
  if(!keys(x,["version","manual","carousel"])||x.version!==1||!Array.isArray(x.manual)||x.manual.length>100||
      !Array.isArray(x.carousel)||x.carousel.length>5||bytes(JSON.stringify(x,null,2)+"\n").length>maxBytes)throw Error("schema");
  const ids=new Set(),links=new Set(),visible=new Set(),pins=new Set();
  for(const row of x.manual){
    if(!keys(row,["id","category","title","summary","href","created_at","expires_at","discussion","hidden"])||typeof row.id!=="string"||!id.test(row.id)||ids.has(row.id)||
        !["公告","资料更新","维护通知"].includes(row.category)||!validText(row.title,600,true)||!validText(row.summary,6000,false,true)||!validURL(row.href)||!timestamp(row.created_at)||typeof row.hidden!=="boolean"||row.expires_at!==null&&(!timestamp(row.expires_at)||Date.parse(row.expires_at)<=Date.parse(row.created_at)))throw Error("schema");
    if(row.discussion!==null){if(!nums(row.discussion)||links.has(row.discussion))throw Error("schema");links.add(row.discussion);}
    ids.add(row.id);if(!row.hidden)visible.add("site:"+row.id);
  }
  for(const r of x.carousel){
    if(typeof r!=="string"||!ref.test(r)||pins.has(r)||r.startsWith("site:")&&!visible.has(r)||r.startsWith("discussion:")&&links.has(Number(r.split(":")[1])))throw Error("schema");
    pins.add(r);
  }
  return x;
}
function validUpdate(next,old,discussions){
  validateConfig(next);const known=new Set(discussions.map(d=>d.number)),existing=new Map(old.manual.map(x=>[x.id,x]));
  // Hide, don't delete. Existing creation time is immutable; the new record
  // timestamp must be a real recent time (editing a saved draft can take hours).
  for(const row of next.manual){
    const previous=existing.get(row.id);if(previous&&previous.created_at!==row.created_at)throw Error("schema");
    if(!previous&&(Date.parse(row.created_at)>Date.now()+60000||Date.parse(row.created_at)<Date.now()-86400000))throw Error("schema");
    if(row.discussion!==null&&(!previous||previous.discussion!==row.discussion)&&!known.has(row.discussion))throw Error("unsynced");
    existing.delete(row.id);
  }
  if(existing.size)throw Error("schema");
  for(const r of next.carousel)if(r.startsWith("discussion:")&&!old.carousel.includes(r)&&!known.has(Number(r.split(":")[1])))throw Error("unsynced");
}
class Upstream extends Error {constructor(status){super("upstream");this.status=status;}}
async function bounded(stream,limit){
  if(!stream)throw Error("missing body");const reader=stream.getReader(),chunks=[];let n=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;n+=value.byteLength;if(n>limit){await reader.cancel();throw Error("size");}chunks.push(value);}}
  finally{reader.releaseLock();}
  const out=new Uint8Array(n);let offset=0;for(const c of chunks){out.set(c,offset);offset+=c.length;}return out;
}
async function data(url,{token,method="GET",body,limit=262144,allowEmpty=false}={}){
  const headers={Accept:"application/vnd.github+json","User-Agent":"Anki-Pipeline-Announcements","X-GitHub-Api-Version":"2026-03-10","Cache-Control":"no-cache,no-store"};
  if(token){if(!url.startsWith(api+"/"))throw Error("token destination");headers.Authorization="Bearer "+token;}
  if(body!==undefined)headers["Content-Type"]="application/json";
  const response=await fetch(url,{method,headers,body:body===undefined?undefined:JSON.stringify(body),redirect:"manual",signal:AbortSignal.timeout(12000)});
  if(!response.ok){await response.body?.cancel();throw new Upstream(response.status);}
  if(response.status===204&&allowEmpty)return null;
  if(!/^application\/(?:json|vnd\.github\+json)(?:\s*;|$)/i.test(response.headers.get("Content-Type")||"")){await response.body?.cancel();throw Error("invalid response");}
  return JSON.parse(decoder.decode(await bounded(response.body,limit)));
}
const hex=v=>Array.from(new Uint8Array(v),b=>b.toString(16).padStart(2,"0")).join("");
const b64=v=>{let str="";for(let i=0;i<v.length;i+=4096)str+=String.fromCharCode(...v.subarray(i,i+4096));return btoa(str);};
const b64url=v=>b64(v).replace(/=/g,"").replace(/\+/g,"-").replace(/\//g,"_");
function decode64(s,limit){
  if(typeof s!=="string"||s.length>limit*2||!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(s))throw Error("base64");
  const v=Uint8Array.from(atob(s),c=>c.charCodeAt(0));if(v.length>limit||b64(v)!==s)throw Error("base64");return v;
}
function concat(...chunks){let n=chunks.reduce((a,b)=>a+b.length,0),out=new Uint8Array(n),p=0;for(const c of chunks){out.set(c,p);p+=c.length;}return out;}
function der(tag,value){const n=value.length, len=n<128?Uint8Array.of(n):n<256?Uint8Array.of(129,n):Uint8Array.of(130,n>>8,n&255);return concat(Uint8Array.of(tag),len,value);}
async function signingKey(pem){
  if(typeof pem!=="string"||pem.length>20000)throw Error("key");
  const match=/^-----BEGIN (RSA PRIVATE KEY|PRIVATE KEY)-----\r?\n([A-Za-z0-9+/=\r\n]+)-----END \1-----\s*$/.exec(pem.trim());
  if(!match)throw Error("key");
  let raw=decode64(match[2].replace(/[\r\n]/g,""),12000);
  // GitHub downloads PKCS#1; WebCrypto accepts PKCS#8. Wrap with
  // rsaEncryption AlgorithmIdentifier (OID 1.2.840.113549.1.1.1, NULL).
  if(match[1]==="RSA PRIVATE KEY")raw=der(0x30,concat(Uint8Array.of(0x02,0x01,0x00,0x30,0x0d,0x06,0x09,0x2a,0x86,0x48,0x86,0xf7,0x0d,0x01,0x01,0x01,0x05,0x00),der(0x04,raw)));
  return crypto.subtle.importKey("pkcs8",raw,{name:"RSASSA-PKCS1-v1_5",hash:"SHA-256"},false,["sign"]);
}
function appConfig(env){
  const appId=env.ANNOUNCEMENTS_GITHUB_APP_ID,installation=env.ANNOUNCEMENTS_GITHUB_INSTALLATION_ID,pem=env.ANNOUNCEMENTS_GITHUB_PRIVATE_KEY;
  if(env.ANNOUNCEMENTS_ENABLED!=="1"||env.ANNOUNCEMENTS_CREATE_PR!=="1"||typeof appId!=="string"||!/^\d{1,16}$/.test(appId)||!Number(appId)||
      typeof installation!=="string"||!/^\d{1,16}$/.test(installation)||!Number(installation)||typeof pem!=="string"||!pem.startsWith("-----BEGIN "))return null;
  return {appId,installation,pem,createPR:true};
}
async function install(c,mode){
  if(mode!=="read"&&mode!=="write")throw Error("token scope");
  const now=Math.floor(Date.now()/1000),header=b64url(bytes('{"alg":"RS256","typ":"JWT"}')),
        payload=b64url(bytes(JSON.stringify({iat:now-60,exp:now+480,iss:c.appId}))),unsigned=header+"."+payload,
        signature=await crypto.subtle.sign("RSASSA-PKCS1-v1_5",await signingKey(c.pem),bytes(unsigned));
  const jwt=unsigned+"."+b64url(new Uint8Array(signature));
  const permissions={contents:mode,pull_requests:mode};
  const result=await data(api+"/app/installations/"+c.installation+"/access_tokens",{token:jwt,method:"POST",body:{repository_ids:[repositoryId],permissions}});
  const granted=result?.permissions,token=result?.token,validToken=typeof token==="string"&&/^[A-Za-z0-9_~+./=-]{16,8192}$/.test(token);
  const expires=Date.parse(result?.expires_at);
  if(!validToken||!Array.isArray(result.repositories)||result.repositories.length!==1||
      result.repositories[0]?.id!==repositoryId||result.repositories[0]?.owner?.id!==ownerId||typeof result.repositories[0]?.full_name!=="string"||result.repositories[0].full_name.toLowerCase()!==repo.toLowerCase()||
      !plain(granted)||granted.contents!==mode||granted.pull_requests!==mode||
      Object.keys(granted).some(k=>!Object.hasOwn(permissions,k)&&!(k==="metadata"&&granted[k]==="read"))||
      Object.hasOwn(granted,"metadata")&&granted.metadata!=="read"||
      !Number.isFinite(expires)||expires<=Date.now()||expires>Date.now()+3660000){
    // Never use or expose a rejected grant; revoke its own well-formed token.
    if(validToken)await revoke(token);
    throw Error("token scope");
  }
  return token;
}
async function revoke(token){try{await data(api+"/installation/token",{method:"DELETE",token,allowEmpty:true});}catch{/* expiry remains bounded by GitHub; no logging */}}
async function head(token){
  const r=await data(base+"/git/ref/heads/"+main,{token});
  if(r.ref!=="refs/heads/main"||r.object?.type!=="commit"||!sha.test(r.object.sha))throw Error("ref");
  return r.object.sha;
}
async function blobSha(v){
  return hex(await crypto.subtle.digest("SHA-1",concat(bytes("blob "+v.length+"\0"),v)));
}
async function current(token){
  const baseSha=await head(token),r=await data(base+"/contents/"+path+"?ref="+baseSha,{token});
  if(r.type!=="file"||r.path!==path||typeof r.content!=="string"||r.encoding!=="base64"||!sha.test(r.sha)||!Number.isSafeInteger(r.size)||r.size>maxBytes||r.size<0)throw Error("file");
  const raw=decode64(r.content.replace(/[\r\n]/g,""),maxBytes);
  if(raw.length!==r.size||await blobSha(raw)!==r.sha)throw Error("hash");
  return {baseSha,fileSha:r.sha,config:validateConfig(JSON.parse(decoder.decode(raw)))};
}
async function synced(){
  // Public endpoint only: never attach the App token, or make owner KV reads.
  try{
    const x=await data(publicNews,{limit:524288});
    if(x.announcementVersion!==1||x.discussionSyncAvailable!==true||!Array.isArray(x.discussions)||x.discussions.length>1000)throw Error("sync");
    const seen=new Set(),discussions=[];
    for(const d of x.discussions){
      if(!nums(d.number)||seen.has(d.number)||!validText(d.title,1200,true)||!timestamp(d.created_at))throw Error("sync");
      seen.add(d.number);discussions.push({number:d.number,title:d.title,created_at:d.created_at});
    }
    return {synced:true,discussions,liveSha:sha.test(x.announcementConfigSha)?x.announcementConfigSha:null};
  }catch{return {synced:false,discussions:[],liveSha:null};}
}
async function pendingPublications(token){
  try{
    const rows=await data(base+"/pulls?state=open&base=main&sort=created&direction=desc&per_page=25",{token,limit:524288});
    if(!Array.isArray(rows))return [];
    return rows.filter(r=>nums(r.number)&&r.base?.ref===main&&r.head?.repo?.full_name===repo&&/^announcement-publish\/[a-f0-9]{24}$/.test(r.head.ref||""))
      .map(r=>({number:r.number})).slice(0,20);
  }catch{return [];}
}
// Cloudflare's shared egress can exhaust GitHub's unauthenticated quota.
// Use a separate, repository-scoped read-only installation token (never the
// write token or the identity OAuth token) for a verified editable source.
// A read-only GET may fall back to the same checked public source; this is
// not proof the publishing connection works, and POST never uses that fallback.
async function readSource(app,{includePending=false,allowPublic=false}={}){
  if(app){
    let token;
    try{
      token=await install(app,"read");
      const source=await current(token);
      const pending=includePending?await pendingPublications(token):[];
      return {source,pending,authenticated:true};
    }catch(e){
      // A malformed or mismatched source must fail closed, not be masked by
      // a second read. Only credential/transport failures can degrade GET.
      if(!allowPublic||token&&!(e instanceof Upstream||["TypeError","TimeoutError","AbortError"].includes(e?.name)))throw e;
    }finally{if(token)await revoke(token);}
  }else if(!allowPublic)throw Error("token scope");
  const source=await current();
  const pending=includePending?await pendingPublications():[];
  return {source,pending,authenticated:false};
}
function canonical(config){return bytes(JSON.stringify({version:1,manual:config.manual.map(r=>({id:r.id,category:r.category,title:r.title,summary:r.summary,href:r.href,created_at:r.created_at,expires_at:r.expires_at,discussion:r.discussion,hidden:r.hidden})),carousel:config.carousel},null,2)+"\n");}
async function candidate(c,previous,next,token){
  const raw=canonical(next);if(raw.length>maxBytes)throw Error("size");
  const desired=await blobSha(raw);if(desired===previous.fileSha)return {state:"unchanged",fileSha:desired};
  const parent=await data(base+"/git/commits/"+previous.baseSha,{token});
  if(parent.sha!==previous.baseSha||!sha.test(parent.tree?.sha))throw Error("commit");
  const blob=await data(base+"/git/blobs",{token,method:"POST",body:{content:b64(raw),encoding:"base64"}});
  if(blob.sha!==desired)throw Error("blob");
  const tree=await data(base+"/git/trees",{token,method:"POST",body:{base_tree:parent.tree.sha,tree:[{path,mode:"100644",type:"blob",sha:desired}]}});
  if(!sha.test(tree.sha))throw Error("tree");
  // The branch name is a deterministic server-derived key. A retry of the
  // same exact edit can recover its existing candidate without creating a
  // second PR. Never update or reuse a branch whose parent/tree differs.
  const branch="announcement-publish/"+hex(await crypto.subtle.digest("SHA-256",bytes(previous.baseSha+"."+desired))).slice(0,24);
  const branchRef="refs/heads/"+branch;
  function matchingCommit(c){return sha.test(c?.sha)&&c.tree?.sha===tree.sha&&c.parents?.length===1&&c.parents[0].sha===previous.baseSha;}
  async function readExisting(){
    let r;
    try{r=await data(base+"/git/ref/heads/"+branch,{token});}
    catch(e){if(e instanceof Upstream&&e.status===404)return null;throw e;}
    if(r.ref!==branchRef||r.object?.type!=="commit"||!sha.test(r.object.sha))throw Error("reference");
    const c=await data(base+"/git/commits/"+r.object.sha,{token});
    if(c.sha!==r.object.sha||!matchingCommit(c))throw new Upstream(409);
    return c;
  }
  if(await head(token)!==previous.baseSha)throw new Upstream(409);
  let commit=await readExisting();
  if(!commit){
    const fresh=await data(base+"/git/commits",{token,method:"POST",body:{message:"content: update public announcements",tree:tree.sha,parents:[previous.baseSha]}});
    if(!matchingCommit(fresh))throw Error("commit");
    if(await head(token)!==previous.baseSha)throw new Upstream(409);
    try{
      const created=await data(base+"/git/refs",{token,method:"POST",body:{ref:branchRef,sha:fresh.sha}});
      if(created.ref!==branchRef||created.object?.sha!==fresh.sha)throw Error("reference");
      commit=fresh;
    }catch(e){if(!(e instanceof Upstream)||e.status!==422&&e.status!==409)throw e;commit=await readExisting();if(!commit)throw e;}
  }
  const compare="https://github.com/"+repo+"/compare/main..."+branch+"?expand=1";
  function matchingPR(pr){return nums(pr?.number)&&pr.base?.ref===main&&pr.head?.ref===branch&&pr.head?.sha===commit.sha;}
  function prResult(pr){return {state:"awaiting_review",fileSha:desired,pullRequestUrl:"https://github.com/"+repo+"/pull/"+pr.number};}
  async function findPR(){
    const rows=await data(base+"/pulls?state=open&base=main&head="+encodeURIComponent("CHNragdoll:"+branch)+"&per_page=5",{token});
    if(!Array.isArray(rows))throw Error("pull requests");
    return rows.find(matchingPR);
  }
  // The App never requests or performs merge. If PR creation fails, recover
  // the already-created candidate via its fixed compare URL.
  try{
    const existing=await findPR();if(existing)return prResult(existing);
    const pr=await data(base+"/pulls",{token,method:"POST",body:{title:"content: update public announcements",body:"Owner-approved announcement candidate; only scripts/library/announcements.json changes. Merge through required main checks.",head:branch,base:main}});
    if(!matchingPR(pr))throw Error("pull request");return prResult(pr);
  }catch{
    try{const existing=await findPR();if(existing)return prResult(existing);}catch{}
    return {state:"candidate_created",fileSha:desired,compareUrl:compare};
  }
}
const json=(reply,status,body,head=false)=>reply(status,head?null:JSON.stringify(body),{"Content-Type":"application/json; charset=utf-8"});
export async function announcementRoute(request,env,reply){
  const url=new URL(request.url);
  if(url.search||url.origin!==env.OWNER_ORIGIN||env.OWNER_AUTH_MODE!=="github"||env.OWNER_GITHUB_ID!==String(ownerId))return reply(403);
  if(!["GET","HEAD","POST"].includes(request.method))return reply(405,null,{Allow:"GET, HEAD, POST"});
  const csrf=await announcementCsrf(request,env);
  if(!csrf)return reply(403);
  if(request.method==="HEAD")return json(reply,200,{},true);
  const app=appConfig(env);
  if(request.method==="GET"){
    try{
      const [{source,pending,authenticated},news]=await Promise.all([readSource(app,{includePending:true,allowPublic:true}),synced()]);
      return json(reply,200,{...source,...news,pending,publishingEnabled:authenticated,createsPullRequest:authenticated,csrf});
    }catch(e){const kind=e instanceof Upstream?"http-"+e.status:["ref","file","base64","hash","schema","invalid response","size","missing body","token scope"].includes(e?.message)?e.message:(e?.name==="TypeError"?"runtime-type-error":e?.name==="TimeoutError"?"timeout":"runtime");return json(reply,503,{error:"announcement_source_unavailable",diagnostic:kind});}
  }
  // The session-bound HMAC is not a credential for GitHub. Exact Origin is
  // required in addition to the token, and no preflight or CORS is supported.
  const provided=request.headers.get("X-Announcement-CSRF");
  if(request.headers.get("Origin")!==env.OWNER_ORIGIN||request.headers.has("Sec-Fetch-Site")&&request.headers.get("Sec-Fetch-Site")!=="same-origin"||
      !provided||!safeEqual(csrf,provided))return reply(403);
  if(!app)return json(reply,503,{error:"publication_not_configured"});
  if(!/^application\/json(?:;\s*charset=utf-8)?$/i.test(request.headers.get("Content-Type")||"")||request.headers.has("Content-Encoding"))return reply(415);
  const length=request.headers.get("Content-Length");
  if(length!==null&&(!/^\d+$/.test(length)||Number(length)>maxBytes+1024))return reply(413);
  let body;
  try{
    body=JSON.parse(decoder.decode(await bounded(request.body,maxBytes+1024)));
    if(!keys(body,["baseSha","fileSha","config"])||typeof body.baseSha!=="string"||typeof body.fileSha!=="string"||!sha.test(body.baseSha)||!sha.test(body.fileSha))throw Error("schema");
    validateConfig(body.config);
  }catch{return json(reply,400,{error:"invalid_announcement"});}
  let token;
  try{
    // Independently re-read and verify main with the read-only installation.
    // No unauthenticated fallback for POST, even when its public source works.
    const [{source:previous},news]=await Promise.all([readSource(app),synced()]);
    if(previous.baseSha!==body.baseSha||previous.fileSha!==body.fileSha)return json(reply,409,{error:"version_conflict"});
    try{validUpdate(body.config,previous.config,news.discussions);}catch(e){return json(reply,400,{error:e.message==="unsynced"?"discussion_not_synchronized":"invalid_announcement"});}
    if(await blobSha(canonical(body.config))===previous.fileSha)return json(reply,200,{state:"unchanged",fileSha:previous.fileSha});
    token=await install(app,"write");
    const result=await candidate(app,previous,body.config,token);
    return json(reply,result.state==="unchanged"?200:202,result);
  }catch(e){return e instanceof Upstream&&[409,422].includes(e.status)?json(reply,409,{error:"version_conflict"}):json(reply,503,{error:"publication_unavailable"});}
  finally{if(token)await revoke(token);}
}
function safeEqual(a,b){if(typeof b!=="string"||a.length!==b.length)return false;let diff=0;for(let i=0;i<a.length;i++)diff|=a.charCodeAt(i)^b.charCodeAt(i);return diff===0;}
