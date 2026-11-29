"""Log da propria GUI (erros do Python e do JavaScript) em %APPDATA%\\NotebookAI\\gui.log, com rotacao."""
import logging
import logging.handlers

from gui.paths import user_dir

log = logging.getLogger("notebookai.gui")


def setup():
    if log.handlers:
        return
    log.setLevel(logging.INFO)
    h = logging.handlers.RotatingFileHandler(user_dir() / "gui.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
