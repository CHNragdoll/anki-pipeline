// Dedicated identity-only GitHub OAuth flow. No user tokens or report contents are stored
// here, and no callback can supply the allowed account, host, credentials or redirect.
const stateName="__Host-owner_oauth", sessionName="__Host-owner_session";
const stateAge=300, sessionAge=3600, encoder=new TextEncoder(), decoder=new TextDecoder("utf-8",{fatal:true});
const base64=/^[A-Za-z0-9_-]+$/, nonce=/^[A-Za-z0-9_-]{43}$/;
const loginPage='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow,noarchive"><title>仅限维护者</title><style>body{background:#f3f5f9;color:#182135;font:16px/1.6 -apple-system,BlinkMacSystemFont,sans-serif;margin:0;display:grid;min-height:100vh;place-items:center}main{box-sizing:border-box;width:min(92%,27rem);padding:2.2rem;background:#fff;border:1px solid #dce3ee;border-radius:1.1rem;box-shadow:0 12px 40px #16315213}h1{margin:0 0 1rem;font-size:1.4rem}p{color:#536077}button{width:100%;font:inherit;font-weight:600;border:0;border-radius:.6rem;padding:.8rem;background:#1575e9;color:#fff;cursor:pointer}button:focus-visible{outline:3px solid #8cc1ff;outline-offset:3px}</style></head><body><main><h1>Star 记录 · 私有统计</h1><p>仅限项目维护者本人。GitHub 登录仅用于核验账号，不访问私有仓库或邮箱。</p><form action="/auth/login" method="post"><button type="submit">使用 GitHub 登录</button></form></main></body></html>';
function canonical(bytes){return btoa(String.fromCharCode(...bytes)).replace(/=/g,"").replace(/\+/g,"-").replace(/\//g,"_");}
function decode(value,max){
  if(typeof value!=="string"||value.length>max||!base64.test(value)||value.length%4===1)throw Error("invalid encoding");
  const raw=Uint8Array.from(atob(value.replace(/-/g,"+").replace(/_/g,"/")),x=>x.charCodeAt(0));
  if(canonical(raw)!==value)throw Error("invalid canonical encoding");return raw;
}
function random(){return canonical(crypto.getRandomValues(new Uint8Array(32)));}
function now(){return Math.floor(Date.now()/1000);}
function same(a,b){if(typeof a!=="string"||typeof b!=="string"||a.length!==b.length)return false;let diff=0;for(let i=0;i<a.length;i++)diff|=a.charCodeAt(i)^b.charCodeAt(i);return diff===0;}
function config(env,request){
  const origin=env.OWNER_ORIGIN, id=env.OWNER_GITHUB_ID, cid=env.OWNER_GITHUB_CLIENT_ID, secret=env.OWNER_GITHUB_CLIENT_SECRET, key=env.OWNER_SESSION_KEY;
  // Only a dedicated project-zone host. Never accept caller-selected settings or a
  // sibling site's cookie, worker preview, custom Host header or cross-site redirect.
  if(typeof origin!=="string"||!/^https:\/\/[a-z0-9][a-z0-9-]{0,50}\.dad\.ac\.cn$/.test(origin)||["https://kaoyan.dad.ac.cn","https://yanxishi.dad.ac.cn","https://www.dad.ac.cn"].includes(origin))return null;
  if(new URL(request.url).origin!==origin||typeof id!=="string"||!/^[1-9][0-9]{0,15}$/.test(id)||!Number.isSafeInteger(Number(id)))return null;
  if(typeof cid!=="string"||!/^[A-Za-z0-9_.-]{8,128}$/.test(cid)||typeof secret!=="string"||!/^[A-Za-z0-9_.-]{16,256}$/.test(secret)||typeof key!=="string"||!/^[a-f0-9]{64}$/.test(key))return null;
  return {origin,id,cid,secret,key,redirect:origin+"/auth/callback"};
}
async function getKey(c){return crypto.subtle.importKey("raw",Uint8Array.from(c.key.match(/../g),v=>parseInt(v,16)),{name:"HMAC",hash:"SHA-256"},false,["sign","verify"]);}
function readCookie(request,name){
  const raw=request.headers.get("Cookie")||"";
  if(raw.length>16384)return null;
  const matches=raw.split(";").map(x=>x.trim()).filter(x=>x.split("=")[0].trim()===name);
  if(matches.length!==1||!matches[0].startsWith(name+"="))return null;
  return matches[0].slice(name.length+1);
}
async function seal(c,kind,data,age){
  const issued=now(),payload=canonical(encoder.encode(JSON.stringify({v:1,purpose:kind,origin:c.origin,client:c.cid,sub:c.id,iat:issued,exp:issued+age,...data})));
  const dataBytes=encoder.encode("owner-github-v1."+payload);
  return "v1."+payload+"."+canonical(new Uint8Array(await crypto.subtle.sign("HMAC",await getKey(c),dataBytes)));
}
async function open(c,token,kind,age){
  if(!token||token.length>2048)return null;
  try{
    const parts=token.split(".");if(parts.length!==3||parts[0]!=="v1"||!nonce.test(parts[2]))return null;
    const [,payload,sig]=parts,raw=decode(payload,1500);
    if(!await crypto.subtle.verify("HMAC",await getKey(c),decode(sig,43),encoder.encode("owner-github-v1."+payload)))return null;
    const d=JSON.parse(decoder.decode(raw)),t=now();
    if(!d||d.v!==1||d.purpose!==kind||d.origin!==c.origin||d.client!==c.cid||d.sub!==c.id||!Number.isSafeInteger(d.iat)||!Number.isSafeInteger(d.exp)||d.iat>t||d.exp-d.iat!==age||d.exp<=t)return null;
    if(kind==="state"&&(!nonce.test(d.state||"")||!nonce.test(d.verifier||"")))return null;
    if(kind==="session"&&!nonce.test(d.sid||""))return null;
    return d;
  }catch{return null;}
}
function cookie(name,value,age){return name+"="+value+"; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age="+age;}
function withCookies(response,...cookies){for(const c of cookies)response.headers.append("Set-Cookie",c);return response;}
function cleanFlow(response){return withCookies(response,cookie(stateName,"",0));}
function method(request,wanted,reply){return request.method===wanted?null:reply(405,null,{Allow:wanted});}
async function githubJSON(url,options){
  // URLs are literals in this module. Refuse redirects: never forward a bearer/client secret.
  const answer=await fetch(url,{...options,redirect:"error",signal:AbortSignal.timeout(12000)});
  if(!answer.ok||!/^application\/json(?:\s*;|$)/i.test(answer.headers.get("Content-Type")||"")||!answer.body)throw Error("identity unavailable");
  const reader=answer.body.getReader(),chunks=[];let length=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;length+=value.length;if(length>65536){await reader.cancel();throw Error("identity response too large");}chunks.push(value);}}
  finally{reader.releaseLock();}
  const bytes=new Uint8Array(length);let pos=0;for(const chunk of chunks){bytes.set(chunk,pos);pos+=chunk.length;}
  return {data:JSON.parse(decoder.decode(bytes)),headers:answer.headers};
}
async function exchange(c,code,verifier){
  const body=new URLSearchParams({client_id:c.cid,client_secret:c.secret,code,redirect_uri:c.redirect,code_verifier:verifier});
  const {data}=await githubJSON("https://github.com/login/oauth/access_token",{method:"POST",headers:{Accept:"application/json","Content-Type":"application/x-www-form-urlencoded"},body});
  // Request no permissions. Even an older authorization with extra scopes must not
  // be accepted. Expiring credentials may include refresh tokens; neither is stored.
  if(!data||data.error||data.scope!==""||typeof data.token_type!=="string"||data.token_type.toLowerCase()!=="bearer"||typeof data.access_token!=="string"||!/^[A-Za-z0-9_]{16,256}$/.test(data.access_token))return false;
  const user=await githubJSON("https://api.github.com/user",{method:"GET",headers:{Accept:"application/vnd.github+json","X-GitHub-Api-Version":"2026-03-10",Authorization:"Bearer "+data.access_token,"User-Agent":"Anki-Pipeline-Owner-Identity"}});
  return user.headers.has("X-OAuth-Scopes")&&user.headers.get("X-OAuth-Scopes")===""&&user.data?.type==="User"&&Number.isSafeInteger(user.data.id)&&String(user.data.id)===c.id;
}
export async function githubGate(request,env,reply){
  try{
    const c=config(env,request);if(!c)return reply(403);
    const url=new URL(request.url),path=url.pathname;
    if(path==="/auth/login"){
      const wrong=method(request,"POST",reply);if(wrong)return wrong;
      if(url.search||request.headers.get("Origin")!==c.origin)return reply(403);
      const state=random(),verifier=random();
      const challenge=canonical(new Uint8Array(await crypto.subtle.digest("SHA-256",encoder.encode(verifier))));
      const authorize=new URL("https://github.com/login/oauth/authorize");
      // Ask for expiring credentials without extra API
      // permission (official GitHub offline_access opt-in). No dynamic return URL.
      authorize.search=new URLSearchParams({client_id:c.cid,redirect_uri:c.redirect,state,code_challenge:challenge,code_challenge_method:"S256",allow_signup:"false",prompt:"select_account",scope:"offline_access"}).toString();
      return withCookies(reply(303,null,{Location:authorize.href}),cookie(stateName,await seal(c,"state",{state,verifier},stateAge),stateAge));
    }
    if(path==="/auth/callback"){
      const wrong=method(request,"GET",reply);if(wrong)return wrong;
      const refuse=()=>cleanFlow(reply(403));
      // Callback state cookie is browser-bound and short-lived. GitHub's code is
      // single-use; no local replay store or token refresh endpoint is necessary.
      if(url.search.length>2048||url.searchParams.size!==2||url.searchParams.getAll("state").length!==1||url.searchParams.getAll("code").length!==1)return refuse();
      const state=await open(c,readCookie(request,stateName),"state",stateAge),code=url.searchParams.get("code");
      if(!state||!same(state.state,url.searchParams.get("state"))||typeof code!=="string"||!/^[a-zA-Z0-9_\-]{8,256}$/.test(code))return refuse();
      try{if(!await exchange(c,code,state.verifier))return refuse();}
      catch{return cleanFlow(reply(503));}
      const next=reply(303,null,{Location:"/"});
      return withCookies(cleanFlow(next),cookie(sessionName,await seal(c,"session",{sid:random()},sessionAge),sessionAge));
    }
    if(path==="/auth/logout"){
      const wrong=method(request,"POST",reply);if(wrong)return wrong;
      if(url.search||request.headers.get("Origin")!==c.origin)return reply(403);
      return withCookies(cleanFlow(reply(204)),cookie(sessionName,"",0));
    }
    const session=await open(c,readCookie(request,sessionName),"session",sessionAge);if(session)return session.exp;
    // Only a data-free entry page reveals a login link; direct resources never do.
    if(["/","/analystic","/analystic/"].includes(path)&&["GET","HEAD"].includes(request.method))
      return reply(401,request.method==="HEAD"?null:loginPage,{"Content-Type":"text/html; charset=utf-8","Referrer-Policy":"same-origin","Content-Security-Policy":"default-src 'none'; frame-ancestors 'none'; base-uri 'none'; style-src 'unsafe-inline'; form-action 'self' https://github.com"});
    return reply(403);
  }catch{return reply(403);}
}
