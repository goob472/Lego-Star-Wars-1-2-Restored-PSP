"""Which game a disc is (#185): its serial, region and version, from a disc image or an extracted folder.

    python tools/discid.py PATH...            prints what each disc is and whether the build supports it

A PS2 disc names its program and version in SYSTEM.CNF (BOOT2 = cdrom0:\\SLUS_210.83;1, VER = 1.01), a PSP disc in
PSP_GAME/PARAM.SFO (DISC_ID, DISC_VERSION). The Setup window uses identify() to put a dropped disc in its place and the
build (full_build.py) to stop with a clear message before it reads a disc it does not support. The exact files are still
checked afterwards (full_build.DISCS): the serial says which release a disc is, not that it is unmodified.
"""
import os
import re
import struct
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.append(HERE)

LSW1 = 'LEGO Star Wars: The Video Game'; LSW2 = 'LEGO Star Wars II: The Original Trilogy'
# The three discs the build needs: slot -> game, platform, region, serial, version, and the program file of a PS2 disc
NEED = {'lsw1_ps2': (LSW1, 'PS2', 'USA', 'SLUS-21083', '1.01', 'SLUS_210.83'),
        'lsw2_ps2': (LSW2, 'PS2', 'USA', 'SLUS-21409', '1.01', 'SLUS_214.09'),
        'lsw2_psp': (LSW2, 'PSP', 'USA', 'ULUS-10155', '1.01', None)}
# The other releases the build takes as well (#185): (serial, version) -> region and edition, program file of a PS2 disc. The game holds the same
# tables in all of them; levels and sounds are the disc's own.
ALSO = {'lsw1_ps2': {('SLUS-21083', '2.00'): ('USA', 'SLUS_210.83'), ('SLES-53194', '1.00'): ('Europe', 'SLES_531.94')}}
# Every known release (the table of #185): serial -> slot, region. Serials that the build does not take come from public
# databases, not from dumps. A Greatest Hits or Platinum disc has the serial of the first release.
KNOWN = {'SLUS-21083': ('lsw1_ps2', 'USA'), 'SLES-53194': ('lsw1_ps2', 'Europe'), 'SLPS-20423': ('lsw1_ps2', 'Japan'),
         'SLUS-21409': ('lsw2_ps2', 'USA'), 'SLES-54221': ('lsw2_ps2', 'Europe'), 'SLPM-66572': ('lsw2_ps2', 'Japan'),
         'ULUS-10155': ('lsw2_psp', 'USA'), 'ULES-00479': ('lsw2_psp', 'Europe')}

OWN_TITLE = 'LEGO Star Wars I+II'   # the finished game (full_build.XMB_TITLE); it keeps the serial of the LSW2 disc

# slot: the place a known release belongs to, else None; version '' = the disc does not say; error: None = supported
Disc = namedtuple('Disc', 'slot serial version region error')


class _Folder:
    """An extracted disc, with the part of discimg.Image that identify() uses."""
    def __init__(self, path): self.path = path

    def lookup(self, rel):
        cur = self.path
        for part in rel.split('/'):
            try: hit = next((n for n in os.listdir(cur) if n.lower() == part.lower()), None)
            except OSError: return None
            if hit is None: return None
            cur = os.path.join(cur, hit)
        return cur if os.path.isfile(cur) else None

    def read(self, rel, limit):
        with open(self.lookup(rel), 'rb') as f: return f.read(limit)

    def close(self): pass


def need_text(slot):
    """The supported disc of a slot in words: 'the USA release for PS2, SLUS-21083 version 1.01'."""
    _, plat, region, serial, ver, _ = NEED[slot]
    s = 'the %s release for %s, %s version %s' % (region, plat, serial, ver)
    for (se, ve), (re_, _f) in ALSO.get(slot, {}).items(): s += ', or version %s' % ve if se == serial else ', or the %s release, %s version %s' % (re_, se, ve)
    return s


def programs(slot):
    """the names a PS2 disc's program file may have"""
    return list(dict.fromkeys([NEED[slot][5]] + [f for _r, f in ALSO.get(slot, {}).values()])) if NEED[slot][5] else []


def serial_of(name):
    """'SLUS_210.83' or 'ULUS10155' -> 'SLUS-21083', 'ULUS-10155'; '' if it is not a serial."""
    m = re.fullmatch(r'([A-Z]{4})[-_]?(\d{3})\.?(\d{2})', name.strip().upper())
    return '%s-%s%s' % m.groups() if m else ''


