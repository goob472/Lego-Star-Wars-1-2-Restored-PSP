# BH missions live test (debug build LSW2_BH, player 1)

Method: teleport to pad, open menu, select, cross, START to skip crawl, wait for flag==1, watch, screenshot, write 2 to debug switch (forced win), wait ~38 s for results, "Mos Eisley Cantina", read completion bits (u16 at B+0x36ec1e).
Mission 1 was verified earlier (menu, start, win, save, bit, restart, time-out). After the time-out, down+cross returned to the Cantina with no save prompt.

| # | Hunter (menu) | load OK | hunters OK | timer OK (3:00 countdown, no x/10) | win OK (flag 2, results) | completion bit | crash |
|---|---|---|---|---|---|---|---|
| 1 | R2-D2 | yes | yes | yes | yes | bit0 set (earlier; gold-brick marker seen in menu) | none |
| 2 | Obi-Wan | yes | yes | yes 2:48 at ~20 s | yes (results show 1/99 gold brick, then 49,200 studs) | bit1 (0x0003) | none |
| 3 | Chewbacca | yes | yes | yes 2:47 | yes | bit2 (0x000f incl. 4) | none |
| 4 | Leia | yes | yes | yes 2:47 (played by accident first) | yes | bit3 | none |
| 5 | Ackbar | yes | yes | yes 2:47 | yes | bit4 (0x1f) | none |
| 6 | Yoda | yes | yes | yes 2:47 | yes | bit5 (0x3f) | none |
| 7 | C-3PO | yes | yes | yes 2:46 | yes | bit6 (0x7f) | none |
| 8 | Lando | yes | yes | yes 2:46 | yes | bit7 (0xff) | none |
| 9 | Luke | yes | yes | yes 2:48 | yes | bit8 (0x1ff) | none |
| 10 | Han | yes | yes | yes 2:46 | yes | bit9 (0x3ff) | none |

Final bits = 0x03ff (all ten). No crashes, no hangs, no relaunch needed.
In-level: 3 hearts-row HUD, yellow countdown at top centre, bounty hunter crowd (Greedo, Bossk, Zam-like, Boba, IG-88 style droid, Dengar-style, stormtroopers as NPCs), no "x/10" counter. Levels visually distinct: cantina, tech shaft, Ewok village, Cloud City-like corridors, Death Star, etc. Han level shows a faded Han portrait at bottom centre (target indicator? unconfirmed).

## Log warnings
- `ATRAC: SCE_KERNEL_ERROR_SCE_ERROR_ATRAC_WRONG_CODECTYPE = sceAtracSetData(0, 08befdbc, 00020000)` printed once per win (every mission 2-10) when the results screen music starts, and at the mission-1 time-out. No visible effect other than probable missing jingle.

## Observations / bugs
1. BH menu remembers the last selected target when reopened (opens on the previous mission, e.g. Han after mission 10). Probably fine, but the first-time cursor is not reset; my first M3 attempt actually launched M4 because of this (test artefact, not a bug).
2. Results screen takes ~35 s after the forced win (wipe transition + brick/studs count-up); pressing down/cross before the menu is up is ignored (first attempt required repeating). Likely stock behaviour of the results sequence.
3. Results screen gold-brick counter showed "1/99" after mission 2 (mission 1's already done); whether BH completions are meant to add gold bricks is unverified.
4. Completed-marker: a gold brick appears above the selected portrait (seen on R2-D2 and Han). Only the selected portrait shows it; other portraits show no marker (only checked 1 and 10 visually; bits all set).
5. No save prompt appeared when returning to the Cantina after any mission (autosave not triggered), so the saved state was not re-verified; bits are in RAM only after missions 2-10.

Screenshots: work\harness\shots (sel*/lvl*/final*).
