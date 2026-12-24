"""Actual Swift helper + fake gh, never call GitHub or real preferences."""
import datetime as dt
import json
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
import uuid
import plistlib

SOURCE = pathlib.Path(__file__).resolve().parents[1] / "apps" / "star-roster"
FIXTURE = r'''#!/usr/bin/python3
import datetime as dt,json,os,pathlib,sys,time,urllib.parse
r=pathlib.Path(__file__).parent
assert sys.argv[1:4]==["api","--hostname","github.com"]
arguments=sys.argv[4:]
post=arguments[:2]==["--method","POST"]
f=r/"calls"
with f.open("a") as s:s.write(("POST" if post else "GET")+"\n");s.flush()
cfg=json.loads((r/"fake.json").read_text())
now=float((r/"clock").read_text())
def iso(epoch):return dt.datetime.fromtimestamp(epoch,dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
def stored_runs():
 p=r/"runs.json";return json.loads(p.read_text()) if p.exists() else []
def runs():
 x=stored_runs()
 for v in x:
  status=v.get("status","completed")
  if status in ("queued","in_progress") and not cfg.get("hold_active") and now-dt.datetime.fromisoformat(v["created_at"].replace("Z","+00:00")).timestamp()>=180:
   status="completed"
  v["status"]=cfg.get("status_by_id",{}).get(str(v["id"]),status)
 return x
def add():
 x=stored_runs();i=9000+len(x)+1
 x.append({"id":i,"created_at":iso(cfg.get("post_created_at",now)),"event":"workflow_dispatch","head_branch":"main","status":"queued"})
 (r/"runs.json").write_text(json.dumps(x));return i
if post:
 assert arguments[2:] == ["repos/CHNragdoll/anki-pipeline/actions/workflows/project-metrics.yml/dispatches","--raw-field","ref=main","--field","return_run_details=true"]
 mode=cfg.get("post","ok")
 if cfg.get("post_delay"):
  (r/"post-started").write_text("yes");time.sleep(cfg["post_delay"])
 if mode=="reject":print("HTTP 403",file=sys.stderr);sys.exit(1)
 if mode=="ambiguous":print("connection reset",file=sys.stderr);sys.exit(1)
 if mode=="hang":
  (r/"post-started").write_text("yes");time.sleep(10);sys.exit(1)
 if mode=="accept_hang":
  add();(r/"post-started").write_text("yes");time.sleep(10);sys.exit(1)
 i=add()
 if mode=="no_id":print("{}");sys.exit(0)
 if mode=="accept_ambiguous":print("connection reset",file=sys.stderr);sys.exit(1)
 print(json.dumps({"workflow_run_id":i}))
else:
 if arguments[0].startswith("repos/CHNragdoll/anki-pipeline/actions/runs/"):
  identifier=int(arguments[0].rsplit("/",1)[1])
  if cfg.get("detail_fail"):print("HTTP 503",file=sys.stderr);sys.exit(1)
  hit=next((x for x in runs() if x["id"]==identifier),None)
  if hit is None:print("HTTP 404",file=sys.stderr);sys.exit(1)
  print(json.dumps(hit));sys.exit(0)
 path,query=arguments[0].split("?",1)
 assert path=="repos/CHNragdoll/anki-pipeline/actions/workflows/project-metrics.yml/runs"
 q=urllib.parse.parse_qs(query);assert q["event"]==["workflow_dispatch"] and q["branch"]==["main"] and q["per_page"]==["1"]
 if cfg.get("lookup_delay"):time.sleep(cfg["lookup_delay"])
 if cfg.get("lookup_advance") is not None:(r/"clock").write_text(str(cfg["lookup_advance"]))
 if cfg.get("lookup_fail"):print("HTTP 503",file=sys.stderr);sys.exit(1)
 if cfg.get("invalid_response"):print('{"not_a_run_list":[]}');sys.exit(0)
 lower=dt.datetime.fromisoformat(q["created"][0][2:].replace("Z","+00:00")) if "created" in q else None
 full_hour_lookup=lower is not None and lower.minute==0 and dt.datetime.fromtimestamp(now,dt.timezone.utc).minute>=30
 if full_hour_lookup:
  (r/"full-hour-started").write_text("yes")
  if cfg.get("full_hour_delay"):time.sleep(cfg["full_hour_delay"])
  if cfg.get("full_hour_advance") is not None:(r/"clock").write_text(str(cfg["full_hour_advance"]))
  if cfg.get("full_hour_fail"):print("HTTP 503",file=sys.stderr);sys.exit(1)
 results=[x for x in runs() if x["event"]=="workflow_dispatch" and x["head_branch"]=="main" and (lower is None or dt.datetime.fromisoformat(x["created_at"].replace("Z","+00:00"))>=lower)]
 if cfg.get("list_max_id") is not None:results=[x for x in results if x["id"]<=cfg["list_max_id"]]
 if cfg.get("visible_only_on_full_hour") and not full_hour_lookup:results=[]
 print(json.dumps({"workflow_runs":[] if cfg.get("hide") else sorted(results,key=lambda x:(x["created_at"],x["id"]),reverse=True)[:1]}))
'''

