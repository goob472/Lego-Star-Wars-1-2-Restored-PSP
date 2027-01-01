# Restored features

The LSW1 port follows the original game as closely as possible. This file lists the deliberate exceptions: features whose
parts ship in LSW1 but do not work there, and which this port completes.

## Power droids collect studs (Negotiations, first area)

- **In the original:** the droid's script has a full routine: find a stud, run to it, pick it up, carry it to the recycle
  bin, drop it, start again. The script turns on a "can collect coins" setting, but no code ever reads it, and the check
  for placed studs only lets player-controlled characters through. So the droid runs to a stud and stands on it for good.
  Whether that was a bug or a late cut is not known. This comes from reading LSW1's PS2 code, not from watching a PS2.
- **In this port:** the setting works. A droid takes the silver stud it was heading for and recycles it, one per trip.
  The stud is gone for the player, as the routine implies, so it counts against True Jedi if you wait too long.
- **Scope:** only characters whose script turns the setting on (only these droids). No cost for anything else.
- **Known limit:** after a while a droid can halt, at a stud it cannot reach or against a doorway. Pathfinding, not the
  pickup.
- **Code:** `droid_collect()` in `work/lsw1_levels/src/lsw1_cmds2.c`. To go back to the original behaviour, remove its call in
  `l1a2_goto_collect_c()` and the "somebody else took it" line in `l1c2_located_c()`.

## Force Sparkles option (all levels, title screen)

- **In the original:** LSW2 draws a sparkle on Force objects. LSW1's PS2 game update has no call to that pass, so
  LSW1 most likely had no sparkle (read from the code, not checked on a PS2). Neither game lets you turn it off.
- **In this port:** an addition, not a restoration. The Options menu gets a "Force Sparkles: On/Off" row below Co-op
  Input Delay. Off removes the sparkle in every level, LSW2's and LSW1's.
- **Scope:** On by default. The setting is stored in a spare byte of the saved option block (old saves read On).
  Back discards a change and Accept keeps it, like the other rows. Off skips only the sparkle spawn, so co-op consoles
  with different settings stay in step.
- **Code:** `work/lsw1_levels/src/lsw1_fsparkle_opt.c`, through the `opt_extra_*` rows in `work/net_src/net_delay.c`
  (first proposed in PR #44). To remove it, delete `lsw1_fsparkle_opt.c`, `hooks_fsparkle_opt.txt` and
  `game_syms_fsparkle_opt.txt`; with no extra rows the Options menu is as before.

## Start skips the credits (end of an episode, LSW1 and LSW2)

- **In the original:** the credits after an episode run their full length (LSW2 PSP: 360 seconds; the port's LSW1
  credits: 120). LSW2 PSP's credits screen already ends early on one input of its menu (the same path as the timer
  running out), but Start does nothing there.
- **In this port:** an addition (#130). Start ends the credits through that same path: the fade out, then the same next
  step as when the credits end on their own (Dexter's Diner after an LSW1 ending, the Cantina after LSW2's), so the
  ending's saves and unlocks are unchanged.
- **Scope:** Start is ignored for the first 3 seconds of the credits, and only a new press counts, so a Start still
  held or pressed during the cut-scene before does not skip them.
- **Code:** `lsw1_credits_update()` in `work/lsw1_levels/src/lsw1_credits.c` (`word 0x0024a890` in `hooks_credits.txt`).
  To remove it, delete that function and the `word` line.

## Characters of both games in both hubs (Cantina and Dexter's Diner)

- **In the original:** each hub has the unlocked characters of its own game walking about. On the PS2, LSW2's Cantina leaves out the characters of
  the first game.
- **In this port:** an addition (#145). Whoever is unlocked in either game can come into both hubs. Each character is there once: one who is
  unlocked in both games comes as his own self of that hub's game, LSW1's in the Diner, LSW2's in the Cantina.
- **Scope:** only who walks about. The shops of both hubs, their prices, the character lists, what is unlocked and the percentage are
  unchanged. A guest who is locked in LSW2 can be taken over in the Cantina, but not into LSW2's Free Play: as the computer's partner his LSW1 self
  goes instead, and a player who is that guest starts on an unlocked character of the list. Vehicles and minikit models stay out, and so does LSW1's Droideka in the Diner, as in LSW1.
- **Code:** `bh_crowd_can()` in `work/bh_src/bh_crowd.c` (Cantina) and `guest()` in `work/lsw1_levels/src/lsw1_crowd.c` (Diner). To go back, let
  `lsw1_twin_state()` return 0 and `guest()` refuse numbers below 242.
