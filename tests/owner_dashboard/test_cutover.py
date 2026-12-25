import gzip,hashlib,io,json,os,re,shutil,subprocess,tempfile,unittest,zipfile
from urllib.error import HTTPError
from pathlib import Path
from unittest.mock import patch
from scripts.owner_dashboard import archive,bundle,cutover,public_stage
from test_boundary import sample
class Tests(unittest.TestCase):
 def test_gate(self):
    self.assertEqual(cutover.mode("",False),"legacy")
    self.assertEqual(cutover.mode("stage",False,web=True),"stage")
    self.assertEqual(cutover.mode("private",True,True,True,True,True),"private")
    for args in (("legacy",True),("stage",True,True),("stage",False),("bad",False),("private",False,True,False,True,True)):
        with self.assertRaises(ValueError):cutover.mode(*args)
    with patch.dict(os.environ,{"OWNER_ALLOWED_DASHBOARD_HOST":"stats.dad.ac.cn"}):
        self.assertEqual(cutover.host_url("https://stats.dad.ac.cn/"),"https://stats.dad.ac.cn")
        for url in ["https://kaoyan.dad.ac.cn/","https://other.dad.ac.cn/","https://stats.dad.ac.cn/?q=private","https://stats.dad.ac.cn:456/"]:
            with self.assertRaises(ValueError):cutover.host_url(url)
 def test_explicit_provider_denial(self):
    url="https://stats.dad.ac.cn/"
    def err(code,body=b"",headers=None):
        return HTTPError(url,code,"synthetic",headers or {"Cache-Control":"private, no-store, no-transform","Content-Type":"text/html","X-Owner-Login":"github-identity-only-v1"},io.BytesIO(body))
    # Read exact static login source locally; no account configuration or external network.
    text=(Path(__file__).resolve().parents[2]/"deploy/owner-dashboard/github-auth.mjs").read_text()
    login=re.search(r"const loginPage='([^']+)';",text).group(1).encode()
    self.assertEqual(hashlib.sha256(login).hexdigest(),cutover.GITHUB_LOGIN_SHA256)
    with err(200,login) as r:cutover.checked_denial("github","/","GET",r)
    with err(200) as r:cutover.checked_denial("github","/","HEAD",r)
    with err(403) as r:cutover.checked_denial("github","/api/v1/history","GET",r)
    access={"Location":"https://fixture.cloudflareaccess.com/cdn-cgi/access/login/test"}
    with err(302,headers=access) as r:cutover.checked_denial("access","/","GET",r)
    for provider,path,method,response in (
        ("github","/","GET",err(200,b'old report')),
        ("github","/","GET",err(200,login+b'metrics-data')),
        ("github","/","GET",err(302,headers=access)),
        ("github","/report/","GET",err(403,b'secret')),
        ("github","/report/","GET",err(200,login)),
        ("github","/","HEAD",err(200,login)),
        ("github","/","GET",err(200,login,headers={"Cache-Control":"public"})),
        ("github","/","GET",err(401,login)),
        ("","/","GET",err(403)),
    ):
        with response,self.assertRaises(ValueError):cutover.checked_denial(provider,path,method,response)
    with patch.dict(os.environ,{"OWNER_ALLOWED_DASHBOARD_HOST":"stats.dad.ac.cn","OWNER_WEB_AUTH_PROVIDER":""}):
        with self.assertRaises(ValueError):cutover.deny_check(url)
 def test_rehearsal_main_environment_no_write(self):
    yaml=(Path(__file__).resolve().parents[2]/".github/workflows/project-metrics.yml").read_text()
    ordinary,job=yaml.split("\n  owner_rehearsal:",1)
    self.assertIn("!inputs.owner_validation_only",ordinary)
    self.assertIn("github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' && inputs.owner_validation_only",job)
    self.assertIn("environment: github-pages",job)
    perms=job.split("    permissions:\n",1)[1].split("    env:",1)[0]
    self.assertEqual([r.strip() for r in perms.splitlines() if r.strip()],["contents: read","actions: read"])
    for disabled in ("actions/deploy-pages","git push","OWNER_KV_WRITE_TOKEN","id-token: write","pages: write"):
        self.assertNotIn(disabled,job)
    self.assertIn('test "$GITHUB_REF" = refs/heads/main',job)
    self.assertIn('test "$GITHUB_SHA" = "$APPROVED_SHA"',job)
    self.assertIn('case "$REHEARSAL_CURRENT_MODE" in ""|legacy)',job)
    self.assertIn("--validation-only",job)
 def test_plain_retirement_requires_migration(self):
    with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{"RUNNER_TEMP":"","OWNER_ALLOWED_DASHBOARD_HOST":"stats.dad.ac.cn"}):
        os.environ["RUNNER_TEMP"]=t;p=Path(t)/"project-metrics-publish";p.mkdir();subprocess.run(["git","init","-q",str(p)],check=True)
        a=p/"runs/123/1";a.mkdir(parents=True);(a/"snapshot.json").write_text("{}");(p/"traffic.svg").write_text("PRIVATE");(p/"snapshot.json").write_text("PRIVATE")
        r=Path(t)/"render";r.mkdir();(r/"downloads.svg").write_text("public badge")
        with self.assertRaises(ValueError):cutover.stage_branch(p,r,"https://stats.dad.ac.cn/")
        self.assertTrue((p/"snapshot.json").exists());(a/"owner-snapshot.json.gpg").write_bytes(b"synthetic fixture")
        cutover.stage_branch(p,r,"https://stats.dad.ac.cn/")
        self.assertTrue((p/cutover.MARKER).is_file());self.assertFalse((a/"snapshot.json").exists());self.assertFalse((p/"snapshot.json").exists())
        self.assertEqual((p/"downloads.svg").read_text(),"public badge");self.assertNotIn("PRIVATE",(p/"traffic.svg").read_text())
 def test_cum_history_not_repeated(self):
    s=sample();s["history"]["views_window"]={"count":16};s["download_slots"]=[{"id":"demo","points":[{"total":111},{"total":123}],"utc_points":[{"total":132}]}]
    c=archive.compact(s);self.assertEqual(c["history"],{"views_window":{"count":16}});self.assertEqual(c["download_slots"][0]["points"],[{"total":123}])
 @unittest.skipUnless(shutil.which("gpg"),"GnuPG unavailable")
 def test_encrypted_app_artifact(self):
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t);home=tmp/"gpg-first";second=tmp/"gpg-second-fresh";d=tmp/"render";d.mkdir()
        with patch.dict(os.environ,{"GNUPGHOME":str(home),"STAR_ROSTER_PASSPHRASE":"synthetic-local-functional-test-only","OWNER_DASHBOARD_URL":"https://stats.dad.ac.cn/","OWNER_ALLOWED_DASHBOARD_HOST":"stats.dad.ac.cn"}):
            s=sample();(d/"index.html").write_text('<html><script id="metrics-data" type="application/json"></script></html>')
            (d/"snapshot.json").write_bytes(bundle.packed_json(s));(d/"history.json").write_bytes(bundle.packed_json(s["history"]))
            self.assertFalse(home.exists());out=tmp/"encrypted";archive.build(d,out,tmp/"sample.gpg")
            self.assertEqual(home.stat().st_mode&0o777,0o700)
            self.assertEqual({p.name for p in out.iterdir()},set(archive.NAMES.values()))
            z=tmp/"app.zip"
            with zipfile.ZipFile(z,"w",compression=zipfile.ZIP_STORED) as f:
                for p in out.iterdir():f.write(p,p.name)
            ptr=archive.pointer(d,"15",archive.sha(z.read_bytes()),"12")
            trial=archive.pointer(d,"15",archive.sha(z.read_bytes()),"12",validation_only=True)
            self.assertTrue(trial["validationOnly"]);self.assertNotIn("dashboardURL",trial);self.assertNotIn("previousArtifactId",trial)
            archive.check_ptr(trial,allow_validation=True)
            with self.assertRaises(ValueError):archive.check_ptr(trial)
            with self.assertRaises(ValueError):archive.pointer(d,"15",archive.sha(z.read_bytes()),"12",ptr,validation_only=True)

            self.assertEqual(ptr["historyFileSha256"],archive.sha((d/"history.json").read_bytes()))
            self.assertEqual(ptr["dashboardURL"],"https://stats.dad.ac.cn/")
            # Subsequent sticky-private invocation starts with NO proof GPG
            # call and a different fresh home: the artifact restore is first.
            with patch.dict(os.environ,{"GNUPGHOME":str(second)}):
                self.assertFalse(second.exists())
                archive.extract_history(z,ptr,tmp/"restored.json")
                self.assertEqual(second.stat().st_mode&0o777,0o700)
                self.assertEqual((tmp/"restored.json").read_bytes(),(d/"history.json").read_bytes())
                self.assertEqual(json.loads((tmp/"restored.json").read_text()),s["history"])
                bad={**ptr,"sha256":"0"*64}
                with self.assertRaises(ValueError):archive.extract_history(z,bad,tmp/"wrong.json")
                self.assertFalse((tmp/"wrong.json").exists())
                with patch.dict(os.environ,{"STAR_ROSTER_PASSPHRASE":"wrong-synthetic-secret"}):
                    with self.assertRaises(RuntimeError):archive.extract_history(z,ptr,tmp/"bad-key.json")
                self.assertFalse((tmp/"bad-key.json").exists())
                alias=tmp/"symlink-home";alias.symlink_to(second,target_is_directory=True)
                with patch.dict(os.environ,{"GNUPGHOME":str(alias)}):
                    with self.assertRaises(ValueError):archive.extract_history(z,ptr,tmp/"bad-home.json")
                self.assertFalse((tmp/"bad-home.json").exists())
                # Real public catalog renderer from the exactly restored
                # history, with the production-triggering feature combination.
                from scripts.render_exam_pages import render
                with patch.dict(os.environ,{"DOWNLOAD_ATTRIBUTION_ENABLED":"1"}):
                    projected=public_stage.stage({**s,"history":json.loads((tmp/"restored.json").read_bytes())},tmp/"public-only","https://owner.example.test/",render,"G-SYNTHETIC1")
                self.assertIn("https://owner.example.test/",(projected/"analystic/index.html").read_text())
                self.assertEqual((projected/"download-analytics.js").read_bytes(),(public_stage.ROOT/"scripts/exam_download_analytics.js").read_bytes())
                self.assertFalse(any(f.name in {"history.json","snapshot.json"} or f.suffix==".gpg" for f in projected.rglob("*")))
            for gpg_home in (home,second):subprocess.run(["gpgconf","--homedir",str(gpg_home),"--kill","gpg-agent"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
if __name__=="__main__":unittest.main()