def sfo_values(b):
    """The text values of a PARAM.SFO."""
    if b[:4] != b'\0PSF' or len(b) < 20: return {}
    keys, data, n = struct.unpack('<3I', b[8:20]); out = {}
    for i in range(min(n, 256)):
        e = b[20 + 16 * i:36 + 16 * i]
        if len(e) < 16: break
        k, fmt, ln, _, off = struct.unpack('<HHIII', e)
        if fmt in (0x204, 0x4):
            key = b[keys + k:].split(b'\0', 1)[0].decode('latin-1')
            out[key] = b[data + off:data + off + ln].split(b'\0', 1)[0].decode('utf-8', 'replace')
    return out


def _read_ids(src):
    """(serial, version) as the disc gives them; ('', '') if it is no PS2 or PSP game disc."""
    if src.lookup('PSP_GAME/PARAM.SFO'):
        v = sfo_values(src.read('PSP_GAME/PARAM.SFO', 1 << 16))
        if v.get('TITLE', '').startswith(OWN_TITLE): return OWN_TITLE, ''
        return serial_of(v.get('DISC_ID', '')), v.get('DISC_VERSION', '').strip()
    if src.lookup('SYSTEM.CNF'):
        t = src.read('SYSTEM.CNF', 4096).decode('latin-1')
        boot = re.search(r'^\s*BOOT2\s*=\s*cdrom0:\\*([^;\s]+)', t, re.I | re.M); ver = re.search(r'^\s*VER\s*=\s*(\S+)', t, re.I | re.M)
        if boot: return serial_of(boot.group(1).replace('\\', '/').split('/')[-1]), ver.group(1) if ver else ''
    for f in (f for slot in NEED for f in programs(slot)):      # a folder that holds only the files the build reads (SETUP.md)
        if src.lookup(f): return serial_of(f), ''
    return '', ''


def unusable(path, by_name=True):
    """Why path cannot be a disc at all, seen without reading it ('' = it may be one). by_name: a file must also have
    the name of a disc image (the Setup window; the command line takes any file that reads as one)."""
    import discimg
    try:
        if os.path.isdir(path): return '' if any(not n.startswith('.') for n in os.listdir(path)) else 'This folder is empty.'
        if not os.path.exists(path): return 'There is no file or folder at this place.'
        ext = os.path.splitext(path)[1].lower()
        if by_name and ext in ('.zip', '.7z', '.rar', '.gz', '.xz'): return 'This is a compressed file. Unpack it first, then add the disc image inside.'
        if by_name and ext not in discimg.EXTS: return 'This file type is not supported.'
        return '' if os.path.getsize(path) else 'This file is empty.'
    except OSError as e: return 'This cannot be read (%s).' % (e.strerror or e)


def identify(path, slot=None):
    """What the disc image or folder at path is. With slot, a disc that belongs to another slot is an error too.
    Always returns a Disc; its error is a sentence for the player."""
    import discimg
    bad = lambda why, *a: Disc(*(a or (None, '', '', '')), why)
    why = unusable(path, by_name=False); folder = os.path.isdir(path)
    if why: return bad(why)
    if folder: src = _Folder(path)
    else:
        try: src = discimg.Image(path)
        except (discimg.ImageError, OSError) + discimg.DAMAGE as e: return bad('This is not a disc image, or it is damaged (%s).' % e)
    try:
        serial, ver = _read_ids(src)
    except (discimg.ImageError, OSError) + discimg.DAMAGE as e:
        return bad('This disc cannot be read: %s' % e)
    finally:
        src.close()
    want = ' This build needs %s.' % need_text(slot) if slot else ''
    if serial == OWN_TITLE: return bad('This is the finished game, not an original disc.' + (want or ' This build needs %s.' % need_text('lsw2_psp')))
    if not serial: return bad(('This folder does not hold an extracted PS2 or PSP disc.' if folder else 'This is not a PS2 or PSP game disc.') + want)
    if serial not in KNOWN: return bad('%s is a different game.%s' % (serial, want), None, serial, ver, '')
    at, region = KNOWN[serial]; game, plat, _, need_serial, need_ver, _ = NEED[at]; me = (at, serial, ver, region)
    if slot and at != slot: return bad('This is %s for %s (%s).%s' % (game, plat, serial, want), *me)
    if (serial != need_serial or (ver and ver != need_ver)) and not any(serial == s and (not ver or ver == v) for s, v in ALSO.get(at, {})):
        return bad('The %s release (%s%s) is not supported yet. This build needs %s.'
                   % (region, serial, ' version ' + ver if ver else '', need_text(at)), *me)
    return Disc(*me, None)


def main(argv):
    if not argv: print(__doc__); return 2
    rc = 0
    for p in argv:
        d = identify(p); rc |= bool(d.error)
        print('%s\n  %s %s %s: %s' % (p, d.serial or '(no serial)', 'v' + d.version if d.version else '(no version)', d.region or '',
                                      d.error or 'supported, %s' % NEED[d.slot][0]))
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
