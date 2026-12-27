const {test}=require("node:test");
const assert=require("node:assert/strict");
const {DatabaseSync}=require("node:sqlite");
const fs=require("node:fs");
const path=require("node:path");
const root=path.join(__dirname,"..");
const origin="http://127.0.0.1:8731", canonical="https://kaoyan.dad.ac.cn";
const legacy="https://chnragdoll.github.io";
const registry={version:1,slots:{
  "math1.questions":{label:"数学一真题",version:"all-math1-questions-20261108.pdf"},
  "annual2027.core":{label:"整包",version:"current.zip"}
}};
const key="local-fixture-secret-not-for-production-0123456789";
function adapter(sql){
  let queue=Promise.resolve();
  return {
    prepare(text){
      const stmt=sql.prepare(text);
      const q=args=>({run:async()=>stmt.run(...args),all:async()=>({results:stmt.all(...args)}),bind:(...args)=>q(args)});
      return q([]);
    },
    async batch(queries){
      const run=queue.then(async()=>{
        sql.exec("BEGIN");
        try{
          const out=[];
          for(const q of queries) out.push(await q.all());
          sql.exec("COMMIT"); return out;
        }catch(e){sql.exec("ROLLBACK");throw e;}
      });
      queue=run.catch(()=>{});
      return run;
    }
  };
}
function setup(t){
  const sql=new DatabaseSync(":memory:");
  t.after(()=>sql.close());
  // Exercise both real local migrations against isolated SQLite. This
  // detects integration drift in parent visibility and published counters.
  for(const filename of ["interactions.sql","interaction-comments.sql"])
    sql.exec(fs.readFileSync(path.join(root,"deploy/kaoyan",filename),"utf8"));
  const env={INTERACTIONS_ENABLED:"1",INTERACTIONS_LOCAL:"1",INTERACTIONS_SIGNING_KEY:key,
    INTERACTIONS_CATALOG:JSON.stringify(registry),INTERACTIONS_DB:adapter(sql)};
  return {sql,env};
}
const cookie=r=>r.headers.get("Set-Cookie")?.split(";")[0];
test("real SQLite likes: cross-listing slot, signed first-party voter, idempotent set/cancel, visible comment count and strict allowlist",async t=>{
  const {default:worker}=await import("../deploy/kaoyan/worker.mjs");
  const {sql,env}=setup(t);
  t.mock.method(globalThis,"fetch",async()=>new Response("unexpected upstream",{status:404}));
  const probe=(route,init={},config=env,host=origin)=>worker.fetch(new Request(host+"/api/interactions/"+route,init),config,{});
  const get=async(id="math1.questions",c)=>probe("summary?ids="+id,{headers:c?{Cookie:c}:{}});
  const first=await get();
  assert.equal(first.status,200);
  assert.match(first.headers.get("Set-Cookie"),/HttpOnly/);
  assert.match(first.headers.get("Set-Cookie"),/SameSite=Lax/i);
  const c=cookie(first); assert.ok(c);
  assert.deepEqual(await first.json(),{items:{"math1.questions":{likes:0,comments:0,liked:false}}});
  const put=(id,liked,headers={},config=env)=>probe("likes/"+id,{method:"PUT",headers:{Origin:origin,"Content-Type":"application/json",...headers},body:JSON.stringify({liked})},config);
  assert.equal((await put("math1.questions",true)).status,409);
  assert.equal((await put("math1.questions",true,{Cookie:c,Origin:legacy})).status,403);
  assert.equal((await put("math1.questions",true,{Cookie:c+"tampered"})).status,409);
  assert.equal((await put("annual2027.core-01",true,{Cookie:c})).status,404);
  assert.equal((await get("annual2027.core-01")).status,404);
  const liked=await put("math1.questions",true,{Cookie:c}); assert.equal(liked.status,200);
  assert.deepEqual(await liked.json(),{likes:1,comments:0,liked:true});
  assert.deepEqual(await(await put("math1.questions",true,{Cookie:c})).json(),{likes:1,comments:0,liked:true});
  for(const res of await Promise.all(Array.from({length:8},()=>put("math1.questions",true,{Cookie:c})))){
    assert.equal(res.status,200);assert.equal((await res.json()).likes,1);
  }
  assert.equal((await put("math1.questions","true",{Cookie:c})).status,400);
  assert.equal((await get("math1.questions,math1.questions")).status,400);
  assert.equal((await get("math1.questions%2Fprivate")).status,400);
  assert.equal((await get("math1.questions",c)).headers.get("Set-Cookie"),null);
  const other=cookie(await get()); assert.notEqual(other,c);
  assert.deepEqual(await(await put("math1.questions",true,{Cookie:other})).json(),{likes:2,comments:0,liked:true});
  const addComment=sql.prepare("INSERT INTO comments(id,resource_id,status,parent_id,hidden_on_delete,user_id,user_login,body,version_json,category,created_at,updated_at) VALUES(?,?,?,?,?,'reader','reader','text','null','other','2026-12-27T00:00:00Z','2026-12-27T00:00:00Z')");
  for(const row of [
    ['1','math1.questions','published',null,0], ['2','math1.questions','hidden',null,0],
    ['3','annual2027.core','deleted',null,0], ['4','math1.questions','published','2',0],
    ['5','math1.questions','deleted',null,1], ['6','math1.questions','published','5',0],
    ['7','annual2027.core','published','3',0]])addComment.run(...row);
  sql.exec("INSERT INTO interaction_like_limits VALUES('expired',0,1,1)");
  assert.deepEqual(await(await get("math1.questions,annual2027.core",c)).json(),{items:{
    "math1.questions":{likes:2,comments:1,liked:true},"annual2027.core":{likes:0,comments:1,liked:false}}});
  assert.deepEqual(await(await put("math1.questions",false,{Cookie:c})).json(),{likes:1,comments:1,liked:false});
  assert.deepEqual(await(await put("math1.questions",false,{Cookie:c})).json(),{likes:1,comments:1,liked:false});
  assert.equal(sql.prepare("SELECT COUNT(*) n FROM interaction_likes").get().n,1);
  assert.equal(sql.prepare("SELECT SUM(likes) n FROM interaction_like_counts").get().n,1);
  assert.equal(sql.prepare("SELECT COUNT(*) n FROM interaction_like_limits WHERE bucket='expired'").get().n,0);
  assert.equal((await probe("summary?ids=math1.questions",{}, {...env,INTERACTIONS_CATALOG:""})).status,503);
  assert.equal((await probe("summary?ids=math1.questions",{},{...env,INTERACTIONS_ENABLED:"0"})).status,503);
  const updated={...env,INTERACTIONS_CATALOG:JSON.stringify({version:1,slots:{...registry.slots,"math1.questions":{label:"数学一更新",version:"new.pdf"}}})};
  assert.equal((await(await probe("summary?ids=math1.questions",{headers:{Cookie:other}},updated)).json()).items["math1.questions"].likes,1);
});

