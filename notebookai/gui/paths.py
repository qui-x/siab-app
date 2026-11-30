"""Politica de pastas da GUI: NUNCA escreve na pasta do programa (Program Files). Exportacoes vao para Documentos,
preferencias e log da GUI para %APPDATA% (ou ~/.config fora do Windows)."""
import json
import os
import sys
from pathlib import Path


def user_dir() -> Path:
    base = os.environ.get("APPDATA") if sys.platform.startswith("win") else None
    d = Path(base) / "NotebookAI" if base else Path.home() / ".config" / "notebookai"
    d.mkdir(parents=True, exist_ok=True)
    return d


def exports_dir(root: Path) -> Path:
    """Documentos\\NotebookAI (gravavel por usuario comum); se nao der, a pasta Exports ao lado dos dados."""
    for cand in (Path.home() / "Documents" / "NotebookAI", Path(root) / "Exports"):
        try:
            cand.mkdir(parents=True, exist_ok=True)
            probe = cand / ".w"
            probe.write_text("x")
            probe.unlink()
            return cand
        except OSError:
            continue
    return Path(os.environ.get("TEMP", "/tmp"))


DEFAULT_PREFS = {"chart_hours": 6, "history_hours": 24, "events_hours": 168, "events_seen_ts": 0.0, "start_page": "painel", "app_icons": True}


def load_prefs() -> dict:
    try:
        d = json.loads((user_dir() / "gui.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return {**DEFAULT_PREFS, **{k: v for k, v in d.items() if k in DEFAULT_PREFS}}


def save_prefs(d: dict) -> dict:
    cur = load_prefs()
    cur.update({k: v for k, v in d.items() if k in DEFAULT_PREFS})
    tmp = user_dir() / "gui.json.tmp"
    tmp.write_text(json.dumps(cur, indent=2), encoding="utf-8")
    tmp.replace(user_dir() / "gui.json")
    return cur
