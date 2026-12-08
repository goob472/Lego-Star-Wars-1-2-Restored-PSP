# LSW1 AI-script commands missing on PSP (subagent report 2026-12-08, condensed). Port: work/lsw1_levels/src/lsw1_cmds.c

## PSP script ABI (verified by disassembly)
- Registered tables: conditions 0x255694 (135 x {name, eval, resolve}, null at 0x255ce8; 0x255ad8 is a junk entry),
  actions 0x255cf4 (166 x {name, fn}). Registered by 0x1ae3c8 (jal 0xc9278) / 0x1ae3bc (jal 0xc9270); lookups 0xc9138 /
  0xc91d4 (registered, then built-in 0x243c20 / 0x243e6c). Unknown names: the whole line is dropped at parse
  (0xc9f48 conditions, 0xc959c actions); a dropped line inside an `and` chain silently merges the chain.
- Resolve: plain C (aictx, arg) once per node at script setup (cur_area already the new area). Eval (call 0xcbe8c):
  a0 aictx, a1 instance, a2 creature, a3 arg, t0 resolved -> f0 (compare as float). Action (call 0xd30c8): f12 dt,
  a0 aictx, a1 instance, a2 creature, a3 argv, t0 argc, t1 first -> v0 (1 = done, 0 = call again next frame).
  Level scripts pass creature = 0. Creature -> char: **(creature+0xac); creature pos float[3] at +0x130.
- Players: P1 *(0x25c0fc), P2 *(0x25c100).
- Bare identifiers as condition names (JustComeFromE, PreviousMessage) are dropped by LSW1 too: skip.

## Door triggers (doortrigger_start blocks): the PSP engine has NO door-trigger system
16 blocks in 8 areas (Negotiations_A/C, Retake_B/E, Kamino_C/D, Kashyyyk_A/D) - doors stay locked. LSW1 parse
0x2a75d0, update 0x294650: all pads pressed (free play: freeplay_count) and force objects done -> unlock + open door,
unless no_finish mark finished. Port: generated table (tools/gen_doortriggers.py) + dt_frame in lsw1_cmds.c; pad
"pressed" = pad gizmo +0x24 != 0 (UNVERIFIED for AI characters).

## Commands
Ported: DoorOpen, GadgetActive (gizmo +0x24 != 0), PlayerOnDoorTrigger, EitherPlayerOnDoorTrigger, GoToDoorTrigger
(AI walk 0xda018, unverified), ResetDoorTrigger, SetDoorFinished, MakeExplosion (= PSP AddDebris 0x1c1954),
ForceFreeze / UsingForceFreeze (PROVISIONAL timed stand-in without the player freeze; Cruiser_C Dooku soft-locks
without them). SetDefensive -> CanDefend alias behind L1_SETDEFENSIVE_ALIAS (needs OK).
Not ported: podrace race AI (CreatePod, FollowSpline, FollowSock, RaceOpponent, RaceLap, SetLapTime, SetPlayType,
UseCurrentSpeed, Sebulba, MushroomCollapse: LSW1 pod subsystem ~8 KB code, weeks), coin droid (CanCollectCoins,
CollectedCount, LocatedCollectable, GoToCollectable, DumpCollectables), BoulderSection, SetFormationCommander.
Skipped: ResetTime (typo, LSW1 drops it too), JustComeFromE, PreviousMessage, DXontPush, RXeferenceScript.
