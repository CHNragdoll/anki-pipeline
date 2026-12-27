import test from "node:test";
import assert from "node:assert/strict";
import {DatabaseSync} from "node:sqlite";
import {readFileSync} from "node:fs";
const moduleURL = new URL("./comments.mjs", import.meta.url);
const {commentRoute} = await import(moduleURL).catch(error => {
  if (error.code === "ERR_MODULE_NOT_FOUND" && error.url === moduleURL.href) return {commentRoute: async () => null};
  throw error;
});
function fixture(production = false) {
  const sqlite = new DatabaseSync(":memory:");
  try { sqlite.exec(readFileSync(new URL("./interaction-comments.sql", import.meta.url), "utf8")); }
  catch (error) { if (error.code !== "ENOENT") throw error; }
  const db = {prepare(sql) {
    const statement = sqlite.prepare(sql);
    const bound = (...params) => ({
      all: async () => ({results:statement.all(...params)}),
      first: async (column) => {const r=statement.get(...params); return !r?null:column?r[column]:r;},
      run: async () => ({success:true,meta:{changes:statement.run(...params).changes}})
    });
    return {...bound(),bind:bound};
  }};
  const origin=production?"https://kaoyan.dad.ac.cn":"http://127.0.0.1:8731";
  const env={INTERACTIONS_DEV_ORIGIN:"http://127.0.0.1:8731",INTERACTIONS_DEV_TEST_AUTH:"1",INTERACTIONS_DB:db};
  const clients = new Map();
  function makeClient(name, cookie = "", csrfToken = "") {
    const obj={name,cookie,csrfToken};
    clients.set(name,obj);return obj;
  }
  const guest=makeClient("guest"),a=makeClient("a"),b=makeClient("b"),owner=makeClient("owner");
  async function request(client,method,path,data=null,headerOverrides={}) {
    const headers={Origin:origin,...(client.cookie?{Cookie:client.cookie}:{}),...(client.csrfToken?{"X-CSRF-Token":client.csrfToken}:{}),...(data===null?{}:{"Content-Type":"application/json"}),...headerOverrides};
    const req=new Request(origin+"/api/interactions/"+path,{method,headers,...(data===null?{}:{body:JSON.stringify(data)})});
    const helpers={db,isWriteOrigin:req.headers.get("Origin")===origin,isAllowedSlot:id=>id==="math1.questions"||id==="math2.questions",resourceVersion:()=>({file:"fixture.pdf",digest:"1".repeat(64),date:"2026-12-27",assetId:111}),json:(body,status=200,extra={})=>Response.json(body,{status,headers:extra})};
    const res=await commentRoute(req,env,{},helpers);
    assert.ok(res instanceof Response,"expected implemented comment/auth endpoint");
    const cookie = res.headers.get("Set-Cookie");
    if(cookie) client.cookie=cookie.split(";")[0];
    const payload=await res.json();
    if(payload.csrfToken!==undefined) client.csrfToken=payload.csrfToken;
    return {status:res.status,...payload,headers:res.headers};
  }
  const sign=(client,identity)=>request(client,"POST","auth/test-login",{identity});
  return {db,sqlite,request,sign,guest,a,b,owner,env};
}
test("complete localhost comment lifecycle, resource isolation, and owner moderation", async()=>{
  const f=fixture(),{request,sign,guest,a,b,owner}=f;
  let r=await request(guest,"GET","session");
  assert.equal(r.authenticated,false);assert.equal(r.testAuthEnabled,true);
  assert.equal((await request(guest,"POST","comments/math1.questions",{body:"bad"})).status,401);
  for(const [client,identity] of [[a,"reader1"],[b,"reader2"],[owner,"owner"]]) {
    r=await sign(client,identity); assert.equal(r.status,200);assert.equal(r.authenticated,true);
  }
  assert.equal((await request(a,"GET","session")).user.isOwner,false);
  assert.equal((await request(owner,"GET","session")).user.isOwner,true);
  const text="<script>alert(1)</script> 勘误";
  r=await request(a,"POST","comments/math1.questions",{body:text,category:"correction",year:2026,question:"17",version:"forged"});
  assert.equal(r.status,201);assert.equal(r.comment.body,text);assert.equal(r.comment.version.file,"fixture.pdf");
  assert.equal(r.comment.year,2026);assert.equal(r.comment.category,"correction");const id=r.comment.id;
  assert.equal((await request(guest,"GET","comments/math2.questions")).total,0);
  assert.equal((await request(b,"PATCH","comments/math1.questions/"+id,{body:"hijack"})).status,403);
  assert.equal((await request(a,"PATCH","comments/math1.questions/"+id,{body:"更新"})).comment.body,"更新");
  assert.equal((await request(b,"POST","comments/math1.questions",{body:"reply",parentId:id})).status,201);
  r=await request(guest,"GET","comments/math1.questions?parentId="+id);
  assert.equal(r.total,1);assert.equal(r.comments[0].body,"reply");
  assert.equal((await request(b,"POST","comments/math1.questions/"+id+"/report",{reason:"incorrect"})).status,200);
  assert.deepEqual((await request(owner,"GET","comments/math1.questions?reported=1")).comments[0].reportReasons,["incorrect"]);
  assert.equal((await request(guest,"GET","comments/math1.questions?reported=1")).status,403);
  assert.equal((await request(guest,"GET","comments/math1.questions")).comments[0].reportReasons,undefined);
  assert.equal((await request(b,"POST","comments/math1.questions/"+id+"/moderate",{action:"hide"})).status,403);
  assert.equal((await request(owner,"POST","comments/math1.questions/"+id+"/moderate",{action:"hide"})).comment.status,"hidden");
  assert.equal((await request(guest,"GET","comments/math1.questions")).comments.length,0);
  assert.equal((await request(guest,"GET","comments/math1.questions?parentId="+id)).status,404);
  r=await request(owner,"GET","comments/math1.questions");assert.equal(r.comments[0].status,"hidden");
  assert.equal((await request(owner,"POST","comments/math1.questions/"+id+"/moderate",{action:"restore"})).comment.status,"published");
  assert.equal((await request(owner,"POST","comments/math1.questions/"+id+"/moderate",{action:"pin"})).comment.pinned,true);
  assert.equal((await request(owner,"POST","comments/math1.questions/"+id+"/moderate",{action:"resolve"})).comment.resolved,true);
  assert.equal((await request(a,"DELETE","comments/math1.questions/"+id)).status,200);
  r=await request(guest,"GET","comments/math1.questions");assert.equal(r.comments[0].status,"deleted");assert.equal(r.comments[0].body,"");
  assert.equal((await request(a,"POST","comments/math1.questions",{body:"no",parentId:id})).status,404);
  r=await request(a,"POST","auth/logout");assert.equal(r.ok,true);
  assert.equal((await request(a,"GET","session")).authenticated,false);
});
test("fail closed on production test-login, wrong origin, CSRF, unknown resource, malformed payload, deep nesting, limits",async()=>{
  const p=fixture(true);
  assert.equal((await p.request(p.guest,"GET","session")).testAuthEnabled,false);
  assert.equal((await p.sign(p.a,"owner")).status,403);
  const {a,b,guest,sign,request}=fixture();
  assert.equal((await request(a,"POST","auth/test-login",{identity:"owner"},{Origin:"https://evil.example"})).status,403);
  assert.equal((await sign(a,"reader1")).status,200);
  assert.equal((await sign(b,"reader2")).status,200);
  assert.equal((await request(a,"POST","comments/unknown.resource",{body:"a"})).status,404);
  assert.equal((await request(a,"POST","comments/math1.questions",{body:"a"},{"X-CSRF-Token":"bad"})).status,403);
  assert.equal((await request(a,"POST","comments/math1.questions",{body:"a"},{Origin:"https://evil.example"})).status,403);
  assert.equal((await request(a,"POST","comments/math1.questions",{body:" "})).status,400);
  const id=(await request(a,"POST","comments/math1.questions",{body:"a"})).comment.id;
  const sub=(await request(b,"POST","comments/math1.questions",{body:"b",parentId:id})).comment.id;
  assert.equal((await request(a,"POST","comments/math1.questions",{body:"b",parentId:sub})).status,400);
  assert.equal((await request(a,"POST","comments/math2.questions",{body:"b",parentId:id})).status,404);
  assert.equal((await request(a,"POST","comments/math1.questions",{body:"a".repeat(2001)})).status,400);
  let limited=false;
  for(let i=0;i<20;i++){let r=await request(a,"POST","comments/math1.questions",{body:"post "+i});if(r.status===429){limited=true;break;}}
  assert.ok(limited,"writer rate limit");
  let first=await request(guest,"GET","comments/math1.questions?limit=1");assert.equal(first.comments.length,1);assert.ok(first.nextCursor);
  let second=await request(guest,"GET","comments/math1.questions?limit=1&cursor="+encodeURIComponent(first.nextCursor));assert.notEqual(second.comments[0].id,first.comments[0].id);
});