test("production reader CORS and write throttling without raw source address persistence",async t=>{
  const {default:worker}=await import("../deploy/kaoyan/worker.mjs");
  const {sql,env:local}=setup(t);
  const env={...local,INTERACTIONS_LOCAL:"0",INTERACTIONS_CATALOG:undefined};
  t.mock.method(globalThis,"fetch",async url=>{assert.equal(String(url),"https://chnragdoll.github.io/anki-pipeline/library/interaction-slots.json");return Response.json(registry)});
  const probe=(route,init={})=>worker.fetch(new Request(canonical+"/api/interactions/"+route,init),env,{});
  const old=await probe("summary?ids=math1.questions",{headers:{Origin:legacy}});
  assert.equal(old.status,200); assert.equal(old.headers.get("Access-Control-Allow-Origin"),legacy);assert.equal(old.headers.get("Set-Cookie"),null);
  assert.equal(old.headers.get("Access-Control-Allow-Credentials"),null);
  assert.equal((await probe("session",{headers:{Origin:legacy}})).status,403);
  const external=await probe("summary?ids=math1.questions",{headers:{Origin:"https://fake.example"}});assert.equal(external.status,403);
  const first=await probe("summary?ids=math1.questions");assert.match(first.headers.get("Set-Cookie"),/__Host-/);assert.match(first.headers.get("Set-Cookie"),/; Secure/);
  const c=cookie(first), point="203.0.113.4";
  let limited=false;
  for(let i=0;i<36;i++){
    const r=await probe("likes/math1.questions",{method:"PUT",headers:{Origin:canonical,Cookie:c,"Content-Type":"application/json","CF-Connecting-IP":point},body:'{"liked":true}'});
    if(r.status===429){limited=true;break;}
    assert.equal(r.status,200);
  }
  assert.equal(limited,true);
  const tables=sql.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").all().map(x=>x.name);
  const storage=JSON.stringify(tables.map(name=>sql.prepare('SELECT * FROM "'+name+'"').all()));
  assert.ok(!storage.includes(point));
  assert.ok(!storage.includes(c.split("=")[1]));
});
