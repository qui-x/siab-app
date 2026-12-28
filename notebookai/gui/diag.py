"""Checklist de saude do NotebookAI. Cada item traz a EVIDENCIA que o originou e o que fazer; nada e deduzido sem prova.
Status: ok | warn | fail | na (nao aplicavel/nao verificavel neste sistema)."""
import shutil
import json
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import psutil

IS_WIN = sys.platform.startswith("win")


def item(i, title, status, evidence, hint=""):
    return {"id": i, "title": title, "status": status, "evidence": evidence, "hint": hint}


def _lhm_process():
    for p in psutil.process_iter(["name", "pid"]):
        try:
            if (p.info["name"] or "").lower().startswith("librehardwaremonitor"):
                return p.info["pid"]
        except psutil.Error:
            continue
    return None


def _service_state(name: str):
    if not IS_WIN:
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\{name}"):
            pass
    except OSError:
        return "ausente"
    try:
        return "rodando" if psutil.win_service_get(name).status() == "running" else "parado"
    except Exception:  # noqa: BLE001
        return "instalado"


def _listen_hosts(port: int):
    try:
        return sorted({c.laddr.ip for c in psutil.net_connections(kind="tcp") if c.status == psutil.CONN_LISTEN and c.laddr.port == port})
    except (psutil.Error, OSError):
        return None


def _http_prefixes(port: int):
    """Consulta os prefixos ativos do HTTP.sys; netstat mostra 0.0.0.0 mesmo com prefixo local."""
    if not IS_WIN:
        return None
    try:
        p = subprocess.run(["netsh", "http", "show", "servicestate"], capture_output=True,
                           text=True, timeout=8, creationflags=0x08000000, errors="replace")
        if p.returncode:
            return None
        return sorted(set(re.findall(rf"https?://[^\s/]+:{port}/", p.stdout, re.IGNORECASE)))
    except (OSError, subprocess.SubprocessError):
        return None


def _lhm_firewall_block(port: int):
    if not IS_WIN or port != 8085:
        return False
    try:
        p = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                            "$r = Get-NetFirewallRule -Name 'NotebookAI-LHM-Block-Remote-8085' -ErrorAction SilentlyContinue; "
                            "if ($r -and $r.Enabled -eq 'True' -and $r.Direction -eq 'Inbound' -and $r.Action -eq 'Block' "
                            "-and @(Get-NetFirewallPortFilter -AssociatedNetFirewallRule $r | "
                            "Where-Object { $_.Protocol -eq 'TCP' -and $_.LocalPort -eq '8085' }).Count -gt 0) "
                            "{ Write-Output 'BLOCKED' }"],
                           capture_output=True, text=True, timeout=8, creationflags=0x08000000)
        return p.returncode == 0 and p.stdout.strip() == "BLOCKED"
    except (OSError, subprocess.SubprocessError):
        return False


def _msi_startup():
    if not IS_WIN:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run") as key:
            return "Start-Background.vbs" in winreg.QueryValueEx(key, "NotebookAI")[0]
    except OSError:
        return False


