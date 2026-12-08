"""maxshot.py OUT.png [crop]: move the PPSSPP window to the largest display, maximise it, capture at full size.
With 'crop', also writes OUT_crop.png of the BH-room table area."""
import ctypes, sys, time, subprocess
from ctypes import wintypes
import win32api, win32gui, win32ui
from PIL import Image
u = ctypes.windll.user32; u.SetProcessDPIAware()
pid = int(subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process PPSSPPWindows64 | Select -First 1).Id"], capture_output=True, text=True).stdout.strip())
found = []
@ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def cb(h, l):
    p = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(p))
    if p.value == pid and u.IsWindowVisible(h): found.append(h)
    return True
u.EnumWindows(cb, 0); h = found[0]
big = max(win32api.EnumDisplayMonitors(), key=lambda m: (m[2][2] - m[2][0]) * (m[2][3] - m[2][1]))[2]
r = wintypes.RECT(); u.GetWindowRect(h, ctypes.byref(r))
if not (big[0] <= r.left < big[2]):
    u.ShowWindow(h, 9); u.SetWindowPos(h, 0, big[0] + 50, big[1] + 50, 800, 600, 0x0004); time.sleep(0.5)
u.ShowWindow(h, 3); time.sleep(1.5)
u.GetClientRect(h, ctypes.byref(r)); w, hh = r.right, r.bottom
hdc = win32gui.GetWindowDC(h); dc = win32ui.CreateDCFromHandle(hdc); mem = dc.CreateCompatibleDC()
bmp = win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(dc, w, hh); mem.SelectObject(bmp)
u.PrintWindow(h, mem.GetSafeHdc(), 3)
info = bmp.GetInfo()
im = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]), bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1)
out = sys.argv[1]; im.save(out); print(out, im.size)
if len(sys.argv) > 2:
    W, H = im.size; im.crop((int(W * .25), int(H * .30), int(W * .55), int(H * .62))).save(out.replace(".png", "_crop.png"))
