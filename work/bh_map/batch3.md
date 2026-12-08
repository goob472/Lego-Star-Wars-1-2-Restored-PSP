# batch3 BH diff (6 functions)

GLOBAL NOTE (affects every section): the PSP build still HAS the BH flag. PS2 DAT_005f5518 == PSP DAT_0025c324 (absolute form) == PSP iGpffff9abc (gp-relative form, appears in 000f58e0 and 001d3988).
Evidence: 001d2770 `(DAT_0025c328==0)&&(DAT_0025c324==0)` vs PS2 `(DAT_003eba38==0)&&(DAT_005f5518==0)`; PSP setters 00110730 (=1) / 00110764 (=param, 3 -> "MK-Panel") mirror PS2 0036dea8 (=1) / 0036df00 (=param, 3 -> 0x465020 "MK-Panel"); both flags are adjacent words in both builds (9abc/9ac0 = 25c324/25c328). Confidence: high.
Companion: PS2 DAT_003eba38 == PSP DAT_0025c328 == iGpffff9ac0. PS2 DAT_003eba40 (freeplay) == PSP DAT_0025c330.
So "compiled out" is only partly true: the flag, its setters, the timer, the 0x10-level-flag clear and many gates survive on PSP. What is missing is listed per function below.
Other offsets seen: PS2 DAT_005f5514 (pointer to mission record, &DAT_003f8470 + n*0xc, fields +0x12 char index) has NO PSP counterpart; PSP 00110730 takes no argument and the per-level timer limit is read from `(&DAT_0036ea28)[*(PTR_DAT_0025c4a0+0x120)*3]` instead.

## PS2 00247098 -> PSP 000f58e0
Match: same function (main level-load/"NewLevel" loop; PS2 size 5836, PSP 6152). Confidence: medium-high. Evidence: same sequence cVar10/cVar8 from level table +0x6c/+0x70 stride -> clear 003eba38 (PSP uGpffff9ac0); 0x1c level special-case; FUN_0027ef70 -> FUN_0012e338 (func_map 0.77, and 0012e338 itself references the flag); FUN_0029d4d8 -> FUN_001475cc (both called with level,1); PSP string "NewLevel". func_map 0.85 agrees.
Flag uses:
- PS2 line 317: `if (DAT_003f1e8c == -1 || (&DAT_003f1288)[lvl*0x6c] == -1 || ((&DAT_003f127a)[lvl*0x6c] & 0x10) == 0) { DAT_005f5518 = 0; }` -> BH mode is cleared when the level being loaded is not flagged 0x10 in the level table (i.e. only BH-capable levels keep it).
  PSP: PRESENT. `if (iGpffff9bdc==-1) {LAB_000f5fc8: uGpffff9abc = 0;} else if ((&DAT_00252418)[lvl*0x70]==-1) uGpffff9abc=0; else if (((&DAT_0025240a)[lvl*0x70] & 0x10)==0) goto LAB_000f5fc8;` located right after `uGpffff97b8 = 0;` (PS2 `DAT_003e4b58 = 0;`) and before `FUN_000f4844(0)` (PS2 FUN_00245b50 area / FUN_0027ef70 call). Same bit 0x10; level record stride 0x6c -> 0x70, flags byte +0x12 still at (+0x12 from 0x...).
- No other flag use in this function. Nothing removed.
BH-only callees/globals: none inside this function. (Neighbour 003eba38 clear -> uGpffff9ac0 = 0 also present.)
Class: gate.

