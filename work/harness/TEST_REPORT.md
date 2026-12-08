# BH mod live test report (partial, stopped by coordinator)

Clients: both PPSSPP instances running the patched game (work\testgame\LSW2_BH), left running. No crashes were observed. No input was sent after the stop request.

## Results
- A. Find BH room / open menu: BLOCKED (not found). About 20 harness actions used. The BH pad was never located, so the menu was never opened.
- B. Mission 1 load, countdown, target icon: NOT RUN (depends on A).
- C. Win / time-out path: NOT RUN.
- D. Completed marker in menu: NOT RUN.
- E. Co-op lobby: NOT RUN.

## Observations in the Cantina (player 1 = Leia, player 2 = white-helmet rebel; Cantina HUD shows timer and 0.0% at start)
- Shots are in work\harness\shots (prefixes a0, a1, b1..b9, c1; the c1 shot was taken but not viewed).
- Walking toward the bar and pressing up/"down" (stick Y=+1) on the bar side steps onto a shop pad (Hints / Characters / Extras counter). This opened a normal shop menu with "Exit / Select" prompts (202155_b1_p1.png). Circle exits it. This is not the BH menu.
- Camera is a fixed, low-angle one with a low curved bar wall in the foreground, so the layout is hard to read. The room is ring-shaped around the bar.
- Doors seen along the back wall: a large tan shutter door marked with a "VI" episode plate, and, to its left and right, two smaller dark arched doorways with a blue plate showing a down-arrow and no episode numeral (202210_b2_p1.png, 202401_b9_p1.png). These look like the best candidates for the bounty door or other side rooms, but I did not enter either.
- Directions from the start (Leia beside the bar): walking away from the camera (stick Y=-1) with a slight right (X about +0.2..+0.7) brings you along the back wall toward the right-hand down-arrow doorway beside a white round table. I never got through it. Not confirmed to be the BH room.
- spec_menu.md notes the BH door may be locked until all bounty hunter characters are unlocked (the PSP dropped that test, so it should open like a normal door).

## Bugs
None confirmed. Open question for the owner: whether the terrain type 0x14 pad exists in the PSP map.ter (spec_menu.md section on risks flags this as likely to prevent the menu from ever opening).
