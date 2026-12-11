"""OS window capture of PPSSPP (PrintWindow), never PPSSPP's own screenshot. grab(path, scale) -> True/False"""
import ctypes, ctypes.wintypes as wt
from PIL import Image
u = ctypes.windll.user32; g = ctypes.windll.gdi32
def _find():
    res = []
    def cb(h, l):
        n = ctypes.create_unicode_buffer(200); u.GetWindowTextW(h, n, 200)
        if n.value.startswith('PPSSPP') and u.IsWindowVisible(h): res.append(h)
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb), 0)
    return res[0] if res else None
def grab(path, scale=0.5):
    h = _find()
    if not h: return False
    r = wt.RECT(); u.GetWindowRect(h, ctypes.byref(r)); w, ht = r.right - r.left, r.bottom - r.top
    dc = u.GetWindowDC(h); mdc = g.CreateCompatibleDC(dc); bmp = g.CreateCompatibleBitmap(dc, w, ht); g.SelectObject(mdc, bmp)
    u.PrintWindow(h, mdc, 2)
    class BI(ctypes.Structure):
        _fields_ = [('s', wt.DWORD), ('w', wt.LONG), ('h', wt.LONG), ('p', wt.WORD), ('b', wt.WORD), ('c', wt.DWORD), ('z', wt.DWORD), ('x', wt.LONG), ('y', wt.LONG), ('u', wt.DWORD), ('i', wt.DWORD)]
    bi = BI(ctypes.sizeof(BI), w, -ht, 1, 32, 0, 0, 0, 0, 0, 0); buf = ctypes.create_string_buffer(w * ht * 4)
    g.GetDIBits(mdc, bmp, 0, ht, buf, ctypes.byref(bi), 0)
    g.DeleteObject(bmp); g.DeleteDC(mdc); u.ReleaseDC(h, dc)
    im = Image.frombuffer('RGBA', (w, ht), buf, 'raw', 'BGRA', 0, 1).convert('RGB')
    im.resize((int(w * scale), int(ht * scale))).save(path); return True
