"""List / extract files from TT Games .DAT archives (LEGO Star Wars II era).

Layout (worked out from pspdat.dat):
  u32 toc_offset at start of file
  at toc: i32 marker, u32 nfiles, nfiles * {u32 offset, u32 zsize, u32 size, u32 flags}
          u32 nnodes, nnodes * {i16 a, i16 prev_sibling, i32 name_offset}
          u32 names_size, names (NUL-terminated)
  node a > 0: folder, its subtree ends at node index a
  node a <= 0: file, file index = -a

Usage:
  python ttdat.py list ARCHIVE [filter]
  python ttdat.py extract ARCHIVE OUTDIR [filter]
  python ttdat.py replace ARCHIVE OUTARCHIVE REPLACE_DIR
  python ttdat.py verify ARCHIVE [EXTRACTED_DIR]

Observed in pspdat.dat: every file offset is a multiple of 0x800, flags are 0, zsize == size,
the TOC follows the last file's data directly (NOT aligned) and runs to end of file.

replace: copies ARCHIVE to OUTARCHIVE; each file under REPLACE_DIR whose relative path (forward
slashes) is an archive path replaces that entry. If it fits in the old slot (size rounded up to
0x800, and not past the next entry's offset) it is written in place; otherwise it is appended at
the next 0x800-aligned offset starting at the old TOC position, and the TOC is rewritten after
the appended data. Entry offset/size/zsize are updated (flags forced to 0), header TOC offset
updated. The name tree is untouched (no new files can be added). Zero replacements -> identical copy.
"""
import hashlib, os, shutil, struct, sys

ALIGN = 0x800


def _parse(path):
    """Returns (toc_offset, toc_bytes, nfiles, [(path, file_index)])."""
    with open(path, "rb") as f:
        toc = struct.unpack("<I", f.read(4))[0]
        f.seek(toc)
        t = f.read()
    n = struct.unpack_from("<I", t, 4)[0]
    files = [struct.unpack_from("<4I", t, 8 + i * 16) for i in range(n)]
    p = 8 + n * 16
    nn = struct.unpack_from("<I", t, p)[0]; p += 4
    nodes = [struct.unpack_from("<hhi", t, p + i * 8) for i in range(nn)]; p += nn * 8
    sz = struct.unpack_from("<I", t, p)[0]
    names = t[p + 4:p + 4 + sz]

    def nm(o):
        return names[o:names.index(b"\0", o)].decode("latin1")

    out = []  # (path, file_index)
    stack = []  # (end_index, name)
    for i, (a, prev, no) in enumerate(nodes):
        while stack and i > stack[-1][0]:
            stack.pop()
        name = nm(no)
        if i == 0:
            stack.append((a, ""))
            continue
        if a > 0:
            stack.append((a, name))
        else:
            parts = [s[1] for s in stack if s[1]] + [name]
            out.append(("/".join(parts), -a))
    return toc, t, n, out


def read_toc(path):
    toc, t, n, idx = _parse(path)
    files = [struct.unpack_from("<4I", t, 8 + i * 16) for i in range(n)]
    return [(p,) + files[i] for p, i in idx]


def _up(x):
    return (x + ALIGN - 1) // ALIGN * ALIGN


