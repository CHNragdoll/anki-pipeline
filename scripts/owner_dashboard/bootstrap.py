"""Local, resumable exact backup of already-public legacy run snapshots.

Default operation is read-only inventory. Encrypted backup output and native
compact companions require explicit 'build'; 'install' only copies verified
ciphertexts to a *dedicated detached data-branch worktree*, never pushes and
never erases the originals. Plain JSON and tar payloads stay in memory.
"""
from __future__ import annotations
import argparse,gzip,hashlib,io,json,os,re,shutil,subprocess,tarfile,tempfile,time
from pathlib import Path
from .archive import compact,sha
from .bundle import ROOT,packed_json
OID=r"(?:[0-9a-f]{40}|[0-9a-f]{64})"
RUN=re.compile(r"runs/([1-9][0-9]*)/([1-9][0-9]*)/snapshot\.json\Z")
PROOF="owner-legacy-backup-proof.gpg"
LIMIT=64*1024**2

def run(repo,*args):
    return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL)
def inventory(repo,ref):
    commit=run(repo,"rev-parse","--verify","--end-of-options",ref+"^{commit}").decode().strip()
    if not re.fullmatch(OID,commit):raise ValueError("invalid commit")
    listing=run(repo,"ls-tree","-rzl",commit,"--","runs")
    entries=[]
    for line in filter(None,listing.split(b"\0")):
        meta,name=line.split(b"\t",1);name=name.decode()
        if not RUN.fullmatch(name):continue
        mode,kind,oid,size=meta.decode().split()
        if mode!="100644" or kind!="blob" or not re.fullmatch(OID,oid) or not 0<int(size)<=LIMIT:raise ValueError("invalid legacy snapshot")
        entries.append([name,oid,int(size)])
    if not entries:raise ValueError("no original snapshots at requested revision")
    entries.sort(key=lambda e:tuple(map(int,RUN.fullmatch(e[0]).groups())))
    return commit,entries
