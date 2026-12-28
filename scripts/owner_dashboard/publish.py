"""Publish an offline prepared bundle to an explicitly configured private KV.

By default this command validates without opening a network connection. A single
trusted writer is required (CI concurrency group, cancel-in-progress: false).
Run with --apply only AFTER the operator has tested the fail-closed Access Worker.
"""
from __future__ import annotations
import argparse, base64, gzip, hashlib, json, os, re, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from .bundle import EXTRAS, MAX_VALUE, MAX_BULK, packed_json, timestamp
CORE={"shell","css","js","report","snapshot","history"}
PREFIX="owner/v1/"
CURRENT=PREFIX+"current"

def validated(bundle):
    index=json.loads((bundle/"current.json").read_bytes())
    rows=json.loads((bundle/"objects.bulk.json").read_bytes())
    if index.get("version")!=1 or not re.fullmatch(r"[0-9a-f]{32}",index["release"]): raise ValueError("invalid release")
    timestamp(index["generatedAt"])
    if "historyImportVersion" in index and index["historyImportVersion"]!=1:raise ValueError("unknown owner history import version")
    keys=set(index["available"])
    if not CORE<=keys<=CORE|EXTRAS or len(index["available"])!=len(keys): raise ValueError("invalid key set")
    if not isinstance(rows,list) or len(rows)!=len(keys): raise ValueError("wrong entry count")
    base=PREFIX+index["release"]+"/"; mapped={}
    for row in rows:
        if set(row)!={"key","value","base64"} or row["base64"] is not True or not row["key"].startswith(base): raise ValueError("invalid row")
        key=row["key"][len(base):]
        if key not in keys or key in mapped: raise ValueError("invalid object key")
        raw=base64.b64decode(row["value"],validate=True)
        if len(raw)>MAX_VALUE or not raw.startswith(b"\x1f\x8b") or raw!=(bundle/(key+".gz")).read_bytes(): raise ValueError("invalid compressed object")
        mapped[key]=(row["value"],hashlib.sha256(raw).digest())
    h=index["reportScriptHashes"]
    if not isinstance(h,list) or not 1<=len(h)<=8 or not all(re.fullmatch(r"sha256-[A-Za-z0-9+/]{43}=",i) for i in h): raise ValueError("invalid script hashes")
    if "cloudflare" in mapped:
        cloud=json.loads(gzip.decompress(base64.b64decode(mapped["cloudflare"][0])))
        if cloud.get("version")==3:
            from .cloudflare_partitions import part_descriptors, unpack
            descriptors=part_descriptors(cloud)
            if index.get("cloudflareParts")!=sorted(descriptors):
                raise ValueError("partition index does not match Cloudflare report")
            for digest in descriptors:
                raw=(bundle/"cloudflare-parts"/(digest+".gz")).read_bytes()
                if len(raw)>MAX_VALUE or hashlib.sha256(raw).hexdigest()!=digest:
                    raise ValueError("invalid prepared Cloudflare partition")
                mapped["cloudflare-parts/"+digest]=(base64.b64encode(raw).decode(),bytes.fromhex(digest))
            unpack(cloud,lambda digest:base64.b64decode(mapped["cloudflare-parts/"+digest][0]))
        elif "cloudflareParts" in index:
            raise ValueError("Cloudflare partition index without partitioned report")
    elif "cloudflareParts" in index:
        raise ValueError("Cloudflare partition index without report")
    return index,mapped

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None

