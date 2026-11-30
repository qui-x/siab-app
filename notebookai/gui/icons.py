"""Icone real do executavel (Windows): SHGetFileInfo -> HICON -> bitmap 32 bits -> PNG (zlib puro, sem Pillow).
Fora do Windows, ou em qualquer falha, devolve None e a GUI usa a letra em bloco colorido."""
import base64
import ctypes
import struct
import sys
import zlib
from collections import OrderedDict

IS_WIN = sys.platform.startswith("win")
_cache: "OrderedDict[str, str | None]" = OrderedDict()


def png_rgba(w: int, h: int, rgba: bytes) -> bytes:
    """PNG RGBA 8 bits sem entrelacamento."""
    raw = b"".join(b"\x00" + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))

    def chunk(t: bytes, d: bytes) -> bytes:
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def bgra_to_rgba(buf: bytes, mask_buf: bytes | None = None) -> bytes:
    """Converte BGRA (DIB) em RGBA. Se TODO o alfa for zero (icone antigo sem canal alfa), usa a mascara AND (1 = transparente)."""
    out = bytearray(len(buf))
    out[0::4], out[1::4], out[2::4], out[3::4] = buf[2::4], buf[1::4], buf[0::4], buf[3::4]
    if not any(out[3::4]):
        if mask_buf is not None:
            out[3::4] = bytes(0 if m else 255 for m in mask_buf[0::4])
        else:
            out[3::4] = b"\xff" * (len(buf) // 4)
    return bytes(out)


def _extract(path: str, size: int = 32) -> bytes | None:
    from ctypes import wintypes
    shell32, user32, gdi32 = ctypes.windll.shell32, ctypes.windll.user32, ctypes.windll.gdi32

    class SHFILEINFOW(ctypes.Structure):
        _fields_ = [("hIcon", wintypes.HANDLE), ("iIcon", ctypes.c_int), ("dwAttributes", wintypes.DWORD),
                    ("szDisplayName", ctypes.c_wchar * 260), ("szTypeName", ctypes.c_wchar * 80)]

    class ICONINFO(ctypes.Structure):
        _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                    ("hbmMask", wintypes.HANDLE), ("hbmColor", wintypes.HANDLE)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    class BITMAP(ctypes.Structure):
        _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long), ("bmHeight", ctypes.c_long),
                    ("bmWidthBytes", ctypes.c_long), ("bmPlanes", wintypes.WORD),
                    ("bmBitsPixel", wintypes.WORD), ("bmBits", ctypes.c_void_p)]

    shell32.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(SHFILEINFOW), wintypes.UINT, wintypes.UINT]
    shell32.SHGetFileInfoW.restype = ctypes.c_size_t
    user32.GetIconInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(ICONINFO)]
    user32.DestroyIcon.argtypes = [wintypes.HANDLE]
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HANDLE, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
    SHGFI_ICON, SHGFI_LARGEICON = 0x100, 0x0
    info = SHFILEINFOW()
    if not shell32.SHGetFileInfoW(path, 0, ctypes.byref(info), ctypes.sizeof(info), SHGFI_ICON | SHGFI_LARGEICON) or not info.hIcon:
        return None
    ii = ICONINFO()
    hdc = None
    try:
        if not user32.GetIconInfo(info.hIcon, ctypes.byref(ii)) or not ii.hbmColor:
            return None
        hdc = user32.GetDC(None)

        def dib(hbm, w, h):
            bi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)    # altura negativa = de cima para baixo
            buf = (ctypes.c_ubyte * (w * h * 4))()
            ok = gdi32.GetDIBits(hdc, hbm, 0, h, buf, ctypes.byref(bi), 0)
            return bytes(buf) if ok else None
        bmp = BITMAP()
        gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
        gdi32.GetObjectW.restype = ctypes.c_int
        if not gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(bmp), ctypes.byref(bmp)):
            return None
        w, h = int(bmp.bmWidth), int(bmp.bmHeight)
        if not (0 < w <= 256 and 0 < h <= 256):
            return None
        color = dib(ii.hbmColor, w, h)
        mask = dib(ii.hbmMask, w, h) if ii.hbmMask else None
        return png_rgba(w, h, bgra_to_rgba(color, mask)) if color else None
    finally:
        if hdc:
            user32.ReleaseDC(None, hdc)
        for hb in (ii.hbmColor, ii.hbmMask):
            if hb:
                gdi32.DeleteObject(hb)
        user32.DestroyIcon(info.hIcon)


def icon_data_url(path: str) -> str | None:
    import os
    if not path or not IS_WIN or os.environ.get("NOTEBOOKAI_NO_ICONS"):      # chave de seguranca: ver preferencia "app_icons"
        return None
    if path in _cache:
        _cache.move_to_end(path)
        return _cache[path]
    try:
        png = _extract(path)
        url = "data:image/png;base64," + base64.b64encode(png).decode() if png else None
    except Exception:  # noqa: BLE001 - qualquer falha de API do Windows: cai na letra
        url = None
    _cache[path] = url
    if len(_cache) > 200:
        _cache.popitem(last=False)
    return url
