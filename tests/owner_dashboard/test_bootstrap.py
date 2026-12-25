import os,shutil,subprocess,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from scripts.owner_dashboard.bootstrap import process,inventory,verify_receipt,extend,crypt
from test_boundary import sample
class Tests(unittest.TestCase):
 @unittest.skipUnless(shutil.which("gpg"),"GnuPG unavailable")
 def test_fresh_runner_first_decrypt_initializes_home_fail_closed(self):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td);seed=tmp/"seed";seed.mkdir(mode=0o700);fresh=tmp/"never-used"
        clear=b"synthetic pre-existing owner receipt, first invocation"
        env={"OWNER_BOOTSTRAP_USE_NATIVE_GPG":"0","STAR_ROSTER_PASSPHRASE":"synthetic-cross-platform-receipt"}
        with patch.dict(os.environ,{**env,"GNUPGHOME":str(seed)}):sealed=crypt(clear)
        with patch.dict(os.environ,{**env,"GNUPGHOME":str(fresh)}):
            self.assertFalse(fresh.exists())
            self.assertEqual(crypt(sealed,True),clear)
            self.assertEqual(fresh.stat().st_mode&0o777,0o700)
            with self.assertRaises(RuntimeError):crypt(sealed[:-8],True)
            with patch.dict(os.environ,{"STAR_ROSTER_PASSPHRASE":"incorrect-synthetic-secret"}):
                with self.assertRaises(RuntimeError):crypt(sealed,True)
            fresh.chmod(0o755)
            with self.assertRaises(ValueError):crypt(sealed,True)
            fresh.chmod(0o700)
        for home in (seed,fresh):subprocess.run(["gpgconf","--homedir",str(home),"--kill","gpg-agent"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 @unittest.skipUnless(shutil.which("gpg"),"GnuPG unavailable")
 def test_exact_readback_resume_and_fail_closed(self):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td);repo=tmp/"source";repo.mkdir()
        def git(*args):return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL)
        git("init","-q");git("config","user.email","fixture@example.invalid");git("config","user.name","Synthetic test");g=tmp/"gpg";g.mkdir(mode=0o700)
        for i in (7,9):
            d=repo/"runs"/str(i)/"1";d.mkdir(parents=True);(d/"snapshot.json").write_text(json.dumps(sample(),indent=i)+"\n")
        git("add","runs");git("commit","-qm","fixture");checkout=tmp/"staging";git("worktree","add","--detach",str(checkout),"HEAD")
        backup=tmp/"backup"
        with patch.dict(os.environ,{"GNUPGHOME":str(g),"STAR_ROSTER_PASSPHRASE":"synthetic-roundtrip-not-a-personal-key"}):
            rec=process(repo,"HEAD",backup,1,True);self.assertEqual(rec["count"],2)
            self.assertEqual(process(repo,"HEAD",backup,1,False),rec)
            self.assertEqual(process(repo,"HEAD",backup,1,False,checkout),rec)
            self.assertTrue((checkout/"runs/7/1/owner-snapshot.json.gpg").exists())
            self.assertNotIn(b'current_assets',(backup/"parts/part-00001.tar.gz.gpg").read_bytes())
            d=repo/"runs/10/1";d.mkdir(parents=True);(d/"snapshot.json").write_text(json.dumps(sample()));git("add","runs");git("commit","-qm","changed")
            with self.assertRaises(ValueError):verify_receipt(rec,repo,"HEAD")
            part=backup/"parts/part-00001.tar.gz.gpg";b=part.read_bytes()
            revised=extend(repo,"HEAD",backup,1);self.assertEqual(revised["count"],3);self.assertEqual(part.read_bytes(),b)
            self.assertEqual(process(repo,"HEAD",backup,1,False),revised);part.write_bytes(b[:len(b)//2])
            with self.assertRaises((ValueError,RuntimeError)):process(repo,"HEAD",backup,1,False)
            subprocess.run(["gpgconf","--homedir",str(g),"--kill","gpg-agent"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
