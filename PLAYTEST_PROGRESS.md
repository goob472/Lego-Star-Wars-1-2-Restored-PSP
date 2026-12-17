# LSW1 playtest progress

Each LSW1 chapter is played start to finish on the port, cutscenes included, until the chapter is fully playable.
Update a row as each chapter is played.

**Status key**

| Status | Meaning |
|---|---|
| ✅ Complete | Played start to finish; no blocking issues |
| 🟡 In progress | Being played; issues may be open |
| ❌ Blocked | Can't be finished; see the notes and the linked issues |
| (blank) | Not played yet |

## Episode I: The Phantom Menace

| # | Chapter | Areas | Status | Tested by | Notes |
|---|---|---|---|---|---|
| 1 | Negotiations | Negotiations_A, B, C | ✅ Complete | goob472 | 17 fixed issues ([list](#episode-i-chapter-1-negotiations)). Open, not blocking: [#85](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/85) (TC-14 on the D-pad) |
| 2 | Invasion of Naboo | Gungan_A, B, C, E | ✅ Complete | goob472 | 8 fixed issues ([list](#episode-i-chapter-2-invasion-of-naboo)) |
| 3 | Escape from Naboo | Rescue_A, B, C, E | | | |
| 4 | Mos Espa Podrace | PodRace_B, C, A | | | |
| 5 | Retake Theed Palace | Retake_A, B, D, E, F, G | | | |
| 6 | Darth Maul | L1Maul_A, B, D, E, F | | | |

## Episode II: Attack of the Clones

| # | Chapter | Areas | Status | Tested by | Notes |
|---|---|---|---|---|---|
| 1 | Discovery on Kamino | Kamino_A, C, D, E, F | | | |
| 2 | Factory Fight | Factory_A, B, D, E, F, G | | | |
| 3 | Jedi Battle | Jedi_B | | | |
| 4 | Gunship Cavalry | Gunship_A, B | | | |
| 5 | Count Dooku | L1Dooku_B, C | | | |

## Episode III: Revenge of the Sith

| # | Chapter | Areas | Status | Tested by | Notes |
|---|---|---|---|---|---|
| 1 | Battle over Coruscant | Dogfight_A | | | |
| 2 | Chancellor in Peril | Cruiser_A, B, C, D, E, F, G | | | |
| 3 | General Grievous | Grievous_A | | | |
| 4 | Defense of Kashyyyk | Kashyyyk_A, B, C, D | | | |
| 5 | Ruin of the Jedi | Temple_A, B, C | | | |
| 6 | Darth Vader | L1Vader_A, B, C | | | |

## Bonus

| # | Chapter | Areas | Status | Tested by | Notes |
|---|---|---|---|---|---|
| 1 | Bonus levels | L1Bonus_A, Bonus_B | | | |

## Issues fixed during playtesting

### Episode I, chapter 1: Negotiations

- [#21](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/21) Chapters started from the Diner skip the opening text crawl (Negotiations)
- [#22](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/22) Negotiations: the red battle droids in the first hallway do not attack the player
- [#23](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/23) Negotiations: timed purple Force levers repeat their sound and the light flickers while the timer runs
- [#24](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/24) Negotiations: droid panels do not show the required droid when the player is next to them
- [#25](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/25) TC-14 walks much more slowly than in LSW1
- [#26](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/26) Negotiations: Force on the hallway vents moves the pieces away instead of tilting them open and dropping studs
- [#27](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/27) Negotiations: no tip about reflecting shots, and deflected shots fly off at random instead of back at the droids
- [#28](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/28) Negotiations: Force glow starts in the wrong place and moves in reverse while building (low)
- [#29](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/29) Negotiations hangar: lavender tint and wrong lighting on the gate and the brown vehicle (from a distance and at certain camera angles)
- [#30](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/30) Negotiations ending cutscene: the brown vehicle is partly invisible
- [#59](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/59) Negotiations: the background music stops after the first door is broken with the Force
- [#61](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/61) Negotiations: no background music (track files not found on the ISO)
- [#62](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/62) Negotiations: TC-14's textures flicker
- [#76](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/76) Crash after "Continue Story" at the end of Negotiations (entering Gungan_Intro2)
- [#84](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/84) Negotiations: the panel tip repeats and flickers in colour during TC-14's panel cutscene
- [#86](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/86) Negotiations: skipping the text crawl with Start also skips the opening cutscene
- [#90](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/90) Negotiations: combat music doesn't play when the first door is broken open with the Force

### Episode I, chapter 2: Invasion of Naboo

- [#31](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/31) Invasion of Naboo: plants do not disappear properly after using the Force on them and look glitchy
- [#32](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/32) Invasion of Naboo: wrong vehicle models cross the screen, some without their rider droids
- [#33](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/33) Invasion of Naboo: Forcing the transport's engine does not destroy it, so the chapter cannot be finished (high priority)
- [#68](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/68) Invasion of Naboo (Gungan_A): the Kaadu crossing the path slides without animating
- [#93](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/93) Invasion of Naboo: a collected minikit isn't counted (HUD and pause menu stay at 0/10)
- [#95](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/95) Invasion of Naboo: the Jar Jar rescue cutscene never plays (obstacle cut name; LSW1 cut frame rates dropped)
- [#96](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/96) Invasion of Naboo: Jar Jar doesn't follow the player properly in the area after the rescue
- [#97](https://github.com/goob472/Lego-Star-Wars-1-2-Restored-PSP/issues/97) Invasion of Naboo: the Force on the gate does not bring the log down (Gungan_C)
