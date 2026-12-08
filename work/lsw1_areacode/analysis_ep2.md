# LSW1 Episode II area code -> PSP port analysis (subagent report 2026-12-08, condensed)

## Shared
- LSW1 +1c functions here = background PRELOAD hint (DAT_003662c0 -> FUN_002533e8 async loads next area). Drop on PSP.
  Walk order: Kamino A->D->C->F->E, Factory A->B->D->E->F->G.
- Globals LSW1 -> PSP ([TT] = proven by TT's ports): cur area 0x3671a4->0x25c4a0; freeplay 0x360788->0x25c330; dt
  0x345ca8->0x25de28; var ctx 0x345dac->0x25c06c [TT]; players 0x35f4d0/d4->0x2498dc/e0 [TT]; controlled 0x35f4f0/f4->
  0x25c0fc/100 [TT]; area+0x1c0 specials->+0x144 [TT]; +0x1b8 particles->+0x13c; +0x2e8 triggers/locators->+0x26c;
  doors +0x240/+0x244 stride 0x94 -> +0x1c0/+0x1c4 stride 0xa0 [TT]; gizmo ptr array +0x250 count +0x1cc; char pos
  +0x68->+0x6c; +0x1a8->+0x1ac; +0x27a/+0x27d->+0x28e/+0x291; +0x1060/1061->+0xf34/f35; MK reveal FUN_002d1400 ->
  0x1d2770 "MK-Appear" (verified).
- Functions: 00114bd8->0x15808 FindSpecialObject[TT]; 00114e50->0x16420 show; 001150e8->0x16204[TT]; 0019e130->0x65c74[TT];
  002b7700->0x1a2704 FindBlowup[TT]; 002136c0->0xdd17c VarGet[TT]; 00213690->0xdd268 VarSet; 002133e0->0xd8658 FindTrigger;
  00213350->0xd85b4 FindLocator[TT]; 0025cea8->0x1351f8(id,1,1,1,0)[TT]; 00261a88->0x13fc14 hearts HUD[TT];
  00260158->0x13f9e4 countdown HUD; 001db8f8->0x9c9fc PlaySfx; 00291ea0->0x188c9c SetGizmoGroupState[TT];
  00296028->0x187a1c FindGizmo; 002948b0->0xf9918 GizmoTrigger; 00250a88->0x125d3c DoorTrigger[TT]; 00106a38->0x532c strcmp;
  00200cf0->0xe0fec particle[TT]; rng 0010ee90->0xfe20, 0010ecc8->0xfd44, 00240448->0x10fdd8; 00290818->0x168384[TT];
  002bce18 spawn AI char -> maybe 0x1b45e8 (GUESS).
- WRONG map entries: 002ae670 (play in-area cut), 002b6e78 (lock blowup done: +0x20|=0x100,&=~0x1000; UNMAPPED),
  00295b70 (gizmo show/hide), 0024aa10, 00244b60, 00247140; 00253640 "use door" doubtful.
- Chars: LSW1 7 jangofett -> LSW2 type 54 / our copy 342 (VERIFY which the level spawns). Jedi_B rescuees 22 PadmeClawed,
  13 anakin_padawan, 5 obiwankenobi_jedimaster. Cuts: 0x34 ep2_droidfactory_outro, 0x3b ep2_gunshipcavalry_outro.

## Gating (must port)
- Kamino_E 246 frame: Jango (char 7) defeated -> story area 248 kamino_outro1 (no delay), freeplay level end. HUD hearts
  when var ShowHearts==1 (TT Dooku pattern 0x1250a0/0x1250fc). Slave I set piece (FUN_00246330) + turrets: not gating, hard.
- Factory_G 259: blowups prison1-4 all done (+0x20&0x101) -> story: lock + play cut ep2_droidfactory_outro at once;
  freeplay: 2 s then level end. Also pins AI_ObiWan at (112.76,0.75,-10.5) with +-30 deg yaw (cosmetic), restraint sfx.
- Jedi_B 262: 7-phase arena (phase 6 skipped). Sub 0 start (3 s wait for phases>=4): P1-3 spawn 6 objective droids at
  locators phase<P>_<N>, AI "phase_droids" (P1 2 destroyer+4 Security; P2 2 destroyer+4 SBD; P3 2 SBD+4 destroyer); P4-5
  6 wave targets from spawners; P7 Jango. Vars Phase, PhaseComplete, ObjectivesLeft, RestrainPadme/Anakin/ObiWan.
  Sub 1: P1-3 done when script sets PhaseComplete==1; P4-5 all 6 killed; P7 Jango dead. Sub 2: 0.1 s, phase>6 -> story
  area 263 jedi_outro / freeplay level end. Generic off-screen spawner (gen_bdroids; luminara, shaakti once in story;
  Geonosian droid/Geonosian), freeplay rescuees "FreePlay_Rescuee" at pillars, columns -> MK 9. HARD.
  Unmapped: 002bce18 spawn, 00257b40 remove char, 00257468 cam visibility, 00230b00, 002b6d10, 00261b28 portraits.
- Gunship_A 265: lasers laser1-5,7 hazard; player vehicle progress char+0x60c > 12.1 (char+0x5e1==0) -> door
  "gunshipa_mid" (else SetNextArea(266)). Offsets unknown on PSP. MEDIUM.
- Gunship_B 266: when level clock DAT_005478a0 >= 15 s: trigger gizmo "poop", 45 s countdown (HUD via 0x13f9e4);
  12 cube_*blow blowups (11 unique) all done -> lock, 1 s, play cut ep2_gunshipcavalry_outro (freeplay level end);
  timeout -> kill both vehicles (fail). Lasers laser_a1..d2 disabled by destroying gun_X. MEDIUM.
- Kamino_C 244 disco floor: tiles dot_off/flash/select/on_NN, trigger DISCO, vars NextDiscoTile/DiscoComplete, gizmos
  disco_off/disco_on, MK 10. Probably gates if scripts read DiscoComplete (check). MEDIUM.

## Not gating
Kamino_A brush stud ejection + rain; Kamino_D 6 levers -> MK 15, vents (maybe gating, undetermined); Kamino_F rain;
Factory_B colour-mix minikit (mini_tube) + belt sfx; Factory_D bucket sfx; Factory_F laser-gate sfx.
