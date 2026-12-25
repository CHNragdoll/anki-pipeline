import os,shutil,subprocess,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from scripts.owner_dashboard.bootstrap import process,inventory,verify_receipt,extend
from test_boundary import sample
class Tests(unittest.TestCase):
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
