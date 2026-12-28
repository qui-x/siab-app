"""Persistencia SQLite (modo WAL). Somente o Agent escreve."""
import json
import sqlite3
import time
import uuid
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sensors(
    id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, label TEXT, unit TEXT,
    source TEXT, first_seen REAL);
CREATE TABLE IF NOT EXISTS apps(
    id INTEGER PRIMARY KEY, exe_path TEXT UNIQUE NOT NULL, exe_name TEXT,
    friendly_name TEXT);
CREATE TABLE IF NOT EXISTS intervals(
    id INTEGER PRIMARY KEY, start_ts REAL NOT NULL, end_ts REAL,
    state TEXT, fg_app_id INTEGER REFERENCES apps(id), ac INTEGER,
    close_reason TEXT);
CREATE TABLE IF NOT EXISTS interval_stats(
    interval_id INTEGER NOT NULL REFERENCES intervals(id),
    sensor_id INTEGER NOT NULL REFERENCES sensors(id),
    min REAL, max REAL, avg REAL, n INTEGER,
    PRIMARY KEY(interval_id, sensor_id));
CREATE TABLE IF NOT EXISTS events(
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, type TEXT NOT NULL,
    severity TEXT NOT NULL, detail_json TEXT, interval_id INTEGER);
CREATE TABLE IF NOT EXISTS app_sessions(
    id INTEGER PRIMARY KEY, app_id INTEGER REFERENCES apps(id), pid INTEGER,
    start_ts REAL, end_ts REAL, foreground_secs REAL, active_secs REAL,
    cpu_avg REAL, cpu_max REAL, gpu_avg REAL, gpu_max REAL,
    ram_avg_mb REAL, ram_max_mb REAL, temp_cpu_max REAL, power_avg_w REAL,
    fps_avg REAL, fps_1low REAL, fps_01low REAL, load_class TEXT);
CREATE TABLE IF NOT EXISTS battery_snapshots(
    ts REAL, design_mwh REAL, full_mwh REAL, remaining_mwh REAL,
    voltage_mv REAL, rate_mw REAL, status TEXT, ac INTEGER, cycles INTEGER,
    health_pct REAL);
CREATE TABLE IF NOT EXISTS system_boots(
    id INTEGER PRIMARY KEY, boot_ts REAL, shutdown_ts REAL,
    shutdown_reason TEXT, clean INTEGER);
