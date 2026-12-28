"""Regression tests for the observed 0.3.1 log failures (isolated data only)."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing

from diagnose_log_persistence import (BASE, START, day, normal, snapshot, new_rec, sample, abrupt_restart)
from agent.txtlog import DailyLog


def hashes(d):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in d.glob("*.txt") if p.is_file()}


def run_day(root, d):
    t = START + d*86400
    r = new_rec(root, t)
    r.feed(sample(t, 0))
    r.feed(sample(t+60, 60))
    r.shutdown(t+120, "test_recovery")
    return snapshot(root)


def blocked_logs(root):
    normal(root, 600, 5, [])
    old = hashes(root/"Logs")
    (root/"Logs").rename(root/"old-logs")
    (root/"Logs").write_text("preserve this", encoding="utf-8")
    result = run_day(root, 5)
    assert result["intervals"] > 160 and result["txt_days"].get(day(START+5*86400))
    assert old == hashes(root/"old-logs")
    archive = list(root.glob("Logs.blocked-*"))
    assert len(archive) == 1 and archive[0].read_text() == "preserve this"
    return {"prior_txt_preserved": len(old), "new_txt_days": len(result["txt_days"]), "sqlite": result["integrity"]}


def corrupt_sqlite(root):
    normal(root, 600, 5, [])
    previous = hashes(root/"Logs")
    db = root/"Data"/"notebookai.db"
    db.rename(db.with_suffix(".test-valid-backup.db"))
    db.write_bytes(b"invalid sqlite file - preserve these bytes")
    result = run_day(root, 5)
    archives = list((root/"Data"/"recovery").glob("*/notebookai.db"))
    assert len(archives) == 1 and archives[0].read_bytes() == b"invalid sqlite file - preserve these bytes"
    assert result["integrity"] == "ok" and result["intervals"] >= 1
    assert all(hashes(root/"Logs").get(k) == v for k,v in previous.items())
    return {"new_db_intervals": result["intervals"], "prior_txt_preserved": len(previous),
            "damaged_db_archived": True, "sqlite": result["integrity"]}


def outbox_count(root):
    with closing(sqlite3.connect(root/"Data"/"notebookai.db")) as db:
        return db.execute("SELECT COUNT(*) FROM txt_outbox").fetchone()[0]


def blocked_txt(root):
    p = root/"Logs"/(day(START)+".txt")
    p.mkdir(parents=True)
    first = run_day(root, 0)
    pending = outbox_count(root)
    assert first["intervals"] == 1 and pending >= 2 and p.is_dir()
    assert "txt_export" in (root/"agent-errors.log").read_text(encoding="utf-8")
    second = run_day(root, 1)
    assert second["intervals"] == 2 and day(START+86400) in second["txt_days"]
    assert outbox_count(root) >= pending
    p.rmdir()
    final = run_day(root, 2)
    assert final["intervals"] == 3 and len(final["txt_days"]) == 3 and outbox_count(root) == 0
    # A duplicate outbox replay after a successful append cannot duplicate a complete entry.
    marker = next(line for line in p.read_text(encoding="utf-8").splitlines() if line.startswith("# NAI-record:"))
    old = p.read_bytes()
    DailyLog(root/"Logs").append_once(marker.split(":", 1)[1], START, "duplicate attempt")
    assert p.read_bytes() == old
    return {"intervals_while_txt_blocked": first["intervals"], "queued_txt_entries": pending,
            "intervals_after_recovery": final["intervals"], "txt_days_after_recovery": len(final["txt_days"]),
            "queue_after": outbox_count(root), "idempotent": True}


def locked_sqlite(root):
    r = new_rec(root, START)
    r.feed(sample(START,0))
    lock = sqlite3.connect(root/"Data"/"notebookai.db")
    lock.execute("BEGIN IMMEDIATE")
    try:
        r.shutdown(START+60, "locked")
        pending = len(list((root/"Pending").glob("*.json")))
        assert pending >= 2 and snapshot(root)["intervals"] == 0
    finally:
        lock.rollback()
        lock.close()
    final = run_day(root, 1)
    assert final["integrity"] == "ok" and final["intervals"] == 2 and len(final["txt_days"]) == 2
    assert not list((root/"Pending").glob("*.json")) and outbox_count(root) == 0
    return {"queued_during_lock": pending, "intervals_after_restart": final["intervals"],
            "txt_days": len(final["txt_days"]), "queue_after": 0}


def legacy_missing_txt(root):
    from agent.store import Store
    db = Store(root/"Data"/"notebookai.db")
    old_date = START
    missing = START+86400
    log = root/"Logs"
    log.mkdir()
    existing = log/(day(old_date)+".txt")
    existing.write_bytes(b"original content")
    for ts in (old_date, missing):
        db.save_interval({"start":ts,"end":ts+60,"state":"estavel","reason":"old","ac":1},
                         {"cpu.util_pct":{"min":10,"max":15,"sum":25,"n":2}}, {})
        db.save_event(ts+61,"test","info",{"restored":True})
    db.checkpoint_and_close()
    before = existing.read_bytes()
    r = new_rec(root,START+2*86400)
    restored = log/(day(missing)+".txt")
    assert restored.exists() and "CPU" in restored.read_text(encoding="utf-8")
    assert existing.read_bytes()==before and outbox_count(root)==0
    data = restored.read_bytes()
    r.shutdown(START+2*86400,"test")
    r = new_rec(root,START+3*86400)
    assert restored.read_bytes()==data
    r.shutdown(START+3*86400,"test")
    return {"restored_missing_days":1,"existing_txt_preserved":True,"idempotent":True}


def heartbeat(root):
    r = new_rec(root, START)
    r.feed(sample(START+60,60))
    r._status(START+60, force=True)
    status = json.loads((root/"agent-status.json").read_text())
    assert status["pid"] == os.getpid() and status["last_sample"] == START+60 and status["db_ok"]
    r.shutdown(START+120,"heartbeat_test")
    supervisor = (BASE/"packaging/payload/scripts/Start-Background.vbs").read_text()
    assert "agent-status.json" in supervisor and "proc.Terminate()" in supervisor and "DateDiff" in supervisor
    return {"last_sample": status["last_sample"], "db_ok": status["db_ok"],
            "supervisor_checks_heartbeat": True}


def runtime_paths(root):
    from common.runtime import default_root
    from gui.main import default_root as gui_root
    from unittest.mock import patch
    with patch.dict(os.environ, {"NOTEBOOKAI_ROOT": str(root)}):
        assert default_root() == gui_root() == root.resolve()
    scheduled = (BASE/"packaging/payload/scripts/Start-Agent-Hidden.vbs").read_text()
    supervisor = (BASE/"packaging/payload/scripts/Start-Background.vbs").read_text()
    assert "--root" in scheduled and "--root" in supervisor
    assert "%APPDATA%" in scheduled and "%APPDATA%" in supervisor
    if sys.platform != "win32":
        return {"shared_root": True, "real_windows_cli": "skipped on non-Windows"}
    install = root.parent/"mock-install"
    install.mkdir()
    env = {**os.environ, "NOTEBOOKAI_ROOT": str(root)}
    results = []
    for explicit in (True, False):
        cmd = [sys.executable, str(BASE/"NotebookAIAgent.py"), "--monitor", "--minutes", "0.1"]
        if explicit:
            cmd += ["--root",str(root)]
        p = subprocess.run(cmd, cwd=install, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=150, env=env)
        assert p.returncode == 0, (p.stdout,p.stderr)
        s = snapshot(root)
        results.append({"intervals":s["intervals"],"txt_bytes":sum(s["txt_days"].values()),"exit":p.returncode})
    assert results[1]["intervals"] > results[0]["intervals"]
    assert results[1]["txt_bytes"] > results[0]["txt_bytes"]
    assert not (install/"NotebookAI_runtime").exists()
    return {"shared_root": True, "consecutive_runs": results, "wrong_directory_created": False}


def main():
    report = {}
    with tempfile.TemporaryDirectory(prefix="nai-032-regression-") as tmp:
        root = Path(tmp)
        cases = {
            "seven_days_two_second_cadence":lambda:normal(root/"seven",2,7,[5]),
            "thirty_days_reopen_same_db":lambda:normal(root/"thirty",60,30,[5,7,15]),
            "abrupt_process_exit_then_restart":lambda:abrupt_restart(root/"abrupt"),
            "blocked_logs_path":lambda:blocked_logs(root/"blocked_logs"),
            "invalid_database_preserved":lambda:corrupt_sqlite(root/"corrupt"),
            "txt_failure_independent_retry":lambda:blocked_txt(root/"txt"),
            "sqlite_lock_durable_queue":lambda:locked_sqlite(root/"lock"),
            "legacy_missing_txt_reconstruction":lambda:legacy_missing_txt(root/"legacy"),
            "heartbeat":lambda:heartbeat(root/"heartbeat"),
            "canonical_runtime_path":lambda:runtime_paths(root/"paths"),
        }
        for name, fn in cases.items():
            try:
                report[name] = {"result":"pass","evidence":fn()}
            except Exception as e:
                import traceback
                report[name] = {"result":"fail","error":repr(e),"traceback":traceback.format_exc()}
            print(name+": "+json.dumps(report[name], ensure_ascii=True), flush=True)
    (BASE/"log-persistence-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return int(any(x["result"]!="pass" for x in report.values()))


if __name__ == "__main__":
    sys.exit(main())
