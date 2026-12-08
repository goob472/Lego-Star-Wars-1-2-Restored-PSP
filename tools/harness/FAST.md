# fast.py - fast PPSSPP test harness

Run with `tools\venv\Scripts\python.exe` (needs `websocket-client`, `pillow`, `pywin32`, all installed in the venv).
`coop.py` is untouched. fast.py uses its **own private PPSSPP copy** so it never touches the busy clients:

| thing | value |
|---|---|
| exe | `work\harness\PPSSPP_fast\PPSSPPFast64.exe` (renamed copy, so `taskkill /IM PPSSPPWindows64.exe` does not hit it; own memstick + savedata copy) |
| config | `work\harness\pfast.ini` (appended): debugger port **45011**, 944x485 window, audio off, no vsync, invisible touch overlay (see fast-forward) |
| game | `work\testgame\LSW2_BH` (override: `Fast.launch(game=...)`) |
| states | `work\harness\states\NAME.ppst` (+ `.json` meta, `.symbols` = blob_symbols.txt of the build that was running) |

## CLI

```
fast.py launch [GAME [STATE]]     start own instance (boot -> debugger ready ~1 s); STATE boots straight into a saved state (--state=)
fast.py kill                      close the instance on --port (only call it for your own instance!)
fast.py status | shot [path [w]] | press BTN [frames] | hold BTN [0] | stick X Y | rd ADDR.. | wr ADDR VAL
fast.py tp X Y Z | wait ADDR VAL [timeout] | save NAME | load NAME | fast on|off | states | bench
fast.py [--port N] [--dry] [--shot-method auto|window|internal] run SCENARIO [args]
```
ADDR are hex Ghidra addresses (module base 0x08804000 is added; values >= 0x01000000 are absolute PSP addresses).
`--port 45001` attaches to another client (read-only commands only; use `--shot-method window` there, see below).

## Python API (`from fast import Fast`)

`Fast.launch(game=None, port=45011, state=None)`, `Fast.attach(port)`; then
`read_u32/read_u32s/read_f32/read(addr,n)/write_u32/write`, `flag() player() menu_depth()` (Ghidra 0x25c324 / 0x25c0fc / 0x25b988),
`press(btn, frames=6)`, `press_seq([...])`, `hold(btn, on)`, `stick(x,y)`, `walk(x,y,frames)`, `teleport(x,y,z, hold=0.25)`
(writes char+0x6c/0x90/0x9c/0xa8 as tp.py does, read-modify-write of the 0x6c..0xb4 block, repeated for `hold` s),
`wait_frames(n)`, `wait_until(pred, timeout, poll=0.05)`, `wait_mem(addr, value)`, `shot(path, width=480)`,
`save_state(name)`, `load_state(name)`, `fast(on)`, `sym(name)` / `debug_cmd_addr()`, `check()`.

* **Waits are in emulated time**: `press()` and `wait_frames()` count the CPU tick counter (222 MHz / 60 = one frame), so they are
  correct at any emulation speed. `wait_until` polls your predicate, runs the crash check every poll and holds fast-forward
  automatically once it has waited > 1 s (`fast_after=None` disables). `wait_frames(n>=120)` fast-forwards by itself.
