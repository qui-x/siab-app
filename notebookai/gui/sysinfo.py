"""Informacoes do sistema para a GUI. Windows: registro e psutil; fora do Windows devolve N/D (nunca inventa)."""
import os
import platform
import sys
import threading
import time

import psutil

IS_WIN = sys.platform.startswith("win")
_EDITIONS = {"Professional": "Pro", "Core": "Home", "CoreSingleLanguage": "Home", "Enterprise": "Enterprise",
             "Education": "Education", "ProfessionalWorkstation": "Pro for Workstations"}


def _reg(path: str, name: str, hive="HKLM"):
    if not IS_WIN:
        return None
    try:
        import winreg
        h = winreg.HKEY_LOCAL_MACHINE if hive == "HKLM" else winreg.HKEY_CURRENT_USER
        with winreg.OpenKey(h, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def os_info() -> dict:
    if IS_WIN:
        cv = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
        build = str(_reg(cv, "CurrentBuildNumber") or "")
        ubr = _reg(cv, "UBR")
        ed = _EDITIONS.get(str(_reg(cv, "EditionID") or ""), str(_reg(cv, "EditionID") or ""))
        major = "11" if build.isdigit() and int(build) >= 22000 else "10"       # ProductName ainda diz "10" no Windows 11
        return {"name": f"Windows {major} {ed}".strip(), "build": f"{build}.{ubr}" if ubr is not None else build,
                "display": _reg(cv, "DisplayVersion")}
    return {"name": f"{platform.system()} {platform.release()}", "build": platform.version()[:40], "display": None}


def model() -> dict:
    bios = r"HARDWARE\DESCRIPTION\System\BIOS"
    mk, md = _reg(bios, "SystemManufacturer"), _reg(bios, "SystemProductName")
    if mk or md:
        return {"manufacturer": mk, "model": md, "text": " ".join(x for x in (mk, md) if x)}
    return {"manufacturer": None, "model": None, "text": "N/D"}


def boot_time() -> float:
    return psutil.boot_time()


class AgentProbe:
    """Localiza o processo do Agent (NotebookAIAgent.exe ou NotebookAIAgent.py) e mede o consumo dele."""

    def __init__(self):
        self._p: psutil.Process | None = None

    def _find(self):
        for p in psutil.process_iter(["pid", "name", "cmdline", "create_time"]):
            try:
                name = (p.info["name"] or "").lower()
                cmd = " ".join(p.info["cmdline"] or []).lower()
                if name == "notebookaiagent.exe" or ("notebookaiagent.py" in cmd and "--monitor" in cmd):
                    if "--monitor" in cmd or name == "notebookaiagent.exe":
                        return psutil.Process(p.info["pid"])
            except (psutil.Error, OSError):
                continue
        return None

    def read(self) -> dict:
        try:
            if self._p is None or not self._p.is_running():
                self._p = self._find()
                if self._p:
                    self._p.cpu_percent(None)
            if self._p is None:
                return {"running": False}
            with self._p.oneshot():
                return {"running": True, "pid": self._p.pid, "since": self._p.create_time(),
                        "cpu_pct": self._p.cpu_percent(None) / (psutil.cpu_count() or 1),
                        "rss_mb": self._p.memory_info().rss / 1048576}
        except (psutil.Error, OSError):
            self._p = None
            return {"running": False}


class StaticInfo:
    """CPU/GPU/RAM/SSD via CIM (PowerShell, ~1-3 s): em segundo plano, uma vez."""

    def __init__(self):
        self.data: dict | None = None
        self.error: str | None = None
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            from agent.collectors import static_info
            self.data = static_info.get()
        except Exception as e:  # noqa: BLE001
            self.error = f"{type(e).__name__}: {e}"

    def cpu_name(self) -> str | None:
        try:
            return self.data["cpu"][0]["Name"].strip() if self.data and self.data.get("cpu") else None
        except (KeyError, IndexError, AttributeError):
            return None