class KV:
    def __init__(self,account,namespace,token):
        if not all(re.fullmatch(r"[0-9a-fA-F]{32}",x or "") for x in (account,namespace)) or not token:
            raise ValueError("configure dedicated owner dashboard namespace and publisher credentials")
        self.base=f"https://api.cloudflare.com/client/v4/accounts/{account}/storage/kv/namespaces/{namespace}"
        self.token=token; self.opener=build_opener(NoRedirect())
    def request(self,method,route,body=None,missing=False,content_type="application/json"):
        req=Request(self.base+route,data=body,method=method,headers={"Authorization":"Bearer "+self.token,"Content-Type":content_type,"Cache-Control":"no-cache"})
        try:
            with self.opener.open(req,timeout=60) as response: return response.read()
        except HTTPError as e:
            if missing and e.code==404: return None
            raise RuntimeError(f"Cloudflare namespace {method} failed (HTTP {e.code}), no pointer recovery attempted") from None
        except (URLError,TimeoutError): raise RuntimeError("Cloudflare unavailable, inspect active manifest before retrying") from None
    def get(self,key): return self.request("GET","/values/"+quote(key,safe=""),missing=True)
    def put(self,key,data):
        result=json.loads(self.request("PUT","/values/"+quote(key,safe=""),data,content_type="application/octet-stream"))
        if result.get("success") is not True: raise RuntimeError("Cloudflare write not confirmed")
    def metadata(self,key):
        raw=self.request("GET","/metadata/"+quote(key,safe=""),missing=True)
        return None if raw is None else json.loads(raw)["result"]
    def partition_keys(self,prefix):
        # Listing does not negatively cache absent values. The REST API's
        # opaque cursor is preserved unchanged on every subsequent page.
        result={};cursor=None;seen=set()
        while True:
            query={"prefix":prefix,"limit":1000}
            if cursor:query["cursor"]=cursor
            response=json.loads(self.request("GET","/keys?"+urlencode(query)))
            if response.get("success") is not True or not isinstance(response.get("result"),list):
                raise RuntimeError("Cloudflare partition inventory unavailable")
            for row in response["result"]:
                key=row.get("name")
                if not isinstance(key,str) or not key.startswith(prefix) or key in result:
                    raise RuntimeError("Invalid Cloudflare partition inventory")
                result[key]=row.get("metadata")
            cursor=(response.get("result_info") or {}).get("cursor")
            if not cursor:return result
            if not isinstance(cursor,str) or cursor in seen:raise RuntimeError("Invalid Cloudflare partition cursor")
            seen.add(cursor)
    def put_many(self,rows):
        body=packed_json(rows)
        if len(body)>MAX_BULK: raise ValueError("encoding exceeds publish budget")
        result=json.loads(self.request("PUT","/bulk",body))
        counts=result.get("result") or {}
        if result.get("success") is not True or counts.get("unsuccessful_keys") or ("successful_key_count" in counts and counts["successful_key_count"]!=len(rows)):
            raise RuntimeError("one or more staging writes not confirmed")

