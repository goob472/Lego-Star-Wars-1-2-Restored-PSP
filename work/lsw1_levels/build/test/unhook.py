"""unhook.py VARIANT group...: VARIANT = hard-linked copy of the test game whose BOOT has the named hooks_<group>.txt sites set back to stock."""
import os, re, struct, sys, shutil, subprocess
R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')); os.chdir(R)
v = 'work/lsw1_levels/build/' + sys.argv[1]; N = 'work/testgame/LSW2_LSW1_levels'
if not os.path.isdir(v): shutil.copytree(N, v, copy_function=os.link)
b = bytearray(open(N + '/PSP_GAME/SYSDIR/BOOT.BIN', 'rb').read()); s = open('PSP_UNPACKED_BACKUP/PSP_GAME/SYSDIR/BOOT.BIN', 'rb').read(); k = 0
for g in sys.argv[2:]:
    only = None
    if '@' in g: g, only = g.split('@')
    for l in open('work/lsw1_levels/src/hooks_%s.txt' % g):
        m = re.match(r'(hook|wrap|jal|word|replace)\s+0x([0-9a-fA-F]+)', l)
        if not m: continue
        a = int(m.group(2), 16)
        if only and a != int(only, 16): continue
        o = a + 0x74; w, = struct.unpack_from('<I', s, o)
        if m.group(1) not in ('wrap', 'jal') or w >> 26 != 3: print('skip', l.strip()[:60]); continue
        t = (((w & 0x3ffffff) << 2) - 0x3ad700) & 0xfffffff          # the site's relocation is based on the blob segment
        struct.pack_into('<I', b, o, 0x0c000000 | t >> 2); k += 1
for f in ('BOOT.BIN', 'EBOOT.BIN'):
    p = v + '/PSP_GAME/SYSDIR/' + f; os.remove(p); open(p, 'wb').write(b)
print('reverted', k, 'sites:', ' '.join(sys.argv[2:]))
