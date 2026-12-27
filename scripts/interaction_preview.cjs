#!/usr/bin/env node
// Loopback-only generated-site review with the actual Worker and a Miniflare D1 binding.
// No account configuration, remote binding, wrangler CLI, tunnel or production secrets.
'use strict';
const fs=require('node:fs'), fsp=fs.promises, path=require('node:path'), http=require('node:http');
const {spawnSync}=require('node:child_process'),crypto=require('node:crypto');
const {Readable}=require('node:stream'),{pipeline}=require('node:stream/promises');
const root=path.resolve(__dirname,'..'), deploy=path.join(root,'deploy','kaoyan');
const defaultState=path.join(root,'.local','interaction-preview');
const schemaNames=['interactions.sql','interaction-comments.sql'];
function dep(name,variable){ try{return require(process.env[variable] || name)}catch(e){throw Error('Local package '+name+' unavailable: set '+variable+' to its installed directory. '+e.message)}}
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.mjs':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json; charset=utf-8','.xml':'application/xml','.png':'image/png','.webp':'image/webp','.svg':'image/svg+xml','.jpg':'image/jpeg','.jpeg':'image/jpeg','.ico':'image/x-icon','.woff2':'font/woff2','.pdf':'application/pdf','.vtt':'text/vtt','.webmanifest':'application/manifest+json'};
const csp="default-src 'self'; connect-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-src 'self' blob:; media-src 'self' blob:; object-src 'none'; worker-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'";
function setStaticHeaders(res,type){res.setHeader('content-type',type);res.setHeader('content-security-policy',csp);res.setHeader('x-content-type-options','nosniff');res.setHeader('cache-control','no-store');res.setHeader('x-robots-tag','noindex, nofollow');}
const fail=(res,n,message)=>{res.statusCode=n;res.setHeader('cache-control','no-store');res.end(message)};
async function serveStatic(req,res,url,site,origin){
  if(!['GET','HEAD'].includes(req.method))return fail(res,405,'Read-only static resource');
  let route;try{route=decodeURIComponent(url.pathname)}catch{return fail(res,400,'Invalid path')}
  if(route.includes('\\')||route.includes('\0')||route.split('/').some(p=>p.startsWith('.')))return fail(res,404,'Not found');
  if(route==='/anki-pipeline'){res.writeHead(308,{location:'/anki-pipeline/'});return res.end()}
  const legacy=route.startsWith('/anki-pipeline/');if(legacy)route=route.slice('/anki-pipeline'.length);
  const resolved=path.resolve(site,'.'+route+(route.endsWith('/')?'index.html':''));
  if(!resolved.startsWith(site+path.sep))return fail(res,404,'Not found');
  let real,stat;try{real=await fsp.realpath(resolved);stat=await fsp.stat(real)}catch{return fail(res,404,'Not found')}
  if(!real.startsWith(site+path.sep))return fail(res,404,'Not found');
  if(stat.isDirectory()){res.writeHead(308,{location:url.pathname+'/'+url.search});return res.end()}
  if(!stat.isFile())return fail(res,404,'Not found');
  const ext=path.extname(real);
  setStaticHeaders(res,mime[ext]||'application/octet-stream');
  if(req.method==='HEAD')return res.end();
  if(ext==='.html'){
    // Only the local download-count synchronizer needs a local base. Keep SEO
    // canonical, direct GitHub asset hrefs, independent download metrics intact.
    const html=(await fsp.readFile(real,'utf8')).replace(/(<script\b[^>]*\bdata-site=")https:\/\/kaoyan\.dad\.ac\.cn\/(")/g,'$1'+origin+(legacy?'/anki-pipeline/':'/')+'$2');
    return res.end(html);
  }
  await pipeline(fs.createReadStream(real),res);
}
async function localKey(state){
  const file=path.join(state,'local-signing.key');
  try{await fsp.writeFile(file,crypto.randomBytes(32).toString('hex'),{flag:'wx',mode:0o600})}
  catch(e){if(e.code!=='EEXIST')throw e}
  return (await fsp.readFile(file,'utf8')).trim();
}
function render(site){
  const result=spawnSync(process.env.PYTHON||'python3',[path.join(root,'scripts','render_exam_pages.py'),site],{cwd:root,env:{...process.env,GA4_MEASUREMENT_ID:'',PYTHONDONTWRITEBYTECODE:'1'},stdio:'inherit'});
  if(result.error)throw result.error;
  if(result.status!==0)throw Error('Website generator failed ('+result.status+')');
}
async function migrate(db){
  // SQLite's own statement parser understands multi-line triggers and quoted semicolons.
  function split(sql){
    const program="import sys,sqlite3,json\nacc='';out=[]\nfor char in sys.stdin.read():\n acc+=char\n if char==';' and sqlite3.complete_statement(acc): out.append(acc);acc=''\nif acc.strip(): raise ValueError('incomplete migration statement')\nprint(json.dumps(out))";
    const parsed=spawnSync(process.env.PYTHON||'python3',['-c',program],{input:sql,encoding:'utf8'});
    if(parsed.status!==0)throw Error('Cannot parse local migration: '+parsed.stderr);
    return JSON.parse(parsed.stdout);
  }
  await db.prepare('CREATE TABLE IF NOT EXISTS _local_preview_schema (name TEXT PRIMARY KEY, digest TEXT NOT NULL)').run();
  for(const name of schemaNames){
    const sql=await fsp.readFile(path.join(deploy,name),'utf8'), hash=crypto.createHash('sha256').update(sql).digest('hex');
    const prior=await db.prepare('SELECT digest FROM _local_preview_schema WHERE name=?').bind(name).first();
    if(prior){if(prior.digest!==hash)throw Error(name+' changed. Archive the local state directory and create a fresh preview; existing review data was NOT deleted.');continue}
    await db.batch([...split(sql).map(stmt=>db.prepare(stmt)),db.prepare('INSERT INTO _local_preview_schema (name,digest) VALUES (?,?)').bind(name,hash)]);
  }
}
async function startPreview({port=8731,state=defaultState,site:providedSite,generate=true}={}){
  const {Miniflare,convertV4MiniflareOptions}=dep('miniflare','MINIFLARE_PATH');
  if(!Number.isInteger(port)||port<0||port>65535)throw Error('Invalid local port');
  state=path.resolve(state);await fsp.mkdir(state,{recursive:true,mode:0o700});
  const target=path.resolve(providedSite||path.join(state,'site'));
  if(generate){await fsp.mkdir(target,{recursive:true});render(target)}
  const site=await fsp.realpath(target);
  const manifest=JSON.parse(await fsp.readFile(path.join(site,'library','interaction-slots.json'),'utf8'));
  if(manifest.version!==1 || !manifest.slots || !Object.keys(manifest.slots).length)throw Error('Missing generated slot registry');
  let mf,origin,initialized=false;const blocked=[];
  const server=http.createServer((req,res)=>{(async()=>{
    if(!initialized)return fail(res,503,'Local preview starting');
    if(req.headers.host!==new URL(origin).host)return fail(res,403,'Loopback host only');
    const url=new URL(req.url,origin);if(url.origin!==origin)return fail(res,403,'Local origin only');
    if(url.pathname.startsWith('/api/interactions/')){
      const headers=new Headers();for(const [k,v] of Object.entries(req.headers)){if(!['host','connection','content-length','transfer-encoding'].includes(k)&&v)headers.set(k,Array.isArray(v)?v.join(','):v)}
      const init={method:req.method,headers,redirect:'manual'};
      if(!['GET','HEAD'].includes(req.method)){let size=0;const parts=[];for await(const p of req){size+=p.length;if(size>64*1024)return fail(res,413,'Request too large');parts.push(p)}init.body=Buffer.concat(parts)}
      const r=await mf.dispatchFetch(url.href,init);res.statusCode=r.status;
      for(const [k,v] of r.headers){if(!['set-cookie','transfer-encoding','connection'].includes(k))res.setHeader(k,v)}
      const cookies=r.headers.getSetCookie();if(cookies.length)res.setHeader('set-cookie',cookies);
      if(r.body&&req.method!=='HEAD')await pipeline(Readable.fromWeb(r.body),res);else res.end();
    }else if(url.pathname.startsWith('/api/')||url.pathname.startsWith('/d/'))return fail(res,404,'Non-interaction APIs disabled in local review');
    else await serveStatic(req,res,url,site,origin);
  })().catch(e=>{console.error('Local preview request:',e.message);if(!res.headersSent)fail(res,500,'Local preview error');else res.destroy()})});
  await new Promise((ok,no)=>{server.once('error',no);server.listen(port,'127.0.0.1',ok)});
  origin='http://127.0.0.1:'+server.address().port;
  const close=async()=>{initialized=false;server.closeAllConnections();await Promise.all([new Promise(ok=>server.close(ok)),mf?.dispose()])};
  try{
    const options={name:'anki-interactions-local',host:'127.0.0.1',port:0,inspectorPort:0,cf:false,telemetry:{enabled:false},
      compatibilityDate:'2025-01-01',modulesRoot:deploy,
      modules:['worker.mjs',...fs.readdirSync(deploy).filter(n=>n.endsWith('.mjs') && n!=='worker.mjs' && !n.endsWith('.test.mjs'))].map(name=>({type:'ESModule',path:path.join(deploy,name)})),
      d1Databases:{INTERACTIONS_DB:'anki-interactions-LOCAL-ONLY'},resourcePersistencePath:path.join(state,'d1'),
      bindings:{INTERACTIONS_ENABLED:'1',INTERACTIONS_LOCAL:'1',INTERACTIONS_CATALOG:JSON.stringify(manifest),INTERACTIONS_SIGNING_KEY:await localKey(state),INTERACTIONS_DEV_TEST_AUTH:'1',INTERACTIONS_DEV_ORIGIN:origin},
      outboundService(request){blocked.push(new URL(request.url).origin);return new Response('Remote Worker fetch disabled in local review',{status:503})}};
    mf=new Miniflare(convertV4MiniflareOptions(options));
    await mf.ready;const db=await mf.getD1Database('INTERACTIONS_DB');await migrate(db);initialized=true;
    return {origin,state,site,db,manifest,blocked,close};
  }catch(e){await close();throw e}
}
if(require.main===module){const args=process.argv.slice(2);
  if(args.length && (args.length!==2||args[0]!=='--port'||!/^\d+$/.test(args[1]))){console.error('Usage: node scripts/interaction_preview.cjs [--port 8731]');process.exitCode=2}
  else startPreview({port:args.length?Number(args[1]):8731}).then(({origin,close})=>{
    console.log('LOCAL INTERACTIONS READY: '+origin+'/resources/math1.questions/ (simulated identities, isolated data; no production writes)');
    let stopping=false;for(const sig of ['SIGINT','SIGTERM'])process.on(sig,async()=>{if(stopping)return;stopping=true;await close()});
  }).catch(e=>{console.error(e);process.exitCode=1});
}
module.exports={startPreview,render,defaultState,serveStatic};
