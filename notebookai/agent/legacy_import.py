"""Explicit, read-only legacy discovery; imports are performed by the sole Agent writer."""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import math
import os
import shutil
import sqlite3
import time
import uuid

from common import runtime
from agent.txtlog import DailyLog

TABLES = ("intervals", "events", "battery_snapshots", "app_sessions", "system_boots")


def _json_key(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                     separators=(",", ":")).encode("ascii")).hexdigest()


def _source_id(path):
    return _json_key(os.path.normcase(str(path.resolve())))[:24]


def sources(root):
    found = {}
    for p in runtime.legacy_roots():
        try:
            p = p.resolve()
            root = Path(root).resolve()
            if p == root or p in root.parents or root in p.parents or not p.is_dir():
                continue
            found[_source_id(p)] = p
        except OSError:
            continue
    return found


def _read_db(path):
    c = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)
    try:
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA query_only=ON")
        c.execute("PRAGMA trusted_schema=OFF")
        return c
    except BaseException:
        c.close()
        raise


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _schema_ok(db):
    if not {"meta", "intervals", "interval_stats", "sensors", "apps", "events"} <= _tables(db):
        return False
    v = db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    return bool(v and str(v[0]) == "1")


def _logs(source):
    d = source / "Logs"
    return sorted(p for p in d.glob("*.txt") if p.is_file() and not p.is_symlink())


def preview(root):
    result = []
    for key, path in sources(root).items():
        info = {"id": key, "path": str(path), "db_state": "missing", "counts": {},
                "first_ts": None, "last_ts": None, "txt_files": 0, "txt_bytes": 0}
        try:
            logs = _logs(path)
            info.update(txt_files=len(logs), txt_bytes=sum(p.stat().st_size for p in logs))
            dbpath = path / "Data" / "notebookai.db"
            if dbpath.is_file():
                with closing(_read_db(dbpath)) as db:
                    if not _schema_ok(db):
                        info["db_state"] = "incompatible"
                    elif db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        info["db_state"] = "damaged"
                    else:
                        info["db_state"] = "ok"
                        info["counts"] = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                                          for t in TABLES if t in _tables(db)}
                        info["first_ts"], info["last_ts"] = db.execute(
                            "SELECT min(start_ts),max(end_ts) FROM intervals").fetchone()
        except (OSError, sqlite3.Error) as exc:
            info["db_state"] = "unreadable"
            info["error"] = str(exc)
        result.append(info)
    return result


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=True, indent=2)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def status(root):
    root = Path(root)
    jobs = list((root / "ImportRequests").glob("*.json"))
    if jobs:
        p = max(jobs, key=lambda x: x.stat().st_mtime)
        return _read_json(root / "ImportStatus" / p.name) or {**_read_json(p), "state": "queued"}
    done = list((root / "ImportStatus").glob("*.json"))
    return _read_json(max(done, key=lambda x: x.stat().st_mtime)) if done else {}


def imported_sources(root):
    return {v["source_id"] for p in (Path(root)/"ImportStatus").glob("*.json")
            if (v := _read_json(p)).get("state") == "done" and v.get("source_id")
            and v.get("db_state") in ("ok", "missing") and not v.get("warnings")
            and not any(c.get("conflict") for c in v.get("counts", {}).values())}


def request(root, source_id):
    root = Path(root)
    if source_id not in sources(root):
        return {"ok": False, "error": "Pasta antiga não reconhecida."}
    if any((root / "ImportRequests").glob("*.json")):
        return {"ok": False, "error": "Já existe uma importação pendente ou em execução."}
    job = {"job_id": uuid.uuid4().hex, "source_id": source_id, "requested_at": time.time()}
    _write_json(root / "ImportRequests" / (job["job_id"]+".json"), job)
    return {"ok": True, **job, "state": "queued"}