* **Crash detection** (inside every call/wait, raises `Crash`): process gone, `cpu.exception`/`memory.exception`/`cpu.assert`/
  `game.quit` events, CPU stepping while not expected, emulated tick counter not advancing for >= 1 s (PPSSPP's crash screen raises no event).
  `Timeout` if the debugger stops answering.
* **Symbols**: `bh_debug_cmd`, `bh_menu_sel` ... move between builds and the EBOOT is rebuilt often. The instance snapshots
  `work\inject\out_bh_test\blob_symbols.txt` at launch (`states\_launch_PORT.symbols`), `save_state` stores the copy next to the
  state, `load_state` switches to the state's copy, so `f.sym("bh_debug_cmd")` always matches the code that is really running.
  `Fast.build_is_stale()` tells you the EBOOT was rewritten after the emulator started (relaunch + re-run `hub_state`).

## How the speed-ups work (and what was found)

* **Save states**: the WebSocket API has no save/load request (the `savestate.*` strings in the exe are events only). The Win32 menu
  *does* answer `WM_COMMAND` posted to the window without focus: 40034 save, 40035 load, 45000 slot 1 (ids enumerated from the live menu).
  `save_state` = slot 1 save -> wait for file -> copy to `states\NAME.ppst`; `load_state` = copy to slot 1 -> load -> wait until a VRAM sentinel
  word written beforehand is overwritten by the restored RAM -> 3 frames. `--state=PATH` also works for booting (`launch(state=NAME)`).
* **Fast-forward**: keyboard `PostMessage` (Tab, F-keys other than the menu accelerators) is *ignored*: PPSSPP reads keyboard via raw input.
  Working method: pfast.ini turns on PPSSPP's touch controls with opacity 0 (invisible, `TouchButtonHideSeconds=0`) which includes the
  on-screen "unthrottle" button; `fast(True)` posts `WM_LBUTTONDOWN` there (at 0.432,0.928 of the client area), `fast(False)` posts `WM_LBUTTONUP`.
  Measured **7-14x** realtime (14x on simple screens). The first use verifies speed by tick rate (`fast_ok`/`fast_rate`).
  Mouse clicks in that bottom-centre area of the window are therefore "fast-forward" - do not click there by hand on the fast instance.
* **Capture**: `PrintWindow(PW_CLIENTONLY|PW_RENDERFULLCONTENT)` into a DIB section via ctypes + Pillow resize; no PowerShell.
  Caveat found: when the Windows display is off / locked / session not composing, DWM serves a *stale frame* (and a desktop grab is black).
  `shot(method="auto")` therefore calibrates once against PPSSPP's own *Take screenshot* command (menu id 40066, GPU read-back, written to
  `memstick\PSP\SCREENSHOT`, read and deleted) and uses that path if the window capture is stale (re-checked every 60 s).
  The "(1) State loaded" / "ms:/PSP/SCREENSHOT/..." toasts of PPSSPP can appear in pictures for a few seconds.
  (`gpu.buffer.screenshot` of the debugger API fails with "Could not download output" on Vulkan; D3D11 hung without a display, so Vulkan stays.)
* **Fast boot**: process start -> debugger answering 0.8-1.0 s; `hub_state` reaches the hub in ~6 s total by fast-forwarding logos/menus.

## Measured (this machine, own instance, 944x485 window)

| operation | old (coop.py / helpers) | fast.py |
|---|---|---|
| screenshot | 5-15 s (PowerShell Add-Type PrintWindow) | window capture 30-90 ms; `shot()` incl. resize+PNG 0.1-0.2 s (internal-screenshot path 0.12-0.22 s) |
| command round trip | python + WebSocket connect per command (~1 s+) | `cpu.status` 0.5 ms; memory read/write 12-14 ms (PPSSPP serves memory requests at frame boundaries; reading a block costs the same as one word, so teleport does 1 read + 1 write) |
| save state / load state | n/a | 0.4-1.2 s / 0.26-0.45 s |
| boot to debugger | ~10 s (port polling via PowerShell) | 0.8-1.0 s |
| boot -> hub, save state `hub` | manual, minutes | **6.2-6.5 s** (`run hub_state`) |
| BH mission N, hub -> forced win | ~90-120 s of sleeps | **6.8-8.8 s** (`run bh_mission N`; tested N=1,2,3,5,7,10) |

## Scenarios (`scenarios.py`)

* `hub_state`: (game.reset if the instance has been up > 30 s) -> wait ~1000 frames to the title menu -> cross (Load Game) -> cross every 45 frames
  (load OK, autosave notice) until the player pointer is set -> settle -> assert flag 0 -> save state `hub`.
* `bh_mission N`: load `hub` -> teleport (23.701, 0.211, -20.829) -> wait menu depth > 0 -> read `bh_menu_sel` (symbol, 0-based cursor) and
  press left/right to reach N-1 (falls back to left x9 + right x(N-1) if the symbol is missing; asserts the cursor) -> cross -> wait flag==1 (set
  at once; crawl starts) -> START once 230 frames later (the crawl only accepts it after "Press START" appears; a second START in-game would pause)
  -> wait until the picture is lit -> shot -> write 2 to `bh_debug_cmd` -> wait flag==2 -> shot -> timings.
  Shots go to `work\harness\shots`. Failure saves `NAME_fail.png`, exit code 1.
* `--dry`: attaches (no launch), runs only the read-only `smoke` scenario: crash check, memory reads, window capture, slot-file / states / symbol discovery.
  No input, no state load, no PPSSPP commands.

## Notes / limits

* Run `launch` + `run hub_state` again after every EBOOT rebuild (states contain the old code; `bh_mission` warns via `build_is_stale()` only for symbols,
  the state itself carries its own symbols so it keeps working, but tests the *old* build).
* One state slot file is used as a transfer area (`PPSSPP_fast\memstick\PSP\PPSSPP_STATE\ULUS10155_1.01_0.ppst`).
* Only the private instance should be driven with input/states/fast-forward. Attaching to port 45001 is safe for memory reads, `status`, and
  `--shot-method window` captures only.
* The crawl-skip delay (`CRAWL_SKIP_FRAMES`) and the 1000-frame title delay are timing constants; if a build changes intro lengths adjust them in `scenarios.py`.
