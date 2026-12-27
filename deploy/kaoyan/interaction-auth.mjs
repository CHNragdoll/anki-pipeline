// Visitor-only authentication. Never consumes owner-dashboard secrets/cookies.
const prefix = "/api/interactions/";
const canonicalOrigin = "https://kaoyan.dad.ac.cn";
// RFC 9207 issuer, not just the GitHub.com origin. See GitHub authentication
// discovery documentation and its OAuth server metadata.
const githubIssuer = "https://github.com/login/oauth";
const sessionAge = 7 * 24 * 3600;
const stateAge = 600;
const encoder = new TextEncoder();
const decoder = new TextDecoder("utf-8",{fatal:true});
const randomRE = /^[a-zA-Z0-9_-]{43}$/;
const userRE = /^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,38})$/;
const testUsers = Object.freeze({
  reader1: {id:"test-reader1",login:"local-reader1"},
  reader2: {id:"test-reader2",login:"local-reader2"},
  owner: {id:"test-owner",login:"local-owner"}
});
const now = ()=>Math.floor(Date.now()/1000);
function base64url(bytes) {
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/g,"");
}
function random() {return base64url(crypto.getRandomValues(new Uint8Array(32)));}
async function digest(value) {return base64url(new Uint8Array(await crypto.subtle.digest("SHA-256",encoder.encode(value))));}
function readCookie(request,name) {
  const parts=(request.headers.get("Cookie")||"").split(";").map(p=>p.trim()).filter(p=>p.startsWith(name+"="));
  return parts.length===1?parts[0].slice(name.length+1):"";
}
function cookie(c,name,value,maxAge) {
  return name+"="+value+"; Path=/; HttpOnly; SameSite=Lax; Max-Age="+maxAge+(c.dev?"":"; Secure");
}
function appendCookie(response,value) {response.headers.append("Set-Cookie",value);return response;}
function localOrigin(value) {return /^http:\/\/(?:localhost|127\.0\.0\.1|\[::1\]):[1-9][0-9]{0,4}$/.test(value||"");}
function config(request,env) {
  const origin=new URL(request.url).origin;
  const dev=env.INTERACTIONS_DEV_TEST_AUTH==="1"&&localOrigin(env.INTERACTIONS_DEV_ORIGIN)&&origin===env.INTERACTIONS_DEV_ORIGIN;
  if(!dev && origin!==canonicalOrigin) return null;
  const clientId=env.INTERACTIONS_GITHUB_CLIENT_ID;
  const clientSecret=env.INTERACTIONS_GITHUB_CLIENT_SECRET;
  const ownerId=String(env.INTERACTIONS_GITHUB_OWNER_ID||"");
  return {origin,dev,realm:(dev?"dev:":"github:")+origin,
    sessionName:dev?"anki_interactions_dev":"__Host-anki_interactions",stateName:dev?"anki_interactions_dev_state":"__Host-anki_interactions_state",
    // Test authentication is never used on any public origin and never shares a realm.
    ownerId,clientId,clientSecret,
    loginAvailable:!dev&&typeof clientId==="string"&&/^[A-Za-z0-9_]{8,128}$/.test(clientId)&&typeof clientSecret==="string"&&clientSecret.length>=20,
    redirect:origin+prefix+"auth/callback"};
}
function sameOrigin(request,c) {
  const o=request.headers.get("Origin");return Boolean(c&&(!o || o===c.origin));
}
function safeReturn(value,c) {
  if(typeof value!=="string" || value.length>1000 || !value.startsWith("/") || value.startsWith("//") ||
     /[\\\u0000-\u001f\u007f]|%(?:2f|5c|0[0-9a-f]|1[0-9a-f]|7f)/i.test(value))return "/";
  try {const u=new URL(value,c.origin);return u.origin===c.origin&&!u.pathname.startsWith("/api/")?u.pathname+u.search+u.hash:"/";}
  catch {return "/";}
}
export async function boundedJSON(request,max=16384) {
  if(!/^application\/(?:json|[a-z\d.+-]+\+json)(?:\s*;|$)/i.test(request.headers.get("Content-Type")||"")||!request.body)throw Error("invalid_json");
  if(Number(request.headers.get("Content-Length")||0)>max)throw Error("invalid_json");
  const reader=request.body.getReader(),chunks=[];let length=0;
  try {
    for(;;){const {done,value}=await reader.read();if(done)break;length+=value.length;
      if(length>max){await reader.cancel();throw Error("invalid_json");}chunks.push(value);}
  } finally {reader.releaseLock();}
  const bytes=new Uint8Array(length);let offset=0;
  for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
  const result=JSON.parse(decoder.decode(bytes));
  if(!result||typeof result!=="object"||Array.isArray(result))throw Error("invalid_json");
  return result;
}
function owner(c,id) {
  return c.dev?id==="test-owner":/^\d+$/.test(id)&&/^\d+$/.test(c.ownerId)&&id===c.ownerId;
}
// Public author labels are computed from the same verified identity boundary
// as the session; the viewer's login and request payload cannot assign a badge.
export function interactionOwnerCheck(request,env) {
  const c=config(request,env);
  return id=>Boolean(c&&owner(c,id));
}
export async function currentInteractionSession(request,env,db) {
  const c=config(request,env);
  if(!sameOrigin(request,c) || !db)return null;
  const token=readCookie(request,c.sessionName);
  if(!randomRE.test(token))return null;
  const row=await db.prepare("SELECT user_id,login,csrf_token FROM interaction_sessions WHERE token_hash=? AND realm=? AND expires_at>?")
    .bind(await digest(token),c.realm,now()).first();
  if(!row||(!c.dev&&!/^\d+$/.test(row.user_id)))return null;
  return {id:row.user_id,login:row.login,isOwner:owner(c,row.user_id),csrfToken:row.csrf_token,tokenHash:await digest(token),realm:c.realm};
}
export function validInteractionCSRF(request,session) {
  return Boolean(session&&randomRE.test(session.csrfToken)&&request.headers.get("X-CSRF-Token")===session.csrfToken);
}
function publicSession(c,session) {
  return {authenticated:Boolean(session),user:session?{id:session.id,login:session.login,isOwner:session.isOwner}:null,
    csrfToken:session?.csrfToken||null,testAuthEnabled:Boolean(c?.dev),loginAvailable:Boolean(c?.loginAvailable)};
}
async function issueSession(c,db,user) {
  const token=random(),csrfToken=random(),tokenHash=await digest(token);
  await db.prepare("INSERT INTO interaction_sessions(token_hash,realm,user_id,login,csrf_token,expires_at) VALUES (?,?,?,?,?,?)")
    .bind(tokenHash,c.realm,user.id,user.login,csrfToken,now()+sessionAge).run();
  // Prune expired rows during new logins; index keeps this inexpensive.
  await db.prepare("DELETE FROM interaction_sessions WHERE expires_at<=?").bind(now()).run();
  return {session:{id:user.id,login:user.login,isOwner:owner(c,user.id),csrfToken},cookie:cookie(c,c.sessionName,token,sessionAge)};
}
async function revoke(request,c,db) {
  const token=readCookie(request,c.sessionName);
  if(randomRE.test(token))await db.prepare("DELETE FROM interaction_sessions WHERE token_hash=? AND realm=?").bind(await digest(token),c.realm).run();
}
function authRedirect(path){return new Response(null,{status:303,headers:{Location:path,"Cache-Control":"no-store","Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff"}});}
async function githubRequest(url,options) {
  // Workers before compatibility date 2026-12-22 reject redirect:"error"
  // before I/O without the fetch_redirect_error flag. Manual mode does not
  // follow redirects; explicitly reject every 3xx without inspecting Location.
  const response=await fetch(url,{...options,redirect:"manual",signal:AbortSignal.timeout(12000)});
  if(response.status>=300&&response.status<400)throw Error("github_request_redirect");
  if(!response.ok)throw Error("github_request_failed");
  const data=await boundedJSON(response,65536);
  return {data,headers:response.headers};
}
async function githubIdentity(c,code,verifier) {
  const body=new URLSearchParams({client_id:c.clientId,client_secret:c.clientSecret,code,code_verifier:verifier,redirect_uri:c.redirect});
  const ua={"User-Agent":"Anki-Pipeline-Visitor-Interaction"};
  const {data:token}=await githubRequest("https://github.com/login/oauth/access_token",{method:"POST",
    headers:{Accept:"application/json","Content-Type":"application/x-www-form-urlencoded",...ua},body});
  // Request identity only and reject any unexpected scopes. Do not persist or log access tokens.
  if(token.error||token.scope!==""||typeof token.token_type!=="string"||token.token_type.toLowerCase()!=="bearer"||
     typeof token.access_token!=="string"||!/^[A-Za-z0-9_]{16,256}$/.test(token.access_token))throw Error("unexpected_scope_or_token");
  const {data:user,headers}=await githubRequest("https://api.github.com/user",{headers:{
    Accept:"application/vnd.github+json","X-GitHub-Api-Version":"2026-03-10",Authorization:"Bearer "+token.access_token,...ua}});
  if(headers.get("X-OAuth-Scopes")!==""||user.type!=="User"||!Number.isSafeInteger(user.id)||user.id<=0||typeof user.login!=="string"||!userRE.test(user.login))
    throw Error("identity_not_verified");
  return {id:String(user.id),login:user.login};
}
export async function authRoute(request,env,helpers) {
  const {db,json,isWriteOrigin}=helpers,path=new URL(request.url).pathname;
  const sessionPath=prefix+"session";
  const actions=prefix+"auth/";
  if(path!==sessionPath&&!path.startsWith(actions))return null;
  const c=config(request,env),url=new URL(request.url);
  const error=(code,status)=>json({error:code},status);
  if(path===sessionPath) {
    if(request.method!=="GET")return error("method_not_allowed",405);
    if(!db)return error("service_unavailable",503);
    const same=sameOrigin(request,c);
    // Legacy-site reads may not observe a canonical site's logged-in session.
    return json(publicSession(same?c:null,same?await currentInteractionSession(request,env,db):null));
  }
  if(!db)return error("service_unavailable",503);
  if(!c)return error("canonical_origin_required",403);
  const action=path.slice(actions.length);
  if(action==="test-login") {
    if(request.method!=="POST")return error("method_not_allowed",405);
    if(!c.dev||!isWriteOrigin||request.headers.get("Origin")!==c.origin)return error("test_auth_disabled",403);
    let data;try{data=await boundedJSON(request);}catch{return error("invalid_json",400);}
    if(typeof data.identity!=="string"||!Object.hasOwn(testUsers,data.identity))return error("invalid_identity",400);
    await revoke(request,c,db);
    const issued=await issueSession(c,db,testUsers[data.identity]);
    return appendCookie(json(publicSession(c,issued.session)),issued.cookie);
  }
  if(action==="logout") {
    if(request.method!=="POST")return error("method_not_allowed",405);
    const session=await currentInteractionSession(request,env,db);
    if(!isWriteOrigin||!validInteractionCSRF(request,session))return error("forbidden",403);
    await revoke(request,c,db);
    return appendCookie(json({ok:true}),cookie(c,c.sessionName,"",0));
  }
  if(action==="login") {
    if(request.method!=="GET")return error("method_not_allowed",405);
    if(!c.loginAvailable)return error("github_login_unconfigured",503);
    // Real login begins only from the canonical website; there are no test sessions on it.
    const site=request.headers.get("Sec-Fetch-Site");
    if(site==="cross-site"||!sameOrigin(request,c))return error("canonical_origin_required",403);
    const state=random(),verifier=random(),returnPath=safeReturn(url.searchParams.get("return"),c);
    const old=readCookie(request,c.stateName);
    if(randomRE.test(old))await db.prepare("DELETE FROM interaction_oauth_state WHERE state_hash=? AND realm=?").bind(await digest(old),c.realm).run();
    await db.prepare("DELETE FROM interaction_oauth_state WHERE expires_at<=?").bind(now()).run();
    await db.prepare("INSERT INTO interaction_oauth_state(state_hash,verifier,return_path,expires_at,realm) VALUES(?,?,?,?,?)")
      .bind(await digest(state),verifier,returnPath,now()+stateAge,c.realm).run();
    const target=new URL("https://github.com/login/oauth/authorize");
    target.search=new URLSearchParams({client_id:c.clientId,redirect_uri:c.redirect,state,code_challenge:await digest(verifier),code_challenge_method:"S256",scope:""}).toString();
    return appendCookie(authRedirect(target.href),cookie(c,c.stateName,state,stateAge));
  }
  if(action==="callback") {
    if(request.method!=="GET")return error("method_not_allowed",405);
    if(!c.loginAvailable)return error("github_login_unconfigured",503);
    const state=url.searchParams.get("state"),code=url.searchParams.get("code"),stateCookie=readCookie(request,c.stateName);
    const issuers=url.searchParams.getAll("iss");
    if(url.search.length>2048||url.searchParams.getAll("state").length!==1||url.searchParams.getAll("code").length!==1||
       issuers.length>1||(issuers.length&&issuers[0]!==githubIssuer)||url.searchParams.size!==2+issuers.length||
       !randomRE.test(state||"")||state!==stateCookie||typeof code!=="string"||!/^[A-Za-z0-9_-]{8,256}$/.test(code))
      return error("invalid_oauth_state",403);
    // Atomically consume the state before provider calls. A replay never reissues a session.
    const row=await db.prepare("DELETE FROM interaction_oauth_state WHERE state_hash=? AND realm=? AND expires_at>? RETURNING verifier,return_path")
      .bind(await digest(state),c.realm,now()).first();
    const clear=resp=>appendCookie(resp,cookie(c,c.stateName,"",0));
    if(!row)return clear(error("invalid_oauth_state",403));
    let user;try{user=await githubIdentity(c,code,row.verifier);}catch{return clear(error("github_login_failed",403));}
    await revoke(request,c,db);
    const issued=await issueSession(c,db,user);
    return appendCookie(clear(authRedirect(safeReturn(row.return_path,c))),issued.cookie);
  }
  return error("not_found",404);
}
