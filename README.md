# Lego Star Wars 1&2 Restored PSP

A mod for the PSP version of *LEGO Star Wars II: The Original Trilogy* (USA, ULUS-10155). It restores features
that the PSP version lost compared to the PS2 version, fixes ad hoc co-op, and ports the levels of the first game,
*LEGO Star Wars: The Video Game* (PS2), into the LSW2 PSP engine.

This is an unofficial fan project. It is not affiliated with or endorsed by Traveller's Tales, TT Games, the LEGO Group,
Lucasfilm, Sony or any other company connected with the games (see [License and legal](#license-and-legal)).

**This repository contains no game data.** It holds only our own source code, build and conversion tools, test
scripts and notes. To build the mod you need your own dumps of the discs (see [Building](#building)).

## Features

The pictures were taken in PPSSPP at 1080p internal resolution. Click one for full size.

### Bounty Hunter missions (restored)

The ten Bounty Hunter missions from the PS2 version are back, started from the Bounty Hunter room in the Cantina.

<table>
<tr><td><img src="docs/screenshots/bh_table.jpg" width="420" alt="Han Solo and Greedo at the table"></td><td>Han Solo and Greedo sit at the table in the Bounty Hunter room.</td></tr>
<tr><td><img src="docs/screenshots/bh_menu.jpg" width="420" alt="Bounty Hunter mission menu"></td><td>The Bounty Hunter Missions menu, opened next to the table.</td></tr>
<tr><td><img src="docs/screenshots/bh_mission.jpg" width="420" alt="Bounty Hunter mission running"></td><td>A mission in progress: the party of six bounty hunters and the mission timer.</td></tr>
</table>

### Route to Dexter's Diner

A wooden walkway on the edge of the island outside the Cantina leads to Mos Eisley in a free roam mode (no
enemies), and from the Millennium Falcon on to Dexter's Diner, the hub of the first game.

<table>
<tr><td><img src="docs/screenshots/walkway.jpg" width="420" alt="Walkway at the tip of the island"></td><td>The walkway at the far tip of the island outside the Cantina.</td></tr>
<tr><td><img src="docs/screenshots/walkway_on.jpg" width="420" alt="On the walkway"></td><td>On the walkway. Crossing it loads Mos Eisley.</td></tr>
<tr><td><img src="docs/screenshots/mos_eisley.jpg" width="420" alt="Mos Eisley free roam"></td><td>Mos Eisley Spaceport in free roam mode.</td></tr>
<tr><td><img src="docs/screenshots/falcon.jpg" width="420" alt="Millennium Falcon in the docking bay"></td><td>The Millennium Falcon in the docking bay at the end of Mos Eisley. Boarding it loads Dexter's Diner.</td></tr>
<tr><td><img src="docs/screenshots/pause_menu_cantina.jpg" width="420" alt="Cantina pause menu with the Diner entry"></td><td>New pause menu entry in the Cantina: "Dexter's Diner" goes straight to the Diner, without the walk.</td></tr>
<tr><td><img src="docs/screenshots/pause_menu.jpg" width="420" alt="Free roam pause menu with the Diner entry"></td><td>The same entry in free roam Mos Eisley.</td></tr>
<tr><td><img src="docs/screenshots/diner.jpg" width="420" alt="Dexter's Diner"></td><td>Dexter's Diner, with the doors to the episodes of the first game.</td></tr>
<tr><td><img src="docs/screenshots/diner_wa7.jpg" width="420" alt="WA-7 in the Diner"></td><td>The waitress droid WA-7 on her round at the counter.</td></tr>
</table>

### Ad hoc co-op fixes and additions

The wide pictures show both consoles of one co-op session, player 1 on the left and player 2 on the right.

<table>
<tr><td><img src="docs/screenshots/coop_lobby.jpg" width="420" alt="Wireless Lobby on two consoles"></td><td>Hosting and joining through the Wireless Lobby. Joining no longer times out on slow links, and a failed connection now ends with a message instead of a hang.</td></tr>
<tr><td><img src="docs/screenshots/coop_cantina.jpg" width="420" alt="Two players in the Cantina"></td><td>Both players in the Cantina, in step on both consoles.</td></tr>
<tr><td><img src="docs/screenshots/coop_bh_menu.jpg" width="420" alt="Bounty Hunter menu in co-op"></td><td>The Bounty Hunter menu in co-op, open on both consoles. Both players confirm the mission.</td></tr>
<tr><td><img src="docs/screenshots/coop_input_delay.jpg" width="420" alt="Co-op input delay option"></td><td>New option: Co-op Input Delay. 2, 4 or 6 frames between a button and its effect: more frames keep the game at 60 pictures a second on slower connections. The host's setting counts for both players. Both need the same version of the game: if someone in the lobby has another one, it says so.</td></tr>
</table>

The network fixes are listed in [work/net_src/README.md](work/net_src/README.md): longer join timeouts, a slower
resend interval, a larger receive queue, watchdogs for stuck connects and stalled frame sync, and guards against
two crashes when the message pool or the reorder buffer is full. Each frame's input now travels in small datagrams that
also repeat every input the other console has not confirmed yet, so a lost packet costs one frame instead of a resend.

### LEGO Star Wars 1 levels in the LSW2 engine

The levels of the first game are converted from the PS2 disc at build time (scenes, textures, animations,
characters, scripts, music) and run on the LSW2 PSP engine, with per-area code ported for bosses, vehicle levels,
set pieces and level endings.

<table>
<tr><td><img src="docs/screenshots/lsw1_negotiations.jpg" width="420" alt="Negotiations"></td><td>Episode I: Negotiations</td></tr>
<tr><td><img src="docs/screenshots/lsw1_escape_naboo.jpg" width="420" alt="Escape from Naboo"></td><td>Episode I: Escape from Naboo</td></tr>
<tr><td><img src="docs/screenshots/lsw1_podrace.jpg" width="420" alt="Mos Espa Pod Race"></td><td>Episode I: Mos Espa Pod Race</td></tr>
<tr><td><img src="docs/screenshots/lsw1_retake_theed.jpg" width="420" alt="Retake Theed Palace"></td><td>Episode I: Retake Theed Palace</td></tr>
<tr><td><img src="docs/screenshots/lsw1_darth_maul.jpg" width="420" alt="Darth Maul"></td><td>Episode I: Darth Maul</td></tr>
<tr><td><img src="docs/screenshots/lsw1_kamino.jpg" width="420" alt="Discovery on Kamino"></td><td>Episode II: Discovery on Kamino</td></tr>
<tr><td><img src="docs/screenshots/lsw1_jedi_battle.jpg" width="420" alt="Jedi Battle"></td><td>Episode II: Jedi Battle</td></tr>
<tr><td><img src="docs/screenshots/lsw1_gunship.jpg" width="420" alt="Gunship Cavalry"></td><td>Episode II: Gunship Cavalry</td></tr>
<tr><td><img src="docs/screenshots/lsw1_dogfight.jpg" width="420" alt="Battle over Coruscant"></td><td>Episode III: Battle over Coruscant</td></tr>
<tr><td><img src="docs/screenshots/lsw1_grievous.jpg" width="420" alt="General Grievous"></td><td>Episode III: General Grievous</td></tr>
<tr><td><img src="docs/screenshots/lsw1_kashyyyk.jpg" width="420" alt="Defense of Kashyyyk"></td><td>Episode III: Defense of Kashyyyk</td></tr>
<tr><td><img src="docs/screenshots/lsw1_ruin.jpg" width="420" alt="Ruin of the Jedi"></td><td>Episode III: Ruin of the Jedi</td></tr>
</table>

### Story flow of the first game

<table>
<tr><td><img src="docs/screenshots/pause_menu_lsw1.jpg" width="420" alt="Pause menu in an LSW1 level"></td><td>Inside the LSW1 levels the pause menu leads back to Dexter's Diner instead of the Cantina.</td></tr>
<tr><td><img src="docs/screenshots/status_screen.jpg" width="420" alt="LSW1 status screen"></td><td>The status screen after a chapter, as in the first game: "Continue Story", "Dexter's Diner" and the hint about the newly opened episodes.</td></tr>
<tr><td><img src="docs/screenshots/story_ending.jpg" width="420" alt="Ending of Episode I"></td><td>The last chapter of an episode leads to that episode's ending (here Episode I).</td></tr>
<tr><td><img src="docs/screenshots/lsw1_credits.jpg" width="420" alt="Credits of the first game"></td><td>After the ending come the credits of the first game, then the Diner.</td></tr>
</table>

### Other additions

- LSW1 music in every LSW1 level.
- Optional HD texture variant built from the PS2 textures, for PSP models with extra memory
  ([work/hd_tex/README.md](work/hd_tex/README.md)). For now only from the command line (`--hd`, see [SETUP.md](SETUP.md)),
  not in the Setup window.
- Studs collected in free roam are banked on exit.
- A "Force Sparkles: On/Off" row in the Options menu turns off the sparkle on Force objects in every level
  ([RESTORED_FEATURES.md](RESTORED_FEATURES.md)).
- Characters unlocked in either game walk about in both hubs, the Cantina and Dexter's Diner ([RESTORED_FEATURES.md](RESTORED_FEATURES.md)).
- "L/R Character Switch" in the Options menu (off by default): in story, in both games' levels (not the vehicle levels), L and R switch
  through the free party members, with the game's own tag, alone and in co-op
  ([RESTORED_FEATURES.md](RESTORED_FEATURES.md)).
- A "Dexter's Diner" entry in the pause menu of the Cantina and of free roam Mos Eisley loads the Diner directly.
- The build can also write the game as an ISO image for a PSP with custom firmware (`--iso`).
- The right stick moves the camera a little around the player, as in LEGO Star Wars II on the PS2, in both games' levels and both
  hubs (not while a scene holds the camera). It is built in: no plugin. A PSP has no right stick, so nothing changes there.
  - **PS Vita (Adrenaline):** in the PSP settings of the Vita (hold the PS button), leave the right stick unassigned.
  - **PPSSPP 2.0 or newer:** the right stick of most controllers is assigned from the start. If yours is not, or your settings come from 1.20 or older,
    assign it once: Settings > Controls > Control mapping, the four "RightAn" entries.

## Requirements

The mod needs a PSP-2000, PSP-3000 or PSP Go with extra memory enabled in the custom firmware. The PSP-1000 is not
supported. See [On a real PSP](#on-a-real-psp) for the setting. It also runs in PPSSPP: use PPSSPP 2.0 or newer. With
PPSSPP 1.20.4's hardware renderers (Vulkan, OpenGL) on the Mac, some characters' shiny second layer
flickers (C-3PO, TC-14 and others; see issue #62). PPSSPP 2.0 on the Mac and PPSSPP on Windows draw them correctly.

### On a real PSP

1. Copy the `.iso` to the `ISO` folder of the memory stick.
2. Turn on extra memory in the custom firmware. The game asks for it, but the firmwares do not read that request from an
   `.iso`, so it has to be set by hand:
   - **ARK-4:** set "Use Extra Memory" in the settings. To turn it on for this game only, add the line
     `ULUS10155, highmem, on` to `SETTINGS.TXT` in the ARK-4 folder (`/PSP/SAVEDATA/ARK_01234/`).
   - **ME / LME:** recovery menu, "Unlock Extra Memory".
   - **PRO:** recovery menu, "Force High Memory Layout".

   Without it, the game only shows "THIS GAME NEEDS EXTRA MEMORY".
3. **Turn the ISO cache off** in the custom firmware's recovery menu:
   - **PRO:** "Inferno & NP9660 Use ISO Cache". It is on by default.
   - **ME / LME:** "Inferno ISO Cache" (a precaution, not tested).

   With it on, a PSP-2000 with PRO stays at a black screen and then turns off.

An `.iso` made with version 0.7.2 or older does not start on a real PSP: it stops with error 80010002
([issue #12](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/12)). Make a new one with the current
version. It is confirmed to start and run on a PSP-2000 with 6.61 PRO-C Infinity (UMD ISO mode Inferno, settings as above).
Other models and firmwares, and a playthrough of every level on a real PSP, are still to be tested.

## Supported game versions

The build takes one disc of each game: LEGO Star Wars II for PSP and for PS2 from the USA, and any of three releases of the first
LEGO Star Wars for PS2. The Setup reads each disc's serial and version, and refuses any other release with a message that names it. Other regions and revisions are not tested yet;
[issue #185](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/185) lists them all.

| Game | Platform | Region | Serial | Version |
|---|---|---|---|---|
| LEGO Star Wars II: The Original Trilogy | PSP | USA | ULUS-10155 | 1.01 |
| LEGO Star Wars II: The Original Trilogy | PS2 | USA | SLUS-21409 | 1.01 |
| LEGO Star Wars: The Video Game | PS2 | USA | SLUS-21083 | 1.01 |
| LEGO Star Wars: The Video Game (Greatest Hits) | PS2 | USA | SLUS-21083 | 2.00 |
| LEGO Star Wars: The Video Game | PS2 | Europe | SLES-53194 | 1.00 |

The three releases of the first game differ in small ways: corrected levels and scripts in Greatest Hits and Europe, and a longer start
movie on the European disc. In co-op, both players need a game made from the same release: they don't find each
other otherwise, and in PPSSPP the lobby says that a player has another version or another disc.

## Building

You need your own discs (LSW2 PSP ULUS-10155, LSW2 PS2 SLUS-21409, LSW1 PS2 SLUS-21083 or SLES-53194) and a few free tools. Each
disc can be a disc image, used as it is (`.iso`, `.cso`, `.chd`, or `.cue` with its `.bin`), or a folder you extracted
it to. [SETUP.md](SETUP.md) lists them and walks through the build. In short:

```
python tools/full_build.py --dev --lsw2-psp DIR|IMAGE --lsw2-ps2 DIR|IMAGE --lsw1-ps2 DIR|IMAGE --out OUTDIR --work WORKDIR
```

The build extracts the discs, rebuilds the LSW2 base mod, compiles the code patches (C compiled for MIPS with Zig
and injected into the game executable by `tools/inject.py`), converts the LSW1 data and writes a game folder that
runs in PPSSPP or on a PSP with custom firmware.

## Layout

| Path | Contents |
|---|---|
| `tools/` | Build pipeline, archive and ELF tools, code injector, emulator test harness |
| `work/bh_src/`, `work/bh_map/` | Bounty Hunter restoration: source and reverse engineering notes |
| `work/net_src/` | Ad hoc co-op network fixes |
| `work/diner/` | Walkway, free roam mode and Dexter's Diner route |
| `work/lsw1_levels/`, `work/lsw1_areacode/` | LSW1 level pipeline and ported per-area code |
| `work/hd_tex/` | Optional HD texture variant |
| `LSW1-2-restored-psp/` | The released LSW2 base mod (1.0.0-rc.1) as deltas, and the delta and archive tools the build uses |
| `LSW1-PSP/` | LSW1 to PSP conversion tools and the engineering log (`PORT_NOTES.md`) |
| `PROJECT_NOTES.md` | How to place a custom object in a level |
| `docs/screenshots/` | The pictures on this page |

## Credits

- [LSW1-PSP](https://github.com/Wheels56/LSW1-PSP) by Wheels56: the original port of *LEGO Star Wars: The Video
  Game* to the LSW2 PSP engine. The `LSW1-PSP/` folder (conversion tools, runtime hooks and `PORT_NOTES.md`) comes
  from that project, and the LSW1 level pipeline here builds on it.
- [PPSSPP](https://www.ppsspp.org/): emulator used for testing; the opcode table in `tools/allegrex_check.py` is
  derived from its source.

## License and legal

**The original games.** *LEGO Star Wars: The Video Game* (2005) and *LEGO Star Wars II: The Original Trilogy* (2006) were
developed by Traveller's Tales. The first was published by Eidos with Giant Interactive Entertainment, the second by
LucasArts and TT Games Publishing. Star Wars, LucasArts and all related characters, names and images are the property of
Lucasfilm Ltd. (© and ™ Lucasfilm Ltd. All rights reserved). The original Star Wars music was composed by John Williams and
belongs to its respective rights holders. LEGO, the LEGO logo and the Minifigure are
trademarks and copyrights of the LEGO Group (© The LEGO Group). PlayStation, PS2 and PSP are trademarks of Sony
Interactive Entertainment Inc. All content of the games belongs to its copyright holders; this project claims no rights in
it and uses the names only to say which games it works with.

**No affiliation.** This project is made by fans and is free of charge. It is not affiliated with, sponsored by, approved by
or endorsed by any of these companies, their successors or any other company connected with the games.

**No game data.** This repository and the Setup contain no game files or assets, apart from the screenshots on this page,
which show the mod running. The reverse engineering notes describe how the games work; files made from game data or game
code are created locally by the tools and are not committed.

**The game you build.** Use only discs that you own. The finished game holds copyrighted content from them, so it is for your
own use: do not share, upload or sell it. The rules for copying and modifying games you own differ between countries, and
following them is up to you. Nothing here gives you permission from the copyright holders.

**This project's code.** The code and documentation of this project are under the [MIT License](LICENSE). The project is a
collaboration with the author of [LSW1-PSP](https://github.com/Wheels56/LSW1-PSP), where the `LSW1-PSP/` folder comes from;
both agreed to use MIT so code can move between the projects
([discussion](https://github.com/Wheels56/LSW1-PSP/issues/1)). The MIT License does not cover the games or the third-party
material below, which keeps its own terms.

**Third-party material in this repository.** `tools/allegrex_check.py` has an opcode table derived from PPSSPP and is under the
GPL, version 2 or later, and so are the PPSSPP patches in `tools/ppsspp/`; `tools/atracdenc_build/` is atracdenc with this project's changes (LGPL 2.1),
which its `CHANGES-LSW.md` lists.

**Third-party software in the Setup.** Qt and PySide6 (LGPL 3), FFmpeg (LGPL on macOS, GPL on Windows), atracdenc, Python, NumPy,
Pillow, Zstandard and the PyInstaller start program. The Setup shows every license and where to get the source code under
"Legal and licenses" at the bottom left; the same texts are in its `licenses` folder and come from `tools/setup_legal.py`.

## Contributing

Pull requests and issues are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Hand-testing is recorded in
[TEST_NOTES.md](TEST_NOTES.md).

## Status

Work in progress: expect bugs. All planned features of the LSW1 port are built, but it is not finished and not
fully faithful to the original yet. The audit of 2026-12-10 (True Jedi targets, droid panels, the Free Play partner
and the other "missing from LSW1" items) is done. A second round of audits on 2026-12-12 found more, from a script
condition that kept Jedi Battle from progressing to door collision, special visibility and rendering details. Most of
it is fixed now (among them the Vader duel ending, locked doors that opened by themselves, objects LSW1 hides at the
start, the Droid Factory conveyor, pressure pads and area restarts); the list and the state of every item are in
[work/lsw1_levels/REVIEW_2026-12-12.md](work/lsw1_levels/REVIEW_2026-12-12.md). Testing is
by automated checks in PPSSPP plus play tests: nobody has played it through from start to finish, and on a
real PSP only the start is confirmed so far (PSP-2000). The current state and known limits are in
[work/lsw1_levels/STATUS.md](work/lsw1_levels/STATUS.md). To build a test copy and help with testing, see
[SETUP.md](SETUP.md).
