# -*- mode: python ; coding: utf-8 -*-
# Executavel da interface (pywebview). onedir, sem console. Construir: pyinstaller NotebookAIGui.spec
# Verificar o pacote:  dist\NotebookAI\NotebookAI.exe --selftest   (imprime JSON e sai com 0 se tudo estiver certo)
# Observacao: upx desligado de proposito (UPX em DLLs do WebView/pythonnet aumenta falso positivo de antivirus e pode corromper).
import sys
from PyInstaller.utils.hooks import collect_submodules

hidden = collect_submodules("webview")
if sys.platform == "win32":
    hidden += ["webview.platforms.edgechromium", "webview.platforms.winforms", "clr_loader", "pythonnet"]

a = Analysis(
    ['NotebookAI.py'],
    pathex=['.'],
    binaries=[],
    datas=[('gui/web', 'gui/web'), ('assets/NotebookAI.ico', 'assets')],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy', 'PIL', 'selenium', 'pytest'],
    noarchive=False,
    optimize=0,
)
a.datas = [d for d in a.datas if not d[0].replace('\\', '/').endswith('gui/web/input.css')]     # fonte do Tailwind nao precisa ir
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='NotebookAI',
    icon='assets/NotebookAI.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='NotebookAI',
)
