"""Owner App packaging/restore. No credentials are embedded in archives or in Git."""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, subprocess, tempfile, zipfile
from pathlib import Path
from .bundle import packed_json, reviewed_snapshot, timestamp
from .publish import KV,CURRENT
NAMES={"snapshot.json":"latest-owner-snapshot.json.gpg","history.json":"latest-owner-history.json.gpg","index.html":"latest-owner-dashboard.html.gpg"}
MAX_ZIP=64*1024**2

def sha(data): return hashlib.sha256(data).hexdigest()
def write(path,data):
    with open(path,"xb") as fp:fp.write(data)
def load(path):return json.loads(Path(path).read_bytes())
def check_ptr(p,allow_validation=False):
    if not isinstance(p,dict) or type(p.get("version"))!=int or p["version"]!=1 or any(type(p.get(k))!=int or p[k]<=0 for k in ["artifactId","runId"]):raise ValueError("invalid retained artifact pointer")
    for k in ("sha256","historySha256"):
        if not isinstance(p.get(k),str) or not re.fullmatch(r'[0-9a-f]{64}',p[k]):raise ValueError("missing artifact checksum")
    if "historyFileSha256" in p and not re.fullmatch(r"[0-9a-f]{64}",str(p["historyFileSha256"])):raise ValueError("invalid history file digest")
    timestamp(p["collectedAt"])
    if "validationOnly" in p:
        if not allow_validation or p["validationOnly"] is not True or "dashboardURL" in p or "previousArtifactId" in p:raise ValueError("validation artifact cannot activate production")
    return p

def secure_gpg_home():
    # --no-options does not initialize GnuPG's default directory. Either the
    # historical proof or the previous encrypted App artifact can be the first
    # invocation on a fresh runner, depending on the sticky private marker.
    home=Path(os.environ.get("GNUPGHOME") or Path.home()/".gnupg")
    if home.is_symlink():raise ValueError("owner-only GnuPG home required")
    home.mkdir(mode=0o700,exist_ok=True)
    if home.is_symlink() or not home.is_dir() or home.stat().st_uid!=os.getuid() or home.stat().st_mode&0o077:
        raise ValueError("owner-only GnuPG home required")
    return home