def replace(arc, outarc, rdir):
    if os.path.abspath(arc) == os.path.abspath(outarc):
        sys.exit("OUTARCHIVE must differ from ARCHIVE")
    toc, t, n, idx = _parse(arc)
    t = bytearray(t)
    ent = [list(struct.unpack_from("<4I", t, 8 + i * 16)) for i in range(n)]
    byp = dict(idx)
    repl = []  # (index, path, fullpath)
    skipped = []
    for root, _, fs in os.walk(rdir):
        for fn in fs:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, rdir).replace(os.sep, "/")
            if rel in byp:
                repl.append((byp[rel], rel, full))
            else:
                skipped.append(rel)
    repl.sort()
    offs = sorted(set(e[0] for e in ent) | {toc})
    shutil.copyfile(arc, outarc)
    inplace = appended = 0
    end = _up(toc)  # next free aligned offset for appended data
    with open(outarc, "r+b") as f:
        for i, rel, full in repl:
            with open(full, "rb") as g:
                data = g.read()
            e = ent[i]
            old_off, old_size = e[0], e[2]
            nxt = offs[offs.index(old_off) + 1]
            cap = min(_up(old_size), nxt - old_off) if old_off % ALIGN == 0 else old_size
            if len(data) <= cap and len(data) > 0:
                f.seek(old_off)
                f.write(data)
                if len(data) < old_size:
                    f.write(b"\0" * (old_size - len(data)))
                e[1] = e[2] = len(data)
                inplace += 1
            else:
                if not appended:  # clear alignment gap (old TOC bytes) before first append
                    f.seek(toc)
                    f.write(b"\0" * (end - toc))
                f.seek(end)
                f.write(data)
                e[0], e[1], e[2] = end, len(data), len(data)
                end = _up(end + len(data))
                appended += 1
            e[3] = 0
        new_toc = toc
        if appended:
            new_toc = max(toc, max(e[0] + e[1] for e in ent))
            f.seek(new_toc)  # TOC directly after last data (like the original)
        else:
            f.seek(toc)
        for i, e in enumerate(ent):
            struct.pack_into("<4I", t, 8 + i * 16, *e)
        f.write(t)
        f.truncate()
        f.seek(0)
        f.write(struct.pack("<I", new_toc))
    print(f"{len(repl)} replaced ({inplace} in place, {appended} appended); "
          f"{len(skipped)} files in REPLACE_DIR not in archive (ignored); toc {toc} -> {new_toc}",
          file=sys.stderr)
    for s_ in skipped[:20]:
        print("  not in archive:", s_, file=sys.stderr)


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def verify(arc, d=None):
    size = os.path.getsize(arc)
    toc, t, n, idx = _parse(arc)
    bad = 0
    ents = [struct.unpack_from("<4I", t, 8 + i * 16) for i in range(n)]
    print(f"file size {size}, toc offset {toc}, toc size {len(t)}, {n} entries, {len(idx)} named")
    if toc + len(t) != size:
        print(f"WARN toc end {toc + len(t)} != file size {size}")
    if len(idx) != n or sorted(i for _, i in idx) != list(range(n)):
        print("ERROR name tree does not cover every file index exactly once"); bad += 1
    spans = []
    unal = 0
    for p, i in idx:
        off, zs, s, fl = ents[i]
        if off + zs > toc:
            print("ERROR out of range / overlaps TOC:", p, off, zs); bad += 1
        if off % ALIGN:
            unal += 1
        if zs != s or fl:
            print("note: compressed/flagged:", p, zs, s, fl)
        if zs:
            spans.append((off, off + zs, p))
    spans.sort()
    for a, b in zip(spans, spans[1:]):
        if b[0] < a[1]:
            print("ERROR overlap:", a[2], b[2]); bad += 1
    print(f"unaligned offsets: {unal}")
    if d:
        ok = diff = missing = 0
        with open(arc, "rb") as f:
            for p, i in idx:
                off, zs, s, fl = ents[i]
                dst = os.path.join(d, *p.split("/"))
                if zs != s or fl:
                    dst += ".compressed"
                if not os.path.isfile(dst):
                    missing += 1
                    continue
                f.seek(off)
                if hashlib.sha256(f.read(zs)).hexdigest() == _sha(dst):
                    ok += 1
                else:
                    diff += 1
                    print("DIFF:", p)
        print(f"compare: {ok} identical, {diff} different, {missing} missing in folder")
        bad += diff
    print("verify:", "FAILED" if bad else "OK")
    return bad


def main():
    cmd, arc = sys.argv[1], sys.argv[2]
    if cmd == "replace":
        return replace(arc, sys.argv[3], sys.argv[4])
    if cmd == "verify":
        sys.exit(1 if verify(arc, sys.argv[3] if len(sys.argv) > 3 else None) else 0)
    entries = read_toc(arc)
    if cmd == "list":
        flt = sys.argv[3].lower() if len(sys.argv) > 3 else ""
        for p, off, zs, s, fl in entries:
            if flt in p.lower():
                print(f"{off:>11} {zs:>10} {s:>10} {fl:>3} {p}")
        print(len(entries), "files", file=sys.stderr)
    elif cmd == "extract":
        outdir = sys.argv[3]
        flt = sys.argv[4].lower() if len(sys.argv) > 4 else ""
        with open(arc, "rb") as f:
            k = 0
            for p, off, zs, s, fl in entries:
                if flt not in p.lower():
                    continue
                f.seek(off)
                data = f.read(zs)
                if zs != s or fl:
                    p += ".compressed"
                dst = os.path.join(outdir, *p.split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as o:
                    o.write(data)
                k += 1
        print(k, "files extracted", file=sys.stderr)


if __name__ == "__main__":
    main()