test("deleting hidden top-level comment cannot resurrect replies", async()=>{
  const {request,sign,guest,a,b,owner}=fixture();
  await sign(a,"reader1");await sign(b,"reader2");await sign(owner,"owner");
  const id=(await request(a,"POST","comments/math1.questions",{body:"root"})).comment.id;
  await request(b,"POST","comments/math1.questions",{body:"reply",parentId:id});
  await request(owner,"POST","comments/math1.questions/"+id+"/moderate",{action:"hide"});
  await request(a,"DELETE","comments/math1.questions/"+id);
  assert.equal((await request(guest,"GET","comments/math1.questions")).total,0);
  assert.equal((await request(guest,"GET","comments/math1.questions?parentId="+id)).status,404);
  const row=(await request(owner,"GET","comments/math1.questions")).comments[0];
  assert.equal(row.status,"deleted");assert.equal(row.author,null);assert.equal(row.body,"");
});
test("mocked GitHub OAuth: PKCE, state/issuer, scoped identity, safe return, no replay",async t=>{
  const f=fixture(true),origin="https://kaoyan.dad.ac.cn";
  Object.assign(f.env,{INTERACTIONS_GITHUB_CLIENT_ID:"mockclient_123",INTERACTIONS_GITHUB_CLIENT_SECRET:"mock-secret-not-a-real-credential",INTERACTIONS_GITHUB_OWNER_ID:"114509813"});
  let githubCalls=0, scope="", jwtCode, redirectAt=null, redirectStatus=302;
  const original=globalThis.fetch;
  t.after(()=>{globalThis.fetch=original;});
  globalThis.fetch=async (url,opts)=>{
    // Cloudflare compatibility dates before 2026-12-22 reject redirect:error
    // before network access. Emulate exactly that behavior.
    if(opts.redirect==="error")throw new TypeError("Unsupported redirect mode in legacy Worker");
    githubCalls++;
    assert.equal(opts.redirect,"manual");
    if(url==="https://github.com/login/oauth/access_token"){
      if(redirectAt==="exchange")return new Response(null,{status:redirectStatus,headers:{Location:"https://redirect.example.invalid/"}});
      jwtCode=opts.body.get("code");
      assert.equal(opts.body.get("redirect_uri"),origin+"/api/interactions/auth/callback");
      assert.match(opts.body.get("code_verifier"),/^[a-zA-Z0-9_-]{43}$/);
      const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(opts.body.get("code_verifier")));
      assert.equal(Buffer.from(digest).toString("base64url"),target.searchParams.get("code_challenge"));
      return Response.json({access_token:"test_token_OnlyMockedValue",token_type:"bearer",scope});
    }
    assert.equal(url,"https://api.github.com/user");
    assert.equal(opts.headers.Authorization,"Bearer test_token_OnlyMockedValue");
    if(redirectAt==="identity")return new Response(null,{status:redirectStatus,headers:{Location:"https://redirect.example.invalid/"}});
    return Response.json({id:114509813,type:"User",login:"CHNragdoll",email:"DO_NOT_PERSIST@example.test"},{headers:{"X-OAuth-Scopes":scope}});
  };
  async function route(path,cookie="") {
    const req=new Request(origin+"/api/interactions/"+path,{headers:cookie?{Cookie:cookie}:{}});
    return commentRoute(req,f.env,{},{db:f.db,json:(body,status=200,extra={})=>Response.json(body,{status,headers:extra}),isAllowedSlot:()=>true,isWriteOrigin:false});
  }
  let start=await route("auth/login?return="+encodeURIComponent("/resources/math1.questions/#comments"));
  assert.equal(start.status,303);
  let target=new URL(start.headers.get("Location"));
  assert.equal(target.origin,"https://github.com");assert.equal(target.searchParams.get("scope"),"");
  assert.equal(target.searchParams.get("code_challenge_method"),"S256");
  let state=target.searchParams.get("state"),cookie=start.headers.get("Set-Cookie").split(";")[0];
  assert.ok(start.headers.get("Set-Cookie").includes("; Secure"));
  const callback=(state)=>"auth/callback?state="+state+"&code=mockCode1234";
  assert.equal((await route(callback("A".repeat(43)),cookie)).status,403);
  assert.equal(githubCalls,0);
  const realIssuer=encodeURIComponent("https://github.com/login/oauth");
  // The current provider includes the full issuer path. Reject lookalike,
  // previously guessed base origin, suffix/prefix variants, and duplicates.
  for(const invalid of [
    "https://evil.example","https://github.com","https://github.com/login/oauth/",
    "https://github.com/login/oauth/evil","https://github.com.evil.example/login/oauth"
  ]) {
    const response=await route(callback(state)+"&iss="+encodeURIComponent(invalid),cookie);
    assert.equal(response.status,403);assert.equal(githubCalls,0);
  }
  for(const suffix of [
    "&iss="+realIssuer+"&iss="+realIssuer,
    "&iss="+realIssuer+"&code=mockDuplicate",
    "&iss="+realIssuer+"&state="+state
  ]) {
    assert.equal((await route(callback(state)+suffix,cookie)).status,403);
    assert.equal(githubCalls,0);
  }
  assert.equal((await route(callback(state)+"&iss="+realIssuer,"")).status,403);
  assert.equal(githubCalls,0);
  // Exact observed callback shape must be accepted with a valid state cookie.
  let response=await route(callback(state)+"&iss="+realIssuer,cookie);
  assert.equal(response.status,303);assert.equal(response.headers.get("Location"),"/resources/math1.questions/#comments");
  assert.equal(jwtCode,"mockCode1234");assert.equal(githubCalls,2);
  const sessionCookie=response.headers.getSetCookie().find(c=>c.startsWith("__Host-anki_interactions=")).split(";")[0];
  const session=await (await route("session",sessionCookie)).json();
  assert.equal(session.authenticated,true);assert.deepEqual(session.user,{id:"114509813",login:"CHNragdoll",isOwner:true});
  assert.equal(session.testAuthEnabled,false);assert.ok(!JSON.stringify(session).includes("DO_NOT_PERSIST"));
  assert.equal((await route(callback(state),cookie)).status,403);assert.equal(githubCalls,2);
  scope="repo";
  start=await route("auth/login?return="+encodeURIComponent("//evil.example/"));
  target=new URL(start.headers.get("Location"));state=target.searchParams.get("state");cookie=start.headers.get("Set-Cookie").split(";")[0];
  assert.equal((await route(callback(state),cookie)).status,403);assert.equal(githubCalls,3);
  scope="";
  start=await route("auth/login?return="+encodeURIComponent("//evil.example/"));
  target=new URL(start.headers.get("Location"));state=target.searchParams.get("state");cookie=start.headers.get("Set-Cookie").split(";")[0];
  response=await route(callback(state),cookie);assert.equal(response.status,303);assert.equal(response.headers.get("Location"),"/");
  assert.equal(githubCalls,5);
  // A response redirect from either fixed GitHub endpoint must never be
  // followed, including 3xx statuses that standard redirect:error may allow.
  const priorSessions=f.sqlite.prepare("SELECT COUNT(*) AS n FROM interaction_sessions").get().n;
  for(const stage of ["exchange","identity"]){
    for(const status of [300,301,302,303,304,307,308]){
      redirectAt=stage;redirectStatus=status;
      start=await route("auth/login");target=new URL(start.headers.get("Location"));
      state=target.searchParams.get("state");cookie=start.headers.get("Set-Cookie").split(";")[0];
      const before=githubCalls;
      response=await route(callback(state)+"&iss="+realIssuer,cookie);
      assert.equal(response.status,403);
      assert.deepEqual(await response.json(),{error:"github_login_failed"});
      assert.equal(githubCalls-before,stage==="exchange"?1:2);
      assert.ok(!response.headers.getSetCookie().some(c=>c.startsWith("__Host-anki_interactions=")));
      assert.equal(f.sqlite.prepare("SELECT COUNT(*) AS n FROM interaction_sessions").get().n,priorSessions);
    }
  }
  redirectAt=null;
  const rows=f.sqlite.prepare("SELECT * FROM interaction_sessions").all();
  assert.ok(rows.length>=1);
  for(const row of rows)assert.ok(!JSON.stringify(row).includes("test_token_")&&!JSON.stringify(row).includes("DO_NOT_PERSIST"));
});
test("owner can expand and restore a hidden last reply without exposing it to readers",async()=>{
  const {request,sign,a,b,owner,guest}=fixture();
  await sign(a,"reader1");await sign(b,"reader2");await sign(owner,"owner");
  const root=(await request(a,"POST","comments/math1.questions",{body:"root"})).comment;
  const child=(await request(b,"POST","comments/math1.questions",{body:"child",parentId:root.id})).comment;
  await request(owner,"POST","comments/math1.questions/"+child.id+"/moderate",{action:"hide"});
  assert.equal((await request(guest,"GET","comments/math1.questions")).comments[0].replyCount,0);
  assert.equal((await request(owner,"GET","comments/math1.questions")).comments[0].replyCount,1);
  assert.equal((await request(guest,"GET","comments/math1.questions?parentId="+root.id)).total,0);
  assert.equal((await request(owner,"GET","comments/math1.questions?parentId="+root.id)).comments[0].status,"hidden");
  await request(owner,"POST","comments/math1.questions/"+child.id+"/moderate",{action:"restore"});
  assert.equal((await request(guest,"GET","comments/math1.questions?parentId="+root.id)).total,1);
});
test("public author metadata labels verified owner only, never trusts client identity",async()=>{
  const {request,sign,guest,a,owner}=fixture();
  await sign(a,"reader1");await sign(owner,"owner");
  const impostor=(await request(a,"POST","comments/math1.questions",{body:"visitor",user_id:"test-owner",author:{id:"test-owner",login:"local-owner",isOwner:true}})).comment;
  assert.deepEqual(impostor.author,{id:"test-reader1",login:"local-reader1",isOwner:false});
  const maintainer=(await request(owner,"POST","comments/math1.questions",{body:"maintainer"})).comment;
  assert.deepEqual(maintainer.author,{id:"test-owner",login:"local-owner",isOwner:true});
  const publicRows=(await request(guest,"GET","comments/math1.questions")).comments;
  assert.equal(publicRows.find(row=>row.id===maintainer.id).author.isOwner,true);
  assert.equal(publicRows.find(row=>row.id===impostor.id).author.isOwner,false);
  assert.ok(publicRows.every(row=>!/^\d+$/.test(row.author.id)));
  const p=fixture(true);
  p.env.INTERACTIONS_GITHUB_OWNER_ID="114509813";
  const timestamp="2026-12-27T08:00:00.000Z";
  for(const [id,userId,login] of [
    ["11111111-1111-1111-1111-111111111111","114509813","CHNragdoll"],
    ["22222222-2222-2222-2222-222222222222","123456789","lookalike"],
    ["33333333-3333-3333-3333-333333333333","test-owner","local-owner"]
  ]) {
    p.sqlite.prepare("INSERT INTO comments(id,resource_id,user_id,user_login,body,version_json,category,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)")
     .run(id,"math1.questions",userId,login,"fixture","null","other",timestamp,timestamp);
  }
  const realRows=(await p.request(p.guest,"GET","comments/math1.questions")).comments;
  assert.equal(realRows.find(row=>row.author.id==="114509813").author.isOwner,true);
  assert.equal(realRows.find(row=>row.author.id==="123456789").author.isOwner,false);
  assert.equal(realRows.find(row=>row.author.id==="test-owner").author.isOwner,false);
});
