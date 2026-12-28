"""One runtime directory for every launcher, independent of working directory."""
import os
import sys
from pathlib import Path


def default_root() -> Path:
    override = os.environ.get("NOTEBOOKAI_ROOT")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        return (Path(os.environ.get("APPDATA") or Path.home()) / "NotebookAI" / "NotebookAI_runtime").resolve()
    return Path(__file__).resolve().parents[1] / "NotebookAI_runtime"


def legacy_roots() -> list[Path]:
    """Report legacy locations; never silently merge, move or erase their data."""
    if sys.platform != "win32":
        return []
    return [Path(p) / "NotebookAI" / "NotebookAI_runtime" for p in
            dict.fromkeys(os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(k))]