CREATE TABLE IF NOT EXISTS ingested_records(id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS txt_outbox(id TEXT PRIMARY KEY, ts REAL NOT NULL, text TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_txt_outbox ON txt_outbox(ts);
CREATE INDEX IF NOT EXISTS ix_intervals_start ON intervals(start_ts);
CREATE INDEX IF NOT EXISTS ix_events_ts ON events(ts, type);
CREATE INDEX IF NOT EXISTS ix_stats_sensor ON interval_stats(sensor_id, interval_id);
CREATE INDEX IF NOT EXISTS ix_sessions_app ON app_sessions(app_id, start_ts);
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=1.0)
        try:
            self.db.execute("PRAGMA busy_timeout=1000")
            result = self.db.execute("PRAGMA quick_check").fetchone()
            if result is None or result[0] != "ok":
                raise CorruptDatabase(str(result))
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript(SCHEMA)
            self.db.execute("INSERT OR IGNORE INTO meta VALUES('schema_version', ?)",
                            (str(SCHEMA_VERSION),))
            self.db.commit()
        except BaseException:
            self.db.close()
            raise
        self._sensor_ids: dict[str, int] = {}
        self._app_ids: dict[str, int] = {}

    def sensor_id(self, key, label=None, unit=None, source=None, ts=0.0) -> int:
        sid = self._sensor_ids.get(key)
        if sid is None:
            self.db.execute(
                "INSERT OR IGNORE INTO sensors(key,label,unit,source,first_seen) VALUES(?,?,?,?,?)",
                (key, label or key, unit, source, ts))
            sid = self.db.execute("SELECT id FROM sensors WHERE key=?", (key,)).fetchone()[0]
            self._sensor_ids[key] = sid
        return sid

    def app_id(self, exe_path: str, exe_name: str, friendly: str) -> int:
        aid = self._app_ids.get(exe_path)
        if aid is None:
            self.db.execute(
                "INSERT OR IGNORE INTO apps(exe_path,exe_name,friendly_name) VALUES(?,?,?)",
                (exe_path, exe_name, friendly))
            aid = self.db.execute("SELECT id FROM apps WHERE exe_path=?", (exe_path,)).fetchone()[0]
            self._app_ids[exe_path] = aid
        return aid

    def save_interval(self, iv: dict, stats: dict[str, dict], meta: dict) -> int:
        cur = self.db.execute(
            "INSERT INTO intervals(start_ts,end_ts,state,fg_app_id,ac,close_reason) VALUES(?,?,?,?,?,?)",
            (iv["start"], iv["end"], iv["state"], iv.get("app_id"), iv.get("ac"), iv["reason"]))
        iid = cur.lastrowid
        for key, s in stats.items():
            m = meta.get(key, {})
            sid = self.sensor_id(key, m.get("label"), m.get("unit"), m.get("source"), iv["start"])
            self.db.execute(
                "INSERT INTO interval_stats VALUES(?,?,?,?,?,?)",
                (iid, sid, s["min"], s["max"], s["sum"] / s["n"], s["n"]))
        return iid

    def save_event(self, ts, etype, severity, detail: dict, interval_id=None):
        self.db.execute(
            "INSERT INTO events(ts,type,severity,detail_json,interval_id) VALUES(?,?,?,?,?)",
            (ts, etype, severity, json.dumps(detail, ensure_ascii=False), interval_id))

    def meta_get(self, key, default=None):
        r = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def meta_set(self, key, value):
        self.db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, str(value)))

    def save_battery_snapshot(self, ts, v: dict):
        self.db.execute(
            "INSERT INTO battery_snapshots VALUES(?,?,?,?,?,?,?,?,?,?)",
            (ts, v.get("design_mwh"), v.get("full_mwh"), v.get("remaining_mwh"), v.get("voltage_mv"),
             v.get("rate_mw"), v.get("status"), v.get("ac"), v.get("cycles"), v.get("health_pct")))

    def commit(self):
        self.db.commit()

    def queue_legacy_missing_days(self, log):
        """One-time upgrade: reconstruct missing daily TXT from committed legacy records.
        Existing TXT files are not overwritten or assumed to be complete.
        """
        if self.meta_get("legacy_txt_recovery_v1"):
            return 0
        from agent.txtlog import DailyLog
        count = 0
        for iid, start, end, state, app, ac, reason in self.db.execute(
            "SELECT i.id,i.start_ts,i.end_ts,i.state,a.friendly_name,i.ac,i.close_reason "
            "FROM intervals i LEFT JOIN apps a ON a.id=i.fg_app_id ORDER BY i.id"
        ):
            if log._path(start).is_file():
                continue
            stats = {}
            for key, lo, hi, avg, n in self.db.execute(
                "SELECT s.key,t.min,t.max,t.avg,t.n FROM interval_stats t "
                "JOIN sensors s ON s.id=t.sensor_id WHERE t.interval_id=?", (iid,)):
                if lo is not None and hi is not None and n:
                    stats[key] = {"min": lo, "max": hi, "n": n, "sum": (avg or 0)*n}
            closed = {"interval": {"start": start, "end": end, "state": state, "fg_app": app,
                                   "ac": None if ac is None else str(ac), "reason": reason}, "stats": stats}
            self.db.execute("INSERT OR IGNORE INTO txt_outbox VALUES(?,?,?)",
                            ("legacy-i-"+str(iid), start, DailyLog.render_interval(closed)))
            count += 1
        for eid, ts, kind, severity, detail in self.db.execute(
            "SELECT id,ts,type,severity,detail_json FROM events ORDER BY id"
        ):
            if log._path(ts).is_file():
                continue
            try:
                detail = json.loads(detail or "{}")
                if not isinstance(detail, dict):
                    detail = {"raw": detail}
            except ValueError:
                detail = {"raw": detail}
            self.db.execute("INSERT OR IGNORE INTO txt_outbox VALUES(?,?,?)",
                            ("legacy-e-"+str(eid), ts, DailyLog.render_event(ts,kind,severity,detail)))
            count += 1
        self.meta_set("legacy_txt_recovery_v1", "1")
        self.commit()
        return count

    def rollback(self):
        self.db.rollback()
        self._sensor_ids.clear()
        self._app_ids.clear()

    def ingest(self, key, record):
        if self.db.execute("SELECT 1 FROM ingested_records WHERE id=?", (key,)).fetchone():
            return
        payload = record["payload"]
        if record["kind"] == "interval":
            iv = dict(payload["interval"])
            name = iv.get("fg_app")
            if name:
                path = record.get("app_path") or name
                iv["app_id"] = self.app_id(path, path.replace("/", chr(92)).split(chr(92))[-1], name)
            self.save_interval(iv, payload["stats"], payload["meta"])
        else:
            self.save_event(record["ts"], payload["type"], payload["severity"], payload["detail"])
        self.db.execute("INSERT INTO txt_outbox VALUES(?,?,?)", (key, record["ts"], record["text"]))
        self.db.execute("INSERT INTO ingested_records VALUES(?)", (key,))

    def outbox(self):
        return self.db.execute("SELECT id,ts,text FROM txt_outbox ORDER BY rowid").fetchall()

    def mark_exported(self, key):
        self.db.execute("DELETE FROM txt_outbox WHERE id=?", (key,))

    def outbox_count(self):
        return self.db.execute("SELECT count(*) FROM txt_outbox").fetchone()[0]

    def checkpoint_and_close(self):
        try:
            self.db.commit()
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            self.db.close()


class CorruptDatabase(sqlite3.DatabaseError):
    pass


def open_recoverable(path: Path, on_recovery):
    """Archive confirmed corruption (including sidecars); never archive a merely locked DB."""
    try:
        return Store(path)
    except sqlite3.DatabaseError as exc:
        code = getattr(exc, "sqlite_errorcode", 0) or 0
        if not isinstance(exc, CorruptDatabase) and (code & 255) not in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
            raise
        if not path.is_file():
            raise
        archive = path.parent / "recovery" / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
        archive.mkdir(parents=True, exist_ok=False)
        moved = []
        try:
            for p in (path, Path(str(path)+"-wal"), Path(str(path)+"-shm")):
                if p.exists():
                    dst = archive / p.name
                    p.rename(dst)
                    moved.append((p, dst))
        except OSError:
            for p, dst in reversed(moved):
                dst.rename(p)
            raise
        on_recovery(f"Banco original preservado em {archive}: {exc}")
        return Store(path)
