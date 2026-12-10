# Lego Star Wars 1&2 Restored PSP

A mod for the PSP version of *LEGO Star Wars II: The Original Trilogy* (USA, ULUS-10155). It restores features
that the PSP version lost compared to the PS2 version, fixes ad hoc co-op, and ports the levels of the first game,
*LEGO Star Wars: The Video Game* (PS2), into the LSW2 PSP engine.

This is an unofficial fan project. It is not affiliated with or endorsed by TT Games, LEGO, Lucasfilm or Sony.

**This repository contains no game data.** It holds only our own source code, build and conversion tools, test
scripts and notes. To build the mod you need your own dumps of the discs (see [Building](#building)).

## Features

### Bounty Hunter missions (restored)

The ten Bounty Hunter missions from the PS2 version are back, started from the Bounty Hunter room in the Cantina.

| | |
|---|---|
| ![Han Solo and Greedo at the table](docs/screenshots/bh_table.png) | Han Solo and Greedo sit at the table in the Bounty Hunter room. |
| ![Bounty Hunter mission menu](docs/screenshots/bh_menu.png) | The Bounty Hunter Missions menu, opened at the table. |
| ![Bounty Hunter mission running](docs/screenshots/bh_mission.png) | A mission in progress: the bounty hunter party and the mission timer. |

### Route to Dexter's Diner

A wooden walkway on the edge of the island outside the Cantina leads to Mos Eisley in a free roam mode (no
enemies), and from the Millennium Falcon on to Dexter's Diner, the hub of the first game.

| | |
|---|---|
| ![Walkway seen from the Cantina island](docs/screenshots/walkway_from_cantina.png) | The walkway at the far tip of the island outside the Cantina. |
| ![On the walkway](docs/screenshots/walkway_on.png) | On the walkway. Stepping onto it loads Mos Eisley. |
| ![Mos Eisley free roam](docs/screenshots/walkway_mos_eisley.png) | Mos Eisley Spaceport in free roam mode. |
| ![Millennium Falcon in the hangar](docs/screenshots/walkway_falcon.png) | The Millennium Falcon in the docking bay at the end of Mos Eisley. Boarding it loads Dexter's Diner. |
| ![Dexter's Diner](docs/screenshots/diner.png) | Dexter's Diner, with the doors to Episodes I to III. |

### Ad hoc co-op fixes and additions

Each picture shows both consoles of one co-op session, player 1 on the left and player 2 on the right.

| | |
|---|---|
| ![Co-op lobby on two consoles](docs/screenshots/coop_lobby.png) | Hosting and joining through the Wireless Lobby. Joining no longer times out on slow links, and a failed connection now ends with a message instead of a hang. |
| ![Bounty Hunter menu in co-op](docs/screenshots/coop_bh_menu.png) | The Bounty Hunter missions work in co-op: the menu opens on both consoles. |
| ![Level select in co-op](docs/screenshots/coop_dropin.png) | Both players in a level room after the second player dropped in. |
| ![Cantina crowd in co-op](docs/screenshots/coop_crowd_sync.png) | The Cantina crowd is kept in step on both consoles. |
| ![Co-op input delay option](docs/screenshots/coop_input_delay.png) | New option: Co-op Input Delay, for smoother play over slower connections. |

The network fixes are listed in [work/net_src/README.md](work/net_src/README.md): longer join timeouts, a slower
resend interval, a larger receive queue, watchdogs for stuck connects and stalled frame sync, and guards against
two crashes when the message pool or the reorder buffer is full.

### LEGO Star Wars 1 levels in the LSW2 engine

The levels of the first game are converted from the PS2 disc at build time (scenes, textures, animations,
characters, scripts, music) and run on the LSW2 PSP engine, with per-area code ported for bosses, vehicle levels,
set pieces and level endings.

| | |
|---|---|
| ![Negotiations](docs/screenshots/lsw1_negotiations_a.png) | Episode I: Negotiations |
| ![Escape from Naboo](docs/screenshots/lsw1_rescue_a.png) | Episode I: Escape from Naboo |
| ![Retake Theed Palace](docs/screenshots/lsw1_retake_a.png) | Episode I: Retake Theed Palace |
| ![Discovery on Kamino](docs/screenshots/lsw1_kamino_a.png) | Episode II: Discovery on Kamino |
| ![Jedi Battle](docs/screenshots/lsw1_jedi_b.png) | Episode II: Jedi Battle |
| ![General Grievous](docs/screenshots/lsw1_grievous_a.png) | Episode III: General Grievous |
| ![Defense of Kashyyyk](docs/screenshots/lsw1_kashyyyk_a.png) | Episode III: Defense of Kashyyyk |
| ![Ruin of the Jedi](docs/screenshots/lsw1_temple_a.png) | Episode III: Ruin of the Jedi |

The level pictures come from an earlier automated smoke test. The LSW2 tutorial hints visible in some of them
have since been removed from the LSW1 levels.

### Other additions

- LSW1 music in every LSW1 level.
- Optional HD texture variant built from the PS2 textures, for PSP models with extra memory
  ([work/hd_tex/README.md](work/hd_tex/README.md)).
- Studs collected in free roam are banked on exit.
- A "Dexter's Diner" entry in the pause menu of the Cantina and of free roam Mos Eisley loads the Diner directly.
- The build can also write the game as an ISO image for a PSP with custom firmware (`--iso`).

## Requirements

The mod needs a PSP-2000, PSP-3000 or PSP Go with extra memory enabled in the custom firmware. The PSP-1000 is not
supported. It also runs in PPSSPP.

## Building

You need your own extracted discs (LSW2 PSP ULUS-10155, LSW2 PS2 SLUS-21409, LSW1 PS2 SLUS-21083) and a few free
tools. [SETUP.md](SETUP.md) lists them and walks through the build. In short:

```
python tools/full_build.py --dev --lsw2-psp DIR --lsw2-ps2 DIR --lsw1-ps2 DIR --out OUTDIR --work WORKDIR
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

## Legal

LEGO, Star Wars and the games are the property of their owners. This repository contains no game files or
assets, apart from the screenshots on this page, which show the mod running. The reverse engineering notes
describe how the games work; files made from game data or game code are created locally by the tools and are not
committed.

Third-party material: the opcode table in `tools/allegrex_check.py` is derived from PPSSPP (GPL 2.0 or later);
`tools/atracdenc/atracdenc-0.2.3-lsw.patch` is a patch for atracdenc (LGPL 2.1); the `LSW1-PSP/` folder comes from
the LSW1-PSP project credited above.

## Status

Work in progress: expect bugs. So far everything has been tested in PPSSPP with automated checks only: it has not
been run on a real PSP, and nobody has played it through from start to finish. The current state and known limits
are in [work/lsw1_levels/STATUS.md](work/lsw1_levels/STATUS.md). Open items are tracked in the notes of each folder. To build
a test copy and help with testing, see [SETUP.md](SETUP.md).
