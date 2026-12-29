import {githubGate} from "./github-auth.mjs";
import {announcementRoute} from "./announcements.mjs";
// Separate Worker: never falls through to the public catalog/Pages origin.
// Access authenticates at the edge; identity is obtained only from the runtime.
export const files = Object.freeze({
  shell: "text/html; charset=utf-8", css: "text/css; charset=utf-8",
  js: "text/javascript; charset=utf-8", report: "text/html; charset=utf-8",
  snapshot: "application/json", history: "application/json",
  "download-sources": "application/json", cloudflare: "application/json",
  "search-console": "application/json", ga4: "application/json",
  reconciliation: "application/json", forks: "application/json", git: "application/json",
  "chart-context": "application/json", activity: "application/json",
});
const dataKeys = new Set(Object.keys(files).filter(k => files[k] === "application/json"));
const route = new Map([["/","shell"],["/analystic/","shell"],["/analystic","shell"],
  ["/ui/owner-dashboard.css","css"],["/ui/owner-dashboard.js","js"],
  ["/report/","report"],["/api/v1/manifest","manifest"],
  ...[...dataKeys].map(k=>["/api/v1/"+k,k]),
  ["/report/history.json","history"],["/report/snapshot.json","snapshot"]]);
const noCache = {"Cache-Control":"private, no-store, no-transform, max-age=0","CDN-Cache-Control":"no-store",
  "Cloudflare-CDN-Cache-Control":"no-store","Vary":"Cookie","Referrer-Policy":"no-referrer",
  "X-Content-Type-Options":"nosniff","Strict-Transport-Security":"max-age=31536000","X-Robots-Tag":"noindex, nofollow, noarchive",
  "Permissions-Policy":"camera=(), microphone=(), geolocation=()", "Cross-Origin-Resource-Policy":"same-origin"};
const csp = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'; object-src 'none'";
function reply(status, body=null, extra={}) {
  return new Response(body,{status,headers:{...noCache,"Content-Security-Policy":csp,...extra}});
}
function valid(manifest) {
  return manifest && manifest.version===1 && /^[a-f0-9]{32}$/.test(manifest.release) &&
    ['a','b'].includes(manifest.slot) && typeof manifest.generatedAt==="string" && Number.isFinite(Date.parse(manifest.generatedAt)) &&
    Array.isArray(manifest.available) && manifest.available.every(k=>typeof k==="string" && Object.hasOwn(files,k)) &&
    ["shell","css","js","report","snapshot","history"].every(k=>manifest.available.includes(k)) &&
    (manifest.cloudflareParts===undefined || (manifest.available.includes("cloudflare") &&
      Array.isArray(manifest.cloudflareParts) && new Set(manifest.cloudflareParts).size===manifest.cloudflareParts.length &&
      manifest.cloudflareParts.every(k=>typeof k==="string" && /^[a-f0-9]{64}$/.test(k)))) &&
    Array.isArray(manifest.reportScriptHashes) && manifest.reportScriptHashes.length>=1 &&
    manifest.reportScriptHashes.length<=8 && manifest.reportScriptHashes.every(h=>/^sha256-[A-Za-z0-9+/]{43}=$/.test(h));
}
async function isOwner(env, ctx) {
  if (!env?.OWNER_EMAIL || !env?.OWNER_ACCESS_AUD ||
      !ctx?.access || ctx.access.aud!==env.OWNER_ACCESS_AUD) return false;
  // No wildcard or domain-wide policy. Do not accept a caller-supplied email or token.
  const expected=env.OWNER_EMAIL.trim().toLowerCase();
  if (!/^[^\s*@,;]+@[^\s*@,;]+$/.test(expected)) return false;
  try {
    const user=await ctx.access.getIdentity();
    return typeof user?.email==="string" && user.email.trim().toLowerCase()===expected;
  } catch { return false; }
}
export default {async fetch(request,env,ctx) {
  // Check even for static, HEAD, errors or invalid routes; never read storage first.
  let expires;
  if(env?.OWNER_AUTH_MODE==="github"){
    const verdict=await githubGate(request,env,reply);if(!Number.isSafeInteger(verdict))return verdict;expires=verdict;
  }else if(env?.OWNER_AUTH_MODE!=="access"||!(await isOwner(env,ctx)))return reply(403);
  const pathname=new URL(request.url).pathname;
  // Exactly one owner-only write route; every other route keeps the read-only gate.
  if(pathname==="/api/v1/announcements"){
    if(env.OWNER_AUTH_MODE!=="github")return reply(403);
    return announcementRoute(request,env,reply);
  }
  if (!["GET","HEAD"].includes(request.method)) return reply(405,null,{Allow:"GET, HEAD"});

  const key=route.get(pathname);
  const part=/^\/api\/v1\/cloudflare-part\/([a-f0-9]{64})$/.exec(pathname)?.[1];
  if (!key && !part) return reply(404);
  try {
    const store=env.OWNER_REPORTS;
    if (!store) return reply(503);
    const index=await store.get("owner/v1/current","json");
    if (!valid(index)) return reply(503);
    if (part) {
      // Authenticated owner only, and only immutable objects referenced by
      // the active manifest. Never expose arbitrary KV keys or old generations.
      if (!index.cloudflareParts?.includes(part)) return reply(404);
      const entry=await store.getWithMetadata("owner/v1/cloudflare-parts/"+part,"stream");
      const packed=entry?.value;
      if (!packed || entry?.metadata?.sha256!==part) {
        if (packed) await packed.cancel();
        return reply(503);
      }
      const headers={"Content-Type":"application/json"};
      if (request.method==="HEAD") { await packed.cancel(); return reply(200,null,headers); }
      return reply(200,packed.pipeThrough(new DecompressionStream("gzip")),headers);
    }
    if (key==="manifest") {
      const out={version:1,generatedAt:index.generatedAt,available:index.available.filter(k=>!["shell","css","js"].includes(k))};
      if(env.OWNER_AUTH_MODE==="github"){out.authentication="github";out.sessionExpiresAt=expires*1000;}
      out.summary=Object.fromEntries(["stars","forks","pdfDownloads","ankiDownloads"].filter(k=>Number.isSafeInteger(index.summary?.[k]) && index.summary[k]>=0).map(k=>[k,index.summary[k]]));
      if (Number.isSafeInteger(index.reportBytes) && index.reportBytes>0) out.reportBytes=index.reportBytes;
      return reply(200,request.method==="HEAD"?null:JSON.stringify(out),{"Content-Type":"application/json"});
    }
    if (!index.available.includes(key)) return reply(404);
    const entry=await store.getWithMetadata("owner/v1/slot-"+index.slot+"/"+key,"stream");
    const packed=entry?.value;
    if (entry?.metadata?.release!==index.release) { if (packed) await packed.cancel(); return reply(503); }
    if (!packed) return reply(503);
    const headers={"Content-Type":files[key]};
    if (key==="report") headers["Content-Security-Policy"]=csp.replace("script-src 'self'","script-src "+index.reportScriptHashes.map(h=>"'"+h+"'").join(" "));
    if (request.method==="HEAD") { await packed.cancel(); return reply(200,null,headers); }
    // Bundle is stored gzip for KV size limits; deliver decoded bytes to browsers.
    return reply(200,packed.pipeThrough(new DecompressionStream("gzip")),headers);
  } catch {return reply(503);}
}};
