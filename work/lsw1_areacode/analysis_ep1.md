# LSW1 Episode I area code -> PSP port analysis (subagent report 2026-12-08, condensed)

## Shared
- LSW1 +0x1c (PSP +0x20) = background preload of the neighbour area (DAT_003662c0 -> FUN_002533e8). PSP does it
  generically: 0xf5090 calls slot +0x20, then 0x128d14 scans table 0x38bf40 rows {area, A, B, pad} (count 0x25e0c0),
  0x118808(A,B,NULL) side test vs line at level+0x1160 -> 0x25c428 (0x25c42c override); free play swaps flag-0x20 areas
  for the status area. Not gating; data only (check our ids get rows / level .txt streaming chain).
- Offsets: level +0x1c0/+0x1b8/+0x1bc/+0x2e8/+0x1914/+0x198 -> +0x144/+0x13c/+0x140/+0x26c/+0x1160/+0x11c; char +0x6c/
  +0x27a/+0x27d -> +0x70/+0x28e/+0x291; char +0x288 (trigger mask bit) -> +0x29d (64-bit mask trigger +0x30/+0x34).
  Special anim control *(*(inst+0x40)+0x48) (+0x50&1 playing, +0x4c time) ~ 0x167d0(&special); position 0x15c50.
  Blowup +0x20 flags (bit1 destroyed, 0x100 removed) same on PSP.
- Functions: 002d1400(n) reveal pickup group -> 0x1d2770; 00114db0->0x20d3ac?; 00114f58->0x16204?; 001d8e90->0x9bf08;
  001dba80->0x9c96c loop sfx; 002ae8f0 get in-area cut instance -> 0xfa7c (0.97); 00173450 snap cut end -> 0x46224?;
  00235920/00231620 shake/rumble -> 0x1068e8/0x1ddbfc; 00250a88 exit door handler -> 0x125d3c; 00231868/00256fb0 ->
  0xff4d4/0x12ffd4. UNMAPPED: 00292bf0 complete force object, 002b7c40/002b7a40 blowup<->special link, 002b6d10 ordered
  statue puzzle, hint system 00260b58/261ee8/261f08/261fa8, 00261b28 icon HUD (~0x13fd9c), 00172eb0.
- Wrong map: 002b6e78->e0fec, 00261fa8->130790, 002e2510->13f444, 00290818->1ee254 (TT uses 0x168384).
- Chars: 2 battledroid 332(62); 9 jarjarbinks 307(94); 11 gungan 243; 31 STAP 248; 46 Kaadu 259; 52 Falumpaset 265.
  Areas LSW1 idx -> ours: 2->199 3->200 4->201 5->202 6->203 8..13->205..210 17..22->214..219 27->224 28->225 29->226
  30->227 36..43->233..240.

## Gating
- PODRACE (B 224 -> C 225 -> A 226, 3 laps): laps + ending live in LSW1's exit-door handler FUN_00250a88 (not in area
  callbacks): door PodRace_A -> PodRace_B does lap++; on lap 3 goes to podrace_outro1 (227) / free play level end.
  FUN_002504d8 resets lap=1 at level start. Minimum port: own lap counter; on lap 3 retarget PodRace_A's exit door
  (door list level+0x1c0 stride 0xa0, target short +0x80) to 227, or redirect NEXT_LEVEL. No position ranking.
  Optional/hard: lap timer + fail (race block level+0x192c, keys laptime/maxlaptime/increment/nattempts_per_increment),
  countdown sfx, mines, tusken snipers, mushroom (B, lap 2) / avalanche (C) set pieces, cuts 0x1a tusken 0x1b sebulba,
  HUD 0x2e1fc8. Engine switch FUN_0023ac70 handles collapsing_mush / avalanche states per lap.
- Retake_G 238: object "r2_door_01" (0x296028 -> PSP 0x187a1c gizmo list) gets flag 0x20 at +0x18 -> 3 s -> story 239
  retake_outro / free play level end. PSP flag offset unknown. Also HUD guard icons (TotalGuards/GuardsToRescue).
- Gungan_B 206 (likely): columns column1..4 completed by FUN_00292bf0 when a player (Jar Jar high jump?) has +0x200
  bit39, +0x5e1==1, +0x60c > 5.245/5.71/6.10/7.80. Hint 0x275 via trigger JarJarHint. Verify in game first.
- Retake_F 237 (maybe): platform1..3 blowup<->special links sync. Verify in game.

## Not gating
NegA pickups groups 0/1 (handles) + coin door sfx; NegB/C force-field loop sfx; GunA pickups 0/1, wildlife/droid
spawner (Kaadu, gungan, Falumpaset, battledroid, STAP at origin_%d -> target_%d), tree fx; GunE statue puzzle -> group 27;
RescC/RetD/RetE sounds; RescE nipple force objects; RetB statue -> group 10, window links.
