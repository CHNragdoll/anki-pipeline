// Resource-scoped comments backed only by INTERACTIONS_DB. Treat every body as
// plain text; the browser must insert it via textContent, never innerHTML.
import {authRoute,currentInteractionSession,validInteractionCSRF,boundedJSON,interactionOwnerCheck} from "./interaction-auth.mjs";
const prefix="/api/interactions/comments/";
const cleanBody = value => typeof value==="string"&&value.trim().length>0&&[...value.trim()].length<=2000&&
  !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(value)?value.trim():null;
const categories=new Set(["question","correction","feedback","other"]);
const idRE=/^[a-f0-9-]{36}$/;
const publicRow="(c.status='published' OR (c.status='deleted' AND c.hidden_on_delete=0 AND c.parent_id IS NULL AND EXISTS(SELECT 1 FROM comments d WHERE d.resource_id=c.resource_id AND d.parent_id=c.id AND d.status='published')))";
const visibleParent="(c.parent_id IS NULL OR EXISTS(SELECT 1 FROM comments p WHERE p.resource_id=c.resource_id AND p.id=c.parent_id AND (p.status='published' OR (p.status='deleted' AND p.hidden_on_delete=0))))";
function now(){return new Date().toISOString();}
function serializeVersion(v) {
  if(!v||typeof v!=="object")return "null";
  const result={};
  if(typeof v.file==="string")result.file=v.file.slice(0,250);
  if(typeof v.digest==="string"&&/^[a-fA-F0-9]{64}$/.test(v.digest))result.digest=v.digest;
  if(["release-metadata","published-checksum"].includes(v.digestSource))result.digestSource=v.digestSource;
  if(typeof v.date==="string"&&v.date.length<=64)result.date=v.date;
  if(Number.isSafeInteger(v.assetId)&&v.assetId>0)result.assetId=v.assetId;
  return Object.keys(result).length?JSON.stringify(result):"null";
}
function format(row,session,authorOwner) {
  let version=null;try{version=JSON.parse(row.version_json);}catch{}
  const deleted=row.status==="deleted";
  const author=deleted?null:{id:row.user_id,login:row.user_login,isOwner:authorOwner(row.user_id)};
  return {id:row.id,parentId:row.parent_id,author,body:deleted?"":row.body,version,
    category:row.category,year:row.exam_year,question:row.question,status:row.status,
    createdAt:row.created_at,updatedAt:row.updated_at,pinned:Boolean(row.pinned),resolved:Boolean(row.resolved),
    canEdit:Boolean(session&&session.id===row.user_id&&!deleted&&row.status==="published"),
    canDelete:Boolean(session&&session.id===row.user_id&&!deleted),
    canModerate:Boolean(session?.isOwner&&!deleted),replyCount:Number((session?.isOwner?row.owner_reply_count:row.reply_count)||0),
    ...(session?.isOwner?{reportCount:Number(row.report_count||0),reportReasons:JSON.parse(row.report_reasons||"[]")}:{})};
}
const select="SELECT c.*, (SELECT COUNT(*) FROM comments d WHERE d.resource_id=c.resource_id AND d.parent_id=c.id AND d.status='published') AS reply_count,(SELECT COUNT(*) FROM comments d WHERE d.resource_id=c.resource_id AND d.parent_id=c.id AND d.status<>'deleted') AS owner_reply_count,(SELECT COUNT(*) FROM interaction_comment_reports r WHERE r.comment_id=c.id) AS report_count,(SELECT json_group_array(reason) FROM (SELECT reason FROM interaction_comment_reports r WHERE r.comment_id=c.id ORDER BY created_at DESC LIMIT 20)) AS report_reasons FROM comments c";
const readRow=(db,slot,id)=>db.prepare(select+" WHERE c.resource_id=? AND c.id=?").bind(slot,id).first();
function cursorOf(row){return btoa(JSON.stringify([row.pinned,row.created_at,row.id])).replace(/=+$/g,"");}
function readCursor(value) {
  try{if(typeof value!=="string"||value.length>180||!/^[A-Za-z0-9+/]+$/.test(value))return null;
    const fields=JSON.parse(atob(value)),[pin,time,id]=fields;
    if(!Array.isArray(fields)||fields.length!==3||![0,1].includes(pin)||typeof time!=="string"||
       !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(time)||typeof id!=="string"||!idRE.test(id))return null;
    return fields;
  }catch{return null;}
}
async function consumeRate(db,session) {
  const epoch=Math.floor(Date.now()/1000);
  // Conditional UPSERT is atomic: concurrent requests cannot exceed a bucket.
  const actor=session.realm+":"+session.id, limits=session.isOwner?[[60,30],[3600,200]]:[[60,8],[3600,40]];
  for(const [window,limit] of limits) {
    const row=await db.prepare("INSERT INTO interaction_comment_rate(actor_id,bucket,window_seconds,attempts) VALUES(?,?,?,1) ON CONFLICT(actor_id,bucket,window_seconds) DO UPDATE SET attempts=attempts+1 WHERE attempts<? RETURNING attempts")
      .bind(actor,Math.floor(epoch/window),window,limit).first();
    if(!row)return false;
  }
  // Bounded cleanup: expired buckets are not retained as identity activity history.
  for(const [window] of limits)await db.prepare("DELETE FROM interaction_comment_rate WHERE actor_id=? AND window_seconds=? AND bucket<?")
    .bind(actor,window,Math.floor(epoch/window)-2).run();
  return true;
}
async function listComments(request,slot,session,db,json,authorOwner) {
  const q=new URL(request.url).searchParams;
  const error=(code,status)=>json({error:code},status);
  const owner=Boolean(session?.isOwner);
  const parentId=q.get("parentId"),reported=q.get("reported")==="1";
  if(reported&&!owner)return error("forbidden",403);
  if(parentId) {
    if(!idRE.test(parentId))return error("invalid_id",400);
    const parent=await readRow(db,slot,parentId);
    if(!parent||parent.parent_id||(!owner&&(parent.status==="hidden"||(parent.status==="deleted"&&parent.hidden_on_delete))))return error("not_found",404);
  }
  const rawLimit=q.get("limit");
  if(rawLimit!==null&&!/^\d{1,2}$/.test(rawLimit))return error("invalid_limit",400);
  const limit=rawLimit===null?20:Number(rawLimit);
  if(limit<1||limit>50)return error("invalid_limit",400);
  const rawCursor=q.get("cursor"),cursor=rawCursor===null?null:readCursor(rawCursor);
  if(rawCursor!==null&&!cursor)return error("invalid_cursor",400);
  let base=" WHERE c.resource_id=?";const args=[slot];
  if(parentId){base+=" AND c.parent_id=?";args.push(parentId);}
  else if(!reported)base+=" AND c.parent_id IS NULL";
  if(!owner)base+=" AND "+publicRow+" AND "+visibleParent;
  if(reported)base+=" AND EXISTS(SELECT 1 FROM interaction_comment_reports r WHERE r.comment_id=c.id)";
  const rowCount=await db.prepare("SELECT COUNT(*) AS n FROM comments c"+base).bind(...args).first();
  let query=select+base;
  if(cursor) {
    query+=" AND (c.pinned<? OR (c.pinned=? AND (c.created_at<? OR (c.created_at=? AND c.id<?))))";
    args.push(cursor[0],cursor[0],cursor[1],cursor[1],cursor[2]);
  }
  query+=" ORDER BY c.pinned DESC,c.created_at DESC,c.id DESC LIMIT ?";
  const {results}=await db.prepare(query).bind(...args,limit+1).all();
  const page=results.slice(0,limit);
  return json({comments:page.map(r=>format(r,session,authorOwner)),nextCursor:results.length>limit?cursorOf(page[page.length-1]):null,total:Number(rowCount?.n||0)});
}
async function createComment(request,slot,session,helpers,authorOwner) {
  const {db,json}=helpers;
  const error=(code,status)=>json({error:code},status);
  let data;try{data=await boundedJSON(request);}catch{return error("invalid_json",400);}
  const body=cleanBody(data.body);
  const category=data.category===undefined?"other":data.category;
  const year=data.year===undefined||data.year===null?null:data.year;
  const question=data.question===undefined||data.question===null||data.question===""?null:data.question;
  const parentId=data.parentId===undefined||data.parentId===null||data.parentId===""?null:data.parentId;
  if(body===null||!categories.has(category)||(year!==null&&(!Number.isInteger(year)||year<1900||year>2199))||
     (question!==null&&(typeof question!=="string"||[...question].length>32||/[\u0000-\u001f\u007f]/.test(question)))||
     (parentId!==null&&(typeof parentId!=="string"||!idRE.test(parentId))))return error("invalid_comment",400);
  if(parentId) {
    const parent=await readRow(db,slot,parentId);
    if(!parent||parent.status!=="published")return error("not_found",404);
    if(parent.parent_id)return error("nested_reply_not_supported",400);
  }
  if(!await consumeRate(db,session))return error("rate_limited",429);
  const version=serializeVersion(await helpers.resourceVersion?.(slot)),timestamp=now(),id=crypto.randomUUID();
  // Re-check parent status in the INSERT so a concurrent hide/delete cannot create a visible orphan.
  const changed=await db.prepare("INSERT INTO comments(id,resource_id,parent_id,user_id,user_login,body,version_json,category,exam_year,question,created_at,updated_at) SELECT ?,?,?,?,?,?,?,?,?,?,?,? WHERE ? IS NULL OR EXISTS(SELECT 1 FROM comments p WHERE p.id=? AND p.resource_id=? AND p.parent_id IS NULL AND p.status='published')")
    .bind(id,slot,parentId,session.id,session.login,body,version,category,year,question,timestamp,timestamp,parentId,parentId,slot).run();
  if(!Number(changed?.meta?.changes))return error("not_found",404);
  return json({comment:format(await readRow(db,slot,id),session,authorOwner)},201);
}
async function updateComment(request,slot,id,action,session,helpers,authorOwner) {
  const {db,json}=helpers,method=request.method;
  const error=(code,status)=>json({error:code},status);
  const row=await readRow(db,slot,id);
  if(!row)return error("not_found",404);
  if(!session.isOwner&&row.parent_id) {
    const parent=await readRow(db,slot,row.parent_id);
    if(!parent||parent.status==="hidden"||(parent.status==="deleted"&&parent.hidden_on_delete))return error("not_found",404);
  }
  if(!action&&method==="PATCH") {
    if(row.user_id!==session.id||row.status!=="published")return error("forbidden",403);
    let data;try{data=await boundedJSON(request);}catch{return error("invalid_json",400);}
    const body=cleanBody(data.body);if(body===null)return error("invalid_comment",400);
    if(!await consumeRate(db,session))return error("rate_limited",429);
    const changed=await db.prepare("UPDATE comments SET body=?,updated_at=? WHERE resource_id=? AND id=? AND user_id=? AND status='published'")
      .bind(body,now(),slot,id,session.id).run();
    if(!Number(changed?.meta?.changes))return error("conflict",409);
    return json({comment:format(await readRow(db,slot,id),session,authorOwner)});
  }
  if(!action&&method==="DELETE") {
    if(row.user_id!==session.id)return error("forbidden",403);
    if(row.status==="deleted")return json({ok:true});
    if(!await consumeRate(db,session))return error("rate_limited",429);
    // Clear text/name, preserve only a tombstone and IDs when replies exist.
    await db.prepare("UPDATE comments SET body='',user_login='',question=NULL,exam_year=NULL,category='other',hidden_on_delete=CASE WHEN status='hidden' THEN 1 ELSE 0 END,status='deleted',pinned=0,resolved=0,updated_at=? WHERE resource_id=? AND id=? AND user_id=? AND status<>'deleted'")
      .bind(now(),slot,id,session.id).run();
    return json({ok:true});
  }
  if(action==="moderate"&&method==="POST") {
    if(!session.isOwner)return error("forbidden",403);
    if(row.status==="deleted")return error("not_found",404);
    let data;try{data=await boundedJSON(request);}catch{return error("invalid_json",400);}
    // Select only fixed SQL fragments; no user content interpolated into a statement.
    const changes={hide:"status='hidden',pinned=0",restore:"status='published'",pin:"pinned=1",unpin:"pinned=0",resolve:"resolved=1",unresolve:"resolved=0"};
    if(typeof data.action!=="string"||!Object.hasOwn(changes,data.action))return error("invalid_moderation",400);
    if(["pin","unpin","resolve","unresolve"].includes(data.action)&&(row.parent_id||row.status!=="published"))return error("invalid_moderation",400);
    if(!await consumeRate(db,session))return error("rate_limited",429);
    const changed=await db.prepare("UPDATE comments SET "+changes[data.action]+",updated_at=? WHERE resource_id=? AND id=? AND status<>'deleted'")
      .bind(now(),slot,id).run();
    if(!Number(changed?.meta?.changes))return error("conflict",409);
    return json({comment:format(await readRow(db,slot,id),session,authorOwner)});
  }
  if(action==="report"&&method==="POST") {
    if(row.status!=="published")return error("not_found",404);
    let data;try{data=await boundedJSON(request);}catch{return error("invalid_json",400);}
    if(typeof data.reason!=="string"||!data.reason.trim()||[...data.reason.trim()].length>250||cleanBody(data.reason)===null)
      return error("invalid_report",400);
    if(!await consumeRate(db,session))return error("rate_limited",429);
    await db.prepare("INSERT INTO interaction_comment_reports(comment_id,reporter_id,reason,created_at) VALUES (?,?,?,?) ON CONFLICT(comment_id,reporter_id) DO NOTHING")
      .bind(id,session.id,data.reason.trim(),now()).run();
    return json({ok:true});
  }
  return error("method_not_allowed",405);
}
export async function commentRoute(request,env,ctx,helpers) {
  const {json,db}=helpers;
  const error=(code,status)=>json({error:code},status),path=new URL(request.url).pathname;
  if(!path.startsWith(prefix)&&path!=="/api/interactions/session"&&!path.startsWith("/api/interactions/auth/"))return null;
  try {
    const auth=await authRoute(request,env,helpers);if(auth)return auth;
    if(!db)return error("service_unavailable",503);
    const pieces=path.slice(prefix.length).split("/");
    if(pieces.length>3||!pieces[0]||!helpers.isAllowedSlot(pieces[0]))return error("not_found",404);
    const [slot,id,action]=pieces;
    if(id!==undefined&&!idRE.test(id))return error("not_found",404);
    if(action!==undefined&&!["moderate","report"].includes(action))return error("not_found",404);
    const session=await currentInteractionSession(request,env,db);
    const authorOwner=interactionOwnerCheck(request,env);
    if(request.method==="GET"&&!id)return await listComments(request,slot,session,db,json,authorOwner);
    if(!["POST","PATCH","DELETE"].includes(request.method))return error("method_not_allowed",405);
    if(!helpers.isWriteOrigin)return error("canonical_origin_required",403);
    if(!session)return error("authentication_required",401);
    if(!validInteractionCSRF(request,session))return error("forbidden",403);
    if(!id&&request.method==="POST")return await createComment(request,slot,session,helpers,authorOwner);
    if(id)return await updateComment(request,slot,id,action,session,helpers,authorOwner);
    return error("method_not_allowed",405);
  } catch {
    // SQL, OAuth and validation details are never returned to a visitor.
    return error("service_unavailable",503);
  }
}
