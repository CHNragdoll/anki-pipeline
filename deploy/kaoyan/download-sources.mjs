// Only aggregate counts. No cookies, IPs, user agents, referrers, or per-user rows.
const api = "/api/download-source/";
const gh = "https://github.com/CHNragdoll/anki-pipeline/releases/download/";
const catalogURL = "https://chnragdoll.github.io/anki-pipeline/download-source-catalog.json";
const origins = new Map([["https://kaoyan.dad.ac.cn", "website"], ["https://chnragdoll.github.io", "legacy"]]);
const fileRE = /^([A-Za-z0-9][A-Za-z0-9._-]{0,99})\/([A-Za-z0-9][A-Za-z0-9._+-]{0,200}\.(?:apkg|pdf|zip|txt))$/i;
const day = ms => new Date(ms + 8 * 3600_000).toISOString().slice(0, 10);
const headers = {"Cache-Control":"private, no-store", "Referrer-Policy":"no-referrer", "X-Robots-Tag":"noindex, nofollow"};
function response(status, extra={}, body=null) { return new Response(body, {status, headers:{...headers, ...extra}}); }
function asset(url) {
  if (!url?.startsWith(gh)) return null;
  const path=url.slice(gh.length);
  return fileRE.test(path) ? path : null;
}
function queryAsset(url) {
  if (url.searchParams.size!==1 || !url.search.startsWith("?asset=")) return null;
  // Preserve literal '+' in release filenames as well as the site's encoded beacon value.
  try {return asset(decodeURIComponent(url.search.slice(7)));} catch {return null;}
}
function shouldCount(request) {
  const h=request.headers;
  return h.get("Sec-GPC")!=="1" && h.get("DNT")!=="1" &&
    !/prefetch|preview|prerender/i.test([h.get("Purpose"),h.get("Sec-Purpose"),h.get("X-Purpose")].join(" ")) &&
    !/bot\b|crawler|spider|slackbot|facebookexternalhit|discordbot|whatsapp|linkpreview/i.test(h.get("User-Agent") || "");
}
let cache;
async function catalog() {
  if (cache && Date.now()<cache.until) return cache.value;
  const r=await fetch(catalogURL, {cf:{cacheTtl:300, cacheEverything:true},redirect:"manual"});
  if (!r.ok) throw new Error("catalog unavailable");
  const data=await r.json();
  if (data.version!==1 || !Array.isArray(data.assets) || !data.assets.length || data.assets.length>5000)
    throw new Error("unexpected catalog");
  const value=new Map();
  for (const key of data.assets) {
    if (typeof key!=="string" || !fileRE.test(key)) continue;
    const meta=data.details?.[key] || {};
    const text=v=>typeof v==="string" && v.length>0 && v.length<=120 ? v : "未标注";
    value.set(key,[text(meta.subject),text(meta.coverage)]);
  }
  if (!value.size) throw new Error("empty catalog");
  cache={until:Date.now()+300_000, value};
  return value;
}
async function record(db, key, source, date) {
  const meta=(await catalog()).get(key);
  if (!meta) return; // Never create unbounded arbitrary asset keys.
  const [release, filename]=key.split("/");
  await db.prepare(`INSERT INTO download_source_day(day,source,release,asset,subject,coverage,requests)
    VALUES(?,?,?,?,?,?,1) ON CONFLICT(day,source,release,asset) DO UPDATE SET requests=requests+1`)
    .bind(date,source,release,filename,...meta).run();
}
function enqueue(request, env, ctx, key, source) {
  if (env?.DOWNLOAD_ATTRIBUTION_ENABLED !== "1" || !env?.DOWNLOAD_SOURCES_DB ||
      !ctx?.waitUntil || !shouldCount(request)) return;
  // Capture the event's day before any asynchronous I/O. Metrics storage is never in the download path.
  ctx.waitUntil(record(env.DOWNLOAD_SOURCES_DB,key,source,day(Date.now())).catch(()=>{}));
}
async function readReport(db, end) {
  const start=day(Date.parse(end+"T00:00:00+08:00")-29*86400_000);
  const rows=[];
  for (let offset=0; ; offset+=500) {
    const {results}=await db.prepare(`SELECT day,source,release,asset,subject,coverage,requests FROM download_source_day
      WHERE day BETWEEN ? AND ? ORDER BY day,source,release,asset LIMIT 500 OFFSET ?`).bind(start,end,offset).all();
    rows.push(...results);
    if (results.length<500) break;
    if (rows.length>60_000) throw new Error("report exceeds limit");
  }
  return {version:1, zone:"Asia/Shanghai", start,end,collectedAt:new Date().toISOString(),rows};
}
export async function downloadSourceRoute(request, env, ctx) {
  const url=new URL(request.url), path=url.pathname;
  if (!path.startsWith(api)) return null;
  const get=request.method==="GET",head=request.method==="HEAD";
  const enabled=env?.DOWNLOAD_ATTRIBUTION_ENABLED==="1" && !!env?.DOWNLOAD_SOURCES_DB;
  if (path===api+"health") {
    if (!get && !head) return response(405,{Allow:"GET, HEAD"});
    if (!enabled) return response(503);
    try {
      await env.DOWNLOAD_SOURCES_DB.prepare("SELECT day FROM download_source_day LIMIT 1").all();
      await catalog();
      return response(200,{"X-Download-Source-Version":"1"},head?null:"ready");
    } catch {return response(503);}
  }
  if (path===api+"report") {
    if (!get) return response(405,{Allow:"GET"});
    if (!env?.DOWNLOAD_SOURCE_REPORT_TOKEN || request.headers.get("Authorization")!=="Bearer "+env.DOWNLOAD_SOURCE_REPORT_TOKEN)
      return response(401);
    if (!enabled) return response(503);
    try {return response(200,{"Content-Type":"application/json; charset=utf-8"},JSON.stringify(await readReport(env.DOWNLOAD_SOURCES_DB,day(Date.now()))));}
    catch {return response(503);}
  }
  if (path===api+"readme") {
    if (!head&&!get) return response(405,{Allow:"GET, HEAD"});
    const key=queryAsset(url);
    if (!key) return response(400);
    if (get) enqueue(request,env,ctx,key,"readme");
    return response(302,{Location:gh+key}); // Even when D1, the catalog or counting is unavailable.
  }
  if (path===api+"click") {
    const origin=request.headers.get("Origin"), source=origins.get(origin);
    if (!source) return response(403);
    const cors={"Access-Control-Allow-Origin":origin,"Vary":"Origin"};
    if (request.method!=="POST") return response(405,{...cors,Allow:"POST"});
    const key=queryAsset(url);
    if (!key) return response(400,cors);
    enqueue(request,env,ctx,key,source);
    return response(204,cors);
  }
  return response(404);
}
