"""Make a small fake LSW2 PSP folder for testing the installer without the real 866 MB pspdat.dat.

    python test/make_fake_psp.py REAL_SMALL_FILES_DIR HUB_ORIG_DIR OUT_DIR

REAL_SMALL_FILES_DIR: a real disc folder (only UMD_DATA.BIN, PARAM.SFO and SYSDIR/BOOT.BIN are read)
HUB_ORIG_DIR: original levels/map/map/... files.  The fake pspdat.dat holds them plus random filler entries,
in the same TT .DAT layout (TOC after the data, 0x800-aligned entries).  Test output only; never shipped.
"""
import os, random, shutil, struct, sys

real, hub, out = sys.argv[1:4]
random.seed(1)
for rel in ('UMD_DATA.BIN', 'PSP_GAME/PARAM.SFO', 'PSP_GAME/SYSDIR/BOOT.BIN'):
    d = os.path.join(out, *rel.split('/'))
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(real, *rel.split('/')), d)
for rel, n in (('PSP_GAME/ICON0.PNG', 1000), ('PSP_GAME/USRDIR/audio/_music/Titles.at3', 300000), ('PSP_GAME/USRDIR/psp_config.txt', 3)):
    d = os.path.join(out, *rel.split('/'))
    os.makedirs(os.path.dirname(d), exist_ok=True)
    open(d, 'wb').write(bytes(random.getrandbits(8) for _ in range(n)))

files = {}
for p in ('levels/map/map/map.ter', 'levels/map/map/ai/script.txt', 'levels/map/map/ai/waitress.scp'):
    files[p] = open(os.path.join(hub, *p.split('/')), 'rb').read()
for k in range(6):
    files['levels/x%d/data%d.bin' % (k % 2, k)] = bytes(random.getrandbits(8) for _ in range(random.randint(10, 9000)))
files['stuff/things.psc'] = bytes(range(256)) * 40

# tree in preorder
tree = {}
for p in files:
    node = tree
    for part in p.split('/')[:-1]:
        node = node.setdefault(part, {})
    node[p.split('/')[-1]] = p
paths = []     # file order = data order
nodes = []     # [a, prev, name]
def walk(name, node):
    me = len(nodes)
    nodes.append([0, -1, name])
    for k in sorted(node):
        v = node[k]
        if isinstance(v, dict):
            walk(k, v)
        else:
            nodes.append([-len(paths), -1, k]); paths.append(v)
    nodes[me][0] = len(nodes) - 1
walk('', tree)
data = bytearray(b'\0' * 0x800)
ents = []
for p in paths:
    off = len(data)
    data += files[p]
    ents.append((off, len(files[p]), len(files[p]), 0))
    if p != paths[-1]:
        data += b'\0' * ((-len(data)) % 0x800)
toc = len(data)
names = bytearray(); noff = []
for n in nodes:
    noff.append(len(names)); names += n[2].encode() + b'\0'
t = struct.pack('<iI', -1, len(ents)) + b''.join(struct.pack('<4I', *e) for e in ents)
t += struct.pack('<I', len(nodes)) + b''.join(struct.pack('<hhi', n[0], n[1], noff[i]) for i, n in enumerate(nodes))
t += struct.pack('<I', len(names)) + names
struct.pack_into('<I', data, 0, toc)
d = os.path.join(out, 'PSP_GAME', 'USRDIR', 'pspdat.dat')
open(d, 'wb').write(bytes(data) + t)
print('fake pspdat', len(data) + len(t), 'bytes,', len(paths), 'entries')
