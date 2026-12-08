# LSW1 area code, Episode III + Bonus (areas 268-302) — condensed from the Ep3 analysis subagent

## Global
- PSP cut by name: 0x19e7bc(0, area, "cut"); lookup 0x19e708 = case-insensitive full compare vs area+0x8b0 (stride 0x100, count area+0x10a8). Cut-name form (with/without `lsw1\`) to verify in memory.
- LSW1 FUN_00241390(delay,slot,start,cnt,area) == PSP 0x11827c(f12,slot,start,cnt,area); free play 0x118228; story cut 0x1182d8(f12,slot,start,cnt,"cut"); test only 0x118140. Object array 0x387f00 (=LSW1 0x54a7a0), state bytes 0x384658 (=0x54a500).
- Boss: 0x118644(id) test; 0x1187c0(f12,id,slot,"cut") story cut; 0x118768 free play.
- Mark gadget consumed: 0x1a4a68 (func_map's 0xe0fec is wrong). memset 0x20d2a4. get anim obj FUN_001153b8 -> 0x167d0. Minikit group reveal: 0x118368(n) wrapper of 0x1d2770.
- Wrong func_map: 0x2ae740, 0x2ae8f0, 0x114e00 (not 0x167d0), 0x2b6e78, 0x2facd8, 0x1153b8.
- All LSW1 +0x1c callbacks write the stream-ahead area (PSP 0x25c428); moot because LSW1 levels are single-arena (bit 0x08). No port needed.
- Char offsets LSW1->PSP: +0x27a->+0x28e, +0x27d->+0x291, +0x6c->+0x70, +0x1a8->+0x1ac, +0x286->+0x29b, +0x1061->+0xf35, +0xf00->+0xdcc, +0x1050 id->+0xf22 (medium).
- In-level bosses use LSW2 ids: Grievous 55, Dooku 98, Palpatine 68, Yoda 5.

## Per area
| area | what | gates? | port |
|---|---|---|---|
| Dogfight_A 268 | chris.c dogfight engine (speed curve, enemy waves, checkpoints door_to_b/c); level end NOT in area code | yes? | hard; test if finishable without it; ask the owner |
| Cruiser_A 270 | starfighter1/2 shown after intro | no | trivial |
| Cruiser_C 272 | Palpatine held in chair while FreePalpatine<2; Dooku (98) hearts if DookuFight==1 | no | hearts trivial; chair medium |
| Cruiser_D 273 | lift / huge-wall chase, r2_lift reverses, crush players, restart area on death | likely | hard (0x25abb8, platform index, save flags unmapped) |
| Cruiser_F 275 | handle1+handle2 done -> 2 s -> Cruiser_Outro1 277; free play level end | YES | trivial |
| Cruiser_G 276 | coin_door SFX | no | trivial |
| Grievous_A 280 | hide rocks_02; Grievous(55) beaten -> cut ep3_generalgrievous_outro / free play end; ShowHearts HUD | YES | trivial |
| Kashyyyk_A 282 | mach_form_a1 -> minikit 0; Yoda byte after order66 cut; wookie icons HUD | no | medium |
| Kashyyyk_B 283 | carrot_poop anim done (time>1) -> minikit 0; mine effects | no | trivial / skip fx |
| Kashyyyk_C 284 | raft1 -> minikit 2 | no | trivial |
| Kashyyyk_D 285 | pod_a1 -> 2 s -> ep3_kashyyyk_outro (PORTED); boulders every 8 s | YES | done; boulders hard |
| Temple_B 290 | big_ball_a4 slot only | no | - |
| Temple_C 291 | force_end done -> cut ep3_ruinofthejedi_outro / free play end | YES | trivial |
| Bonus_A 300 | var BonusLevelComplete==1 -> goto Bonus_Status 302 (no free play branch) | YES | trivial |
| Bonus_B 301 | L/E/G/O_1..5 built in order -> LEGO_pop anim | probably | LSW2 has same start at PSP 0x124580; reuse TT's frame if found |

Cut ids: 0x4d generalgrievous_outro, 0x50 kashyyyk_order66, 0x51 kashyyyk_outro, 0x54 ruinofthejedi_outro.
