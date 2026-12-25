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
  const parts=url.search.slice(1).split("&");
  if (!parts[0].startsWith("asset=") || parts.length>2 || (parts.length===2&&!parts[1].startsWith("page="))) return null;
  // Preserve literal '+' in filenames. Malformed page metadata must not break a download.
  try {return asset(decodeURIComponent(parts[0].slice(6)));} catch {return null;}
}
const canonicalPathRE=/^\/(?:$|(?:math|politics|english|cs408|management199|economics396|answer-sheets|workbooks)\/$|(?:catalog|resources)\/[A-Za-z0-9][A-Za-z0-9._-]{0,120}\/$)/;
function pageURL(source,path) {
  if(source==="readme") return "https://github.com/CHNragdoll/anki-pipeline";
  return (source==="website"?"https://kaoyan.dad.ac.cn":"https://chnragdoll.github.io/anki-pipeline")+path;
}
function initiatingPage(request,source,known) {
  if(source==="readme") return ["/","readme-entry"]; // Tagged README entry; NOT proof of where a copied link was clicked.
  const path=new URL(request.url).searchParams.get("page");
  if(!path||!canonicalPathRE.test(path)||!known.has(path)) return null;
  let evidence="tagged";
  // Keep only a match flag; never persist raw Referer, its query, or an outside origin.
  // Root-only origin referrers are ambiguous, so do not call them a path match.
  try {
    const r=new URL(request.headers.get("Referer"));
    if(!r.username&&!r.password&&!r.port&&path!=="/"&&r.origin+r.pathname===pageURL(source,path)) evidence="matching-referrer";
  } catch {}
  return [path,evidence];
}
function shouldCount(request) {
  const h=request.headers;
  return h.get("Sec-GPC")!=="1" && h.get("DNT")!=="1" &&
    (request.method!=="GET" || (!h.has("Sec-Fetch-Dest") || ["document","empty"].includes(h.get("Sec-Fetch-Dest")))) &&
    (request.method!=="GET" || !h.has("Sec-Fetch-Mode") || h.get("Sec-Fetch-Mode")==="navigate") &&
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
  const pages=new Set(Array.isArray(data.pages)&&data.pages.length<=1000 ? data.pages.filter(x=>typeof x==="string"&&canonicalPathRE.test(x)) : []);
  const dataWithPages={assets:value,pages};
  cache={until:Date.now()+300_000, value:dataWithPages};
  return dataWithPages;
}
const second = ms => new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
const pageSize=500;
async function record(db, key, source, received, request) {
  const {assets,pages}=await catalog();
  const meta=assets.get(key);
  if (!meta) return;
  const [release, filename]=key.split("/");
  // One transaction: never expose a timed request twice or without its daily total.
  const writes=[
    db.prepare(`INSERT INTO download_source_day(day,source,release,asset,subject,coverage,requests)
      VALUES(?,?,?,?,?,?,1) ON CONFLICT(day,source,release,asset) DO UPDATE SET requests=requests+1`)
      .bind(day(received),source,release,filename,...meta),
    db.prepare(`INSERT INTO download_source_second(received_at,source,release,asset,committed_at,requests)
      VALUES(?,?,?,?,strftime('%Y-%m-%dT%H:%M:%SZ','now'),1)
      ON CONFLICT(received_at,source,release,asset,committed_at) DO UPDATE SET requests=requests+1`)
      .bind(second(received),source,release,filename)
  ];
  const marked=initiatingPage(request,source,pages);
  if(marked) writes.push(db.prepare(`INSERT INTO download_source_page_second(received_at,source,release,asset,committed_at,page_path,evidence,requests)
      VALUES(?,?,?,?,strftime('%Y-%m-%dT%H:%M:%SZ','now'),?,?,1)
      ON CONFLICT(received_at,source,release,asset,committed_at,page_path,evidence) DO UPDATE SET requests=requests+1`)
      .bind(second(received),source,release,filename,...marked));
  await db.batch(writes);
}
function enqueue(request, env, ctx, key, source) {
  if (env?.DOWNLOAD_ATTRIBUTION_ENABLED !== "1" || !env?.DOWNLOAD_SOURCES_DB ||
      !ctx?.waitUntil || !shouldCount(request)) return;
  ctx.waitUntil(record(env.DOWNLOAD_SOURCES_DB,key,source,Date.now(),request).catch(()=>{}));
}
const isoRE=/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
function validDay(v) {return typeof v==="string" && /^\d{4}-\d{2}-\d{2}$/.test(v) && Number.isFinite(Date.parse(v)) && new Date(v).toISOString().slice(0,10)===v;}
function cursorData(url) {
  if (!url.search || ["?detail=1","?detail=2"].includes(url.search)) return null;
  if(url.searchParams.size!==1 || !url.searchParams.has("cursor")) throw Error("bad cursor");
  const raw=url.searchParams.get("cursor");
  if(!/^[A-Za-z0-9_-]{1,800}$/.test(raw)) throw Error("bad cursor");
  const v=JSON.parse(atob(raw.replace(/-/g,"+").replace(/_/g,"/")));
  if(!Array.isArray(v)||(![6,7].includes(v.length))||!v.every(x=>typeof x==="string")|| (v.length===7&&v[6]!=="2")||
     (v[5]!=="" && !validDay(v[5]))||
     !isoRE.test(v[0])||!Number.isFinite(Date.parse(v[0]))||!isoRE.test(v[1])||
     !["website","readme","legacy"].includes(v[2])||!fileRE.test(v[3]+"/"+v[4])) throw Error("bad cursor");
  return v;
}
const encodeCursor = v=>btoa(JSON.stringify(v)).replace(/=/g,"").replace(/\+/g,"-").replace(/\//g,"_");
async function readReport(db, cursor, detailed, partition, pageDetails=false) {
  const asOf=cursor?.[0] ?? (await db.prepare("SELECT strftime('%Y-%m-%dT%H:%M:%SZ','now','-1 second') AS cutoff").all()).results[0].cutoff;
  const end=partition||day(Date.parse(asOf)), endMs=Date.parse(end+"T00:00:00+08:00");
  const first=second(endMs-(partition?0:29)*86400_000), until=second(endMs+86400_000), start=day(Date.parse(first));
  const base={version:1,zone:"Asia/Shanghai",start,end,asOf,collectedAt:asOf};
  if(!cursor) {
    const rows=[];
    let after=["","","",""];
    for (;;) {
      // Daily totals remain authoritative, including date-only records from the old Worker.
      // Remove increments committed after our closed-second cutoff from the live totals.
      const {results}=await db.prepare(`WITH later AS (
        SELECT date(received_at,'+8 hours') AS day, source,release,asset,sum(requests) AS n FROM download_source_second
        WHERE received_at>=? AND received_at<? AND committed_at>? GROUP BY 1,2,3,4)
        SELECT d.day,d.source,d.release,d.asset,d.subject,d.coverage,d.requests-coalesce(l.n,0) AS requests
        FROM download_source_day d LEFT JOIN later l USING(day,source,release,asset)
        WHERE d.day BETWEEN ? AND ? AND (d.day,d.source,d.release,d.asset)>(?,?,?,?)
        AND d.requests>coalesce(l.n,0) ORDER BY d.day,d.source,d.release,d.asset LIMIT 500`)
        .bind(first,until,asOf,start,end,...after).all();
      rows.push(...results);
      if(rows.length>60_000) throw Error("use single-day export");
      if(results.length<500) break;
      const r=results.at(-1);after=[r.day,r.source,r.release,r.asset];
    }
    base.rows=rows;
    if(!detailed) {delete base.asOf;return base;}
    base.timedRequests=(await db.prepare(`SELECT coalesce(sum(requests),0) AS n FROM download_source_second
      WHERE received_at>=? AND received_at<? AND committed_at<=?`).bind(first,until,asOf).all()).results[0].n;
  }
  const args=[first,until,asOf,...(cursor?cursor.slice(1,5):[])];
  const {results}=await db.prepare(`SELECT s.received_at AS occurredAt,s.source,s.release,s.asset,d.subject,d.coverage,sum(s.requests) AS requests
    FROM download_source_second s JOIN download_source_day d ON d.day=date(s.received_at,'+8 hours') AND
    (d.source,d.release,d.asset)=(s.source,s.release,s.asset)
    WHERE s.received_at>=? AND s.received_at<? AND s.committed_at<=?
    ${cursor?"AND (s.received_at,s.source,s.release,s.asset)<(?,?,?,?)":""}
    GROUP BY s.received_at,s.source,s.release,s.asset ORDER BY s.received_at DESC,s.source DESC,s.release DESC,s.asset DESC LIMIT 501`)
    .bind(...args).all();
  let events=results.slice(0,pageSize), more=results.length>pageSize;
  if(pageDetails&&events.length) {
    const key=e=>[e.occurredAt,e.source,e.release,e.asset];
    const equal=(a,b)=>a.every((v,i)=>v===b[i]);
    // Cap an HTTP page, not the archive. Normally a full 500 second groups fit;
    // exceptionally wide page dimensions shorten the page at a whole event boundary.
    const {results:details}=await db.prepare(`SELECT received_at AS occurredAt,source,release,asset,page_path,evidence,sum(requests) AS requests
      FROM download_source_page_second WHERE (received_at,source,release,asset)<=(?,?,?,?)
      AND (received_at,source,release,asset)>=(?,?,?,?) AND committed_at<=?
      GROUP BY 1,2,3,4,5,6 ORDER BY received_at DESC,source DESC,release DESC,asset DESC,page_path,evidence LIMIT 4001`)
      .bind(...key(events[0]),...key(events.at(-1)),asOf).all();
    if(details.length>4000) {
      const boundary=key(details.at(-1));
      const i=events.findIndex(x=>equal(key(x),boundary));
      if(i<=0) throw Error("page dimension exceeds one response");
      events=events.slice(0,i);more=true;
    }
    const parents=new Map(events.map(x=>[JSON.stringify(key(x)),x]));
    for(const row of details) {
      const parent=parents.get(JSON.stringify(key(row))); if(!parent) continue;
      if(row.source==="readme" ? (row.page_path!=="/"||row.evidence!=="readme-entry") :
          (!canonicalPathRE.test(row.page_path)||!["tagged","matching-referrer"].includes(row.evidence)||
          (row.page_path==="/"&&row.evidence==="matching-referrer"))) throw Error("invalid stored page dimension");
      (parent.pages??=[]).push({url:pageURL(row.source,row.page_path),evidence:row.evidence,requests:row.requests});
    }
    for(const e of events) if(e.pages && e.pages.reduce((n,p)=>n+p.requests,0)>e.requests) throw Error("page counts exceed second");
  }
  const last=events.at(-1);
  return {...base,events,eventsTruncated:more,eventsNext:more?encodeCursor([asOf,last.occurredAt,last.source,last.release,last.asset,partition||"",...(pageDetails?["2"]:[])]):null};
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
      await env.DOWNLOAD_SOURCES_DB.prepare("SELECT received_at FROM download_source_second LIMIT 1").all();
      await env.DOWNLOAD_SOURCES_DB.prepare("SELECT received_at FROM download_source_page_second LIMIT 1").all();
      await catalog();
      return response(200,{"X-Download-Source-Version":"1","X-Download-Channel-Gateway":"3"},head?null:"ready");
    } catch {return response(503);}
  }
  if (path===api+"report") {
    if (!get) return response(405,{Allow:"GET"});
    if (!env?.DOWNLOAD_SOURCE_REPORT_TOKEN || request.headers.get("Authorization")!=="Bearer "+env.DOWNLOAD_SOURCE_REPORT_TOKEN)
      return response(401);
    if (!enabled) return response(503);
    let cursor=null,partition="",pageDetails=url.searchParams.get("detail")==="2";
    try {
      if(url.searchParams.size===2 && ["1","2"].includes(url.searchParams.get("detail")) && url.searchParams.has("day")) {
        partition=url.searchParams.get("day"); if(!validDay(partition)||partition>day(Date.now())) return response(400);
      } else {cursor=cursorData(url); if(cursor) {partition=cursor[5];pageDetails=cursor[6]==="2";}}
    } catch {return response(400);}
    try {return response(200,{"Content-Type":"application/json; charset=utf-8"},JSON.stringify(await readReport(env.DOWNLOAD_SOURCES_DB,cursor,Boolean(url.search),partition,pageDetails)));}
    catch {return response(503);}
  }
  const channel=path.slice(api.length);
  if (["readme","website","legacy"].includes(channel)) {
    if (!head&&!get) return response(405,{Allow:"GET, HEAD"});
    const key=queryAsset(url);
    if (!key) return response(400);
    if (get) enqueue(request,env,ctx,key,channel);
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
