"""Real macOS App Git-worktree fixtures: no user repo, no network, no index mutation."""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
import shutil

APP = os.environ.get("STAR_GIT_WORKTREE_APP", "")
ENV = {**os.environ, "GIT_CONFIG_NOSYSTEM":"1", "GIT_CONFIG_GLOBAL":"/dev/null",
       "GIT_NO_LAZY_FETCH":"1", "GIT_TERMINAL_PROMPT":"0", "GIT_OPTIONAL_LOCKS":"0"}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None

@unittest.skipUnless(sys.platform=="darwin" and APP, "Requires actual signed macOS StarRoster candidate")
class Worktree(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="star-git-worktree-fixture-")
        self.root=pathlib.Path(self.tmp.name).resolve()
        (self.root/".star-git-worktree-fixture").write_text("no-live-services\n")
        self.repo=self.root/"repo";self.repo.mkdir()
        self.git("init","-q","-b","main")
        self.git("config","user.email","fixture@example.invalid")
        self.git("config","user.name","Fixture")
        self.file(".gitignore","ignored/\n")
        self.file("one.txt","one\n");self.file("two.txt","two\n")
        self.file("remove.txt","remove\n");self.file("rename old.txt","rename\n")
        self.file("cloud.txt","cloud-only-placeholder-pretend\n")
        self.file("folder/nested.txt","nested\n")
        self.file("same\tname.txt","same\n")
        self.git("add",".");self.git("commit","-qm","fixture initial")
    def tearDown(self):
        self.tmp.cleanup()
    def file(self,path,body):
        p=self.repo/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body)
        return p
    def git(self,*args,repo=None):
        p=self.repo if repo is None else repo
        return subprocess.check_output(["/usr/bin/git","--no-optional-locks","-c","protocol.allow=never","-C",str(p),*args],env=ENV)
    def index_path(self):
        p=self.git("rev-parse","--git-path","index").decode().strip()
        return pathlib.Path(p) if p.startswith("/") else self.repo/p
    def write_config(self,dataless=None,failure=None,repository=None):
        (self.root/"fixture.json").write_text(json.dumps({"repository":repository or self.repo.name,
           "dataless":dataless or [],"statusFailure":failure}))
    def inspect(self,dataless=None,failure=None,render=False,expected_ok=True,repository=None):
        self.write_config(dataless,failure,repository)
        path=self.index_path()
        before=sha(path);start=time.monotonic()
        result=subprocess.run([APP,"--git-worktree-ui-fixture" if render else "--git-worktree-fixture",str(self.root)],
                              env=ENV,capture_output=True,timeout=20,text=True)
        self.elapsed=time.monotonic()-start
        self.assertEqual(before,sha(path),"Probe must never rewrite Git index")
        if not expected_ok:
            self.assertNotEqual(result.returncode,0);return result
        self.assertEqual(result.returncode,0,(result.stdout,result.stderr))
        out=json.loads(result.stdout.splitlines()[-1])
        self.assertTrue(os.path.samefile(out["repositoryPath"], self.repo), (out["repositoryPath"], self.repo))
        return out
    def assert_partial_safe(self,r):
        self.assertFalse(r["complete"]);self.assertTrue(r["partialMetadataOnly"])
        self.assertNotIn("工作区干净",r["summary"])
        self.assertIn("部分核查",r["summary"])
        self.assertIsNone(r["untracked"])
        self.assertFalse(r["partial"]["ignoreAndUntrackedChecked"])
        self.assertFalse(r["partial"]["fullStatusAttempted"])
        self.assertNotIn("status",[c[0] for c in r["commands"]])
        self.assertNotIn("diff",[c[0] for c in r["commands"]])
    def test_complete_materialized_clean(self):
        r=self.inspect()
        self.assertTrue(r["complete"]);self.assertEqual(r["summary"],"工作区干净")
        self.assertEqual((r["staged"],r["unstagedConfirmed"],r["untracked"]),(0,0,0))
        self.assertIn("status",[c[0] for c in r["commands"]])
    def test_complete_materialized_dirty_matches_real_porcelain(self):
        self.file("one.txt","one edited\n");self.git("add","one.txt")
        self.file("one.txt","more changes after staging\n")
        self.file("two.txt","two edited\n")
        self.git("mv","rename old.txt","rename new.txt")
        self.git("rm","remove.txt")
        self.file("not tracked.txt","new")
        self.file("ignored/local","ignored")
        r=self.inspect()
        self.assertTrue(r["complete"])
        self.assertEqual((r["staged"],r["unstagedConfirmed"],r["untracked"]),(3,2,1))
        staged={f["path"]:f for f in r["files"]["已暂存"]}
        self.assertEqual(staged["rename new.txt"]["oldPath"],"rename old.txt")
        self.assertEqual(staged["remove.txt"]["status"],"D")
        self.assertEqual(staged["one.txt"]["status"],"M")
        self.assertEqual({f["path"] for f in r["files"]["未暂存"]},{"one.txt","two.txt"})
        self.assertEqual(r["files"]["未跟踪"][0]["path"],"not tracked.txt")
        real=self.git("status","--porcelain=v1","-z","--untracked-files=normal")
        self.assertIn(b"MM one.txt",real);self.assertIn(b"R  rename new.txt\0rename old.txt",real)
    def test_touch_unchanged_content_no_false_dirty_and_no_index_write(self):
        p=self.repo/"one.txt";st=p.stat()
        os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns+2_000_000_000))
        r=self.inspect();self.assertTrue(r["complete"])
        self.assertEqual(r["summary"],"工作区干净")
    def test_partial_cloud_index_rename_deletion_candidates_and_no_filter(self):
        self.file(".gitattributes","*.txt filter=worktreefixture\n")
        self.git("add",".gitattributes");self.git("commit","-qm","attributes")
        filter_path=self.root/"forbidden-filter.sh"
        marker=self.root/"filter-called"
        filter_path.write_text("#!/bin/sh\nprintf called >> '"+str(marker)+"'\ncat\n");filter_path.chmod(0o700)
        self.git("config","filter.worktreefixture.clean",str(filter_path))
        self.git("mv","rename old.txt","rename new.txt")
        self.git("rm","remove.txt")
        if marker.exists():marker.unlink()  # setup git rm may legitimately invoke it
        self.file("one.txt","definitely different size but candidate only\n")
        (self.repo/"two.txt").unlink()
        self.file("unknown-untracked.txt","not scanned")
        r=self.inspect(dataless=["cloud.txt"],render=True);self.assert_partial_safe(r)
        self.assertFalse(marker.exists(),"metadata-only path must never call clean filter")
        self.assertEqual(r["partial"]["cloud"],1)
        staged={f["path"]:f for f in r["files"]["已暂存"]}
        self.assertEqual(staged["rename new.txt"],{"path":"rename new.txt","oldPath":"rename old.txt","status":"R"})
        self.assertEqual(staged["remove.txt"]["status"],"D")
        self.assertEqual(r["files"]["未暂存"],[{"path":"two.txt","oldPath":"","status":"D"}])
        self.assertIn("one.txt",[f["path"] for f in r["files"]["元数据候选"]])
        self.assertTrue((self.root/"worktree-status.png").read_bytes().startswith(b"\x89PNG"))
    def test_partial_root_ignore_and_nested_unknown_ignore(self):
        r=self.inspect(dataless=[".gitignore"]);self.assert_partial_safe(r)
        self.assertEqual(r["partial"]["cloud"],1)
        self.file("folder/.gitignore","ignored\n")
        r=self.inspect(dataless=["folder/.gitignore"]);self.assert_partial_safe(r)
        self.assertEqual(r["partial"]["cloud"],0,"untracked ignore is unknown, not a tracked cloud file")
    def test_partial_dataless_ancestor_not_deleted(self):
        r=self.inspect(dataless=["folder"]);self.assert_partial_safe(r)
        self.assertEqual(r["partial"]["cloud"],1)
        self.assertFalse(any(f["path"]=="folder/nested.txt" for f in r["files"]["未暂存"]))
    def test_partial_symlink_ancestor_not_followed(self):
        outside=self.root/"outside";outside.mkdir();(outside/"nested.txt").write_text("foreign fixture")
        shutil.rmtree(self.repo/"folder");(self.repo/"folder").symlink_to(outside,target_is_directory=True)
        r=self.inspect();self.assert_partial_safe(r)
        self.assertGreaterEqual(r["partial"]["unavailable"],1)
        self.assertNotIn("folder/nested.txt",[f["path"] for f in r["files"]["未暂存"]])
    def test_skip_worktree_is_unknown_not_deleted(self):
        self.git("update-index","--skip-worktree","cloud.txt");(self.repo/"cloud.txt").unlink()
        r=self.inspect();self.assert_partial_safe(r);self.assertGreaterEqual(r["partial"]["unavailable"],1)
        self.assertNotIn("cloud.txt",[f["path"] for f in r["files"]["未暂存"]])
    def test_metadata_only_duplicate_oid_rename_ambiguity_kept_add_delete(self):
        self.file("duplicate1","same");self.file("duplicate2","same")
        self.git("add",".");self.git("commit","-qm","duplicates")
        self.git("mv","duplicate1","new1");self.git("mv","duplicate2","new2")
        r=self.inspect(dataless=["cloud.txt"]);self.assert_partial_safe(r)
        rr={f["path"]:f["status"] for f in r["files"]["已暂存"]}
        self.assertEqual(rr,{"duplicate1":"D","duplicate2":"D","new1":"A","new2":"A"})
    def test_full_status_failure_retains_exact_index_and_never_clean(self):
        self.file("one.txt","changed staged\n");self.git("add","one.txt")
        for failure in ("error","timeout"):
            r=self.inspect(failure=failure)
            self.assertFalse(r["complete"]);self.assertTrue(r["partial"]["fullStatusAttempted"])
            self.assertFalse(r["partialMetadataOnly"]);self.assertEqual(r["staged"],1)
            self.assertIn("全量状态未完成",r["partial"]["explanation"])
            self.assertNotIn("未读取工作树正文",r["partial"]["explanation"])
            self.assertNotIn("工作区干净",r["summary"])
    def test_actual_full_status_watchdog_with_slow_filter(self):
        self.file(".gitattributes","one.txt filter=slowfixture\n");self.git("add",".gitattributes");self.git("commit","-qm","attrs")
        script=self.root/"slow-filter";mark=self.root/"slow-called"
        script.write_text("#!/bin/sh\nprintf called > '"+str(mark)+"'\n/bin/sleep 11\n/bin/cat\n");script.chmod(0o700)
        self.git("config","filter.slowfixture.clean",str(script))
        self.git("config","filter.slowfixture.required","true")
        changed=self.file("one.txt","two\n"); st=changed.stat()
        os.utime(changed,ns=(st.st_atime_ns,st.st_mtime_ns+2_000_000_000))
        r=self.inspect()
        self.assertTrue(mark.exists(),"actual full status reached slow filter")
        self.assertFalse(r["complete"]);self.assertTrue(r["partial"]["fullStatusAttempted"])
        self.assertIn("超时",r["partial"]["reason"])
        self.assertLess(self.elapsed,10.5)
    def test_nested_repo_is_not_scanned_by_full_status(self):
        n=self.repo/"nested-git";n.mkdir();self.git("init","-q",repo=n)
        r=self.inspect();self.assert_partial_safe(r)
    def test_sparse_or_dataless_git_index_fails_closed(self):
        r=self.inspect(dataless=[".git/index"],expected_ok=False)
        self.assertIn("索引",r.stdout)
    def test_exact_linked_worktree_does_not_switch_to_parent(self):
        linked=self.root/"linked";self.git("worktree","add","-q","-b","linked",str(linked))
        self.repo=linked
        self.file("one.txt","linked change\n")
        r=self.inspect()
        self.assertTrue(r["complete"]);self.assertEqual(r["branch"],"linked")
        self.assertEqual(r["unstagedConfirmed"],1)
        self.assertEqual(r["files"]["未暂存"][0]["path"],"one.txt")
    def test_git_audit_forces_metadata_even_all_materialized(self):
        before=sha(self.index_path());result=subprocess.check_output([APP,"--git-worktree-audit",str(self.repo)],env=ENV,text=True,timeout=12)
        r=json.loads(result);self.assert_partial_safe(r)
        self.assertNotIn("files",r);self.assertEqual(before,sha(self.index_path()))
    def test_malformed_fixture_does_not_launch_live_app(self):
        result=subprocess.run([APP,"--git-worktree-fixture"],env=ENV,capture_output=True,timeout=6)
        self.assertEqual(result.returncode,64)

if __name__=="__main__":unittest.main()
