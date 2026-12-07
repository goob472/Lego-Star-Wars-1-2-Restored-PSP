# Lego Star Wars 1&2 Restored PSP

Mods, fixes and quality-of-life improvements for **LEGO Star Wars II: The Original Trilogy** on PSP (US, ULUS-10155),
with a web-based installer that builds the modded game from discs you own. No game files are included in this
repository or in the release: every byte that comes from the game is read from your own extracted discs at install time.

Fan-made, not affiliated with or endorsed by the LEGO Group, Lucasfilm, TT Games or Sony.

## Install (players)

1. Extract your own discs to folders (all three are required):
   - **LEGO Star Wars II - PSP (US, ULUS-10155)**: the folder with `UMD_DATA.BIN` and `PSP_GAME`.
   - **LEGO Star Wars II - PS2 (US, SLUS-21409)** (used by the PS2 HD textures option).
   - **LEGO Star Wars - PS2 (US, SLUS-21083)** (used by the Dexter's Diner option).
   Steps 2-4 on the page appear once all three are valid.
2. Download `LSW1-2-Restored-PSP-Installer-<version>.zip` from the Releases page, unzip it and open
   `web-installer.html` in **Google Chrome or Microsoft Edge** (desktop; other browsers cannot write folders).
3. Choose your folders, then **Choose Output Folder**, then **Install**. A new folder `LSW1-2 Restored PSP` is created
   and every modded file is read back and checked against the release build.
4. Optional, step 4 on the page: pick your PPSSPP folder (portable or installed; get PPSSPP from
   [ppsspp.org/download](https://www.ppsspp.org/download/) if you don't have it) and the page writes the recommended ad-hoc co-op
   network settings (networking on, the same online ad hoc server for both players, default `socom.cc`, relay off, UPnP
   on, port offset 10000) and 1080p full screen (rendering 4x PSP = 1920x1088) into `PSP/SYSTEM/ppsspp.ini`, keeping a
   backup as `ppsspp.ini.lsw2-backup`. Close PPSSPP first. For an installed PPSSPP the page asks for its memory stick
   folder (`Documents\PPSSPP`, or the path in `installed.txt`).
5. Optional desktop launcher (Windows, checkbox in step 3): after installing, "Save Launcher to Desktop" writes
   `Play LEGO Star Wars II.bat`. Double-click it to start the game full screen (`PPSSPPWindows64.exe --fullscreen`).
   A web page cannot see full folder paths, so the installer leaves small `lsw2-game-<id>.id` / `lsw2-ppsspp-<id>.id`
   marker files; the launcher finds them on its first run (or asks once for PPSSPP) and remembers the paths in
   `%LOCALAPPDATA%\LSW1-2-Restored-PSP`.
6. Play it in PPSSPP (File > Load the folder, or `PSP_GAME/SYSDIR/EBOOT.BIN` in it) or on a PSP with custom firmware
   (the modded EBOOT is unencrypted).

Everything runs locally in the page. Nothing is uploaded and your own folders are only read.

## What the mod changes

- **Restores all 10 PS2-only Bounty Hunter missions**: the mission menu in the Cantina's Bounty Hunter room (it opens once
  Han Solo and Greedo are both unlocked), hunter teams, 3:00 countdown, target icon, "target caught" wins, "Out of time",
  results screen and time bonus, completion saved (gold brick on completed missions), restart. Works in two-player
  ad-hoc co-op. Missions: R2-D2, Obi-Wan, Chewbacca, Leia, Admiral Ackbar, Yoda, C-3PO, Lando, Luke (Tatooine), Han Solo.
  PSP Challenge mode and the prequel boss battles are unchanged.
- **Han Solo and Greedo sit at the Bounty Hunter table** once each is unlocked normally (set dressing, invincible).
- **The barman is back** behind the Cantina counter, as on PS2.
- **The Cantina crowd wanders the bar again**, ported from the PS2 version's character streamer (same order, filters and
  memory limit). In ad-hoc co-op both consoles add the same characters on the same frame.
- **333 MHz CPU** (instead of 222 MHz) for a smoother frame rate.
- **Extended memory** on PSP-2000/3000/Go (PARAM.SFO MEMSIZE=1). A PSP-1000 runs exactly as before.
- **Ad-hoc co-op network fixes** (also for PPSSPP over the internet): join timeout ~10 s instead of ~1.7 s; a join that never
  connects shows "could not connect" instead of hanging (HOME > Exit Game works again); "Connection to other player lost"
  after 20 s instead of 30 s or a frozen game; fewer needless resends and a bigger receive buffer; two crash fixes.
- **Co-op Input Delay** (title screen > Options): Off (default), 2, 3 or 4 frames. Each console plays with both players'
  inputs from N frames earlier, so the network round trip no longer stalls every frame. In PPSSPP at a simulated 70 ms
  round trip: Off ~21 fps, 2 frames ~37, 3 frames ~48, 4 frames ~58. Both players must pick the same value (each value
  has its own lobby). With it on, packets are sent twice and the shared frame time is smoothed.
- **Fix: saving on Memory Sticks larger than ~2-4 GB** (stock "not enough space" bug).
- **Fix: results-screen music** (the ATRAC3 track was opened as ATRAC3plus and never played).

Ad-hoc co-op over PPSSPP: both players must use the same ad-hoc server and different nicknames/MAC addresses. Public servers
share the lobby name with every LSW2 player online; the Input Delay lobbies avoid that.

### Optional build variants

- **PS2 HD textures** (available): UI, level and character textures converted at install time from your own LSW2 PS2 disc
  (`installer/js/hdtex.js`, a byte-exact port of the HD tools: same-shape power-of-two upscales only, PS2 palettes kept,
  levels up to 256x256, characters up to 128x128). The character pool is raised by what the HD character textures add,
  so the Cantina crowd stays the same size, and the build gets its own ad-hoc co-op lobbies (STARWHD0, STARHDL2-4).
  PSP-2000/3000/Go only (extra memory), not the PSP-1000. Both co-op players need the HD build. The installer checks
  the result against the tested HD build's hashes (`installer/data/hd.js`).
- **Dexter's Diner via Mos Eisley** (coming later): a bridge outside the Cantina leads through a free-roam Mos Eisley to
  LEGO Star Wars 1's Dexter's Diner, built from your LSW1 PS2 disc.

## How the installer avoids shipping game data

`installer/data/main.js` holds one delta per changed file (`tools/delta.py`, format `LSWD`): COPY instructions that point
into your own original file, and ADD runs that hold only new bytes (our compiled code, our script, a few edited bytes).
`tools/audit_data.py` checks that no stored run of 16 or more bytes exists in the original game files:

```
PSP_GAME/SYSDIR/EBOOT.BIN     new bytes 58287   game-data hits 0
PSP_GAME/PARAM.SFO            new bytes    34   game-data hits 0
levels/map/map/ai/script.txt  new bytes    10   game-data hits 0
levels/map/map/ai/waitress.scp new bytes  359   game-data hits 0
levels/map/map/map.ter        new bytes     2   game-data hits 0
```

The installer only accepts the original US v1.01 files (checked by SHA-256) and verifies the result:

| File | SHA-256 of the modded file |
| --- | --- |
| `PSP_GAME/SYSDIR/EBOOT.BIN` = `BOOT.BIN` | `8ed68e001791475230820d8c5e4f80c36ac34b147d0f9699152ada6e684f2d7c` |
| `PSP_GAME/USRDIR/pspdat.dat` | `5580dc64d870cef9fc73833283bd72e619f4f5b4b8d146631c6ba58d19fb016b` |
| `PSP_GAME/PARAM.SFO` | `550e53b93674d8a29408e47b1370d4fb0d4b1045df02a19e962bcc7a10826fc4` |

## Build from source (developers)

Needs Python 3.10+ and **zig 0.17.1** (`pip install ziglang==0.17.1`, then set `LSW2_ZIG` to its `zig` binary, or put
zig on PATH). The build is reproducible: Windows and Linux produce the same EBOOT.BIN.

```
python build.py --psp "PATH/TO/LEGO Star Wars II - PSP" [--game]
python tools/audit_data.py --orig-psp "PATH/TO/LEGO Star Wars II - PSP"
python tools/package_release.py
```

`build.py` compiles and injects the code (`tools/build_eboot.py` -> `tools/inject.py`), sets MEMSIZE, makes the Cantina
files (`tools/hubmod.py`), rebuilds `pspdat.dat` (`tools/ttdat.py`), and writes `installer/data/main.js`. `--game` also
writes a ready game folder to `build/game`. Your disc folder is only read.

Test builds with the debug win/time-out switch and skip-intro: `python tools/build_eboot.py --boot ... --debug`.

Tests (no game files needed beyond the small PSP files): `test/make_fake_psp.py` makes a small fake disc folder;
`test/install_node.js` runs the installer core in Node; `test/browser_e2e.js` clicks through the real page in Chromium
(Playwright) and compares every output file with `build.py --game`; `test/ttdat_append_test.js` compares the JS archive
writer with `tools/ttdat.py`; `test/ppsspp_e2e.js` checks the PPSSPP setup step on portable and installed layouts.
HD option: `test/make_fake_hd.py` packs sample scenes/models you extracted yourself into small fake PSP and PS2 archives;
run the HD tools in Python on them for a reference, then `HD_PS2_DIR=... HD_REF=... node test/browser_e2e.js ...` checks
the in-browser HD install is byte-identical to it.

## Layout

| Path | What |
| --- | --- |
| `src/bh/` | Bounty Hunter restore, crowd, sitters, barman, CPU clock, audio and save fixes (C, hooks, game symbols) |
| `src/net/` | Co-op network fixes, Input Delay option, smoothing (`net_lagsim.c` is a test-only latency simulator, never shipped) |
| `src/rt/` | Runtime/ABI helpers linked into the code blob |
| `src/hubmod/` | Our Cantina sitter script |
| `tools/` | Build tools: `inject.py` (code injection into the PSP ELF), `ttdat.py` (TT .DAT archives), `sfo.py`, word patchers, `delta.py`, data/audit/release scripts |
| `installer/` | The web installer: `web-installer.html` plus plain JS, with Bootstrap 5 and Bootstrap Icons bundled in `vendor/` (MIT); works offline from `file://` |
| `docs/` | Development notes (hook tables, reverse-engineering notes, network design) |
| `test/` | Installer tests |
