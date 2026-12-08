# Jedi_B (262, LSW1 73) — decoded (subagent report 2026-12-08, condensed)

State block 0x550dd0 (0x5fd8 bytes, zeroed at start). Records 0x5c: 0..255 generic spawn points, 256+ phase objectives.
Globals: 0x556cb4 phase, 0x556cb6 state, 0x556cb8 timer; var handles Phase / PhaseComplete / ObjectivesLeft /
RestrainPadme / RestrainAnakin / RestrainObiWan.

- State 0 (0x248d30): wait until phase+1 < 4 or timer >= 3; phase++ (6 -> 7); spawn via table 0x3c5930; set Phase,
  ObjectivesLeft = count, PhaseComplete = 0; state 1.
  - P1-3 (0x248e28): 7 chars at locators phase<P>_1..7, script phase_droids, LSW1 0x2bce18 (PSP 0x1b45e8);
    death callback char+0xed0 (PSP +0xd90) = 0x248ae8. P1 2 destroyer + 5 BattleDroid_Security; P2 2 destroyer +
    5 SuperBattleDroid; P3 2 SuperBattleDroid + 5 destroyer.
  - P4-6 (0x249008): 6 objective types assigned to generic spawn points (P4 6x Security; P5 3x Security, 3x SBD).
  - P7: nothing (level.scp spawns Jango after ep2_jedibattle_midtro).
- State 1 (0x249238 via 0x3c5950): P1-3 done when PhaseComplete == 1 (set by party.scp / freeplay_rescuee.scp after
  ObjectivesLeft == 0 -> ActivateGadget pillarNa -> ForceComplete pillarN_01blow). P4-6 when 6 kill flags set (5 s
  forced hunt). P7 when Jango (LSW1 char 7) dead / hp 0.
- State 2: 0.1 s; phase > 6 -> story idx 0x4a (Jedi_Outro 263), free play level end.
- Frame also: free-play rescuees (FreePlay_Rescuee) at the visible pillar part; Restrain* pinning; generic
  off-screen battle spawner (frustum 0x257468, gen_bdroids; Jedi 0x75, Luminara 0x6d, Shaak Ti 0x6e, Geonosians
  0x41/0x43); column minikit 9 via 0x2b6d10.
- PSP: spawn 0x1b45e8 (11 args), locator 0xd85b4(*(area+0x26c), name) 0x3c-byte records, type name -> id
  0x1ad604 + 0x1ad7c4, remove char 0x13284c, remove spawned 0xfa55c, char locator +0x3e4, on-dead +0xd90.
- func_map wrong: 0x114ee8 -> 0x1b4f60.
- Port: lsw1_area_ep2.c. P4/P5 stand-in at phase locators is PROVISIONAL (gameplay change, ask the owner).
