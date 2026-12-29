r"""Make the data the Setup ships for the full build: the EBOOT as a delta against the player's own BOOT.BIN.

    python tools/make_release_data.py <original BOOT.BIN> <built EBOOT.BIN> [out json]
    (default out: tools/release_data/eboot_full.json)
    <built EBOOT.BIN>: WORKDIR/root/work/inject/out_lsw1/EBOOT.BIN of a full_build.py --dev, which leaves the fingerprint of its
    source beside it (EBOOT.BIN.code). It must be this folder's: the build and the packaged Setup refuse a program of other source.

The delta (LSWD, LSW1-2-restored-psp/tools/delta.py) holds COPY runs into the user's BOOT.BIN and ADD runs of new
bytes (our compiled code, patched words). Audit: no ADD run may contain 16 or more consecutive bytes that also occur
in the original BOOT.BIN (same rule as LSW1-2-restored-psp/tools/audit_data.py), so no game code is shipped.
"""
import base64, hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'LSW1-2-restored-psp', 'tools'))
import delta                                                    # noqa: E402

KEY = 16


def add_runs(d):
    """(offset in target, bytes) of every ADD op of an LSWD delta."""
    assert d[:4] == b'LSWD'
    p = 5; _, p = delta._read_varint(d, p); out = []; pos = 0
    while True:
        op = d[p]; p += 1
        if op == 0: return out
        if op == 1:
            _, p = delta._read_varint(d, p); ln, p = delta._read_varint(d, p); pos += ln
        elif op == 2:
            ln, p = delta._read_varint(d, p); out.append((pos, d[p:p + ln])); p += ln; pos += ln
        else: raise ValueError('bad op %d' % op)


def audit(src, d):
    idx = {}
    for i in range(0, len(src) - KEY + 1):
        idx.setdefault(src[i:i + KEY], i)
    hits = []
    for pos, b in add_runs(d):
        for i in range(0, len(b) - KEY + 1):
            if b[i:i + KEY] in idx: hits.append(pos + i); break
    new = sum(len(b) for _, b in add_runs(d))
    return new, hits


def main():
    a = sys.argv[1:]
    if len(a) < 2: sys.exit(__doc__)
    src, dst = open(a[0], 'rb').read(), open(a[1], 'rb').read()
    out = a[2] if len(a) > 2 else os.path.join(HERE, 'release_data', 'eboot_full.json')
    import full_build
    if hashlib.sha256(src).hexdigest() != full_build.DISCS['lsw2_psp']['files']['PSP_GAME/SYSDIR/BOOT.BIN'][1]: sys.exit('%s is not the disc\'s BOOT.BIN (WORKDIR/base/EBOOT.BIN is patched already): PSP_GAME/SYSDIR/BOOT.BIN of LEGO Star Wars II for PSP' % a[0])
    if not os.path.isfile(a[1] + '.code'): sys.exit('%s.code is missing: take the EBOOT.BIN in root/work/inject/out_lsw1 of a --dev build made without experiment switches (GEN_, BH_, NET_ ...: its log names them)' % a[1])
    code = open(a[1] + '.code').read()
    if code != full_build.eboot_code(): sys.exit('this EBOOT.BIN was made from other source than this folder\'s: build again with --dev')
    d = delta.make(src, dst)
    if delta.apply(src, d) != dst: sys.exit('delta does not reproduce the EBOOT')
    new, hits = audit(src, d)
    print('EBOOT %s: delta %d bytes, new bytes %d, game-data hits %d' % (hashlib.sha256(dst).hexdigest()[:12], len(d), new, len(hits)))
    if hits: sys.exit('AUDIT FAILED: ADD runs contain original BOOT.BIN bytes at target offsets %s' % [hex(h) for h in hits[:10]])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(dict(src_sha256=hashlib.sha256(src).hexdigest(), sha256=hashlib.sha256(dst).hexdigest(), size=len(dst), code=code,
                   delta=base64.b64encode(d).decode()), open(out, 'w'), indent=1)
    print('wrote', out)


if __name__ == '__main__':
    main()
