r"""Annotate work\lsw1_areacode\*.c (LSW1 per-area code, Ghidra) in place: string constants (0x3c....) get their text,
FUN_x get their LSW2 PSP match from work\func_map_lsw1.tsv when there is one. Re-runnable (strips old notes)."""
import glob, os, re, sys, csv
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
import l1elf
l1elf.load(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1_SLUS_210.83.elf'))
fmap = {}
p = os.path.join(ROOT, 'work', 'func_map_lsw1.tsv')
if os.path.exists(p):
    for r in csv.DictReader(open(p), delimiter='\t'): fmap[int(r['ps2'], 16)] = (r['psp'], r['confidence'])


def s_at(v):
    try:
        s = l1elf.cstr(v)
        return s if s and len(s) < 80 and all(32 <= ord(c) < 127 for c in s) else None
    except Exception: return None


for f in sorted(glob.glob(os.path.join(ROOT, 'work', 'lsw1_areacode', '*.c'))):
    t = open(f).read()
    t = re.sub(r' /\*\[[^\]]*\]\*/', '', t)
    t = re.sub(r'\b(0x3[0-9a-f]{5})\b', lambda m: m.group(1) + (' /*["%s"]*/' % s_at(int(m.group(1), 16)) if s_at(int(m.group(1), 16)) else ''), t)
    t = re.sub(r'\bFUN_([0-9a-f]{8})\b', lambda m: m.group(0) + (' /*[psp %s %s]*/' % fmap[int(m.group(1), 16)] if int(m.group(1), 16) in fmap else ''), t)
    open(f, 'w').write(t)
print('annotated', len(fmap), 'mapped functions')