def publish(store,index,mapped):
    old_bytes=store.get(CURRENT)
    old=json.loads(old_bytes) if old_bytes is not None else None
    if old is not None and (old.get("slot") not in {"a","b"} or old.get("version")!=1):
        raise ValueError("unexpected existing namespace data; do not write")
    if old is not None and old.get("historyImportVersion")==1 and index.get("historyImportVersion")!=1:
        raise ValueError("owner imported history is active; refuse to publish a partial/downgraded bundle")
    if old is not None and "cloudflareParts" in old and "cloudflareParts" not in index:
        raise ValueError("partitioned Cloudflare history active; refuse to downgrade")
    if old is not None and index["release"]==old.get("release"):
        return old
    if old is not None:
        timestamp(old["generatedAt"])
        from datetime import datetime
        if datetime.fromisoformat(index["generatedAt"].replace("Z","+00:00"))<datetime.fromisoformat(old["generatedAt"].replace("Z","+00:00")):
            raise ValueError("refusing a stale generation")
    slot="b" if old and old["slot"]=="a" else "a"
    base=PREFIX+"slot-"+slot+"/"
    from .cloudflare_partitions import PART_PREFIX, valid_id
    parts={k.split("/",1)[1]:v for k,v in mapped.items() if k.startswith("cloudflare-parts/")}
    core={k:v for k,v in mapped.items() if not k.startswith("cloudflare-parts/")}
    if sorted(parts)!=index.get("cloudflareParts",[]) or not all(valid_id(k) and v[1].hex()==k for k,v in parts.items()):
        raise ValueError("partition publication plan does not match index")
    # Do not GET absent immutable keys before writing: Cloudflare caches
    # negative lookups. Inventory via list, then read and verify existing keys.
    inventory=store.partition_keys(PART_PREFIX) if parts else {}
    protected=set((old or {}).get("cloudflareParts",[]))
    reused=[];pending=[]
    for digest,value in parts.items():
        key=PART_PREFIX+digest
        if key in inventory or digest in protected:
            metadata=inventory.get(key)
            if metadata is not None and metadata!={"sha256":digest}:
                raise RuntimeError("existing Cloudflare partition metadata mismatch; old pointer retained")
            reused.append((key,digest))
        else:
            pending.append(dict(key=key,value=value[0],base64=True,metadata={"sha256":digest}))
    print(f"Cloudflare partitions: {len(reused)} existing, {len(pending)} new.",flush=True)
    def confirm(item):
        key,digest=item
        raw=store.get(key)
        if raw is None:return "value not visible"
        if hashlib.sha256(raw).hexdigest()!=digest:
            raise RuntimeError("Cloudflare partition digest mismatch; old pointer retained")
        metadata=store.metadata(key)
        if metadata is None:return "metadata not visible"
        if metadata!={"sha256":digest}:
            raise RuntimeError("Cloudflare partition metadata mismatch; old pointer retained")
        return None
    def verify(items):
        # Retry only absent value/metadata after a confirmed write. Never retry
        # a corrupt digest, incorrect metadata, auth error, or write itself.
        # One shared backoff for the remaining keys limits runtime and API use.
        missing=list(items)
        for delay in (0,10,20,40,20):
            if not missing:return
            if delay:time.sleep(delay)
            with ThreadPoolExecutor(max_workers=4) as pool:
                reasons=list(pool.map(confirm,missing))
            missing=[item for item,reason in zip(missing,reasons) if reason]
            if missing:
                counts={reason:reasons.count(reason) for reason in set(reasons) if reason}
                print(f"Cloudflare partition round: {len(missing)} awaiting visibility; {counts}",flush=True)
        if missing:raise RuntimeError("Cloudflare partition readback still unavailable after bounded wait; old pointer retained")
    verify(reused)
    batch=[];size=2
    for row in pending:
        n=len(packed_json(row))+1
        if batch and (size+n>MAX_BULK or len(batch)>=1000):
            store.put_many(batch);batch=[];size=2
        batch.append(row);size+=n
    if batch:store.put_many(batch)
    verify([(row["key"],row["metadata"]["sha256"]) for row in pending])
    print("Cloudflare partition content and metadata fully verified.",flush=True)
    rows=[dict(key=base+k,value=v[0],base64=True,metadata={"release":index["release"]}) for k,v in sorted(core.items())]
    if len(packed_json(rows))>MAX_BULK: raise ValueError("encoded staging exceeds publication budget")
    store.put_many(rows)
    for k,(_,digest) in core.items():
        val=store.get(base+k)
        if val is None or hashlib.sha256(val).digest()!=digest or store.metadata(base+k)!={"release":index["release"]}:
            raise RuntimeError("staging verification failed; old pointer retained")
    # Single writer is a prerequisite. The recheck also prevents common operator mistakes.
    if store.get(CURRENT)!=old_bytes: raise RuntimeError("publisher conflict; not promoting")
    current={**index,"slot":slot}
    store.put(CURRENT,packed_json(current))
    readback=store.get(CURRENT)
    if not readback or json.loads(readback)!=current: raise RuntimeError("pointer not confirmed; verify before retrying")
    return current

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("bundle",type=Path);p.add_argument("--apply",action="store_true")
    a=p.parse_args(); index,rows=validated(a.bundle)
    if not a.apply: print(f"Validated {len(rows)} private objects; no network activity.");return
    kv=KV(os.getenv("OWNER_CF_ACCOUNT"),os.getenv("OWNER_KV_NAMESPACE"),os.getenv("OWNER_KV_WRITE_TOKEN"))
    publish(kv,index,rows); print(f"Published and verified {len(rows)} private KV objects. Edge delivery still needs authenticated validation.")
if __name__=="__main__": main()