def gpg(source,destination,decrypt=False):
    secret=os.environ.get("STAR_ROSTER_PASSPHRASE","")
    if not secret or "\n" in secret: raise ValueError("archive credential unavailable")
    home=secure_gpg_home()
    args=["gpg","--no-options","--homedir",str(home),"--quiet","--batch","--no-tty","--pinentry-mode","loopback","--no-symkey-cache","--passphrase-fd","0","--output",str(destination)]
    if decrypt:args+=["--decrypt"]
    else:args+=["--compress-algo","ZLIB","--compress-level","6","--cipher-algo","AES256","--symmetric"]
    r=subprocess.run(args+[str(source)],input=(secret+"\n").encode(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if r.returncode:raise RuntimeError("archive encryption/decryption failed; not advancing")
    destination.chmod(0o600)

def compact(s):
    # Native Export discards rolling history for per-run samples. Preserve the
    # whole current sample, latest slot points and windows; cumulative time
    # series are saved in the separate fully verified history file.
    s=dict(s);s["history"]={k:v for k,v in s["history"].items() if k in {"views_window","clones_window"}}
    s["download_slots"]=[{**v,**{k:v[k][-1:] for k in ("points","utc_points") if k in v}} for v in s.get("download_slots",[])]
    return s

def build(source,out,compact_out):
    data=load(source/"snapshot.json");history=load(source/"history.json");reviewed_snapshot(data,history)
    if 'id="metrics-data"' not in (source/"index.html").read_text():raise ValueError("full dashboard artifact required")
    out.mkdir(mode=0o700)
    for name,encrypted in NAMES.items():gpg(source/name,out/encrypted)
    if sum(f.stat().st_size for f in out.iterdir())>MAX_ZIP-1024**2:raise ValueError("App artifact exceeds storage budget")
    with tempfile.TemporaryDirectory(dir=out.parent) as t:
        small=Path(t)/"one-sample.json";write(small,packed_json(compact(data)));gpg(small,compact_out)
        # Verify *all* three members before allowing the producer to publish them.
        for name,encrypted in NAMES.items():
            restored=Path(t)/name;gpg(out/encrypted,restored,True)
            if sha(restored.read_bytes())!=sha((source/name).read_bytes()):raise RuntimeError("App archive read-back failed")
        check=Path(t)/"sample-check.json";gpg(compact_out,check,True)
        if small.read_bytes()!=check.read_bytes():raise RuntimeError("per-run sample did not round-trip")

def pointer(render,artifact,artifact_sha,run,previous=None,validation_only=False):
    i={"version":1,"artifactId":int(artifact),"runId":int(run),"sha256":artifact_sha.removeprefix("sha256:"),
       "collectedAt":timestamp(load(render/"snapshot.json")["collected_at"]),"historySha256":sha(packed_json(load(render/"history.json")))}
    i["historyFileSha256"]=sha((render/"history.json").read_bytes())
    if validation_only:
        if previous is not None:raise ValueError("rehearsal cannot link a production pointer")
        i["validationOnly"]=True
        check_ptr(i,allow_validation=True)
    else:
        from .cutover import host_url
        i["dashboardURL"]=host_url(os.environ["OWNER_DASHBOARD_URL"])+"/"
        check_ptr(i)
        if previous:i["previousArtifactId"]=check_ptr(previous)["artifactId"]
    return i

def extract_history(zip_path,expected,destination):
    if zip_path.stat().st_size>MAX_ZIP or sha(zip_path.read_bytes())!=expected["sha256"]:raise ValueError("artifact checksum mismatch")
    with zipfile.ZipFile(zip_path) as z:
        members=z.infolist()
        if len(members)!=3 or {m.filename for m in members}!=set(NAMES.values()) or sum(m.file_size for m in members)>MAX_ZIP:
            raise ValueError("unexpected encrypted artifact members")
        with tempfile.TemporaryDirectory(dir=destination.parent) as t:
            encrypted=Path(t)/"history.gpg";write(encrypted,z.read(NAMES["history.json"]))
            restored=Path(t)/"history.json";gpg(encrypted,restored,True)
            if expected.get("historyFileSha256") and sha(restored.read_bytes())!=expected["historyFileSha256"]:raise ValueError("exact history file checksum mismatch")
            if sha(packed_json(load(restored)))!=expected["historySha256"]:raise ValueError("restored history mismatch")
            shutil.copyfile(restored,destination);destination.chmod(0o600)

def restore(expected,dest):
    import gzip
    check_ptr(expected)
    if dest.exists():raise FileExistsError("restore target not empty")
    with tempfile.TemporaryDirectory(dir=dest.parent) as t:
        archive=Path(t)/"bundle.zip"
        with archive.open("xb") as f:
            p=subprocess.run(["gh","api","repos/CHNragdoll/anki-pipeline/actions/artifacts/"+str(expected["artifactId"])+"/zip"],stdout=f,stderr=subprocess.DEVNULL)
        if p.returncode==0:
            extract_history(archive,expected,dest);return "App artifact"
    # Expired/pruned GitHub artifact: use the already published *private* KV
    # history, and insist it exactly matches the last committed pointer's digest.
    kv=KV(os.getenv("OWNER_CF_ACCOUNT"),os.getenv("OWNER_KV_NAMESPACE"),os.getenv("OWNER_KV_WRITE_TOKEN"))
    m=json.loads(kv.get(CURRENT) or b"null")
    if not isinstance(m,dict) or m.get("slot") not in {"a","b"} or m.get("generatedAt")!=expected["collectedAt"]:
        raise ValueError("artifact unavailable and private history checkpoint does not match; stop, do not reset history")
    key="owner/v1/slot-"+m["slot"]+"/history";meta=kv.metadata(key)
    if meta.get("release")!=m.get("release"):raise ValueError("stale private restore slot")
    raw=kv.get(key)
    if not raw:raise ValueError("private backup unavailable")
    hist=gzip.decompress(raw)
    if sha(packed_json(json.loads(hist)))!=expected["historySha256"]:raise ValueError("private backup mismatch")
    write(dest,hist);return "verified private backup"

def main():
    os.umask(0o077);p=argparse.ArgumentParser();sub=p.add_subparsers(dest="command",required=True)
    s=sub.add_parser("build");s.add_argument("render",type=Path);s.add_argument("out",type=Path);s.add_argument("sample",type=Path)
    s=sub.add_parser("pointer");s.add_argument("render",type=Path);s.add_argument("output",type=Path);s.add_argument("artifact");s.add_argument("digest");s.add_argument("run");s.add_argument("--previous",type=Path);s.add_argument("--validation-only",action="store_true")
    s=sub.add_parser("restore");s.add_argument("pointer",type=Path);s.add_argument("destination",type=Path)
    a=p.parse_args()
    if a.command=="build":build(a.render,a.out,a.sample)
    elif a.command=="pointer":write(a.output,packed_json(pointer(a.render,a.artifact,a.digest,a.run,load(a.previous) if a.previous and a.previous.is_file() else None,a.validation_only)))
    else:print("Restored:",restore(load(a.pointer),a.destination))
if __name__=="__main__":main()