def _backup(db, path, heartbeat):
    # SQLite's backup API includes committed WAL content and never copies a live DB byte by byte.
    if path.is_file():
        return
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    start = time.monotonic()
    try:
        with closing(sqlite3.connect(tmp)) as dest:
            def progress(*_):
                heartbeat()
                if time.monotonic()-start > 120:
                    raise TimeoutError("Tempo excedido ao criar cópia SQLite.")
            db.backup(dest, pages=256, progress=progress, sleep=0.05)
            if dest.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("Cópia SQLite inválida.")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        shutil.copy2(src, tmp)
        tmp.replace(dst)
    finally:
        tmp.unlink(missing_ok=True)


def _digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _details(value):
    try:
        d = json.loads(value or "{}")
        return d if isinstance(d, dict) else {"raw": d}
    except (TypeError, ValueError):
        return {"raw": value}


def _date(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def _queue_text(store, key, ts, body, seen, log_dir):
    day = _date(ts)
    if day not in seen:
        try:
            seen[day] = (log_dir / (day+".txt")).read_text(encoding="utf-8", errors="replace")
        except OSError:
            seen[day] = ""
    # Avoid repeating legacy entries already present in an unmarked 0.3.1 TXT.
    if body in seen[day]:
        return
    store.db.execute("INSERT OR IGNORE INTO txt_outbox VALUES(?,?,?)", (key, ts, body))


def _merge(store, source, log_dir, heartbeat):
    """One atomic transaction, preserving old foreign-key semantics and avoiding overlaps."""
    db = store.db
    count = {t: {"added": 0, "duplicate": 0, "conflict": 0} for t in TABLES}
    app_ids, app_names, sensor_ids, interval_ids = {}, {}, {}, {}
    seen_txt = {}
    dates = set()
    tables = _tables(source)
    try:
        db.execute("BEGIN IMMEDIATE")
        for r in source.execute("SELECT id,exe_path,exe_name,friendly_name FROM apps"):
            app_ids[r["id"]] = store.app_id(r["exe_path"], r["exe_name"], r["friendly_name"])
            app_names[r["id"]] = r["friendly_name"]
        for r in source.execute("SELECT id,key,label,unit,source,first_seen FROM sensors"):
            sensor_ids[r["id"]] = store.sensor_id(r["key"], r["label"], r["unit"], r["source"], r["first_seen"])
        for i, row in enumerate(source.execute(
                "SELECT id,start_ts,end_ts,state,fg_app_id,ac,close_reason FROM intervals ORDER BY start_ts,id")):
            if i % 100 == 0:
                heartbeat()
            oid, start, end, state, app, ac, reason = tuple(row)
            if not math.isfinite(start) or not math.isfinite(end) or end < start:
                count["intervals"]["conflict"] += 1
                continue
            date = _date(start)
            dates.add(date)
            aid = app_ids[app] if app is not None else None
            stats = [tuple(x) for x in source.execute(
                "SELECT s.id,s.key,t.min,t.max,t.avg,t.n FROM interval_stats t "
                "JOIN sensors s ON s.id=t.sensor_id WHERE t.interval_id=? ORDER BY s.key", (oid,))]
            values = [(sensor_ids[sid], lo, hi, avg, n) for sid, _, lo, hi, avg, n in stats]
            match = None
            for cid, st, ap, power, why in db.execute(
                    "SELECT id,state,fg_app_id,ac,close_reason FROM intervals WHERE start_ts=? AND end_ts=?", (start,end)):
                if (st,ap,power,why) == (state,aid,ac,reason):
                    current = list(db.execute("SELECT sensor_id,min,max,avg,n FROM interval_stats WHERE interval_id=? ORDER BY sensor_id",(cid,)))
                    if current == sorted(values):
                        match = cid
                        break
            if match is not None:
                interval_ids[oid] = match
                count["intervals"]["duplicate"] += 1
                continue
            # Distinct, overlapping intervals can inflate utilization/duration; keep in the source archive.
            if db.execute("SELECT 1 FROM intervals WHERE (start_ts<? AND end_ts>?) OR "
                          "(start_ts=? AND end_ts=?) LIMIT 1",(end,start,start,end)).fetchone():
                count["intervals"]["conflict"] += 1
                continue
            cur = db.execute("INSERT INTO intervals(start_ts,end_ts,state,fg_app_id,ac,close_reason) VALUES(?,?,?,?,?,?)",
                             (start,end,state,aid,ac,reason))
            cid = cur.lastrowid
            interval_ids[oid] = cid
            db.executemany("INSERT INTO interval_stats(interval_id,sensor_id,min,max,avg,n) VALUES(?,?,?,?,?,?)",
                           [(cid,*x) for x in values])
            c = {"interval": {"start":start,"end":end,"state":state,"fg_app":app_names.get(app),
                             "ac":None if ac is None else str(ac),"reason":reason},
                 "stats": {key:{"min":lo,"max":hi,"sum":(avg or 0)*(n or 0),"n":n}
                           for _,key,lo,hi,avg,n in stats if lo is not None and hi is not None}}
            body = DailyLog.render_interval(c)
            _queue_text(store, "import-i-"+_json_key([start,end,state,aid,ac,reason,values]), start,body,seen_txt,log_dir)
            count["intervals"]["added"] += 1
        for i, row in enumerate(source.execute("SELECT ts,type,severity,detail_json,interval_id FROM events ORDER BY ts,id")):
            if i % 100 == 0:
                heartbeat()
            ts, kind, severity, detail, old_i = tuple(row)
            if not math.isfinite(ts):
                count["events"]["conflict"] += 1
                continue
            dates.add(_date(ts))
            detail = _details(detail)
            if any(_details(r[0]) == detail for r in db.execute(
                    "SELECT detail_json FROM events WHERE ts=? AND type=? AND severity=?", (ts,kind,severity))):
                count["events"]["duplicate"] += 1
                continue
            store.save_event(ts, kind, severity, detail, interval_ids.get(old_i))
            _queue_text(store,"import-e-"+_json_key([ts,kind,severity,detail]),ts,
                        DailyLog.render_event(ts,kind,severity,detail),seen_txt,log_dir)
            count["events"]["added"] += 1
        # Exact NULL-safe identity for auxiliary tables. Data columns are fixed by schema v1.
        aux = {
            "battery_snapshots": "ts design_mwh full_mwh remaining_mwh voltage_mv rate_mw status ac cycles health_pct",
            "app_sessions": "app_id pid start_ts end_ts foreground_secs active_secs cpu_avg cpu_max gpu_avg gpu_max ram_avg_mb ram_max_mb temp_cpu_max power_avg_w fps_avg fps_1low fps_01low load_class",
            "system_boots": "boot_ts shutdown_ts shutdown_reason clean",
        }
        for table, spec in aux.items():
            if table not in tables:
                continue
            cols = spec.split()
            for i, row in enumerate(source.execute(f"SELECT {','.join(cols)} FROM {table}")):
                if i % 100 == 0:
                    heartbeat()
                vals = list(row)
                if table == "app_sessions" and vals[0] is not None:
                    vals[0] = app_ids[vals[0]]
                where = " AND ".join(col+" IS ?" for col in cols)
                if db.execute(f"SELECT 1 FROM {table} WHERE {where} LIMIT 1",vals).fetchone():
                    count[table]["duplicate"] += 1
                    continue
                db.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' for _ in cols)})", vals)
                count[table]["added"] += 1
        store.commit()
    except BaseException:
        store.rollback()
        raise
    return count, dates


def perform(root, source, job_id, store, heartbeat, flush):
    """Archive source and active DB, then merge with explicit conflict reporting."""
    root, source = Path(root), Path(source)
    archive = root / "LegacyImports" / job_id
    archive.mkdir(parents=True, exist_ok=True)
    warnings = []
    store.commit()
    _backup(store.db, archive/"current-before.db", heartbeat)
    original_logs = archive/"OriginalTXT"
    for p in _logs(source):
        heartbeat()
        target = original_logs/p.name
        if not target.is_file():
            _copy(p, target)
    source_db = source/"Data"/"notebookai.db"
    db_state = "missing"
    counts = {t:{"added":0,"duplicate":0,"conflict":0} for t in TABLES}
    structured_dates = set()
    if source_db.is_file() or (archive/"source.db").is_file():
        try:
            if not (archive/"source.db").is_file():
                with closing(_read_db(source_db)) as src:
                    _backup(src, archive/"source.db", heartbeat)
            db_state = "saved"
        except (sqlite3.DatabaseError, OSError, TimeoutError) as exc:
            db_state = "unreadable"
            warnings.append("Banco antigo não pôde ser lido: "+str(exc))
            for p in (source_db, Path(str(source_db)+"-wal"), Path(str(source_db)+"-shm")):
                if p.is_file():
                    target = archive/"RawDatabase"/p.name
                    if not target.exists():
                        _copy(p,target)
        if db_state == "saved":
            with closing(_read_db(archive/"source.db")) as src:
                db_state = "ok" if _schema_ok(src) else "incompatible"
                if db_state == "ok":
                    # A destination/merge failure is reported as a failed job, never as an unreadable old DB.
                    counts, structured_dates = _merge(store,src,root/"Logs",heartbeat)
                else:
                    warnings.append("Banco antigo tem esquema incompatível; foi preservado, sem mesclar.")
    flush()
    copied, duplicates, separate, failed_txt = 0,0,0,0
    # Keep raw text in the active data directory too, without overwriting or mixing a different day's log.
    for p in sorted(original_logs.glob("*.txt")):
        try:
            heartbeat()
            d = root/"Logs"
            d.mkdir(parents=True,exist_ok=True)
            target = d/p.name
            digest = _digest(p)
            if target.is_file() and _digest(target) == digest:
                duplicates += 1
                continue
            if target.exists() or p.stem in structured_dates:
                target = d/(p.stem+".legado-"+digest[:16]+".txt")
                if target.is_file() and _digest(target) == digest:
                    duplicates += 1
                    continue
                if target.exists():
                    raise OSError("Nome de arquivo legado já ocupado.")
                _copy(p,target)
                separate += 1
            else:
                _copy(p,target)
                copied += 1
        except OSError as exc:
            failed_txt += 1
            warnings.append(f"TXT {p.name} preservado somente na cópia: {exc}")
    return {"db_state":db_state,"counts":counts,"txt_copied":copied,"txt_duplicate":duplicates,
            "txt_separate":separate,"txt_archived_only":failed_txt, "archive":str(archive),
            "warnings":warnings,"txt_pending":store.outbox_count()}


def process_next(root, store, heartbeat, flush):
    root = Path(root)
    jobs = sorted((root/"ImportRequests").glob("*.json"))
    if not jobs:
        return None
    p = jobs[0]
    request_data = _read_json(p)
    sid = request_data.get("source_id")
    st = {"job_id":p.stem,"source_id":sid,"state":"running","started_at":time.time()}
    status_path = root/"ImportStatus"/p.name
    # A completed job whose request cleanup was interrupted must not be repeated.
    previous = _read_json(status_path)
    if previous.get("state") in ("done","error"):
        p.unlink(missing_ok=True)
        return previous
    _write_json(status_path, st)
    try:
        src = sources(root).get(sid)
        if src is None or request_data.get("job_id") != p.stem or not (len(p.stem)==32 and p.stem.isalnum()):
            raise ValueError("Solicitação ou pasta antiga inválida.")
        st.update(perform(root,src,p.stem,store,heartbeat,flush),state="done")
    except Exception as exc:
        st.update(state="error",error=f"{type(exc).__name__}: {exc}",archive=str(root/"LegacyImports"/p.stem))
    st["finished_at"] = time.time()
    _write_json(status_path,st)
    p.unlink(missing_ok=True)
    return st
