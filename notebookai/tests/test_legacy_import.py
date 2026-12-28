"""Real SQLite imports through the Agent's request queue; never touches Program Files."""
import datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from contextlib import closing
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent import legacy_import as imp
from agent.store import Store
from agent.recorder import Recorder
from agent.intervals import Sample
from common import runtime

T = datetime.datetime(2026,1,1,12).timestamp()
def date(t): return datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d")
def count(db,table): return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
def hash_all(path):
    return {str(p.relative_to(path)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob("*") if p.is_file() and not p.name.endswith(("-shm","-wal"))}
def sample(t): return Sample(t,{"cpu.util_pct":15.0},{"state.fg_app":"Agent","state.ac":"1"}, {})
def iv(s,t,end,app,cpu):
    return s.save_interval({"start":t,"end":end,"state":"estavel","app_id":app,"ac":"1","reason":"test"},
        {"cpu.util_pct":{"min":cpu,"max":cpu+2,"sum":cpu*2+2,"n":2}},{"cpu.util_pct":{"label":"CPU","unit":"%"}})
def create_root(root,legacy=False):
    s=Store(root/"Data"/"notebookai.db")
    if not legacy:
        s.app_id("unused","unused","Unused")
        s.sensor_id("unused","unused")
    a=s.app_id("C:/App.exe","App.exe","Editor")
    first=iv(s,T,T+60,a,10)
    s.save_event(T+61,"shared","info",{"same":1},first)
    if legacy:
        x=iv(s,T+180,T+240,a,20)
        iv(s,T+90,T+150,a,30) # overlaps active interval, must be archived not merged
        iv(s,T+86400,T+86460,a,50)
        s.save_event(T+241,"legacy","info",{"source":"old"},x)
        s.save_battery_snapshot(T+86400, {"design_mwh":50000,"full_mwh":48000,"status":"Charging"})
        s.db.execute("INSERT INTO app_sessions(app_id,pid,start_ts,end_ts,foreground_secs) VALUES(?,?,?,?,?)",(a,99,T+180,T+240,60))
        s.db.execute("INSERT INTO system_boots(boot_ts,clean) VALUES(?,?)",(T-1000,1))
    else:
        iv(s,T+80,T+160,a,40)
    s.save_battery_snapshot(T, {"design_mwh":50000,"full_mwh":49000,"status":"Charging"})
    s.checkpoint_and_close()
    (root/"Logs").mkdir()
    (root/"Logs"/(date(T)+".txt")).write_text("old log" if legacy else "active original",encoding="utf-8")
    if legacy:
        (root/"Logs"/(date(T+86400)+".txt")).write_text("legacy day 2",encoding="utf-8")
        (root/"Logs"/(date(T+2*86400)+".txt")).write_text("TXT only",encoding="utf-8")

def test_merge(base):
    root, old = base/"active",base/"old"
    create_root(root)
    create_root(old,True)
    before=hash_all(old)
    with patch.object(runtime,"legacy_roots",return_value=[old,root]):
        candidates=imp.preview(root)
        assert len(candidates)==1 and candidates[0]["counts"]["intervals"]==4 and candidates[0]["txt_files"]==3
        sid=candidates[0]["id"]
        assert not imp.request(root,"invalid")["ok"]
        queued=imp.request(root,sid)
        assert queued["ok"] and imp.status(root)["state"]=="queued"
        assert not imp.request(root,sid)["ok"]
        r=Recorder(root)
        r.feed(sample(T+3*86400))
        result=imp.status(root)
        print("FIRST_IMPORT",json.dumps(result,ensure_ascii=True),flush=True)
        assert result["state"]=="done",result
        assert result["counts"]["intervals"]=={"added":2,"duplicate":1,"conflict":1},result
        assert result["counts"]["events"]=={"added":1,"duplicate":1,"conflict":0}
        assert result["counts"]["battery_snapshots"]["added"]==1
        assert result["counts"]["app_sessions"]["added"]==1 and result["counts"]["system_boots"]["added"]==1
        assert result["txt_pending"]==0 and result["txt_copied"]==1 and result["txt_separate"]==2
        assert hash_all(old)==before
        archive=Path(result["archive"])
        with closing(sqlite3.connect(archive/"current-before.db")) as db:
            assert count(db,"intervals")==2
        with closing(sqlite3.connect(archive/"source.db")) as db:
            assert count(db,"intervals")==4
        assert len(list((archive/"OriginalTXT").glob("*.txt")))==3
        with closing(sqlite3.connect(root/"Data"/"notebookai.db")) as db:
            assert count(db,"intervals")==4 and count(db,"events")==2
            assert count(db,"battery_snapshots")==2 and count(db,"system_boots")==1
            assert db.execute("SELECT a.exe_path FROM intervals i JOIN apps a ON i.fg_app_id=a.id WHERE i.start_ts=?",(T+180,)).fetchone()[0]=="C:/App.exe"
            assert db.execute("SELECT s.key FROM interval_stats t JOIN sensors s ON t.sensor_id=s.id JOIN intervals i ON i.id=t.interval_id WHERE i.start_ts=?",(T+180,)).fetchone()[0]=="cpu.util_pct"
            assert db.execute("SELECT i.start_ts FROM events e JOIN intervals i ON i.id=e.interval_id WHERE e.type='legacy'").fetchone()[0]==T+180
            assert db.execute("PRAGMA quick_check").fetchone()[0]=="ok"
        assert (root/"Logs"/(date(T)+".txt")).read_text().startswith("active original\n")
        assert (root/"Logs"/(date(T+2*86400)+".txt")).read_text()=="TXT only"
        txt_before=hash_all(root/"Logs")
        assert imp.request(root,sid)["ok"]
        r._last_import_check=-1e20
        r.feed(sample(T+3*86400+2))
        again=imp.status(root)
        print("REIMPORT",json.dumps(again,ensure_ascii=True),flush=True)
        assert again["state"]=="done"
        assert again["counts"]["intervals"]=={"added":0,"duplicate":3,"conflict":1}
        assert all(v["added"]==0 for v in again["counts"].values())
        assert again["txt_duplicate"]==3 and hash_all(root/"Logs")==txt_before
        assert hash_all(old)==before
        r.shutdown(T+3*86400+3,"test")
    return result

def test_damaged(base):
    root, old = base/"active2",base/"old2"
    (old/"Data").mkdir(parents=True); (old/"Logs").mkdir()
    damaged=old/"Data"/"notebookai.db"
    damaged.write_bytes(b"invalid sqlite data")
    (old/"Logs"/(date(T)+".txt")).write_text("only old TXT",encoding="utf-8")
    before=hash_all(old)
    with patch.object(runtime,"legacy_roots",return_value=[old]):
        r=Recorder(root)
        sid=imp.preview(root)[0]["id"]
        assert imp.request(root,sid)["ok"]
        r.feed(sample(T+86400))
        result=imp.status(root)
        print("DAMAGED",json.dumps(result,ensure_ascii=True),flush=True)
        assert result["state"]=="done" and result["db_state"]=="unreadable",result
        assert (Path(result["archive"])/"RawDatabase"/"notebookai.db").read_bytes()==damaged.read_bytes()
        assert (root/"Logs"/(date(T)+".txt")).read_text()=="only old TXT"
        assert hash_all(old)==before and sid not in imp.imported_sources(root)
        r.shutdown(T+86400+2,"test")
    return result

def test_txt_retry(base):
    root,old=base/"active3",base/"old3"
    create_root(old, True)
    r=Recorder(root)
    (root/"Logs"/(date(T)+".txt")).mkdir(parents=True)
    with patch.object(runtime,"legacy_roots",return_value=[old]):
        assert imp.request(root,imp.preview(root)[0]["id"])["ok"]
        r.feed(sample(T+3*86400))
        result=imp.status(root)
        print("TXT_RETRY",json.dumps(result,ensure_ascii=True),flush=True)
        assert result["state"]=="done" and result["txt_pending"]>0,result
        assert (root/"Logs"/(date(T+86400)+".txt")).is_file()
        (root/"Logs"/(date(T)+".txt")).rmdir()
        r._flush()
        assert r.store.outbox_count()==0 and (root/"Logs"/(date(T)+".txt")).is_file()
        r.shutdown(T+3*86400+2,"test")
    return result

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="notebookai-legacy-test-") as d:
        root=Path(d)
        results={"merge":test_merge(root),"damaged":test_damaged(root),"txt_retry":test_txt_retry(root)}
    print("LEGACY_IMPORT_PASS",flush=True)
    (Path(__file__).resolve().parents[1]/"legacy-import-report.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
