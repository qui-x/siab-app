"""Diagnostic for NotebookAI 0.3.1 persistence. No production data is touched."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from agent.intervals import Sample
from agent.recorder import Recorder

START = dt.datetime(2030, 1, 1).timestamp()
REPORT = {}

def day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))

def new_rec(root, ts):
    with patch("agent.recorder.time.time", return_value=ts):
        return Recorder(root)

def sample(ts, i):
    app = "Editor" if (i // 1800) % 3 else "Browser"
    return Sample(ts, {
        "cpu.util_pct": 18 if app == "Editor" else 42,
        "ram.used_gb": 4.2 if app == "Editor" else 6.7,
        "gpu.util_pct": 7, "cpu.package_temp_c": 48, "battery.pct": 80,
    }, {"state.fg_app": app, "state.ac": "1"}, {})

def snapshot(root):
    db = sqlite3.connect(root / "Data" / "notebookai.db")
    try:
        check = db.execute("PRAGMA quick_check").fetchone()[0]
        rows = db.execute("SELECT count(*), min(start_ts), max(end_ts) FROM intervals").fetchone()
        days = dict(db.execute("SELECT date(start_ts,'unixepoch','localtime'), count(*) FROM intervals GROUP BY 1"))
        stats = db.execute("SELECT count(*) FROM interval_stats").fetchone()[0]
    finally:
        db.close()
    texts = {p.stem: p.stat().st_size for p in (root / "Logs").glob("*.txt") if p.is_file()}
    return {"integrity": check, "intervals": rows[0], "first": rows[1], "last": rows[2],
            "db_days": days, "txt_days": texts, "stats": stats}

def normal(root, cadence, days_total, restart_days):
    rec = new_rec(root, START)
    last = 0
    checkpoints = {}
    sample_count = 0
    for d in range(1, days_total + 1):
        until = d * 86400
        for sec in range(last, until, cadence):
            rec.feed(sample(START + sec, sec))
            sample_count += 1
        last = until
        if d in restart_days or d == days_total:
            rec.shutdown(START + until - cadence, "diagnostic_restart")
            s = snapshot(root)
            expected = {day(START + x) for x in range(0, until, cadence)}
            assert s["integrity"] == "ok", s
            assert expected <= set(s["txt_days"]), (expected - set(s["txt_days"]), s)
            assert expected <= set(s["db_days"]), (expected - set(s["db_days"]), s)
            assert s["last"] >= START + until - cadence, s
            assert all(s["txt_days"][x] > 0 for x in expected)
            checkpoints[str(d)] = {"intervals": s["intervals"], "txt_days": len(s["txt_days"]),
                                   "db_days": len(s["db_days"]), "stats": s["stats"],
                                   "last_record": day(s["last"]), "sqlite": s["integrity"]}
            if d != days_total:
                rec = new_rec(root, START + until)
    return {"samples": sample_count, "simulated_days": days_total, "cadence_seconds": cadence,
            "restart_days": restart_days, "checkpoints": checkpoints}

def abrupt_restart(root):
    script = """
import sys, os
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from agent.recorder import Recorder
from agent.intervals import Sample
from unittest.mock import patch
t = float(sys.argv[3])
with patch('agent.recorder.time.time', return_value=t):
    r = Recorder(Path(sys.argv[2]))
for i in range(12):
    r.feed(Sample(t+i*60, {'cpu.util_pct': 20.0}, {'state.fg_app': 'A' if i<4 else 'B', 'state.ac': '1'}, {}))
