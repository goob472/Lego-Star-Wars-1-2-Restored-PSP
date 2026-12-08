import sys,json; sys.path.insert(0,'/tmp/bp/scripts'); import sheet
G='/tmp/bp/u/work/ps2_extract/levels/'
J=[
('01_tatooine_e_lever_bridge','episode_iv/tatooine/tatooine_e/tatooine_e','bridge_final0[1-3]','Tatooine E: big lever bridge (Tatooine)','bridge_final01-03, the 3 sections as placed in the level'),
('02_tatooine_c_box_bridge','episode_iv/tatooine/tatooine_c/tatooine_c','box_push_01','Tatooine C: box bridge (Tatooine)','box_push_01: a sandstone block you push into the gap (boxbridge_terr is only its invisible collision)'),
('04_endor_a_bridge_01','episode_vi/endorbattle/endorbattle_a/endorbattle_a','bridge_01','Endor A: wooden walkway 1','bridge_01, stored upright as in the level file (it is lowered in game)'),
('05_endor_a_bridge_02','episode_vi/endorbattle/endorbattle_a/endorbattle_a','bridge_02','Endor A: wooden walkway 2 (lever bridge)','bridge_02, stored upright as in the level file (the lever lowers it)'),
('06_endor_d_built_bridge','episode_vi/endorbattle/endorbattle_d/endorbattle_d','bridge1_\\d+_end','Endor D: buildable bridge (built state)','bridge1_01_end .. bridge1_16_end'),
('07_dagobah_a_bridge','episode_v/dagobah/dagobah_a/dagobah_a','bridge_0[1-3]','Dagobah A: bridge','bridge_01-03'),
('09_dagobah_c_cog_bridge','episode_v/dagobah/dagobah_c/dagobah_c','bridge_(\\d+|cog)','Dagobah C: cog bridge','bridge_1-24 + bridge_cog'),
('11_dagobah_e_force_bridge','episode_v/dagobah/dagobah_e/dagobah_e','Bridge_A','Dagobah E: Bridge_A','Bridge_A (whole piece)'),
('13_cloudcity_escape_c_bridge','episode_v/cloudcityescape/cloudcityescape_c/cloudcityescape_c','bridge_[1-4]','Cloud City Escape C: metal bridge','bridge_1-4, in their stored (raised) positions'),
('14_cloudcity_trap_a_bridge','episode_v/cloudcitytrap/cloudcitytrap_a/cloudcitytrap_a','bridge_[12]','Cloud City Trap A: bridge','bridge_1, bridge_2, in their stored (raised) positions'),
('15_cloudcity_trap_b_bridge','episode_v/cloudcitytrap/cloudcitytrap_b/cloudcitytrap_b','bridge_\\d+','Cloud City Trap B: buildable bridge','bridge_1-23, in their stored positions'),
('16_deathstar_rescue_b_bridge','episode_iv/deathstarrescue/deathstarrescue_b/deathstarrescue_b','bridge1_built','Death Star Rescue B: bridge (built)','bridge1_built'),
('17_deathstar_rescue_c_spin_bridge','episode_iv/deathstarrescue/deathstarrescue_c/deathstarrescue_c','spin_bridge','Death Star Rescue C: spinning bridge','spin_bridge'),
('18_blockade_runner_b_bridge','episode_iv/blockaderunner/blockaderunner_b/blockaderunner_b','bridge_1','Blockade Runner B: bridge','bridge_1'),
]
only=sys.argv[1:]
res=[]
for o,g,p,t,s in J:
    if only and not any(o.startswith(x) for x in only): continue
    try: r=sheet.make(G+g+'.gsc',p,t,s,'/tmp/bp/out/'+o+'.png')
    except Exception as e: print('ERR',o,e); r=None
    if r: res.append(r)
json.dump(res,open('/tmp/bp/out/index.json','w'),indent=1)
