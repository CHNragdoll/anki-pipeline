import {commentRoute} from "./comments.mjs";

// Public interactive resources are represented by the same stable top-level
// download slots used by the library. Never infer a new slot from a filename,
// a ZIP member, or a URL supplied by a visitor.
const prefix="/api/interactions/";
const canonical="https://kaoyan.dad.ac.cn";
const oldOfficial="https://chnragdoll.github.io";
const catalogURL=oldOfficial+"/anki-pipeline/library/interaction-slots.json";
const slotRE=/^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$/;
const digestRE=/^[0-9a-f]{64}$/;
const localHosts=new Set(["localhost","127.0.0.1","[::1]"]);
const maxBatch=80;
let productionCatalog;

function parseCatalog(data){
    if(data?.version!==1||!data.slots||typeof data.slots!=="object"||Array.isArray(data.slots))
        throw Error("invalid catalog");
    const rows=Object.entries(data.slots);
    if(!rows.length||rows.length>1000)throw Error("invalid catalog");
    const result=new Map();
    for(const [id,meta] of rows){
        if(!slotRE.test(id)||typeof meta?.label!=="string"||!meta.label.trim()||meta.label.length>300||
            typeof meta.version!=="string"||!meta.version.trim()||meta.version.length>240||
            /[\/\\\u0000-\u001f\u007f]/.test(meta.version))
            throw Error("invalid catalog entry");
        if(meta.file!==undefined&&meta.file!==meta.version)throw Error("inconsistent version");
        const row={file:meta.version};
        if(typeof meta.digest==="string"&&digestRE.test(meta.digest)){
            row.digest=meta.digest;
            if(meta.digestSource==="release-metadata"||meta.digestSource==="published-checksum")
                row.digestSource=meta.digestSource;
        }
        if(typeof meta.date==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(meta.date))row.date=meta.date;
        if(Number.isSafeInteger(meta.assetId)&&meta.assetId>0)row.assetId=meta.assetId;
        result.set(id,row);
    }
    return result;
}

async function readCatalog(env,isLocal){
    // Local runs never consult an upstream registry or production state, even
    // if the local manifest is absent/invalid. Fail closed instead.
    if(isLocal)return parseCatalog(JSON.parse(env.INTERACTIONS_CATALOG||"null"));
    if(productionCatalog?.until>Date.now())return productionCatalog.value;
    const r=await fetch(catalogURL,{redirect:"manual",cf:{cacheTtl:60,cacheEverything:true}});
    if(!r.ok)throw Error("catalog unavailable");
    const value=parseCatalog(await r.json());
    productionCatalog={until:Date.now()+60_000,value};
    return value;
}

const encoder=new TextEncoder();
function b64url(bytes){return btoa(String.fromCharCode(...bytes)).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"");}
function unbase64(value){
    if(!/^[A-Za-z0-9_-]+$/.test(value))throw Error("invalid b64");
    return Uint8Array.from(atob(value.replace(/-/g,"+").replace(/_/g,"/")),c=>c.charCodeAt(0));
}
function importKey(secret){
    if(typeof secret!=="string"||encoder.encode(secret).length<32)throw Error("signing key unavailable");
    return crypto.subtle.importKey("raw",encoder.encode(secret),{name:"HMAC",hash:"SHA-256"},false,["sign","verify"]);
}
async function sign(key,text){return b64url(new Uint8Array(await crypto.subtle.sign("HMAC",key,encoder.encode(text))));}
function getCookie(request,name){
    const values=(request.headers.get("Cookie")||"").split(";").map(x=>x.trim()).filter(x=>x.startsWith(name+"="));
    return values.length===1?values[0].slice(name.length+1):null;
}
async function verifiedVoter(request,key,name){
    const raw=getCookie(request,name);
    const match=raw?.match(/^v1\.([A-Za-z0-9_-]{43})\.([A-Za-z0-9_-]{43})$/);
    if(!match)return null;
    const [,id,sig]=match;
    try{
        // Reject non-canonical encodings as well as invalid signatures.
        const signature=unbase64(sig);
        if(b64url(signature)!==sig||b64url(unbase64(id))!==id)return null;
        if(!await crypto.subtle.verify("HMAC",key,signature,encoder.encode("vote-cookie:"+id)))return null;
        return sign(key,"vote-id:"+id);
    }catch{return null;}
}
async function newVoter(key,name,isLocal){
    const id=b64url(crypto.getRandomValues(new Uint8Array(32)));
    const sig=await sign(key,"vote-cookie:"+id);
    const cookie=name+"=v1."+id+"."+sig+"; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000"+(isLocal?"":"; Secure");
    return {id:await sign(key,"vote-id:"+id),cookie};
}
const resultRows=result=>{
    if(result?.success===false||!Array.isArray(result?.results))throw Error("invalid D1 result");
    return result.results;
};
const commentsFilter="c.status='published' AND (c.parent_id IS NULL OR EXISTS(SELECT 1 FROM comments p WHERE p.id=c.parent_id AND p.resource_id=c.resource_id AND (p.status='published' OR (p.status='deleted' AND p.hidden_on_delete=0))))";
function summaryQueries(db,ids,voterId=null){
    const marks=ids.map(()=>"?").join(",");
    return [
        db.prepare("SELECT resource_id,likes FROM interaction_like_counts WHERE resource_id IN ("+marks+")").bind(...ids),
        db.prepare("SELECT resource_id,COUNT(*) AS comments FROM comments c WHERE "+commentsFilter+" AND resource_id IN ("+marks+") GROUP BY resource_id").bind(...ids),
        db.prepare("SELECT resource_id FROM interaction_likes WHERE voter_id=? AND resource_id IN ("+marks+")").bind(voterId,...ids)
    ];
}
function summaryResult(ids,results){
    const items=Object.create(null);
    for(const id of ids)items[id]={likes:0,comments:0,liked:false};
    for(const row of resultRows(results[0]))items[row.resource_id].likes=row.likes;
    for(const row of resultRows(results[1]))items[row.resource_id].comments=row.comments;
    for(const row of resultRows(results[2]))items[row.resource_id].liked=true;
    return items;
}
async function summaries(db,ids,voterId){
    return summaryResult(ids,await db.batch(summaryQueries(db,ids,voterId)));
}