def git_id(raw,oid):
    return hashlib.new("sha1" if len(oid)==40 else "sha256",b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def crypt(data,decrypt=False):
    args=["gpg","--no-options","--quiet","--batch","--no-tty","--pinentry-mode","loopback","--no-symkey-cache"]
    def invoke(auth,fd=()):
        cmd=args+auth+["--output","-"]+(["--decrypt"] if decrypt else ["--compress-algo","none" if data[:2]==bytes((31,139)) else "ZLIB","--cipher-algo","AES256","--symmetric"])
        result=subprocess.run(cmd,input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,pass_fds=fd)
        if result.returncode:raise RuntimeError("archive encryption/decryption failed")
        return result.stdout
    if os.environ.get("OWNER_BOOTSTRAP_USE_NATIVE_GPG")=="1":
        # Same GnuPG mechanism as the installed Star app. Only GnuPG opens the
        # already provisioned owner-only credential file. Its bytes are never
        # read, captured, placed in an environment variable, or copied here.
        key=Path.home()/".local/share/anki-pipeline/star-roster/passphrase"
        if key.is_symlink() or not key.is_file() or key.stat().st_uid!=os.getuid() or (key.stat().st_mode&0o077):
            raise ValueError("native owner GnuPG credential unavailable or directory permissions unsuitable")
        return invoke(["--passphrase-file",str(key)])
    secret=os.getenv("STAR_ROSTER_PASSPHRASE","")
    if not secret or len(secret)>1000 or "\n" in secret:raise ValueError("existing owner archive credential required")
    # --no-options deliberately does not initialize the default GnuPG home.
    # The private-mode proof is the first GPG call in a fresh CI runner. Even
    # valid ciphertext can produce status 2 if the directory is absent. Never
    # accept a nonzero return; initialize a strictly owner-only home first.
    home=Path(os.environ.get("GNUPGHOME") or Path.home()/".gnupg")
    home.mkdir(mode=0o700,exist_ok=True)
    if home.is_symlink() or not home.is_dir() or home.stat().st_uid!=os.getuid() or home.stat().st_mode&0o077:
        raise ValueError("owner-only GnuPG home required")
    args.extend(["--homedir",str(home)])
    if decrypt:
        # Match the existing production archive decryption convention: fd 0
        # contains the passphrase and only ciphertext is persisted briefly.
        # Cleartext is captured in memory after GPG returns success.
        with tempfile.TemporaryDirectory(prefix="owner-sealed-") as directory:
            sealed=Path(directory)/"input.gpg"
            with os.fdopen(os.open(sealed,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"wb") as f:f.write(data)
            cmd=args+["--passphrase-fd","0","--output","-","--decrypt",str(sealed)]
            result=subprocess.run(cmd,input=(secret+"\n").encode(),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            if result.returncode:raise RuntimeError("archive encryption/decryption failed")
            return result.stdout
    r,w=os.pipe()
    try:
        with os.fdopen(w,"wb") as p:p.write(secret.encode()+b"\n")
        return invoke(["--passphrase-fd",str(r)],(r,))
    finally:os.close(r)
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    reserve=int(os.environ.get("OWNER_BOOTSTRAP_RESERVE_GIB","0"))*1024**3
    if reserve<0 or shutil.disk_usage(p.parent).free < reserve+len(data)+1024**2:raise RuntimeError("disk reserve reached; safe to resume later")
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
    tmp.chmod(0o600);os.replace(tmp,p)
def member(tar,name,data):
    meta=tarfile.TarInfo(name);meta.size=len(data);meta.mode=0o600;meta.mtime=0
    tar.addfile(meta,io.BytesIO(data))
def compact_path(folder,name):
    return folder/"app-samples"/Path(name).with_name("owner-snapshot.json.gpg")
def check_compact(folder,name,raw,create):
    p=compact_path(folder,name)
    expected=packed_json(compact(json.loads(raw)))
    if not p.exists() and create:save(p,crypt(expected))
    if p.is_symlink() or not p.exists() or crypt(p.read_bytes(),True)!=expected:raise ValueError("companion copy failed comparison")
def make_part(repo,rows):
    encoded=io.BytesIO()
    with gzip.GzipFile(fileobj=encoded,mode="wb",compresslevel=3,mtime=0) as gz,tarfile.open(fileobj=gz,mode="w|") as tar:
        checks={}
        for name,oid,size in rows:
            raw=run(repo,"cat-file","blob",oid)
            if len(raw)!=size or git_id(raw,oid)!=oid:raise ValueError("source blob mismatch")
            checks[name]=sha(raw);member(tar,name,raw)
        member(tar,"checksums.json",packed_json(checks))
    if len(encoded.getvalue())>LIMIT:raise ValueError("backup part exceeds budget; use smaller part size in a new folder")
    return crypt(encoded.getvalue())
def verify_part(cipher,rows,folder,create):
    zipped=crypt(cipher,True);want={r[0]:r[1:] for r in rows};seen={}
    with tarfile.open(fileobj=io.BytesIO(zipped),mode="r|gz") as tar:
        checks=None
        for m in tar:
            if not m.isfile() or m.size>LIMIT:raise ValueError("unexpected backup member")
            if m.name=="checksums.json":
                if checks is not None:raise ValueError("duplicate manifest")
                checks=json.load(tar.extractfile(m));continue
            if m.name not in want or m.name in seen or m.size!=want[m.name][1]:raise ValueError("unexpected backup path")
            raw=tar.extractfile(m).read()
            if git_id(raw,want[m.name][0])!=want[m.name][0]:raise ValueError("restored legacy bytes differ")
            seen[m.name]=sha(raw);check_compact(folder,m.name,raw,create)
    if set(seen)!=set(want) or checks!=seen:raise ValueError("restored manifest incomplete")
def receipt(revision,entries,part_digests):
    return {"version":1,"repository":"CHNragdoll/anki-pipeline","revision":revision,"count":len(entries),"inventorySha256":sha(packed_json(entries)),"partsSha256":sha(packed_json(part_digests)),"exactRestoreVerified":True}
def verify_receipt(proof,repo,ref):
    commit,rows=inventory(repo,ref)
    if not isinstance(proof,dict) or proof.get("version")!=1 or proof.get("repository")!="CHNragdoll/anki-pipeline" or proof.get("exactRestoreVerified") is not True or proof.get("count")!=len(rows) or proof.get("inventorySha256")!=sha(packed_json(rows)) or not re.fullmatch(OID,proof.get("revision","")) or not re.fullmatch("[a-f0-9]{64}",proof.get("partsSha256","")):raise ValueError("complete prior backup of these exact source objects is not verified")
    return commit
def ranges(ends,batch):
    start=0
    for end in ends:
        if type(end)!=int or end<=start:raise ValueError("invalid segment boundary")
        yield from ((n,min(end,n+batch)) for n in range(start,end,batch));start=end

def extend(repo,ref,folder,batch):
    repo=repo.resolve();folder=folder.resolve()
    if folder.is_relative_to(repo) or folder.stat().st_mode&0o077:raise ValueError("owner-only backup directory required")
    old=json.loads((folder/"plan.json").read_bytes())
    if old.get("batch")!=batch:raise ValueError("retain the recorded batch size")
    prev,base=inventory(repo,old["revision"]);new,rows=inventory(repo,ref)
    if rows[:len(base)]!=base:
        raise ValueError("legacy set is not append-only; review before continuing")
    ends=old.get("segments") or [len(base)]
    if ends[-1]!=len(base) or old.get("inventorySha256")!=sha(packed_json(base)):raise ValueError("invalid prior plan")
    saved=folder/"receipts"/(prev+".gpg");oldproof=saved if saved.is_file() else folder/PROOF
    digests=[sha((folder/"parts"/f"part-{i:05d}.tar.gz.gpg").read_bytes()) for i,_ in enumerate(ranges(ends,batch),1)]
    prior=receipt(prev,base,digests)
    if json.loads(crypt(oldproof.read_bytes(),True))!=prior:raise ValueError("prior verified encrypted chunks do not match")
    if len(rows)==len(base):return prior
    save(saved,oldproof.read_bytes())
    for n in range(len(base),len(rows),batch):
        chunk=rows[n:n+batch];part=folder/"parts"/f"part-{len(digests)+1:05d}.tar.gz.gpg"
        if not part.exists():save(part,make_part(repo,chunk))
        data=part.read_bytes();verify_part(data,chunk,folder,True);digests.append(sha(data))
    result=receipt(new,rows,digests);cipher=crypt(packed_json(result))
    if json.loads(crypt(cipher,True))!=result:raise ValueError("extension receipt did not round trip")
    save(folder/"receipts"/(new+".gpg"),cipher);save(folder/PROOF,cipher)
    save(folder/"plan.json",packed_json(dict(version=1,revision=new,count=len(rows),batch=batch,inventorySha256=result["inventorySha256"],segments=ends+[len(rows)])))
    print("Only new snapshots were encrypted; earlier verified ciphertext parts remained unchanged:",len(rows)-len(base))
    return result

def process(repo,ref,folder,batch,create,install=None):
    repo=repo.resolve();folder=folder.resolve()
    if folder.is_relative_to(repo) or not 1<=batch<=32:raise ValueError("use private output outside the repo and 1–32 files per part")
    if create:folder.mkdir(exist_ok=True,parents=False,mode=0o700)
    if not folder.is_dir() or folder.stat().st_mode&0o077:raise ValueError("backup folder must be owner-only")
    plan=folder/"plan.json";existing=json.loads(plan.read_bytes()) if plan.exists() else None
    revision,rows=inventory(repo,existing["revision"] if existing else ref)
    fields={"version":1,"revision":revision,"count":len(rows),"batch":batch,"inventorySha256":sha(packed_json(rows))}
    ends=(existing or {}).get("segments") or [len(rows)]
    if ends[-1]!=len(rows):raise ValueError("incorrect final segment")
    if existing and "segments" in existing:fields["segments"]=ends
    if existing!=fields:
        if existing or not create:raise ValueError("changed recovery plan; use recorded batch size/revision")
        save(plan,packed_json(fields))
    digests=[];t0=time.monotonic()
    for part_index,(start,end) in enumerate(ranges(ends,batch),1):
        chunk=rows[start:end];p=folder/"parts"/f"part-{part_index:05d}.tar.gz.gpg"
        if create and not p.exists():save(p,make_part(repo,chunk))
        if p.is_symlink() or not p.is_file():raise ValueError("missing recovery part")
        cipher=p.read_bytes();verify_part(cipher,chunk,folder,create);digests.append(sha(cipher))
        if create and (start==0 or len(digests)%5==0):
            done=min(start+batch,len(rows));elapsed=time.monotonic()-t0
            print(f"Read-back verified {done}/{len(rows)} snapshots ({elapsed:.0f}s); estimated remaining {(len(rows)-done)*elapsed/done/60:.1f} min",flush=True)
    rec=receipt(revision,rows,digests);proof=folder/PROOF
    if create:save(proof,crypt(packed_json(rec)))
    if json.loads(crypt(proof.read_bytes(),True))!=rec:raise ValueError("backup receipt mismatch")
    if install:
        dest=install.resolve()
        if dest==repo or not (dest/".git").is_file() or run(dest,"rev-parse","--is-inside-work-tree").strip()!=b"true" or run(dest,"branch","--show-current").strip():raise ValueError("need isolated detached data-branch worktree")
        verify_receipt(rec,dest,"HEAD") # stable originals; do not install into a diverged worktree
        if run(dest,"status","--porcelain","--untracked-files=normal").strip():raise ValueError("data worktree has other changes")
        for name,_,_ in rows:
            src=compact_path(folder,name);p=dest/Path(name).with_name("owner-snapshot.json.gpg")
            if p.is_symlink():raise ValueError("refusing symlink")
            if p.exists():
                if crypt(p.read_bytes(),True)!=crypt(src.read_bytes(),True):raise ValueError("different existing compact sample")
            else:save(p,src.read_bytes())
        save(dest/PROOF,proof.read_bytes())
    return rec
def main():
    os.umask(0o077);p=argparse.ArgumentParser(description=__doc__);p.add_argument("operation",choices=("inventory","build","verify","extend","install"));p.add_argument("--repo",type=Path,default=ROOT)
    p.add_argument("--ref",default="refs/remotes/origin/project-metrics");p.add_argument("--output",type=Path);p.add_argument("--batch",type=int,default=12);p.add_argument("--data-worktree",type=Path)
    a=p.parse_args()
    if a.operation=="inventory":
        rev,rows=inventory(a.repo,a.ref);print("Source revision:",rev,"snapshots:",len(rows),"uncompressed source bytes (streamed, not written):",sum(r[2] for r in rows));return
    if not a.output or (a.operation=="install" and not a.data_worktree):p.error("explicit owner-only output and (install only) detached data worktree required")
    r=(extend(a.repo,a.ref,a.output,a.batch) if a.operation=="extend" else process(a.repo,a.ref,a.output,a.batch,a.operation=="build",a.data_worktree if a.operation=="install" else None))
    print("Verified exact original files and their native compact companions:",r["count"],"at",r["revision"],"; no Git push, no plaintext backup on disk.")
if __name__=="__main__":main()
