"""Issue #153: LSW1 area-entry cuts. PASS/FAIL, no emulator.

LSW1's area record names a cut to play when the area is entered: the low byte of +0x38 is an index into the cut table
(0xff = none), played once per level by 0x2acf84 -> 0x2adf00. lsw1_setpiece.c (l1s_entry_cuts) starts the same cut on
the PSP. This checks that its table matches LSW1 for every ported play area: same areas, same cut names, and that
LSW1 plays the cut only when it is in the area's own cut list (+0x28; 0x2adf00 returns otherwise): such a cut is
listed and must stay out of the table (Temple_A names ep3_ruinofthejedi_intro2, which Temple_Intro2 plays).
Cut-type and status areas are left out (their cuts play through level_intro / the status scene).
  python work/lsw1_levels/tools/audit_entry_cuts.py [SLUS_210.83]   (needs work/lsw1_levels/build/manifest.json)
"""
import json, os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
import l1elf

elf = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, '..', 'LEGO Star Wars 1 - PS2', 'SLUS_210.83')
l1elf.load(elf)
cuts = l1elf.cut_table()
man = json.load(open(os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'manifest.json')))
port = {a['lsw1_name'].lower(): a for a in man['areas'] if a.get('lsw1_name')}

src = open(os.path.join(ROOT, 'work', 'lsw1_levels', 'src', 'lsw1_setpiece.c'), 'rb').read().decode('latin-1')
block = re.search(r'l1s_entry_cuts\[\]\s*=\s*\{(.*?)\n\};', src, re.S)
if not block: sys.exit('FAIL: l1s_entry_cuts not found in lsw1_setpiece.c')
table = {int(a): c.lower() for a, c in re.findall(r'\{\s*(\d+)\s*,\s*"([^"]+)"\s*\}', block.group(1))}

want, bad = {}, []
for a in l1elf.area_table():
    w = struct.unpack('<42I', bytes.fromhex(a['raw']))
    idx = w[14] & 0xff
    p = port.get(a['name'].lower())
    if idx == 0xff or not p: continue
    if p['flags'] & 0x60: continue                      # 0x20 cut area, 0x40 status area
    name = cuts[idx]['name'].split('\\')[-1].lower()
    in_list = idx in l1elf.area_cuts(a['raw'])
    print('%-16s area %3d  cut 0x%02x %-32s %s' % (a['name'], p['id'], idx, name, '' if in_list else '(not in its cut list: LSW1 plays nothing)'))
    if in_list: want[p['id']] = name

for i in sorted(set(want) | set(table)):
    if want.get(i) != table.get(i):
        bad.append('area %d: LSW1 %s, lsw1_setpiece.c %s' % (i, want.get(i), table.get(i)))
print('%d entry cuts, table %d rows' % (len(want), len(table)))
for b in bad: print('FAIL', b)
print('PASS' if not bad else 'FAIL')
sys.exit(1 if bad else 0)