// Rate limits use fixed short windows; source addresses are HMAC'ed with the
// window before they ever reach D1. Limits are deliberately approximate
// anti-abuse, not real-person identity. Expired buckets are pruned in bounded
// batches. All keys/values are server-generated; no raw address/agent/cookie.
async function permitVote(db,key,voterId,request,isLocal){
    const now=Math.floor(Date.now()/1000);
    const start=Math.floor(now/60)*60;
    const expires=start+180;
    const voter=await sign(key,"vote-limit:voter:"+start+":"+voterId);
    // Cloudflare injects CF-Connecting-IP on the production request. Local
    // fixtures do not trust it. If missing in production, keep per-voter limit
    // and a shared fallback bucket rather than trusting X-Forwarded-For.
    const address=isLocal?"local":(request.headers.get("CF-Connecting-IP")||"unavailable").slice(0,128);
    const source=await sign(key,"vote-limit:source:"+start+":"+address);
    const bucket=(name,max)=>db.prepare(
        "INSERT INTO interaction_like_limits(bucket,window_start,expires_at,requests) VALUES(?,?,?,1) "+
        "ON CONFLICT(bucket,window_start) DO UPDATE SET requests=requests+1 "+
        "WHERE requests<? RETURNING requests").bind(name,start,expires,max);
    const results=await db.batch([
        bucket(voter,20),bucket(source,60),
        db.prepare("DELETE FROM interaction_like_limits WHERE rowid IN (SELECT rowid FROM interaction_like_limits WHERE expires_at<=? ORDER BY expires_at LIMIT 250)").bind(now)
    ]);
    return resultRows(results[0]).length===1&&resultRows(results[1]).length===1;
}

async function readVoteBody(request){
    if(!/^application\/json(?:\s*;|$)/i.test(request.headers.get("Content-Type")||""))return null;
    if(+request.headers.get("Content-Length")>1024||!request.body)return null;
    const reader=request.body.getReader();
    let total=0;
    const chunks=[];
    try{
        for(;;){
            const {done,value}=await reader.read();
            if(done)break;
            total+=value.byteLength;
            if(total>1024){await reader.cancel();return null;}
            chunks.push(value);
        }
        const bytes=new Uint8Array(total);
        let offset=0;
        for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}
        const obj=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
        if(!obj||Array.isArray(obj)||Object.keys(obj).length!==1||typeof obj.liked!=="boolean")return null;
        return obj;
    }catch{return null;}finally{reader.releaseLock();}
}