## PS2 00265120 -> PSP 001149cc
Match: same function (end-of-level-setup / per-player anim-set selection; PS2 2616 bytes, PSP 2420). Confidence: high. Evidence: same 0x1c-vs-0x20 `0xb0`, DAT_003eb970 bitmask (PSP DAT_0025c2f8) blocks (&1,&2,&4,&0x10,&0x20), "Freeplay"/"party" strings, FUN_00222f98 -> FUN_000cba2c, loop of 8 players at PSP &DAT_002498dc (PS2 &DAT_003e9278).
Flag uses (2):
1. PS2 ~l.121: inside the per-player loop `if (DAT_003eba40 == 0) { if (DAT_005f5518 != 0) { pcVar7 = s_Mission_00455bf8; goto LAB_00265520; } ...weapon-name lookup... } else { pcVar7 = "Freeplay"; LAB_00265520: if (FUN_00228928(anim_tbl,pcVar7,0,1,0)!=0) use pcVar7; else try "party", else "GeneralParty"(0x455be8) }`
   Plain words: in BH mode each player's animation/behaviour set is looked up as "Mission" (falling back to "party", then "GeneralParty") instead of the per-weapon name (Blaster etc.) that normal story mode uses.
   PSP: REMOVED, no trace and no "Mission" string in dump_psp. PSP shape is `if (DAT_0025c330 == 0) { lookup (*(*piVar6+100)+0xc) name ... "NoWeapon"/"Blaster"/local_3c ...; "party"/"GeneralParty" } else { "Freeplay" -> "party" -> "GeneralParty" }`. The removed branch sits as a new first test inside `if (DAT_0025c330 == 0) {` right after `FUN_000f8cd0();` (PS2 FUN_00249c88): `if (DAT_0025c324 != 0) { name="Mission"; goto the same "Freeplay" fallback block (iVar4 = FUN_000c9314(*(PTR+0x26c),name,0,1,0) ...) }`. Note the shared fallback label means PSP's "Freeplay" else-branch (lines ~164-179) would need the string pointer turned into a variable.