def epoch(hour,minute=0,second=0):
    # Beijing time, independent of the test machine display timezone.
    return int(dt.datetime(2026,12,24,hour,minute,second,tzinfo=dt.timezone(dt.timedelta(hours=8))).timestamp())

@unittest.skipUnless(sys.platform=="darwin", "True native Swift helper is macOS-only")
class Scheduler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.own_helper=None
        provided=os.getenv("STAR_METRICS_HELPER")
        if provided:
            cls.helper=pathlib.Path(provided).resolve()
        else:
            cls.own_helper=tempfile.TemporaryDirectory(prefix="star-metrics-build-")
            cls.helper=pathlib.Path(cls.own_helper.name)/"StarMetricsScheduler"
            subprocess.run(["swiftc","-swift-version","5","-Onone",
                            str(SOURCE/"MetricsScheduler.swift"),str(SOURCE/"MetricsSchedulerLaunchAgent.swift"),
                            str(SOURCE/"MetricsSchedulerAgent.swift"),"-o",str(cls.helper)],check=True)
        assert cls.helper.is_file()
    @classmethod
    def tearDownClass(cls):
        if cls.own_helper:cls.own_helper.cleanup()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="star-metrics-fixture-")
        self.root=pathlib.Path(self.tmp.name).resolve()
        (self.root/".star-metrics-fixture").write_text("fake-gh-only\n")
        self.gh=self.root/"gh";self.gh.write_text(FIXTURE);self.gh.chmod(0o700)
        self.config();self.clock(epoch(19,0,0))
    def tearDown(self):self.tmp.cleanup()
    def config(self,**cfg):(self.root/"fake.json").write_text(json.dumps(cfg))
    def clock(self,x):(self.root/"clock").write_text(str(x))
    def cmd(self,*args):return [str(self.helper),"--fixture",str(self.root),str(self.gh),*map(str,args)]
    def run_helper(self,*args):return subprocess.check_output(self.cmd(*args),text=True,timeout=15)
    def init(self,enabled=True,legacy=None):
        args=["init","true" if enabled else "false"]
        if legacy is not None:args.append(str(legacy))
        self.run_helper(*args)
    def log(self):
        p=self.root/"calls";return p.read_text().splitlines() if p.exists() else []
    def posts(self):return self.log().count("POST")
    def state(self):return json.loads((self.root/"state"/"state.json").read_text())
    def seed_run(self,identifier,created,event="workflow_dispatch"):
        p=self.root/"runs.json";rows=json.loads(p.read_text()) if p.exists() else []
        rows.append({"id":identifier,"event":event,"head_branch":"main",
                     "created_at":dt.datetime.fromtimestamp(created,dt.timezone.utc).isoformat().replace("+00:00","Z")})
        p.write_text(json.dumps(rows))
    def wait_marker(self,n,timeout=6):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if (self.root/n).exists():return
            time.sleep(.01)
        self.fail("fake process did not reach "+n)
    def test_default_hourly_and_boundary(self):
        self.init();self.run_helper("tick");self.clock(epoch(19,30));self.run_helper("tick")
        self.assertEqual(self.posts(),1)
        self.clock(epoch(20));self.run_helper("tick");self.assertEqual(self.posts(),2)
    def test_migration_off_manual_same_slot(self):
        self.init(False);self.assertIn("off",self.run_helper("status"));self.run_helper("tick")
        self.assertEqual(self.log(),[])
        self.run_helper("manual");self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.run_helper("mode","hourly");self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_legacy_hour_suppresses_old_ambiguous_slot(self):
        self.clock(epoch(19,28));self.init(legacy=epoch(19));self.run_helper("tick")
        self.run_helper("mode","halfHourly");self.clock(epoch(19,30));self.run_helper("tick")
        self.assertEqual(self.posts(),0)
        self.clock(epoch(20));self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_legacy_exact_first_half_run_allows_new_latter_half_once(self):
        self.clock(epoch(20,13));self.init(legacy=epoch(20))
        self.seed_run(5158,epoch(20,0,3))
        self.assertIn("runID=5158",self.run_helper("tick"))
        self.run_helper("mode","halfHourly")
        self.clock(epoch(20,29,59));self.run_helper("tick");self.assertEqual(self.posts(),0)
        self.clock(epoch(20,30))
        self.assertIn("runID=",self.run_helper("tick"))
        self.run_helper("tick");self.run_helper("manual")
        self.assertEqual(self.posts(),1)
        self.assertIn("确在前半槽",self.run_helper("status"))
        self.run_helper("mode","hourly");self.run_helper("tick")
        self.assertEqual(self.posts(),1)
    def test_legacy_actual_late_run_in_latter_half_not_duplicated(self):
        self.clock(epoch(20,40));self.init(legacy=epoch(20));self.run_helper("mode","halfHourly")
        self.seed_run(5159,epoch(20,35))
        self.assertIn("runID=5159",self.run_helper("tick"))
        self.assertEqual(self.posts(),0)
    def test_legacy_late_run_appears_between_half_and_full_lookup(self):
        self.clock(epoch(20,40));self.init(legacy=epoch(20));self.run_helper("mode","halfHourly")
        self.seed_run(5160,epoch(20,35));self.config(visible_only_on_full_hour=True)
        self.assertIn("runID=5160",self.run_helper("tick"))
        self.assertEqual(self.posts(),0)
        self.assertEqual(self.posts(),0)
        self.assertGreaterEqual(self.log().count("GET"),2)
    def test_legacy_no_precise_evidence_current_half_hold(self):
        self.clock(epoch(20,30));self.init(legacy=epoch(20));self.run_helper("mode","halfHourly")
        self.assertIn("迁移保护",self.run_helper("tick"))
        self.run_helper("manual")
        self.assertEqual(self.posts(),0)
    def test_legacy_hour_lookup_fails_then_precise_evidence_allows_retry(self):
        self.clock(epoch(20,30));self.init(legacy=epoch(20));self.run_helper("mode","halfHourly")
        self.seed_run(5161,epoch(20,0,3));self.config(full_hour_fail=True)
        self.assertIn("保持迁移保护",self.run_helper("tick"));self.assertEqual(self.posts(),0)
        self.config();self.run_helper("tick")
        self.assertEqual(self.posts(),1)
    def test_legacy_two_processes_same_new_half_deduplicate(self):
        self.clock(epoch(20,30));self.init(legacy=epoch(20));self.run_helper("mode","halfHourly")
        self.seed_run(5162,epoch(20,0,3))
        a=subprocess.Popen(self.cmd("tick"),stdout=subprocess.PIPE)
        b=subprocess.Popen(self.cmd("manual"),stdout=subprocess.PIPE)
        a.communicate(timeout=10);b.communicate(timeout=10)
        self.assertEqual((a.returncode,b.returncode,self.posts()),(0,0,1))
    def test_legacy_cross_slot_during_full_hour_lookup_never_posts_old_slot(self):
        self.clock(epoch(20,59,59));self.init(legacy=epoch(20));self.run_helper("mode","halfHourly")
        self.seed_run(5163,epoch(20,0,3));self.config(full_hour_advance=epoch(21))
        self.assertIn("不补发旧槽",self.run_helper("tick"));self.assertEqual(self.posts(),0)
        self.config();self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_legacy_mode_changes_during_full_hour_lookup_no_post(self):
        self.clock(epoch(20,30));self.init(legacy=epoch(20));self.run_helper("mode","halfHourly")
        self.seed_run(5164,epoch(20,0,3));self.config(full_hour_delay=.6)
        p=subprocess.Popen(self.cmd("tick"),stdout=subprocess.PIPE)
        self.wait_marker("full-hour-started");self.run_helper("mode","hourly")
        p.communicate(timeout=10)
        self.assertEqual((p.returncode,self.posts()),(0,0))
    def test_legacy_exact_hour_only_allows_its_latter_half(self):
        # Clock rollback into a prior hour must not release the later legacy marker.
        self.clock(epoch(19,30));self.init(legacy=epoch(20));self.run_helper("mode","halfHourly")
        self.seed_run(5165,epoch(19,0,3));self.run_helper("tick")
        self.assertEqual(self.posts(),0)
        self.assertEqual(self.posts(),0)
    def test_half_hour_switch_bidirectional(self):
        self.init();self.run_helper("tick");self.clock(epoch(19,29,59));self.run_helper("mode","halfHourly")
        self.run_helper("tick");self.assertEqual(self.posts(),1)
        self.clock(epoch(19,30));self.run_helper("tick");self.assertEqual(self.posts(),2)
        self.run_helper("mode","hourly");self.run_helper("manual");self.assertEqual(self.posts(),2)
    def test_late_hour_attempt_counts_in_current_half_hour(self):
        self.clock(epoch(19,35));self.init();self.run_helper("tick")
        self.run_helper("mode","halfHourly");self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_two_processes_and_manual_share_one_slot(self):
        self.init()
        a=subprocess.Popen(self.cmd("tick"),stdout=subprocess.PIPE)
        b=subprocess.Popen(self.cmd("manual"),stdout=subprocess.PIPE)
        a.communicate(timeout=10);b.communicate(timeout=10)
        self.assertEqual((a.returncode,b.returncode,self.posts()),(0,0,1))
    def test_accepted_missing_id_no_duplicate_reconciliation(self):
        self.init();self.config(post="no_id",hide=True)
        self.assertIn("等待运行编号",self.run_helper("tick"))
        self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.config();self.assertIn("runID=9001",self.run_helper("tick"));self.assertEqual(self.posts(),1)
    def test_ambiguous_post_empty_lookup_not_blind_retried(self):
        self.init();self.config(post="ambiguous")
        self.run_helper("tick");self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.clock(epoch(20));self.config();self.run_helper("tick");self.assertEqual(self.posts(),2)
    def test_ambiguous_post_accepted_remote_eventually_visible(self):
        self.init();self.config(post="accept_ambiguous",hide=True)
        self.run_helper("tick");self.run_helper("tick");self.config()
        self.assertIn("runID=9001",self.run_helper("tick"));self.assertEqual(self.posts(),1)
    def test_explicit_reject_retry_and_backoff(self):
        self.init();self.config(post="reject");self.run_helper("tick")
        self.clock(epoch(19,0,59));self.config();self.run_helper("tick");self.assertEqual(self.posts(),1)
        self.clock(epoch(19,1));self.run_helper("tick");self.assertEqual(self.posts(),2)
    def test_lookup_failure_never_post_then_fault_recovery(self):
        self.init();self.config(lookup_fail=True);self.run_helper("tick");self.assertEqual(self.posts(),0)
        self.config(invalid_response=True);self.run_helper("tick");self.assertEqual(self.posts(),0)
        self.config();self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_current_remote_manual_run_prevents_post(self):
        self.init();(self.root/"runs.json").write_text(json.dumps([{
            "id":444,"event":"workflow_dispatch","head_branch":"main",
            "created_at":dt.datetime.fromtimestamp(epoch(19),dt.timezone.utc).isoformat().replace("+00:00","Z")}]))
        self.assertIn("runID=444",self.run_helper("tick"));self.assertEqual(self.posts(),0)
    def test_cron_is_not_manual_slot(self):
        self.init();(self.root/"runs.json").write_text(json.dumps([{
            "id":443,"event":"schedule","head_branch":"main",
            "created_at":dt.datetime.fromtimestamp(epoch(19),dt.timezone.utc).isoformat().replace("+00:00","Z")}]))
        self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_wake_only_current_slot_and_missed_observation_log(self):
        self.init();self.run_helper("mode","halfHourly");self.run_helper("tick")
        self.clock(epoch(21,12));self.run_helper("tick");self.assertEqual(self.posts(),2)
        self.assertIn("3 个过去时间槽",self.run_helper("status"))
    def test_clock_crosses_slot_during_lookup(self):
        self.clock(epoch(19,59,59));self.init();self.config(lookup_advance=epoch(20))
        self.run_helper("tick");self.assertEqual(self.posts(),0)
        self.config();self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_off_during_lookup_prevents_submit(self):
        self.init();self.config(lookup_delay=.6)
        p=subprocess.Popen(self.cmd("tick"),stdout=subprocess.PIPE)
        self.wait_marker("calls");self.run_helper("mode","off")
        p.communicate(timeout=10);self.assertEqual((p.returncode,self.posts()),(0,0))
    def test_concurrent_configuration_lifecycle_cannot_leave_agent_mode_stale(self):
        self.init()
        a=subprocess.Popen(self.cmd("mode-transaction","off",.5),stdout=subprocess.PIPE)
        self.wait_marker("config-entered")
        b=subprocess.Popen(self.cmd("mode-transaction","halfHourly",0),stdout=subprocess.PIPE)
        a.communicate(timeout=10);b.communicate(timeout=10)
        self.assertEqual((a.returncode,b.returncode),(0,0))
        self.assertEqual((self.root/"fixture-agent-mode").read_text(),"halfHourly")
        self.assertIn("halfHourly",self.run_helper("status"))

    def test_off_during_post_waits_for_durable_outcome_then_no_automatic_again(self):
        self.init();self.config(post_delay=.6)
        p=subprocess.Popen(self.cmd("tick"),stdout=subprocess.PIPE)
        self.wait_marker("post-started")
        self.run_helper("mode","off")
        p.communicate(timeout=10)
        self.assertEqual(p.returncode,0)
        self.assertEqual(self.state()["attempts"][-1]["phase"],"accepted")
        self.assertEqual(self.posts(),1)
        self.clock(epoch(20));self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_beijing_midnight_independent_of_fractional_offset_system_tz(self):
        self.clock(epoch(23,59,59));self.init()
        env={**os.environ,"TZ":"America/St_Johns"}
        subprocess.run(self.cmd("tick"),env=env,check=True,capture_output=True,timeout=10)
        self.clock(epoch(23,59,59)+1)
        subprocess.run(self.cmd("tick"),env=env,check=True,capture_output=True,timeout=10)
        # The prior run is still queued at 00:00; the new slot waits rather than overlap.
        self.assertEqual(self.posts(),1)
        self.clock(epoch(23,59,59)+181)
        subprocess.run(self.cmd("tick"),env=env,check=True,capture_output=True,timeout=10)
        self.assertEqual(self.posts(),2)
        self.assertEqual(self.state()["attempts"][-1]["originalSlot"]["start"],epoch(23,59,59)+1)
    def test_fixture_missing_marker_rejects_without_dispatch(self):
        (self.root/".star-metrics-fixture").unlink()
        result=subprocess.run(self.cmd("tick"),capture_output=True,timeout=10)
        self.assertEqual(result.returncode,64);self.assertEqual(self.log(),[])
    def test_killed_pending_does_not_resubmit(self):
        self.init();self.config(post="hang")
        p=subprocess.Popen(self.cmd("tick"),stdout=subprocess.PIPE,start_new_session=True)
        try:
            self.wait_marker("post-started")
            os.killpg(p.pid,signal.SIGKILL);p.communicate(timeout=5)
            self.assertEqual(self.state()["attempts"][-1]["phase"],"pending")
            self.config();self.run_helper("tick");self.assertEqual(self.posts(),1)
        finally:
            if p.poll() is None:os.killpg(p.pid,signal.SIGKILL);p.wait()
    def test_killed_after_acceptance_reconciles_existing(self):
        self.init();self.config(post="accept_hang")
        p=subprocess.Popen(self.cmd("tick"),stdout=subprocess.PIPE,start_new_session=True)
        try:
            self.wait_marker("post-started")
            os.killpg(p.pid,signal.SIGKILL);p.communicate(timeout=5)
            self.config();self.assertIn("runID=9001",self.run_helper("tick"));self.assertEqual(self.posts(),1)
        finally:
            if p.poll() is None:os.killpg(p.pid,signal.SIGKILL);p.wait()
    def test_corrupt_state_never_dispatches(self):
        self.init();self.run_helper("tick")
        (self.root/"state"/"state.json").write_text("{")
        p=subprocess.run(self.cmd("tick"),capture_output=True,timeout=10)
        self.assertNotEqual(p.returncode,0);self.assertEqual(self.posts(),1)
    def test_manual_after_completed_same_slot_creates_new_then_auto_dedups(self):
        self.clock(epoch(20,52));self.init();self.run_helper("mode","halfHourly")
        self.seed_run(5158,epoch(20,30,3))
        self.assertIn("runID=9002",self.run_helper("manual"))
        self.assertEqual(self.posts(),1)
        self.run_helper("tick");self.assertEqual(self.posts(),1)
        self.assertIn("正在执行",self.run_helper("manual"));self.assertEqual(self.posts(),1)
        self.clock(epoch(20,56));self.assertIn("runID=9003",self.run_helper("manual"))
        self.assertEqual(self.posts(),2);self.run_helper("tick");self.assertEqual(self.posts(),2)
    def test_manual_active_previous_slot_then_auto_waits_until_complete(self):
        self.clock(epoch(20,59,30));self.init();self.run_helper("mode","halfHourly")
        self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.clock(epoch(21));self.run_helper("tick");self.assertEqual(self.posts(),1)
        self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.clock(epoch(21,3));self.run_helper("tick");self.assertEqual(self.posts(),2)
    def test_manual_actual_creation_crosses_boundary_consumes_new_auto_slot(self):
        self.clock(epoch(20,59,59));self.init();self.run_helper("mode","halfHourly")
        self.config(post_created_at=epoch(21));self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.clock(epoch(21));self.config(hide=True)
        self.run_helper("tick");self.assertEqual(self.posts(),1)
        self.config();self.run_helper("tick");self.assertEqual(self.posts(),1)
        self.clock(epoch(21,4));self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_manual_unknown_not_reconciled_to_previous_completed_id_across_slot(self):
        self.clock(epoch(20,59,50));self.init();self.run_helper("mode","halfHourly")
        self.seed_run(5158,epoch(20,30,3));self.config(post="ambiguous")
        self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.config();self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.clock(epoch(21));self.run_helper("tick");self.assertEqual(self.posts(),1)
        self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.assertEqual(self.state()["attempts"][-1]["phase"],"uncertain")
    def test_manual_no_id_crosses_slot_reconciles_pending_once_then_future_auto(self):
        self.clock(epoch(20,59,59));self.init();self.run_helper("mode","halfHourly")
        self.config(post="no_id",post_created_at=epoch(21));self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.clock(epoch(21));self.config();self.run_helper("tick")
        attempts=self.state()["attempts"]
        self.assertEqual(len(attempts),1);self.assertEqual(attempts[0]["runID"],9001)
        self.clock(epoch(21,30));self.run_helper("tick");self.assertEqual(self.posts(),2)
    def test_manual_accepted_newer_run_not_released_by_stale_latest_listing(self):
        self.clock(epoch(20,52));self.init();self.run_helper("mode","halfHourly")
        self.seed_run(5158,epoch(20,30,3));self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.config(list_max_id=5158)
        self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.clock(epoch(20,56));self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.config();self.run_helper("manual");self.assertEqual(self.posts(),2)
    def test_manual_unknown_status_and_exact_status_error_no_post(self):
        self.clock(epoch(20,52));self.init();self.run_helper("mode","halfHourly")
        self.seed_run(5158,epoch(20,30,3))
        self.config(status_by_id={"5158":"unrecognized"});self.run_helper("manual")
        self.assertEqual(self.posts(),0)
        self.config(detail_fail=True);self.run_helper("manual");self.assertEqual(self.posts(),0)
        self.config();self.run_helper("manual");self.assertEqual(self.posts(),1)
    def test_manual_two_concurrent_requests_one_new_when_latest_completed(self):
        self.clock(epoch(20,52));self.init();self.run_helper("mode","halfHourly")
        self.seed_run(5158,epoch(20,30,3))
        a=subprocess.Popen(self.cmd("manual"),stdout=subprocess.PIPE);b=subprocess.Popen(self.cmd("manual"),stdout=subprocess.PIPE)
        a.communicate(timeout=10);b.communicate(timeout=10)
        self.assertEqual((a.returncode,b.returncode,self.posts()),(0,0,1))
    def test_manual_legacy_completed_old_hour_allows_explicit_new_run(self):
        self.clock(epoch(20,15));self.init(legacy=epoch(20))
        self.seed_run(5158,epoch(20,0,3));self.run_helper("manual")
        self.assertEqual(self.posts(),1);self.run_helper("tick");self.assertEqual(self.posts(),1)
    def test_manual_unknown_no_id_is_not_rebound_to_previous_completed_run(self):
        self.clock(epoch(20,52));self.init();self.run_helper("mode","halfHourly")
        self.seed_run(5158,epoch(20,30,3));self.config(post="no_id")
        self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.config(list_max_id=5158);self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.config();self.run_helper("manual");self.assertEqual(self.posts(),1)
        self.assertEqual(self.state()["attempts"][-1]["runID"],9002)

    def test_actual_bundled_agent_diagnostic_plist(self):
        p=plistlib.loads(subprocess.check_output([str(self.helper),"--diagnose"],timeout=10))
        self.assertEqual(p["Label"],"local.anki-pipeline.star-roster.metrics-scheduler")
        self.assertEqual(p["StartInterval"],15);self.assertEqual(p["StartCalendarInterval"],[{"Minute":0},{"Minute":30}])
        self.assertTrue(p["RunAtLoad"]);self.assertEqual(self.log(),[])
    @unittest.skipUnless(os.getenv("STAR_METRICS_APP"),"Opt-in actual full candidate AppKit controls, no real app state")
    def test_actual_app_ui_fixture(self):
        app=os.environ["STAR_METRICS_APP"]
        bad=subprocess.run([app,"--metrics-ui-fixture"],timeout=10,capture_output=True)
        self.assertEqual(bad.returncode,64)
        (self.root/".star-metrics-ui-fixture").write_text("no-live-services\n")
        subprocess.run([app,"--metrics-ui-fixture",str(self.root)],check=True,capture_output=True,timeout=10)
        receipt=json.loads((self.root/"ui-receipt.json").read_text())
        self.assertTrue(receipt["actualSettingsModePersisted"])
        self.assertFalse(receipt["productionAccess"])
        rows=receipt["nativeAppKitHostedViews"]
        self.assertEqual([r["mode"] for r in rows],["hourly","halfHourly","off"])
        self.assertEqual([r["nextBeijingSlotUTC"] for r in rows],["2026-12-24T12:00:00Z","2026-12-24T11:30:00Z",""])
        for row in rows:
            raw=(self.root/row["nativeViewSnapshot"]).read_bytes()
            self.assertEqual(raw[:8],b"\x89PNG\r\n\x1a\n")
            self.assertGreater(len(raw),10000)
        self.assertEqual(len({(self.root/r["nativeViewSnapshot"]).read_bytes() for r in rows}),3)
        self.assertEqual(receipt["legacyProtectionUntilUTC"],"2026-12-24T12:00:00Z")
        migration=(self.root/receipt["legacyProtectionSnapshot"]).read_bytes()
        self.assertEqual(migration[:8],b"\x89PNG\r\n\x1a\n")
        self.assertGreater(len(migration),10000)
        self.assertNotEqual(migration,(self.root/"halfHourly.png").read_bytes())
        self.assertEqual(self.log(),[])

    @unittest.skipUnless(os.getenv("STAR_METRICS_TEST_LAUNCHD")=="1","Opt-in isolated launchd smoke, no real app/credentials")
    def test_real_user_launchd_fixture_no_ui(self):
        self.init()
        template=plistlib.loads(subprocess.check_output([str(self.helper),"--diagnose"],timeout=10))
        label="local.anki-pipeline.star-roster.metrics-test."+uuid.uuid4().hex
        template.update(Label=label,ProgramArguments=self.cmd("tick"),StartInterval=2)
        p=self.root/(label+".plist");p.write_bytes(plistlib.dumps(template))
        domain=f"gui/{os.getuid()}"
        subprocess.run(["/usr/bin/plutil","-lint",str(p)],check=True,capture_output=True)
        try:
            subprocess.run(["/bin/launchctl","bootstrap",domain,str(p)],check=True,capture_output=True)
            deadline=time.monotonic()+12
            while self.posts()<1 and time.monotonic()<deadline:time.sleep(.1)
            self.assertEqual(self.posts(),1)
            # At least one further launchd firing with no app instance; same-slot dedup.
            time.sleep(3)
            self.assertEqual(self.posts(),1)
            subprocess.run(["/bin/launchctl","print",domain+"/"+label],check=True,capture_output=True)
        finally:
            subprocess.run(["/bin/launchctl","bootout",domain+"/"+label],capture_output=True)
        self.assertNotEqual(subprocess.run(["/bin/launchctl","print",domain+"/"+label],capture_output=True).returncode,0)

if __name__=="__main__":unittest.main()