os._exit(0)
"""
    subprocess.run([sys.executable, "-c", script, str(BASE), str(root), str(START)], check=True)
    before = snapshot(root)
    assert before["integrity"] == "ok" and before["intervals"] >= 1, before
    r = new_rec(root, START + 86400)
    for i in range(12):
        r.feed(sample(START + 86400 + i*60, i*60))
    r.shutdown(START + 86400 + 720, "recovered")
    after = snapshot(root)
    assert after["integrity"] == "ok"
    assert after["intervals"] > before["intervals"]
    assert len(after["txt_days"]) >= 2
    return {"before_intervals": before["intervals"], "after_intervals": after["intervals"],
            "txt_days_after": len(after["txt_days"]), "sqlite": after["integrity"]}

def record_fault(root, kind):
    # Create five days of legitimate data, then inject a persistent filesystem fault.
    normal(root, 600, 5, [])
    archive = root / "Logs-before-fault"
    log_dir = root / "Logs"
    if kind == "logs_path_is_file":
        log_dir.rename(archive)
        log_dir.write_text("obstruction", encoding="utf-8")
        preserved = archive
    elif kind == "database_invalid":
        db = root / "Data" / "notebookai.db"
        db.rename(db.with_suffix(".preserved.db"))
        db.write_text("invalid sqlite data", encoding="utf-8")
        preserved = log_dir
    else:
        raise ValueError(kind)
    old_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in preserved.glob("*.txt")}
    # Use fresh OS processes, so abandoned SQLite handles cannot leak into the next attempt.
    worker = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from agent.recorder import Recorder
from agent.intervals import Sample
from unittest.mock import patch
t = float(sys.argv[3])
try:
    with patch('agent.recorder.time.time', return_value=t):
        r = Recorder(Path(sys.argv[2]))
    r.feed(Sample(t, {'cpu.util_pct': 20.0}, {'state.fg_app': 'A', 'state.ac': '1'}, {}))
    r.shutdown(t + 60, 'attempt')
    print('no error')
except Exception as e:
    print(f'{type(e).__name__}: {e}')
    sys.exit(1)
"""
    errors = []
    for attempt in range(2):
        p = subprocess.run([sys.executable, "-c", worker, str(BASE), str(root),
                            str(START + 5*86400 + attempt*86400)], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=30)
        errors.append({"exit": p.returncode, "output": (p.stdout+p.stderr).strip()})
    assert old_hashes == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in preserved.glob("*.txt")}
    return {"injected_fault": kind, "fresh_start_attempts": errors,
            "prior_txt_files_preserved": len(old_hashes)}

def txt_failure(root):
    r = new_rec(root, START)
    r.feed(sample(START, 0))
    r.feed(sample(START+60, 60))
    p = root / "Logs" / (day(START)+".txt")
    p.mkdir() # opening this daily TXT as a file must fail, and it stays obstructed across restarts
    errors = []
    try:
        r.shutdown(START+120, "write_failure")
        errors.append("no error")
    except Exception as e:
        errors.append(f"{type(e).__name__}: {e}")
    finally:
        r.store.db.close()
    s = snapshot(root)
    return {"injected_fault": "daily TXT path cannot be appended",
            "exception": errors, "committed_intervals": s["intervals"],
            "sqlite": s["integrity"]}

def lock_failure(root):
    r = new_rec(root, START)
    r.feed(sample(START, 0))
    lock = sqlite3.connect(root / "Data" / "notebookai.db")
    lock.execute("BEGIN IMMEDIATE")
    errors = []
    try:
        r.shutdown(START + 60, "write_lock")
        errors.append("no error")
    except Exception as e:
        errors.append(f"{type(e).__name__}: {e}")
    finally:
        lock.rollback()
        lock.close()
        r.store.db.close()
    return {"injected_fault": "another SQLite writer holds a transaction",
            "exception": errors, "snapshot": snapshot(root)}

def path_check():
    scheduled = (BASE / "packaging/payload/scripts/Start-Agent-Hidden.vbs").read_text()
    supervisor = (BASE / "packaging/payload/scripts/Start-Background.vbs").read_text()
    cli = (BASE / "agent/cli.py").read_text()
    gui = (BASE / "gui/main.py").read_text()
    return {
        "scheduled_launcher_passes_root": "--root" in scheduled,
        "scheduled_launcher_uses_install_cwd": "shell.CurrentDirectory = app" in scheduled,
        "cli_relative_default_root": 'default="NotebookAI_runtime"' in cli,
        "supervisor_uses_appdata": "%APPDATA%" in supervisor,
        "gui_uses_appdata": 'os.environ.get("APPDATA"' in gui,
        "supervisor_checks_process_name_only": "SELECT Name FROM Win32_Process" in supervisor,
    }

