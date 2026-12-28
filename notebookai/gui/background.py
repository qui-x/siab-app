"""Inicia os coletores instalados como processos independentes da janela."""
import subprocess
import sys
from pathlib import Path


def _running(name: str, expected: Path, root: Path | None = None) -> bool:
    import psutil
    for proc in psutil.process_iter(["name", "exe", "cmdline"]):
        try:
            if (proc.info["name"] or "").lower() == name.lower():
                executable = proc.info["exe"]
                if executable and Path(executable).resolve() != expected.resolve():
                    continue
                cmd = proc.info.get("cmdline") or []
                if root is not None and "--root" in cmd:
                    i = cmd.index("--root")
                    if len(cmd) > i+1 and Path(cmd[i+1]).resolve() != root.resolve():
                        continue
                return True
        except (psutil.Error, OSError):
            continue
    return False


def ensure_installed(root: Path) -> dict:
    """A GUI apenas inicia; fechar a janela nunca encerra Agent ou LHM."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return {"installed": False}
    base = Path(sys.executable).resolve().parent.parent
    agent = base / "NotebookAIAgent.exe"
    lhm = base / "LibreHardwareMonitor" / "LibreHardwareMonitor.exe"
    if not agent.is_file():
        return {"installed": False}
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    result = {"installed": True, "agent": False, "lhm": False}
    for exe, name, args in ((lhm, "LibreHardwareMonitor.exe", []),
                            (agent, "NotebookAIAgent.exe", ["--monitor", "--minutes", "0", "--root", str(root)])):
        if not exe.is_file():
            continue
        if _running(name, exe, root if exe == agent else None):
            result["lhm" if exe == lhm else "agent"] = True
            continue
        try:
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = subprocess.SW_HIDE
            subprocess.Popen([str(exe), *args], cwd=str(base), creationflags=flags,
                             startupinfo=startup, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
            result["lhm" if exe == lhm else "agent"] = True
        except OSError as e:
            result["lhm" if exe == lhm else "agent"] = str(e)
    return result
