"""Put the two PPSSPP windows side by side, each filling half of the work area (physical pixels)."""
import ctypes, ctypes.wintypes as wt
u = ctypes.windll.user32; u.SetProcessDPIAware()
wins = []
def cb(h, l):
    n = u.GetWindowTextLengthW(h); b = ctypes.create_unicode_buffer(n + 1); u.GetWindowTextW(h, b, n + 1)
    if u.IsWindowVisible(h) and b.value.startswith('PPSSPP'): wins.append(h)
    return True
u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb), 0)
r = wt.RECT(); u.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0); w = (r.right - r.left) // 2; h = r.bottom - r.top
wins.sort()
for i, hw in enumerate(wins[:2]):
    u.ShowWindow(hw, 9); u.MoveWindow(hw, r.left + i * w, r.top, w, h, True)
print('tiled', len(wins), 'windows, each', w, 'x', h)
