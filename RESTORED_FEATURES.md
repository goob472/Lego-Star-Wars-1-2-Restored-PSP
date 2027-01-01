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

## L and R switch through the party (story, both games)

- **In the original:** in story you switch characters only by standing in front of a party member and pressing the tag button
  (Triangle here). L and R do nothing there; in Free Play they change the character. The same in both games.
- **In this port:** an addition (#114), **off by default**: "L/R Character Switch: On/Off" in the Options menu, below Force Sparkles. With it on,
  in story R tags the next party member and L the previous one, in a fixed order, without
  walking up to them. Triangle works as before.
- **It is the game's own tag:** the same swap, sound and trails of blue light from the old character to the new one, and the
  same rules for when the player may tag.
- **Co-op:** one setting for both players, the host's; either of them can change it for both in the pause menu. A player who joins keeps his own
  saved setting for later, unless it is changed in that game. It only takes party members nobody plays; the other player's character is passed over, and
  with nobody free nothing happens. Swapping with each other stays as it was: Triangle, and the other player agrees.
- **Against saving studs with it:** the hearts stay with the player, as with every tag, so switching does not heal. The next switch is
  possible after half a second, the game's own wait. In a jump or a fall L and R do nothing, so nobody gets out of a pit that way.
- **Scope:** the whole party, however far away (Triangle reaches 0.7), such as TC-14 at the start of Negotiations. Never one a script
  keeps from being tagged or has not joined the party yet (Han and Chewbacca in the Sarlacc level; R2-D2 in the Droid Factory and C-3PO in
  the bonus level until they are found), one who rides, or one who is falling. Not while the player rides. Not in the hubs, in Free Play and Bounty Hunter
  missions, or in the vehicle levels.
- **Two players:** only party members within 3 units of one of them. Both share one camera, and the game pulls the other player along when
  one is far away.
- **Setting:** bit 1 of the option byte that holds Force Sparkles, saved with the other options.
- **Code:** `work/lsw1_levels/src/lsw1_lrtag.c`; the row and the setting are in `lsw1_fsparkle_opt.c` (`l1_opt_lr()`). To remove the switch,
  delete `lsw1_lrtag.c`, `hooks_lrtag.txt` and `game_syms_lrtag.txt`, and the row's lines there.