def run(root: Path, lhm_url: str, agent: dict, tasks: dict, db_health: dict, live_keys: set, lhm_result=None) -> list[dict]:
    out = []
    pid = _lhm_process()
    out.append(item("lhm_proc", "LibreHardwareMonitor em execução", "ok" if pid else ("fail" if IS_WIN else "na"),
                    f"processo encontrado (PID {pid})" if pid else "nenhum processo LibreHardwareMonitor encontrado",
                    "" if pid else "Abra o LibreHardwareMonitor (como administrador) ou ative a tarefa NotebookAI-LibreHardwareMonitor."))
    # servidor web
    http_ok, http_msg = False, ""
    try:
        from agent.collectors import lhm_poller, lhm_tree
        tree = lhm_tree.parse_tree(lhm_poller.http_fetch(lhm_url, 3.0))
        http_ok, http_msg = True, f"{lhm_url} respondeu com {len(tree.sensors)} sensores"
    except Exception as e:  # noqa: BLE001
        http_msg = f"{lhm_url}: {getattr(e, 'kind', type(e).__name__)}: {e}"
    out.append(item("lhm_http", "Servidor web do LHM respondendo", "ok" if http_ok else "fail", http_msg,
                    "" if http_ok else "No LHM: Options > Remote Web Server > Run (porta 8085)."))
    has_t = "cpu.package_temp_c" in live_keys
    out.append(item("cpu_temp", "Temperatura da CPU chegando",
                    "ok" if has_t else ("warn" if http_ok else "na"),
                    "cpu.package_temp_c presente nas leituras" if has_t else ("o LHM responde, mas sem temperatura de CPU" if http_ok else "sem leitura do LHM para avaliar"),
                    "" if has_t or not http_ok else "O LHM precisa rodar como administrador e o driver PawnIO precisa estar instalado."))
    sv = _service_state("PawnIO")
    if sv is None:
        out.append(item("pawnio", "Driver PawnIO (leitura da CPU)", "na", "verificável apenas no Windows"))
    elif sv in ("rodando", "instalado"):
        out.append(item("pawnio", "Driver PawnIO (leitura da CPU)", "ok", f"serviço PawnIO {sv}"))
    elif has_t:
        out.append(item("pawnio", "Driver PawnIO (leitura da CPU)", "na", f"serviço PawnIO {sv}, mas a temperatura da CPU está chegando (outro mecanismo de leitura em uso)"))
    else:
        out.append(item("pawnio", "Driver PawnIO (leitura da CPU)", "warn", f"serviço PawnIO {sv} e a temperatura da CPU não chega",
                        "Segundo a documentação do LHM 0.9.x, a leitura da CPU depende do driver PawnIO; o instalador do NotebookAI não o inclui. Instale-o (pawnio.eu) e reinicie o LHM."))
    run_ = agent.get("running")
    out.append(item("agent", "Agent em execução (gravação)", "ok" if run_ else "fail",
                    f"processo encontrado (PID {agent['pid']}, CPU {agent['cpu_pct']:.1f}%, {agent['rss_mb']:.0f} MB)" if run_ else "nenhum processo do Agent encontrado",
                    "" if run_ else "Inicie o Agent (tarefa NotebookAI-Agent ou Start-Agent-Hidden.vbs). Sem ele nada é gravado."))
    try:
        status = json.loads((root / "agent-status.json").read_text(encoding="utf-8"))
        age = max(0, time.time() - float(status["heartbeat"]))
        fresh = age < 180 and bool(run_)
        out.append(item("agent_heartbeat", "Atividade real do Agent", "ok" if fresh else "fail",
                        f"Heartbeat ha {age:.0f}s | fila local: {status.get('pending', 0)}",
                        "" if fresh else "O supervisor reinicia o Agent quando a atividade para."))
        for field, title in (("db_ok", "Gravacao SQLite"), ("txt_ok", "Exportacao TXT")):
            good = bool(status.get(field))
            out.append(item(field, title, "ok" if good else "warn",
                            f"Fila TXT: {status.get('txt_backlog', 0)} | {status.get('last_error') or 'sem erro'}",
                            "" if good else "Falha registrada. Os dados pendentes serao reenviados automaticamente."))
    except (OSError, ValueError, KeyError, TypeError):
        out.append(item("agent_heartbeat", "Atividade real do Agent", "warn" if run_ else "na",
                        "Heartbeat indisponivel; confirme a versao 0.3.3 do Agent."))
    from agent.legacy_import import sources, imported_sources
    old = sources(root)
    if old:
        complete = set(old) <= imported_sources(root)
        out.append(item("legacy_data", "Histórico de pasta antiga", "ok" if complete else "warn",
                        "; ".join(str(p) for p in old.values()),
                        "Originais preservados. Veja o resultado em Recuperar histórico." if complete else
                        "Use Recuperar histórico nas Configurações para revisar e importar."))
    msi_startup = _msi_startup()
    if msi_startup:
        out.append(item("startup", "Início automático", "ok", "NotebookAI registrado no início do Windows pelo instalador"))
    for name, v in tasks.items():
        if msi_startup and v is False:
            continue
        out.append(item("task_" + name, f"Tarefa agendada {name}", {True: "ok", False: "warn"}.get(v, "na"),
                        {True: "instalada", False: "não instalada"}.get(v, "verificável apenas no Windows"),
                        "" if v is not False else "Rode Ativar-Inicio-Automatico.cmd (como administrador) para iniciar com o Windows."))
    st = db_health.get("state")
    out.append(item("db", "Banco SQLite legível", "ok" if st == "ok" else ("warn" if st == "missing" else "fail"), db_health.get("message") or "legível, esquema compatível",
                    "" if st == "ok" else "Confirme que o Agent gravou ao menos uma vez e que esta janela usa a mesma pasta de dados."))
    lw = db_health.get("last_write")
    if st == "ok" and lw:
        age = time.time() - lw
        st2 = "ok" if age < 600 else "na"
        out.append(item("db_fresh", "Última gravação concluída no banco", st2,
                        f"última alteração do arquivo há {age / 60:.0f} min; intervalos ainda abertos ficam na memória até mudar o estado",
                        "" if st2 == "ok" else "O horário do arquivo não prova falha: confira o histórico após uma mudança de aplicativo ou desligamento."))
    port = urllib.parse.urlsplit(lhm_url).port or 8085
    hosts = _listen_hosts(port)
    if hosts is None:
        out.append(item("exposure", f"Exposição da porta {port}", "na", "não foi possível listar as conexões deste sistema"))
    elif not hosts:
        out.append(item("exposure", f"Exposição da porta {port}", "na", f"nada escutando na porta {port} agora"))
    else:
        prefixes = _http_prefixes(port)
        broad = any(re.search(r"https?://(?:\+|\*|0\.0\.0\.0):", u) for u in (prefixes or []))
        local_only = bool(prefixes) and not broad and all(
            re.search(r"https?://(?:127\.0\.0\.1|localhost|\[::1\]):", u, re.I) for u in prefixes)
        wide = any(h in ("0.0.0.0", "::") for h in hosts)
        blocked = _lhm_firewall_block(port) if wide or broad else False
        status = "ok" if blocked or local_only or not wide else "warn"
        detail = (f"prefixo HTTP ativo: {', '.join(prefixes)}" if prefixes else
                  f"escutando em {', '.join(hosts)}; prefixo HTTP não confirmado")
        if blocked:
            detail += "; regra de entrada NotebookAI bloqueia acesso pela rede"
        out.append(item("exposure", f"Exposição da porta {port}", status, detail,
                        "Instale a versão atual do NotebookAI e confirme a regra de bloqueio da porta 8085 no Firewall do Windows." if status == "warn" else ""))
    try:
        free = shutil.disk_usage(root if Path(root).exists() else Path(root).anchor or "/").free / 2**30
        out.append(item("disk", "Espaço livre na pasta de dados", "ok" if free > 1 else "warn", f"{free:.1f} GB livres", "" if free > 1 else "Libere espaço: o banco cresce com o uso."))
    except OSError:
        out.append(item("disk", "Espaço livre na pasta de dados", "na", "não foi possível medir"))
    return out