export async function interactionRoute(request,env,ctx){
    const url=new URL(request.url);
    if(!url.pathname.startsWith(prefix))return null;
    const path=url.pathname.slice(prefix.length);
    const db=env?.INTERACTIONS_DB;
    const isLocal=env?.INTERACTIONS_LOCAL==="1"&&localHosts.has(url.hostname);
    const activeTarget=isLocal||env?.INTERACTIONS_LOCAL!=="1"&&url.origin===canonical;
    const origin=request.headers.get("Origin");
    const isWriteOrigin=activeTarget&&origin===url.origin;
    const legacyReader=activeTarget&&!isLocal&&origin===oldOfficial;
    const readAllowed=activeTarget&&(!origin||isWriteOrigin||legacyReader);
    const readMethod=["GET","HEAD"].includes(request.method);
    function json(data,status=200,extraHeaders={}){
        const headers=new Headers(extraHeaders);
        headers.set("Cache-Control","private, no-store");
        headers.set("Content-Type","application/json; charset=utf-8");
        headers.set("Vary","Origin");
        headers.set("X-Content-Type-Options","nosniff");
        headers.set("X-Robots-Tag","noindex, nofollow");
        headers.set("Referrer-Policy","no-referrer");
        if(legacyReader&&readMethod)headers.set("Access-Control-Allow-Origin",oldOfficial);
        return new Response(request.method==="HEAD"?null:JSON.stringify(data),{status,headers});
    }
    if(!activeTarget||!readAllowed)return json({error:"forbidden"},403);
    if(request.method==="OPTIONS"){
        const method=request.headers.get("Access-Control-Request-Method");
        if(!legacyReader||method!=="GET")return json({error:"forbidden"},403);
        return new Response(null,{status:204,headers:{"Access-Control-Allow-Origin":oldOfficial,
            "Access-Control-Allow-Methods":"GET","Vary":"Origin","Cache-Control":"private, no-store"}});
    }
    // No cross-origin mutation or old-domain cookie use. Same-origin browser
    // navigation may omit Origin (OAuth login/callback validates own state);
    // every actual mutation below or in the comment module requires Origin.
    if(legacyReader&&(!readMethod||(path!=="summary"&&!/^comments\/[A-Za-z0-9][A-Za-z0-9._-]{0,119}$/.test(path))))
        return json({error:"forbidden"},403);
    if(env?.INTERACTIONS_ENABLED!=="1"||!db)return json({error:"unavailable"},503);
    try{
        const key=await importKey(env.INTERACTIONS_SIGNING_KEY);
        const registry=await readCatalog(env,isLocal);
        const valid=id=>typeof id==="string"&&slotRE.test(id)&&registry.has(id);
        const name=isLocal?"anki_interactions_voter_local":"__Host-anki_interactions_voter";
        let voterId=legacyReader?null:await verifiedVoter(request,key,name);
        const helpers={json,db,isWriteOrigin,isLocal,origin:url.origin,voterId,isAllowedSlot:valid,
            resourceVersion:id=>registry.has(id)?{...registry.get(id)}:null,
            readSummary:async(id,who=null)=>{
                if(!valid(id))throw Error("unknown resource");
                return (await summaries(db,[id],who))[id];
            }};

        if(path==="summary"){
            if(request.method!=="GET")return json({error:"method_not_allowed"},405,{Allow:"GET"});
            if(url.searchParams.size!==1||!url.searchParams.has("ids"))return json({error:"invalid_ids"},400);
            const ids=url.searchParams.get("ids").split(",");
            if(!ids.length||ids.length>maxBatch||new Set(ids).size!==ids.length||
                ids.some(id=>!slotRE.test(id)))return json({error:"invalid_ids"},400);
            if(ids.some(id=>!valid(id)))return json({error:"unknown_resource"},404);
            // Establish the signed voter before the first PUT. Never mint or
            // transmit cookies for the legacy cross-origin read or prefetch.
            let created;
            const fetchSite=request.headers.get("Sec-Fetch-Site");
            if(!voterId&&!legacyReader&&(!fetchSite||fetchSite==="same-origin"||fetchSite==="none")){
                created=await newVoter(key,name,isLocal);
                voterId=created.id;
            }
            const items=await summaries(db,ids,voterId);
            return json({items},200,created?{"Set-Cookie":created.cookie}:{});
        }
        if(path.startsWith("likes/")){
            if(request.method!=="PUT")return json({error:"method_not_allowed"},405,{Allow:"PUT"});
            if(!isWriteOrigin)return json({error:"forbidden"},403);
            const id=path.slice(6);
            if(!valid(id))return json({error:"unknown_resource"},404);
            if(url.search)return json({error:"invalid_request"},400);
            if(!voterId)return json({error:"voter_required"},409);
            const body=await readVoteBody(request);
            if(!body)return json({error:"invalid_request"},400);
            if(!await permitVote(db,key,voterId,request,isLocal))return json({error:"rate_limited"},429,{"Retry-After":"60"});
            const change=body.liked?db.prepare("INSERT OR IGNORE INTO interaction_likes(resource_id,voter_id) VALUES(?,?)").bind(id,voterId):
                db.prepare("DELETE FROM interaction_likes WHERE resource_id=? AND voter_id=?").bind(id,voterId);
            const results=await db.batch([change,...summaryQueries(db,[id],voterId)]);
            return json(summaryResult([id],results.slice(1))[id]);
        }
        // The comment/auth module enforces its own OAuth, owner, CSRF and
        // method checks. Public reads and writes share this validated registry.
        const comment=await commentRoute(request,env,ctx,helpers);
        return comment||json({error:"not_found"},404);
    }catch{
        return json({error:"unavailable"},503);
    }
}
