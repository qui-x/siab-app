"""NotebookAI GUI: janela pywebview (WebView2 no Windows 11) sem moldura, com barra de titulo propria.
    python -m gui.main [--root PASTA] [--debug]
O Agent continua sendo o unico que grava; esta janela le o SQLite e coleta ao vivo em modo somente leitura."""
import argparse
import os
import sys
from pathlib import Path


def default_root() -> Path:
    """Mesma pasta de dados que o Agent usa quando iniciado a partir da pasta do programa (NotebookAI_runtime)."""
    env = os.environ.get("NOTEBOOKAI_ROOT")
    if env:
        return Path(env)
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("APPDATA", str(Path.home()))) / "NotebookAI" / "NotebookAI_runtime"
    base = Path(__file__).resolve().parents[1]
    return base / "NotebookAI_runtime"


def web_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "gui" / "web"
    return Path(__file__).resolve().parent / "web"


WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"


def webview2_version() -> str | None:
    """Versao do runtime do WebView2 (Windows). None = nao encontrado. Fora do Windows: 'n/a'."""
    if not sys.platform.startswith("win"):
        return "n/a"
    import winreg
    guid = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for hive, path in ((winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
                       (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
                       (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{guid}")):
        try:
            with winreg.OpenKey(hive, path) as k:
                v = winreg.QueryValueEx(k, "pv")[0]
                if v and v != "0.0.0.0":
                    return str(v)
        except OSError:
            continue
    return None


def _message(title: str, text: str) -> None:
    """Caixa de mensagem nativa (a janela web pode nao existir ainda)."""
    try:
        if sys.platform.startswith("win"):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
        else:
            print(f"{title}: {text}", file=sys.stderr)
    except Exception:  # noqa: BLE001
        pass


def selftest(root: Path) -> int:
    """Verificacao do pacote para o instalador/suporte: nao abre janela."""
    import json
    res = {"frozen": bool(getattr(sys, "frozen", False)), "web_dir": str(web_dir()), "root": str(root)}
    res["web_files"] = {f: (web_dir() / f).is_file() for f in ("index.html", "app.css", "responsive.css", "logo.png", "core.js", "painel.js", "historico.js", "apps.js", "eventos.js", "config.js", "main.js")}
    try:
        from gui.bridge import Api
        res["api_methods"] = len([m for m in dir(Api) if not m.startswith("_")])
        res["db_health"] = Api(root).settings()["db_health"]
    except Exception as e:  # noqa: BLE001
        res["bridge_error"] = f"{type(e).__name__}: {e}"
    try:
        import webview
        res["pywebview"] = getattr(webview, "__version__", "importado")
    except Exception as e:  # noqa: BLE001
        res["pywebview_error"] = f"{type(e).__name__}: {e}"
    res["webview2"] = webview2_version()
    if sys.platform == "win32":
        from gui.diag import _lhm_firewall_block
        res["firewall_block_8085"] = _lhm_firewall_block(8085)
    txt = json.dumps(res, indent=2, ensure_ascii=False)
    try:                                         # o .exe da GUI nao tem console: o resultado tambem vai para um arquivo
        from gui.paths import user_dir
        (user_dir() / "selftest.json").write_text(txt, encoding="utf-8")
    except OSError:
        pass
    print(txt)
    ok = all(res["web_files"].values()) and "bridge_error" not in res and "pywebview_error" not in res and res["webview2"] is not None
    return 0 if ok else 2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="NotebookAI")
    ap.add_argument("--root", default=None, help="pasta Data/Logs/Exports do Agent")
    ap.add_argument("--debug", action="store_true", help="abre as ferramentas do desenvolvedor do WebView")
    ap.add_argument("--selftest", action="store_true", help="verifica o pacote (arquivos web, ponte, banco) e sai, sem abrir janela")
    ap.add_argument("--background-start", action="store_true", help="inicia coletores instalados e sai, sem abrir janela")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest(Path(args.root) if args.root else default_root())
    from gui.background import ensure_installed
    root = Path(args.root) if args.root else default_root()
    if args.background_start:
        result = ensure_installed(root)
        return 0 if result.get("agent") else 2
    from gui import guilog
    from gui.paths import user_dir
    from gui.singleton import SingleInstance
    guilog.setup()
    inst = SingleInstance(user_dir() / "gui.lock")
    if not inst.acquire():
        _message("NotebookAI", "O NotebookAI já está aberto.")
        return 3
    if webview2_version() is None:
        guilog.log.error("WebView2 nao encontrado")
        _message("NotebookAI", "O componente Microsoft Edge WebView2 Runtime não foi encontrado.\n\n"
                 f"Instale-o em:\n{WEBVIEW2_URL}\n\ne abra o NotebookAI novamente.")
        return 4
    try:
        import webview
        from gui.bridge import Api
        startup = ensure_installed(root)
        guilog.log.info("Coletores independentes da janela: %s", startup)
        api = Api(root)
        window = webview.create_window(
            "NotebookAI", url=str(web_dir() / "index.html"), js_api=api, width=1440, height=900, min_size=(720, 560),
            resizable=True, frameless=False, background_color="#050f17", text_select=False)
        api._attach(window)
        window.events.closed += api._shutdown
        guilog.log.info("GUI iniciada | dados em %s | WebView2 %s", root, webview2_version())
        icon = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "assets" / "NotebookAI.ico"
        webview.start(api._start, debug=args.debug, icon=str(icon) if icon.is_file() else None)
        return 0
    except Exception:  # noqa: BLE001
        import traceback
        guilog.log.error("falha fatal:\n%s", traceback.format_exc())
        _message("NotebookAI", "Erro ao iniciar a interface. Detalhes em %APPDATA%\\NotebookAI\\gui.log")
        return 1
    finally:
        inst.release()


if __name__ == "__main__":
    sys.exit(main())