def summarize(items: list[dict]) -> dict:
    c = {k: sum(i["status"] == k for i in items) for k in ("ok", "warn", "fail", "na")}
    c["level"] = "fail" if c["fail"] else ("warn" if c["warn"] else "ok")
    return c


def run_agent_diagnostic(timeout: float = 90.0) -> dict:
    """Roda o `--diagnostic` do Agent com pasta TEMPORARIA (nao toca no banco real) e devolve o relatorio."""
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="nai_gui_diag_"))
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).parent.parent / "NotebookAIAgent.exe"
        cmd = [str(exe)]
    else:
        cmd = [sys.executable, str(Path(__file__).resolve().parents[1] / "NotebookAIAgent.py")]
    try:
        p = subprocess.run(cmd + ["--diagnostic", "--root", str(tmp)], capture_output=True, text=True, timeout=timeout,
                           creationflags=0x08000000 if IS_WIN else 0, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return {"ok": False, "error": "NotebookAIAgent não encontrado ao lado desta janela"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"o diagnóstico excedeu {timeout:.0f} s"}
    rep = sorted((tmp / "Exports").glob("diagnostic_*.txt"))
    text = rep[-1].read_text(encoding="utf-8") if rep else (p.stdout + p.stderr)
    return {"ok": p.returncode == 0, "exit": p.returncode, "text": text, "file": str(rep[-1]) if rep else None}
