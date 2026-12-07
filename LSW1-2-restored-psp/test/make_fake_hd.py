"""Make a small fake LSW2 PSP folder + fake LSW2 PS2 folder for testing the HD textures option, from sample files
you extracted yourself (test output only; never shipped, never committed).

    python test/make_fake_hd.py REAL_SMALL_FILES_DIR PSP_SRC_TREE PS2_SRC_TREE OUT_DIR

PSP_SRC_TREE / PS2_SRC_TREE: folders laid out like the archives (stuff/..., levels/..., chars/...).
OUT_DIR gets psp/ (UMD_DATA.BIN, PSP_GAME/...pspdat.dat) and ps2/ (SLUS_214.09, game.dat).
"""
import os, shutil, struct, sys


def pack(src, dst):
    files = {}
    for r, _, fs in os.walk(src):
        for f in fs:
            p = os.path.relpath(os.path.join(r, f), src).replace(os.sep, '/')
            files[p] = open(os.path.join(r, f), 'rb').read()
    tree = {}
    for p in files:
        node = tree
        for part in p.split('/')[:-1]:
            node = node.setdefault(part, {})
        node[p.split('/')[-1]] = p
    paths, nodes = [], []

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
    data = bytearray(b'\0' * 0x800); ents = []
    for p in paths:
        off = len(data); data += files[p]; ents.append((off, len(files[p]), len(files[p]), 0))
        if p != paths[-1]:
            data += b'\0' * ((-len(data)) % 0x800)
    toc = len(data); names = bytearray(); noff = []
    for n in nodes:
        noff.append(len(names)); names += n[2].encode() + b'\0'
    t = struct.pack('<iI', -1, len(ents)) + b''.join(struct.pack('<4I', *e) for e in ents)
    t += struct.pack('<I', len(nodes)) + b''.join(struct.pack('<hhi', n[0], n[1], noff[i]) for i, n in enumerate(nodes))
    t += struct.pack('<I', len(names)) + names
    struct.pack_into('<I', data, 0, toc)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(bytes(data) + t)
    return len(data) + len(t)


if __name__ == '__main__':
    real, psrc, gsrc, out = sys.argv[1:5]
    for rel in ('UMD_DATA.BIN', 'PSP_GAME/PARAM.SFO', 'PSP_GAME/SYSDIR/BOOT.BIN'):
        d = os.path.join(out, 'psp', *rel.split('/')); os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(os.path.join(real, *rel.split('/')), d)
    print('psp', pack(psrc, os.path.join(out, 'psp', 'PSP_GAME', 'USRDIR', 'pspdat.dat')))
    print('ps2', pack(gsrc, os.path.join(out, 'ps2', 'game.dat')))
    open(os.path.join(out, 'ps2', 'SLUS_214.09'), 'wb').write(b'x')