def real_windows_cli(root):
    if sys.platform != "win32":
        return {"skipped": "Windows only"}
    attempts = []
    for _ in range(2):
        cmd = [sys.executable, str(BASE/"NotebookAIAgent.py"), "--monitor", "--minutes", "0.15",
               "--root", str(root)]
        p = subprocess.run(cmd, cwd=BASE, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
        s = snapshot(root)
        attempts.append({"exit": p.returncode, "intervals": s["intervals"], "txt_days": len(s["txt_days"]),
                         "txt_bytes": sum(s["txt_days"].values()), "sqlite": s["integrity"],
                         "output_tail": (p.stdout+p.stderr)[-2000:]})
    assert all(a["exit"] == 0 and a["sqlite"] == "ok" and a["txt_days"] for a in attempts), attempts
    assert attempts[1]["intervals"] > attempts[0]["intervals"], attempts
    assert attempts[1]["txt_bytes"] > attempts[0]["txt_bytes"], attempts
    # Actual CLI launched from a stand-in installation directory, as the scheduled VBS does:
    # without --root, a separate NotebookAI_runtime is generated rather than appdata.
    install = root.parent / "mock-install-directory"
    install.mkdir()
    p = subprocess.run([sys.executable, str(BASE/"NotebookAIAgent.py"), "--monitor", "--minutes", "0.08"],
                       cwd=install, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    alternate = install / "NotebookAI_runtime"
    wrong = snapshot(alternate)
    unchanged = snapshot(root)
    assert p.returncode == 0 and wrong["intervals"] >= 1 and wrong["txt_days"], (p.returncode, p.stdout, p.stderr, wrong)
    assert unchanged["intervals"] == attempts[-1]["intervals"], unchanged
    return {"correct_root_attempts": attempts,
            "launch_without_root": {"exit": p.returncode, "alternate_txt_days": len(wrong["txt_days"]),
                                    "alternate_intervals": wrong["intervals"],
                                    "configured_root_intervals_unchanged": unchanged["intervals"]}}

def main():
    failures = []
    with tempfile.TemporaryDirectory(prefix="notebookai-log-diagnosis-") as tmp:
        tmp = Path(tmp)
        cases = [
            ("seven_days_two_second_cadence", lambda: normal(tmp/"fast", 2, 7, [5])),
            ("thirty_days_reopen_same_db", lambda: normal(tmp/"long", 60, 30, [5, 7, 15])),
            ("abrupt_process_exit_then_restart", lambda: abrupt_restart(tmp/"abrupt")),
            ("persistent_logs_path_failure", lambda: record_fault(tmp/"logs_fault", "logs_path_is_file")),
            ("persistent_database_failure", lambda: record_fault(tmp/"db_fault", "database_invalid")),
            ("daily_txt_append_failure", lambda: txt_failure(tmp/"append")),
            ("sqlite_writer_contention", lambda: lock_failure(tmp/"lock")),
            ("launcher_path_inspection", path_check),
            ("real_windows_cli_twice_same_root", lambda: real_windows_cli(tmp/"cli")),
        ]
        for name, fn in cases:
            try:
                REPORT[name] = {"result": "completed", "evidence": fn()}
            except Exception as exc:
                import traceback
                REPORT[name] = {"result": "test_failed", "error": repr(exc), "traceback": traceback.format_exc()}
                failures.append(name)
            print(name + ": " + json.dumps(REPORT[name], ensure_ascii=True), flush=True)
    out = Path(os.environ.get("NOTEBOOKAI_DIAGNOSTIC_REPORT", str(BASE/"log-persistence-report.json")))
    out.write_text(json.dumps(REPORT, indent=2, ensure_ascii=True), encoding="utf-8")
    print("Diagnostic cases failed:", failures, flush=True)
    return int(bool(failures))

if __name__ == "__main__":
    sys.exit(main())