2. PS2 ~l.167: `if (DAT_003eba40 == 0 && DAT_005f5518 == 0 && *(int*)(*piVar11+0xbe4) == 0 && FUN_00222e70(player+0x2b8,"InActive") != 0) player->flags(+0x208) &= ~0x100000000000;`  (don't clear that bit in BH mode).
   PSP: `if (((DAT_0025c330 == 0) && (*(int *)(*piVar6 + 0xbe4) == 0)) && (FUN_000cbc24(*piVar6+0x2b8,"InActive") != 0)) *(uint*)(*piVar6+0x20c) &= 0xffffefff;` -> the `DAT_0025c324 == 0` term is missing (insert between the DAT_0025c330 and 0xbe4 tests).
BH-only callees/globals: none new (uses "Mission" string only; no PSP match for that string). Offsets: PS2 +0x274 (anim table) = PSP +0x26c; PS2 player +0x208 (u64) = PSP +0x20c (u32, bit 0x100000000000>>? becomes 0x1000 i.e. 0xffffefff); +0xbe4 same; player array 8 slots both; PS2 PTR+0x118 = 1 final store also present in PSP.
Class: gate (two flag checks, one selects a string).

## PS2 0033bee8 -> PSP 001d2770
Match: same function ("MK-Appear": spawn-appear effect for minikit-like entries of id param_1 in three 0x34-stride arrays; PS2 436, PSP 392). Confidence: high (string 0x463570 = "MK-Appear" by call shape; FUN_0021f790 -> FUN_000e0fec, FUN_001ee658 -> FUN_0009c9fc("MK-Appear")). func_map 0.87 agrees.
Flag uses:
- PS2 l.8: `if ((DAT_003eba38 == 0) && (DAT_005f5518 == 0)) { ...three loops... }` -> in BH mode (or the 003eba38 mode) the whole "appear" effect is skipped.
  PSP: PRESENT, identical: `if ((DAT_0025c328 == 0) && (DAT_0025c324 == 0)) {`. Nothing removed.
Offsets: PTR_DAT +0x10f0/+0x10f4/+0x1104 and counts +0x1118/+0x111c/+0x112c on PS2 = +0x10e8/+0x10ec/+0x10fc and +0x1110/+0x1114/+0x1124 on PSP (all -8). Entry stride 0x34 same.
BH-only callees/globals: none.
Class: gate.

## PS2 0033b1e8 -> PSP 001d3988
Match: same function (per-frame update of collectible entries, ends with "MK-Loop" 0x463550; PS2 1440, PSP 1584). Confidence: high. Evidence: same -0.1 float compare, 100000.0 nearest search, +0x2e/+0x32/+0x2d/+0x2a entry fields, FUN_0033c950 -> FUN_001d26b0, FUN_0021f660 -> FUN_000e0cd4, FUN_0021f948 -> FUN_000e1338, FUN_001abfa0 -> FUN_0006d090. func_map 0.94 agrees.
Flag uses:
- PS2 l.34: `if (DAT_005f5518 != 0) { return; }` (right after `if (*(int*)(param_1+0x10d4) != 0) return;`) -> in BH mode the collectibles are neither updated nor drawn/animated (they are hidden/inactive).
  PSP: NOT a plain early return. PSP has the flag but uses it differently inside the loop: `if ((iGpffff9ac0 == 0) || (type not in {4,5,9})) { if (iGpffff9abc == 0) { if (type != 9) {...normal update...} } else if (type == 9) {...same update body...} }`. So with the BH flag set PSP skips every type except type 9 (and skips type 9 when not in BH); PS2 skips everything and never processes type 9 at all (`!= 9` test). Meaning of type 9 on PSP: unclear (not used on PS2 in this function; likely PSP-only or BH-target pickups; need another function to tell). Missing trace of the PS2 early return: it would sit between `if (*(int *)(param_1 + 0x10cc) != 0) return;` and `fVar11 = 100000.0;` as `if (iGpffff9abc != 0) return;`. Whether restoring PS2 behaviour (return) or keeping the PSP type-9 handling is right is a decision, not something the code settles.
- Related, non-flag difference: PS2 uses DAT_003eba38 as `(DAT_003eba38==0 || 1 < type-4) && type != 9` (types 4,5 skipped when set); PSP `(iGpffff9ac0==0 || type not 4,5,9)`.
Offsets: param_1 +0x10d4 (PS2) = +0x10cc (PSP); +0x13c, +0x120 equal; entry layout equal; PS2 flag table (&DAT_003f538a)[t*0x34]&1 = PSP (&DAT_00256292)[t*0x34].
BH-only callees/globals: none identified (only the flag).
Class: gate (with a PSP-side variant; behaviour on PSP unclear, see above).

## PS2 003413e8 -> PSP 001d8cf0   (NOT 00142230: func_map candidate is WRONG)
Match: func_map gives 00142230, which is the HUD fade-in/out function that this one CALLS (001d8cf0 calls 00142230 at its end). The real counterpart is PSP 001d8cf0 (func_map has it matched to PS2 002571d0 at 0.93, which looks wrong: 002571d0 has different callees 0010d7a0/0010d7b0/00256730; I did not check further). Evidence for 001d8cf0: per-frame timer-tick function; `& 2` and `& 0x200` flag tests on (*(PTR+300))+4; the `36000.0 <` clamp; `+0x124 != -1` counter add; `DAT_005f5518 == 1` block that ends with FUN_0036df00(3) = PSP `DAT_0025c324 == 1 ... FUN_00110764(3)`; callees map 1:1 (FUN_0036df00->00110764, FUN_0026a5b8->0010fdd8, FUN_002936c8->00141384, FUN_00341dc8->001d8c54, tick helper inlined on PS2 -> 001d8c90 on PSP). Confidence: high. (PS2 1972 vs PSP 708 bytes because PSP uses the 001d8c90 helper.)
Flag uses (PS2 one, line 100):
- PS2: `if (((DAT_005f5518 == 1) && (*(int*)(PTR+0x120) != -1)) && ((*(byte*)(*(int*)(PTR+0x130)+0x2a) & 0x10) != 0)) { fVar4 = *(float*)(&DAT_005bb9ec + *(char*)(DAT_005f5514+0x12)*4); if (fVar4 == 0.0) fVar4 = (float)(int)*(short*)(&DAT_003f8480 + *(char*)(DAT_005f5514+0x12)*0x18); tick timer DAT_005f5530/34/38/3c by frame dt; if (fVar4 <= DAT_005f5530) FUN_0036df00(3); }`
  Plain words: BH countdown/stopwatch: while BH mission active in a level whose record has bit 0x10, advance the mission timer; when it reaches the mission time limit (per-mission override table, else table default) end the mission via FUN_0036df00(3) (fail/finish, shows MK-Panel).
  PSP: PRESENT in 001d8cf0, same place (after the `& 0x200` / 36000.0 block, before FUN_00141384): `if ((DAT_0025c324==1) && (+0x120 != -1) && (*(byte*)(*(+0x130)+0x2e) & 0x10) != 0 && (FUN_001d8c90(&DAT_00384668), (float)(&DAT_0036ea28)[lvl*3] <= *(float*)(0x380000+0x4668))) FUN_00110764(3);`. Differences: record byte +0x2a (PS2) -> +0x2e (PSP); timer struct 0x5f5530 -> 0x384668 (ticked by helper 001d8c90); limit comes from `DAT_0036ea28[level*3]` (indexed by +0x120 level) instead of the per-mission DAT_005f5514 record + override table DAT_005bb9ec/DAT_003f8480; the PS2 mission-index (DAT_005f5514) lookup is gone.
- Also in PSP 00142230 (the wrongly matched function, HUD): `DAT_0025c324` used at 3 spots (`DAT_0025e134 = DAT_0025ce5c + 1.0`; `fVar7 *= (1.0 - DAT_0025c768)` when DAT_0025c6fc!=0; `if (DAT_0025c324==0) {...}` guarding minikit/HUD fade-ins) - these are the HUD side of BH and are present; PS2 equivalent is a different function (not in this batch).
BH-only callees/globals: FUN_0036df00 (-> PSP 00110764, present), FUN_0036dea8 (-> 00110730, present), DAT_005f5530..3c timer (-> DAT_00384668), DAT_005f5514 mission record pointer (no PSP match), table DAT_003f8470/3f8480/005bb9ec (no PSP match; replaced by DAT_0036ea28).
Class: logic (real timer/limit behaviour), but already present in PSP; only the per-mission table is missing.

## PS2 002615e0 -> PSP 0010cc44
Match: same function (pause/main-menu item-activate handler; PS2 396, PSP 460). Confidence: high. Evidence: `param_1+0x68`/`+0x34` selection, FUN_001eb9e8 -> FUN_0009bf08 string "MenuSelect" (0x452bd0) and "MenuNoEntry" (0x452c08), FUN_002081d8 -> FUN_000c2738 with args 6,7,8,9, FUN_00289698 -> FUN_00133048 with the 8-slot player clear of bit 0x40000(0xfffbffff). func_map 0.88 agrees. PSP adds a call FUN_0010c674() and a `FUN_00209094()/+0x120==0x1c` branch (sets DAT_0025c258=1, FUN_000c2738(10,..)) that PS2 lacks (PSP-only, not BH).
Flag uses:
- PS2 l.54: in the `iVar3 == 2` item (when DAT_003e4b98==0): `if ((DAT_003eba38 != 0) || (DAT_005f5518 != 0)) { sound = "MenuNoEntry"; return; } uVar4 = 7; ... FUN_002081d8(7,-1,-1)` -> in BH mode (or the other mode) this menu entry is refused with the "no entry" sound instead of opening screen 7.
  PSP: PRESENT, same: `else if ((DAT_0025c060==0) && (iVar7=3, iVar4==2)) { if (DAT_0025c324==0 && DAT_0025c328==0) FUN_000c2738(7,0xffffffff,0xffffffff); else sound="MenuNoEntry"; }`. Nothing removed.
BH-only callees/globals: none.
Class: gate.

## Summary
- Key finding: PSP did NOT compile the BH flag out: PS2 DAT_005f5518 = PSP DAT_0025c324 / iGpffff9abc, with setters 00110730/00110764, the timer in 001d8cf0, level clear in 000f58e0 and gates in 001d2770, 0010cc44 all present.
- Genuinely missing in this batch: (1) 001149cc "Mission" anim-set lookup plus the `DAT_0025c324==0` term in the "InActive" test; (2) 001d3988 early return for BH (PSP instead has a type-9-only variant, unclear meaning); (3) the per-mission record DAT_005f5514 / tables DAT_003f8470, DAT_003f8480, DAT_005bb9ec (PSP uses DAT_0036ea28[level*3]).
- func_map error: PS2 003413e8 should map to PSP 001d8cf0 (not 00142230, which is its callee); PS2 002571d0 -> 001d8cf0 is probably wrong too.
- Offsets: most struct fields shift -8 on PSP (+0x10f0->+0x10e8, +0x274->+0x26c, +0x10d4->+0x10cc, +0x118/+0x11c/+0x120 mixed); level-table stride 0x6c->0x70; some u64 flags became u32.
