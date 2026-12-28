"""Durable ingest, independent SQLite/TXT export and observable recovery."""
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

from agent.events import EventDetector
from agent.intervals import IntervalEngine, Sample
from agent.store import open_recoverable
from agent.txtlog import DailyLog
from common.config import Config


class Recorder:
    def __init__(self, root: Path, cfg: Config | None = None, on_interval=None, on_event=None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.cfg = cfg or Config()
        self.store = None
        self.log = DailyLog(self.root / "Logs")
        self.spool = self.root / "Pending"
        self.engine = IntervalEngine(self.cfg)
        self.det = EventDetector(self.cfg)
        self._last_flush = time.time()
        self._last_status = -1e20
        self._needs_retry = True
        self._last_import_check = -1e20
        self._last_error_at = {}
        self._last_error = ""
        self._memory = {}
        self._app_paths = {}
        self._db_ok = self._txt_ok = False
        self._last_db_commit = self._last_txt_write = None
        self._backlog = 0
        self._last_sample = None
        self.on_interval = on_interval
        self.on_event = on_event
        self._ensure_store()
        self._flush()
        self._status(time.time(), force=True)

    def error(self, stage, exc):
        now = time.time()
        self._last_error = f"{stage}: {type(exc).__name__}: {exc}"
        # Rate-limit repeated failures but retain diagnostic evidence across restarts.
        if now - self._last_error_at.get(self._last_error, -1e20) < 60:
            return
        self._last_error_at[self._last_error] = now
        try:
            p = self.root / "agent-errors.log"
            if p.exists() and p.stat().st_size > 2_000_000:
                p.replace(self.root / "agent-errors.previous.log")
            with p.open("a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + self._last_error + "\n")
        except OSError:
            pass

    def _ensure_store(self):
        if self.store is None:
            try:
                self.store = open_recoverable(self.root / "Data" / "notebookai.db",
                    lambda msg: self.error("recovery", RuntimeError(msg)))
                self.store.queue_legacy_missing_days(self.log)
            except (OSError, sqlite3.Error) as exc:
                self.error("sqlite_open", exc)
                if self.store is not None:
                    self.store.db.close()
                    self.store = None
        return self.store is not None

    def register_app(self, name, exe_path):
        if name and exe_path:
            self._app_paths[name] = exe_path

    def _queue(self, record):
        key = f"{time.time_ns():020d}-{uuid.uuid4().hex}"
        self._memory[key] = record
        self._needs_retry = True
        self._spool_memory()

    def _spool_memory(self):
        if not self._memory:
            return
        try:
            self.spool.mkdir(parents=True, exist_ok=True)
            for key, record in list(self._memory.items()):
                p = self.spool / (key + ".json")
                tmp = p.with_suffix(".tmp")
                with tmp.open("w", encoding="utf-8") as f:
                    json.dump(record, f, ensure_ascii=True)
                    f.flush()
                    os.fsync(f.fileno())
                tmp.replace(p)
                del self._memory[key]
        except (OSError, ValueError, TypeError) as exc:
            self.error("pending_spool", exc)

    def _persist(self, closed_list):
        for c in closed_list:
            iv = c["interval"]
            self._queue({"kind": "interval", "ts": iv["start"], "payload": c,
                         "app_path": self._app_paths.get(iv.get("fg_app")), "text": self.log.render_interval(c)})
            if self.on_interval:
                self.on_interval(c)

    def _emit(self, ts, e):
        ts = e.get("ts", ts)
        self._queue({"kind": "event", "ts": ts, "payload": e,
                     "text": self.log.render_event(ts, e["type"], e["severity"], e["detail"])})
        if self.on_event:
            self.on_event(ts, e)

    def _flush(self):
        self._needs_retry = True
        self._spool_memory()
        if not self._ensure_store():
            self._db_ok = False
            return
        store = self.store
        files = []
        try:
            files = sorted(self.spool.glob("*.json"))
            for p in files:
                try:
                    record = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    self.error("pending_read", exc)
                    continue
                store.ingest(p.stem, record)
            # If the spool path is unavailable, SQLite itself is the durable fallback.
            for key, record in self._memory.items():
                store.ingest(key, record)
            store.commit()
            self._memory.clear()
            self._db_ok = True
            self._last_db_commit = time.time()
            # Delete only records confirmed committed; any leftover file is idempotent.
            for p in files:
                if store.db.execute("SELECT 1 FROM ingested_records WHERE id=?", (p.stem,)).fetchone():
                    try:
                        p.unlink(missing_ok=True)
                    except OSError as exc:
                        self.error("pending_cleanup", exc)
            self._backlog = store.outbox_count()
        except (sqlite3.Error, OSError) as exc:
            self._db_ok = False
            self.error("sqlite_write", exc)
            try:
                store.rollback()
            except sqlite3.Error as rollback_error:
                self.error("sqlite_rollback", rollback_error)
                store.db.close()
                self.store = None
            code = getattr(exc, "sqlite_errorcode", 0) or 0
            if self.store is not None and (code & 255) in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_IOERR):
                self.store.db.close()
                self.store = None
            return
        # A blocked TXT date does not block SQLite or other writable dates.
        self._txt_ok = True
        try:
            for key, ts, body in store.outbox():
                try:
                    self.log.append_once(key, ts, body)
                except OSError as exc:
                    self._txt_ok = False
                    self.error("txt_export", exc)
                    continue
                self._last_txt_write = time.time()
                store.mark_exported(key)
                store.commit()
            self._backlog = store.outbox_count()
            self._txt_ok = self._txt_ok and self._backlog == 0
            self._needs_retry = bool(self._memory or self._backlog or any(self.spool.glob("*.json")))
        except (OSError, sqlite3.Error) as exc:
            self._txt_ok = False
            self.error("txt_export", exc)
            try:
                store.rollback()
            except sqlite3.Error as rollback_error:
                self.error("sqlite_rollback", rollback_error)

    def _status(self, ts, force=False):
        now = time.monotonic()
        if not force and now - self._last_status < 30:
            return
        self._last_status = now
        try:
            data = {"pid": os.getpid(), "root": str(self.root), "heartbeat": time.time(),
                    "last_sample": self._last_sample, "db_ok": self._db_ok, "txt_ok": self._txt_ok,
                    "last_db_commit": self._last_db_commit, "last_txt_write": self._last_txt_write,
                    "pending": len(self._memory) + sum(1 for _ in self.spool.glob("*.json")),
                    "txt_backlog": self._backlog, "last_error": self._last_error}
            tmp = self.root / "agent-status.tmp"
            tmp.write_text(json.dumps(data, ensure_ascii=True), encoding="utf-8")
            tmp.replace(self.root / "agent-status.json")
        except OSError as exc:
            self.error("heartbeat", exc)

    def _check_imports(self):
        now = time.monotonic()
        if now-self._last_import_check < 3 or not self.store or not self._db_ok:
            return
        self._last_import_check = now
        try:
            from agent.legacy_import import process_next
            def flush():
                self._needs_retry = True
                self._flush()
            job = process_next(self.root, self.store, lambda: self._status(time.time()), flush)
            if job:
                self._status(time.time(), force=True)
                if job.get("state") == "error":
                    self.error("legacy_import", RuntimeError(job.get("error")))
        except Exception as exc:
            self.error("legacy_import", exc)

    def feed(self, s: Sample, extra_events=None):
        self._last_sample = s.ts
        events = self.det.check(s) + list(extra_events or [])
        critical = [e for e in events if e["severity"] == "critico"]
        closed = (self.engine.force_close(s, "evento:" + critical[0]["type"])
                  if critical else self.engine.feed(s))
        self._persist(closed)
        for e in events:
            self._emit(s.ts, e)
        if closed or events or (self._needs_retry and not 0 <= s.ts - self._last_flush < self.cfg.flush_secs):
            self._flush()
            self._last_flush = s.ts
        self._check_imports()
        self._status(s.ts)

    def shutdown(self, ts, reason):
        try:
            self._persist(self.engine.close_current(ts, reason))
            self._emit(ts, {"type": "encerramento", "severity": "info", "detail": {"motivo": reason}})
            self._flush()
            self._status(ts, force=True)
        finally:
            if self.store:
                try:
                    self.store.checkpoint_and_close()
                except (OSError, sqlite3.Error) as exc:
                    self.error("sqlite_close", exc)
                self.store = None
