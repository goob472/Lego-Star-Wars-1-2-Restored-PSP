#!/usr/bin/env python
r"""inject.py - add new code to a PSP PRX-style BOOT.BIN and hook existing functions.

USAGE
  armips blob (legacy, unchanged):
    python tools\inject.py --in work\inject\in\BOOT.BIN --src work\inject\src\blob.asm \
        --hook 0x3628=lsw2_hook_demo [--syms work\inject\src\game_syms.txt] [--out work\inject\out]

  C / .S blob (Zig's bundled clang + lld, tools\zig-x86_64-windows-0.17.1\zig.exe):
    python tools\inject.py --in work\inject\in\BOOT.BIN --src work\inject\src\demo.c [--src more.c --src x.S] \
        --syms work\inject\src\game_syms.txt --hook 0x144200=my_handler --jal 0x147364=my_jal \
        --word 0x255ad0=my_getter --replace 0x1b83c0=my_func [-I dir] [--out work\inject\out]
    --src may be repeated; all .c/.S are compiled and linked into the one new segment.  A .asm (armips) source
    can only be used alone (no mixing with C); write assembly as .S for clang if you need it next to C.

HOOK KINDS (ADDR is a module-relative Ghidra address; SYM a function in the blob)
  --hook    ADDR=SYM   trampoline hook: `j tramp ; nop` replaces the 2 instrs at ADDR; tramp saves regs, calls
                       SYM(uint32_t *regs): regs[0..31] GPRs (regs[29]=sp, read-only), [32]=hi, [33]=lo,
                       [34..65]=$f0..$f31 raw bits, [66]=fcr31.  Everything is saved before and RESTORED FROM regs[]
                       after the handler (edits take effect, e.g. regs[34+12]=0 zeroes f12), then the displaced
                       instrs run and it jumps to ADDR+8.  Displaced instrs must be position independent.
                       Frame is 288 bytes on the game stack.  See tools\rt\bh_abi.h (also BH_F()/BH_FREG()).
  --jal     ADDR=SYM   the existing `jal X` at ADDR becomes `jal SYM`; its existing R_MIPS_26 reloc entry is edited
                       (addr_seg -> 2), no entry added.  SYM keeps the normal C ABI (args in a0-a3, the delay slot stays).  NOT ABI safe for
                       float args / >4 int args / odd-$f callee-saved regs: prefer --wrap.
  --wrap    ADDR=PRE,POST  ABI-SAFE call wrapper for an existing `jal X` (either name may be `-`).  Like --jal the jal's
                       R_MIPS_26 entry is edited (addr_seg -> 2) so the call lands in a generated trampoline, which
                         1. saves the FULL register file into a regs[] frame (same layout as --hook: GPRs, hi/lo, $f0-$f31, fcr31;
                            regs[29] = caller sp, regs[31] = caller ra) and sets regs[67] = 0 ("skip original" flag),
                         2. calls PRE(regs) if given (PRE may edit any arg register incl. $f12.., or set regs[67]=1 and put
                            results in regs[2]/regs[3]/regs[34] (v0/v1/f0) to skip the original call),
                         3. copies the caller's 4 stack-arg words (0..12(caller sp)) into the new frame's 16-byte arg area, restores
                            EVERY register from regs[] and, if regs[67]==0, executes `jal X ; nop` with the exact game-ABI registers,
                         4. saves the whole register file again (v0/v1/f0.. now hold the results; regs[29]/regs[31] are not re-saved),
                         5. calls POST(regs) if given (may read/edit results), restores everything and `jr`s to the caller's ra.
                       With POST `-` steps 4-5 are left out: after step 3 the frame is popped and the original is entered by a
                       plain `j X` with the caller's ra and sp (it returns straight to the caller; a skip returns at once). With
                       PRE `-` steps 1-3 keep only ra, regs[29], regs[67]=0 and the 4 stack-arg words ($1 is used as scratch): the
                       registers reach the original as they came.
                       A gate after the names skips the whole wrap (the original is entered by `j X`, every register as it
                       came) where its handlers would do nothing: `PRE,POST@word:SYM` while the u32 SYM (blob) is 0;
                       `PRE,POST@area:TABLE:MASK` unless TABLE[(GAME_cur_area->+0x11c) & 0x3ff] & MASK (TABLE: u8[1024] in
                       the blob; no area = skipped). Each gate must be implied by its handlers' own early-outs.
                       PRE/POST are plain C functions `void f(uint32_t *regs)`.  Frame 288 bytes (16 byte o32 arg area + 68 words),
                       sp stays 8-byte aligned.  A site that passes more than 4 stack words (>12 int args) is not supported.
                       Because every register (incl. odd $f21.. and fcr31) is restored from regs[], the C code never has to follow
                       the game's ABI.  Use this for EVERY jal redirect.  --jal remains for hand-written asm that preserves regs.
  --word    ADDR=SYM   the 32-bit pointer stored at ADDR (data, e.g. script getter table slot) becomes &SYM; its
                       existing R_MIPS_32 entry is edited (addr_seg -> 2).
  --move    ADDR:SIZE=SYM  move a game table/array: every relocated reference (HI16/LO16 pair or R_MIPS_32) whose
                       target lies in [ADDR, ADDR+SIZE) (game vaddr, seg0 or seg1) is retargeted to SYM + (target-ADDR)
                       and its relocation entries get addr_seg 2.  SYM is an array in the blob (it may be larger than
                       SIZE, e.g. a character table with appended entries).  Refuses a HI16 whose LO16s point both
                       inside and outside the range.  The old storage is left as it is (no longer referenced).
  --replace ADDR=SYM   the first two instrs of the game function at ADDR become `j SYM ; nop` (new R_MIPS_26 entry);
                       SYM acts as the replacement function (same ABI, returns to the caller).

C MODEL / FLAGS (see CFLAGS below)
  -target mipsel-freestanding-none -mcpu=mips2 -msingle-float -Os -ffreestanding -fno-builtin -nostdlib
  -fno-pic -mno-abicalls -G0 -mno-gpopt (the last one silences clang's 'small-data vs -mabicalls' warning; no $gp use at
  all, checked after the link) -mno-check-zero-division (no teq/break after div) -ffunction-sections -fdata-sections.
  Only MIPS II + single FPU opcodes get generated; the output is scanned (tools\allegrex_check.py, table from PPSSPP
  MIPSTables.cpp) and the build fails on any opcode Allegrex lacks (mul, traps, double FPU, ...).  64-bit int
  division / double math need helpers we do not link (undefined symbol error); memcpy/memset/memmove/memcmp/strlen
  come from tools\rt\rt.c automatically (only if referenced).  Only the o32 ABI is available: for float args / >4 int
  args use tools\rt\bh_abi.h (bh_call / BH_ENTRY thunks, game ABI = floats in $f12.., ints a0-a3,t0-t3).
  Initialised .data is stored in the segment; .bss is zero-filled in the file (filesz == memsz).  Zig caches go to work\zigcache.
  Game symbols: game_syms.txt lines `name 0xADDR`; in C declare `extern uint32_t name;` or `void name(void);`
  (address-of / call becomes a relocation against seg0 (addr < 0x25a878) or seg1).  They are passed to the linker as
  absolute symbols (`name = 0xADDR;` in the generated linker script).
  Relocations are derived the same way as for armips: link twice (real base / shifted base + shifted game syms),
  diff -> R_MIPS_26, HI16+LO16, R_MIPS_32 with the right addr_seg (0/1 game, 2 own).  Output verification relinks at
  the simulated runtime base and requires byte equality with the loader-relocated image.

WHAT IT DOES (all modes)
  * Builds the blob as flat code at LSW2_BASE = the vaddr of a NEW PT_LOAD segment (#2) appended after the module's
    last segment (.bss end, 0x100 aligned).  (.bss of the blob is stored as zeros in the file.)
  * Rewrites address words so they hold segment-relative values (the PSP PRX convention, loader adds the segment
    base), and writes PSP relocation sections (type 0x700000A0) for them.
  * Appends everything at the end of the file (original bytes untouched except hook sites, edited reloc entries,
    e_phoff/e_phnum, and section header slots 58..60 + 64 which were unused/relocated), writes BOOT.BIN and
    EBOOT.BIN (same bytes).
  * Re-parses the output, simulates the PSP loader's relocation at a fake load base, rebuilds the blob directly at that
    base and requires byte equality, disassembles every patched site, hook trampolines and the blob code.
"""
import argparse, os, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pspelf, mipsdis as m, allegrex_check

MAC = sys.platform == 'darwin'
ARMIPS = os.path.join(HERE, 'armips', 'armips' if MAC else 'armips.exe')
ZIG = os.path.join(HERE, 'zig-aarch64-macos-0.17.1', 'zig') if MAC else os.path.join(HERE, 'zig-x86_64-windows-0.17.1', 'zig.exe')
RT_DIR = os.path.join(HERE, 'rt')
CFLAGS = ['-target', 'mipsel-freestanding-none', '-mcpu=mips2', '-msingle-float', '-Os',
          '-ffreestanding', '-fno-builtin', '-nostdlib', '-fno-pic', '-mno-abicalls', '-G0', '-mgpopt', '-mno-check-zero-division',
          '-ffunction-sections', '-fdata-sections', '-fno-stack-protector', '-fno-unwind-tables',
          '-mstack-alignment=16',      # the game uses lv.q/sv.q on its stack: a PSP stops if sp is not a multiple of 16
          '-fno-asynchronous-unwind-tables', '-fno-ident', '-fno-jump-tables', '-Wall', '-Werror=implicit-function-declaration',
          '-Wdouble-promotion',
          # game code (0x5a3ac etc.) clobbers $f21-$f31 without saving them: never allocate odd FP regs
          '-Xclang', '-target-feature', '-Xclang', '+nooddspreg',
          # zig leaves the abicalls feature on, so LLVM treated $gp as allocatable; +noabicalls with -mgpopt (and -G0:
          # no small data) makes it reserve $gp, which the game's code needs
          '-Xclang', '-target-feature', '-Xclang', '+noabicalls']
SHT_SCE_REL = 0x700000A0
R32, R26, HI16, LO16 = 2, 4, 5, 6
LOADBASE = 0x08804000          # fake runtime base used for the verification simulation
# probe deltas (distinct, word aligned, low 16 bits non-zero so hi AND lo change)
D_SEG = {2: 0x00102000, 0: 0x00200104, 1: 0x00400208}
SAVE = [n for n in range(1, 32) if n != 29]        # every GPR except zero and sp (sp is stored as sp+FRAME)
NREGS = 67                      # regs[0..31] GPR, [32] hi, [33] lo, [34..65] $f0..$f31, [66] fcr31
FRAME = 16 + 4 * NREGS + 4      # 16 arg area + regs, 8-byte aligned (288)
assert FRAME % 8 == 0
ZIGENV = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=os.path.join(HERE, '..', 'work', 'zigcache'),
              ZIG_LOCAL_CACHE_DIR=os.path.join(HERE, '..', 'work', 'zigcache'))


def uses_gp(w):
    """True if the instruction reads/writes $gp (28) as an integer register."""
    op = w >> 26
    rs, rt, rd = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
    if op == 0: return 28 in (rs, rt, rd)
    if op in (2, 3, 0x10, 0x12): return False
    if op == 0x11: return rs in (0, 2, 4, 6) and rt == 28
    if op in (0x31, 0x39): return rs == 28
    if op == 0xf: return rt == 28
    return 28 in (rs, rt)


def die(msg):
    print('ERROR: ' + msg)
    sys.exit(1)


def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def align(x, a): return (x + a - 1) // a * a
def s16(x): return x - 0x10000 if x & 0x8000 else x


# ---------------------------------------------------------------- armips
def read_syms(path):
    out = {}
    for ln in open(path):
        p = ln.split()
        if len(p) == 2 and not p[1].startswith('.') and p[1] != '0':
            out[p[1].split(',')[0]] = int(p[0], 16)
    return out


def run_armips(asm, base, gsyms, tag, workdir):
    """gsyms: name -> final (already shifted) address.  Returns (bytes, symbols)."""
    os.makedirs(workdir, exist_ok=True)
    binp = os.path.join(workdir, tag + '.bin')
    symp = os.path.join(workdir, tag + '.sym')
    for p in (binp, symp):
        if os.path.exists(p): os.remove(p)
    cmd = [ARMIPS, os.path.abspath(asm), '-sym2', symp, '-definelabel', 'LSW2_BASE', '0x%x' % base,
           '-strequ', 'OUTBIN', binp.replace('\\', '/'), '-erroronwarning']
    for k, v in gsyms.items():
        cmd += ['-definelabel', k, '0x%x' % v]
    r = subprocess.run(cmd, cwd=os.path.dirname(os.path.abspath(asm)), capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(binp):
        die('armips failed (%s):\n%s%s' % (tag, r.stdout, r.stderr))
    return open(binp, 'rb').read(), read_syms(symp)


# ---------------------------------------------------------------- C / .S build (zig cc + ld.lld)
def read_elf(path):
    d = open(path, 'rb').read()
    shoff, = struct.unpack_from('<I', d, 32)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', d, 46)
    secs = []
    for i in range(shnum):
        n, t, fl, ad, off, sz, lk, inf, al, es = struct.unpack_from('<IIIIIIIIII', d, shoff + shentsize * i)
        secs.append(dict(name_off=n, type=t, flags=fl, addr=ad, off=off, size=sz, link=lk, info=inf, entsize=es))
    so = secs[shstrndx]['off']
    for x in secs:
        e = d.index(b'\0', so + x['name_off'])
        x['name'] = d[so + x['name_off']:e].decode()
    syms = {}
    for x in secs:
        if x['type'] == 2:
            st = secs[x['link']]['off']
            for j in range(x['size'] // 16):
                no, val, sz, info, oth, shn = struct.unpack_from('<IIIBBH', d, x['off'] + 16 * j)
                e = d.index(b'\0', st + no)
                nm = d[st + no:e].decode()
                if nm and shn != 0 and (info & 0xf) in (0, 1, 2) and (info >> 4) in (0, 1):
                    syms[nm] = dict(value=val, size=sz, shndx=shn, bind=info >> 4, typ=info & 0xf)
    return d, secs, syms


def run(cmd, what, cwd=None):
    return said(subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, env=ZIGENV), cmd, what)


def said(r, cmd, what):
    if r.returncode != 0:
        die('%s failed:\n  %s\n%s%s' % (what, ' '.join(cmd), r.stdout, r.stderr))
    if r.stderr.strip():
        print('  [%s] %s' % (what, r.stderr.strip().replace('\n', '\n   ')))
    return r


def compile_c(srcs, wd, incs):
    if not os.path.exists(ZIG):
        die('zig not found at ' + ZIG)
    from concurrent.futures import ThreadPoolExecutor
    objs = []; cmds = []
    for sp in srcs + [os.path.join(RT_DIR, 'rt.c'), os.path.join(RT_DIR, 'bh_abi.c')]:
        o = os.path.join(wd, os.path.splitext(os.path.basename(sp))[0] + '.o')
        cmd = [ZIG, 'cc'] + CFLAGS + os.environ.get('BH_EXTRA_CFLAGS', '').split() + ['-c', os.path.abspath(sp), '-o', o, '-I', RT_DIR] + sum([['-I', i] for i in incs], [])
        if sp.lower().endswith('.s'):
            cmd[2:2] = ['-x', 'assembler-with-cpp']
        if o in objs: die('two sources named ' + os.path.basename(sp))
        cmds.append(cmd); objs.append(o)
    with ThreadPoolExecutor(os.cpu_count() or 1) as ex:           # one compiler per core; messages and objects in the sources' order
        for cmd, r in zip(cmds, ex.map(lambda c: subprocess.run(c, capture_output=True, text=True, env=ZIGENV), cmds)):
            if r.returncode: ex.shutdown(wait=False, cancel_futures=True)      # the others need not start any more
            said(r, cmd, 'zig cc ' + os.path.basename(cmd[cmd.index('-c') + 1]))
    return objs


def link_c(objs, base, gsyms, roots, tag, wd):
    """Link at `base` with game symbols fixed to the given absolute addresses.  Returns (blob bytes, syms, text_range)."""
    ld = os.path.join(wd, tag + '.ld')
    elf = os.path.join(wd, tag + '.elf')
    with open(ld, 'w') as f:
        for k, v in gsyms.items():
            f.write('%s = 0x%x;\n' % (k, v))
        f.write("""SECTIONS {
  . = 0x%x;
  .text : { *(.text .text.*) }
  .rodata : { *(.rodata .rodata.* .rodata1) }
  .data : { *(.data .data.* .sdata .sdata.*) }
  .bss : { *(.sbss .sbss.* .bss .bss.* COMMON) }
  /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.gnu.attributes) *(.comment) *(.pdr) *(.mdebug*) *(.note*) *(.eh_frame*) *(.debug*) *(.rel*) }
}
""" % base)
    cmd = [ZIG, 'ld.lld', '-m', 'elf32ltsmip', '-T', ld, '-e', '0', '--gc-sections', '--no-rosegment', '-o', elf] + \
          sum([['-u', r] for r in roots], []) + objs
    run(cmd, 'ld.lld ' + tag)
    d, secs, syms = read_elf(elf)
    alloc = [x for x in secs if x['flags'] & 2 and x['size']]
    for x in alloc:
        if x['addr'] < base:
            die('section %s below base' % x['name'])
    end = max(x['addr'] + x['size'] for x in alloc)
    img = bytearray(end - base)
    text = (0, 0)
    for x in alloc:
        if x['type'] != 8:
            img[x['addr'] - base:x['addr'] - base + x['size']] = d[x['off']:x['off'] + x['size']]
        if x['name'] == '.text':
            text = (x['addr'] - base, x['addr'] - base + x['size'])
    out = {k: v['value'] for k, v in syms.items() if k not in gsyms and k != '_gp' and v['shndx'] < 0xff00 and not k.startswith('$')}
    return bytes(img), out, text


def load_game_syms(path):
    d = {}
    if path and os.path.exists(path):
        for ln in open(path):
            ln = ln.split('#')[0].strip()
            if ln:
                n, a = ln.split()[:2]
                d[n] = int(a, 0)
    return d


# ---------------------------------------------------------------- probe -> relocations
LO_OPS = (9, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x28, 0x29, 0x2a, 0x2b, 0x2e, 0x31, 0x39)


def writes_reg(x, reg):
    op = x >> 26
    if op == 0:
        f = x & 0x3f
        return f not in (8, 0x18, 0x19, 0x1a, 0x1b, 0x11, 0x13, 0xc, 0xd) and ((x >> 11) & 31) == reg
    if op in (8, 9, 0xa, 0xb, 0xc, 0xd, 0xe, 0xf, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26):
        return ((x >> 16) & 31) == reg
    if op == 3: return reg == 31
    return False


def cfg_lo_users(wa, wb, i, reg, n, limit=4000):
    """users (rs == reg, lo-offset ops, word differs in probe) reachable from the lui at word i before reg is
    rewritten; follows both branch outcomes, j targets and delay slots (blob-relative word indices)"""
    def writes(x):
        op = x >> 26
        if op == 0:
            f = x & 0x3f
            return f not in (8, 0x18, 0x19, 0x1a, 0x1b, 0x11, 0x13, 0xc, 0xd) and ((x >> 11) & 31) == reg
        if op in (8, 9, 0xa, 0xb, 0xc, 0xd, 0xe, 0xf, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26):
            return ((x >> 16) & 31) == reg
        if op == 3: return reg == 31
        return False
    def reads(x):
        op = x >> 26
        rs, rt = (x >> 21) & 31, (x >> 16) & 31
        if op == 0: return rs == reg or rt == reg
        if op in (2, 3, 0xf): return False
        if op in (4, 5, 0x14, 0x15, 0x28, 0x29, 0x2a, 0x2b, 0x2e): return rs == reg or rt == reg   # branches, stores
        if op == 0x11: return ((x >> 21) & 31) in (4,) and rt == reg                                  # mtc1
        return rs == reg
    users, seen, todo, steps = [], set(), [i + 1], 0
    READ[0] = False
    while todo and steps < limit:
        j = todo.pop()
        while 0 <= j < n and j not in seen and steps < limit:
            seen.add(j); steps += 1
            x = wa[j]; op = x >> 26
            if ((x >> 21) & 31) == reg and op in LO_OPS and wa[j] != wb[j]:
                users.append(j)
            if reads(x): READ[0] = True
            if writes(x): break
            if op == 2:                                    # j: delay slot then target
                if j + 1 < n and not writes(wa[j + 1]):
                    if ((wa[j + 1] >> 21) & 31) == reg and (wa[j + 1] >> 26) in LO_OPS and wa[j + 1] != wb[j + 1]: users.append(j + 1)
                    seen.add(j + 1)
                    todo.append(((x & 0x3ffffff) - (BLOBBASE_WORD[0])) if BLOBBASE_WORD[0] is not None else -1)
                break
            if op == 0 and (x & 0x3f) in (8, 9):           # jr / jalr: function end (jalr returns, keep going)
                if (x & 0x3f) == 8: break
            if op in (1, 4, 5, 6, 7, 0x14, 0x15, 0x16, 0x17):
                off = (x & 0xffff) - (0x10000 if x & 0x8000 else 0)
                todo.append(j + 1 + off)
            j += 1
    return sorted(set(u for u in users if u > i or True))


READ = [True]           # cfg_lo_users: was reg read at all on a reachable path (False -> dead lui)
BLOBBASE_WORD = [None]   # set by probe_relocs: blob base address >> 2 (j targets are absolute word addresses)


def probe_relocs(A, B, base, segv):
    """A = real assembly, B = probe assembly (shifted). Returns (patched bytes A', relocs[(off,type,addr_seg)])."""
    if len(A) != len(B):
        die('probe assembly differs in size (%d vs %d): layout depends on addresses' % (len(A), len(B)))
    n = len(A) // 4
    wa = list(struct.unpack('<%dI' % n, A[:n * 4]))
    wb = list(struct.unpack('<%dI' % n, B[:n * 4]))
    out = list(wa)
    relocs = []
    claimed = set()
    BLOBBASE_WORD[0] = base >> 2

    def seg_of(addr):
        return 0 if addr < segv[1] else (1 if addr < segv[2] else 2)

    def check(addr, delta, what):
        s = seg_of(addr)
        if delta != D_SEG[s]:
            die('%s at blob+0x%x: target 0x%x is in segment %d but moved by 0x%x in probe (expected 0x%x)' % (what, i * 4, addr, s, delta, D_SEG[s]))
        return s

    for i in range(n):
        a, b = wa[i], wb[i]
        if a == b or i in claimed:
            continue
        op = a >> 26
        pc = base + 4 * i
        if op in (2, 3) and (b >> 26) == op:
            ta = ((a & 0x3ffffff) << 2) | (pc & 0xf0000000)
            tb = ((b & 0x3ffffff) << 2) | (pc & 0xf0000000)
            s = check(ta, tb - ta, 'j/jal')
            out[i] = (a & 0xfc000000) | (((ta - segv[s]) >> 2) & 0x3ffffff)
            relocs.append((4 * i, R26, s)); claimed.add(i)
        elif ((b - a) & 0xffffffff) in D_SEG.values():
            d = (b - a) & 0xffffffff
            s = check(a, d, '.word pointer')
            out[i] = (a - segv[s]) & 0xffffffff
            relocs.append((4 * i, R32, s)); claimed.add(i)
        elif op == 0xf:
            reg = (a >> 16) & 31
            los = []
            for j in range(i + 1, min(n, i + 200)):
                x = wa[j]
                if wa[j] != wb[j] and ((x >> 21) & 31) == reg and (x >> 26) in LO_OPS:
                    los.append(j)
                if (x >> 26) == 0xf and ((x >> 16) & 31) == reg:
                    break
            if not los:   # hoisted / reordered code: walk the control flow from the lui (branches, jumps, delay slots)
                los = cfg_lo_users(wa, wb, i, reg, n)
            if not los:
                die('lui at blob+0x%x differs in probe but no addiu/lw/sw user found (ori-built address?)' % (i * 4))
            fa = ((a & 0xffff) << 16) + s16(wa[los[0]] & 0xffff)
            fb = ((b & 0xffff) << 16) + s16(wb[los[0]] & 0xffff)
            s = check(fa, fb - fa, 'lui/lo pair')
            new = fa - segv[s]
            out[i] = (a & 0xffff0000) | (((new + 0x8000) >> 16) & 0xffff)
            relocs.append((4 * i, HI16, s)); claimed.add(i)
            if all(j in claimed for j in los):
                # every user already relocated under an earlier lui with the same hi: the loader takes a HI16's
                # carry from the LO16 right after it, so move one shared LO16 out of the earlier group (if that
                # group keeps at least one) to sit right after this HI16
                moved = False
                for j in los:
                    e = next((q for q, r in enumerate(relocs) if r[0] == 4 * j and r[1] == LO16), None)
                    if e is None: continue
                    h = e - 1
                    while relocs[h][1] == LO16: h -= 1
                    g = e + 1
                    while g < len(relocs) and relocs[g][1] == LO16: g += 1
                    if g - h - 1 >= 2 and relocs[e][2] == s:
                        ent = relocs.pop(e); relocs.append(ent); moved = True
                        break
                if not moved:
                    die('lui at blob+0x%x: all LO users shared with another lui and none can be moved' % (i * 4))
                continue
            for j in los:
                full = ((a & 0xffff) << 16) + s16(wa[j] & 0xffff)
                if full != fa and ((full + 0x8000) >> 16) != ((fa + 0x8000) >> 16):
                    die('LO user at blob+0x%x has a different carry than the first one' % (j * 4))
                if j in claimed: continue      # already relocated via another lui on the same reg (same hi): once only
                out[j] = (wa[j] & 0xffff0000) | ((full - segv[s]) & 0xffff)
                relocs.append((4 * j, LO16, s)); claimed.add(j)
        elif (a >> 26) in LO_OPS and (a & 0xffff0000) == (b & 0xffff0000):
            # lo user far from its (hoisted) lui: pair with the nearest earlier lui on the base register that differs
            reg = (a >> 21) & 31; k = None
            for j in range(i - 1, max(-1, i - 4000), -1):
                x = wa[j]
                if (x >> 26) == 0xf and ((x >> 16) & 31) == reg:
                    k = j if wa[j] != wb[j] else None
                    break
            if k is None:
                die('word at blob+0x%x changes in probe but is not a recognised absolute reference: %08x %s' % (i * 4, a, m.dis(a, base + 4 * i)))
            full = ((wa[k] & 0xffff) << 16) + s16(a & 0xffff)
            fullb = ((wb[k] & 0xffff) << 16) + s16(b & 0xffff)
            s_ = check(full, fullb - full, 'far lui/lo pair')
            if out[k] == wa[k]:       # the lui itself not relocated yet (it had no near user)
                out[k] = (wa[k] & 0xffff0000) | ((((full - segv[s_]) + 0x8000) >> 16) & 0xffff)
                relocs.append((4 * k, HI16, s_)); claimed.add(k)
            elif ((full + 0x8000) >> 16) != (((((wa[k] & 0xffff) << 16)) + 0x8000) >> 16) and False:
                pass
            out[i] = (a & 0xffff0000) | ((full - segv[s_]) & 0xffff)
            relocs.append((4 * i, LO16, s_)); claimed.add(i)
        else:
            die('word at blob+0x%x changes in probe but is not a recognised absolute reference: %08x %s' % (i * 4, a, m.dis(a, base + 4 * i)))
    return struct.pack('<%dI' % n, *out) + A[n * 4:], relocs


# ---------------------------------------------------------------- trampoline
class Tramp:
    def __init__(self):
        self.words = []
        self.relocs = []   # (word_index, type, addr_seg, target_addr (absolute link-time vaddr))

    def w(self, x): self.words.append(x & 0xffffffff)

    def jump(self, op, target, seg, segv):
        self.relocs.append((len(self.words), R26, seg, target))
        self.w((op << 26) | (((target - segv[seg]) >> 2) & 0x3ffffff))

    def hilo(self, hi_word, lo_word, target, seg, segv):
        """`lui` (hi_word, imm 0) + a load/addiu using its low half (lo_word, imm 0): an absolute address as a HI16 entry
        followed at once by its LO16 (the loader's pairing; rel_table keeps emission order). Values are seg-relative."""
        v = target - segv[seg]
        self.relocs.append((len(self.words), HI16, seg, target)); self.w(hi_word | (((v + 0x8000) >> 16) & 0xffff))
        self.relocs.append((len(self.words), LO16, seg, target)); self.w(lo_word | (v & 0xffff))


def build_tramp(A, d0, d1, handler, seg2v, segv):
    t = Tramp()
    t.w(m.addiu(29, 29, -FRAME))
    for n in SAVE:
        t.w(m.sw(n, 16 + 4 * n, 29))
    t.w(m.addiu(1, 29, FRAME)); t.w(m.sw(1, 16 + 4 * 29, 29))
    t.w(m.mfhi(8)); t.w(m.sw(8, 16 + 4 * 32, 29))
    t.w(m.mflo(8)); t.w(m.sw(8, 16 + 4 * 33, 29))
    for n in range(32):
        t.w(m.swc1(n, 16 + 4 * (34 + n), 29))
    t.w(m.cfc1(8, 31)); t.w(m.sw(8, 16 + 4 * 66, 29))
    t.w(m.addiu(4, 29, 16))
    t.jump(3, handler, 2, segv)
    t.w(m.NOP)
    t.w(m.lw(8, 16 + 4 * 66, 29)); t.w(m.ctc1(8, 31))
    for n in range(32):
        t.w(m.lwc1(n, 16 + 4 * (34 + n), 29))
    t.w(m.lw(8, 16 + 4 * 32, 29)); t.w(m.mthi(8))
    t.w(m.lw(8, 16 + 4 * 33, 29)); t.w(m.mtlo(8))
    for n in SAVE:
        t.w(m.lw(n, 16 + 4 * n, 29))
    t.w(m.addiu(29, 29, FRAME))
    t.w(d0)
    t.jump(2, A + 8, 0, segv)
    t.w(d1)                     # delay slot
    return t


WREG_FLAG = 67                  # regs[67] = "skip original call" flag of --wrap frames (68 words, FRAME is unchanged)


def build_wrap(A, jal_word, pre, post, seg2v, segv, gate=None):
    """Trampoline for `--wrap`.  pre/post: link-time addresses or None; gate: None, ('word', addr, seg) or
    ('area', ptr_addr, ptr_seg, table_addr, mask).  Returns (Tramp, markers)."""
    t = Tramp()
    mk = {}
    R = lambda n: 16 + 4 * n

    def save(skip31):
        for n in SAVE:
            if skip31 and n == 31: continue
            t.w(m.sw(n, R(n), 29))
        t.w(m.mfhi(8)); t.w(m.sw(8, R(32), 29))
        t.w(m.mflo(8)); t.w(m.sw(8, R(33), 29))
        for n in range(32):
            t.w(m.swc1(n, R(34 + n), 29))
        t.w(m.cfc1(8, 31)); t.w(m.sw(8, R(66), 29))

    def restore(skip1):
        t.w(m.lw(8, R(66), 29)); t.w(m.ctc1(8, 31))
        for n in range(32):
            t.w(m.lwc1(n, R(34 + n), 29))
        t.w(m.lw(8, R(32), 29)); t.w(m.mthi(8))
        t.w(m.lw(8, R(33), 29)); t.w(m.mtlo(8))
        for n in SAVE:
            if skip1 and n == 1: continue
            t.w(m.lw(n, R(n), 29))

    xt = ((jal_word & 0x3ffffff) << 2) + segv[0]
    mk['shape'] = 'pre' if post is None else ('post' if pre is None else 'both')
    mk['gate'] = gate[0] if gate else None
    mk['gate_info'] = gate
    LUI = lambda rt: (0xf << 26) | (rt << 16)
    if gate and gate[0] == 'word':
        # the wrap's handlers do nothing while the word is 0: go straight to the original (registers, ra, sp untouched;
        # $1 is free at a call). `lui $1 ; lw $1,lo($1) ; bne $1,$0,full ; nop ; j X ; nop`
        t.hilo(LUI(1), (0x23 << 26) | (1 << 21) | (1 << 16), gate[1], gate[2], segv)
        bi = len(t.words); t.w(0); t.w(m.NOP)
        mk['plain'] = len(t.words); t.jump(2, xt, 0, segv); t.w(m.NOP)
        t.words[bi] = (5 << 26) | (1 << 21) | ((len(t.words) - (bi + 1)) & 0xffff)
        mk['gate_end'] = mk['body0'] = len(t.words)
        t.w(m.addiu(29, 29, -FRAME))
    elif gate and gate[0] == 'area':
        # the handlers do nothing outside some areas: table[(*(area ptr) + 0x11c) & 0x3ff] & mask, a byte table in the
        # blob (ids alias mod 1024: a false positive only runs the full wrap). $24 is borrowed through its frame slot,
        # so the original gets every register as it came.
        mk['body0'] = len(t.words)
        t.w(m.addiu(29, 29, -FRAME)); t.w(m.sw(24, R(24), 29))
        t.hilo(LUI(1), (0x23 << 26) | (1 << 21) | (1 << 16), gate[1], gate[2], segv)          # $1 = area ptr
        b0 = len(t.words); t.w(0); t.w(m.NOP)                                                   # beq $1,$0,plain
        t.w((0x23 << 26) | (1 << 21) | (1 << 16) | 0x11c)                                       # lw $1,0x11c($1)
        t.w((0xc << 26) | (1 << 21) | (1 << 16) | 0x3ff)                                        # andi $1,$1,0x3ff
        v = gate[3] - segv[2]
        t.relocs.append((len(t.words), HI16, 2, gate[3])); t.w(LUI(24) | (((v + 0x8000) >> 16) & 0xffff))
        t.w((1 << 21) | (24 << 16) | (1 << 11) | 0x21)                                          # addu $1,$1,$24
        t.relocs.append((len(t.words), LO16, 2, gate[3])); t.w((0x24 << 26) | (1 << 21) | (1 << 16) | (v & 0xffff))   # lbu
        t.w((0xc << 26) | (1 << 21) | (1 << 16) | (gate[4] & 0xffff))                           # andi $1,$1,mask
        mk['plain'] = len(t.words)
        t.words[b0] = (4 << 26) | (1 << 21) | ((mk['plain'] - (b0 + 1)) & 0xffff)
        t.w(m.lw(24, R(24), 29))                                                                # $24 back on both paths
        b1 = len(t.words); t.w(0); t.w(m.NOP)                                                   # bne $1,$0,full
        t.jump(2, xt, 0, segv); t.w(m.addiu(29, 29, FRAME))                                     # plain: frame popped
        t.words[b1] = (5 << 26) | (1 << 21) | ((len(t.words) - (b1 + 1)) & 0xffff)
        mk['gate_end'] = len(t.words)
        # the beq at b0 lands on `lw $24` (mk['plain']): with no area $1 is 0 and the bne falls through to the plain jump
    else:
        mk['gate_end'] = mk['body0'] = 0
        t.w(m.addiu(29, 29, -FRAME))
    if pre is None:
        # POST only: nothing edits the registers before the call, so they go to the original as they came; only ra
        # (overwritten by our jal), regs[29] (for POST) and the caller's stack args (sp moves) are kept. $1 is free.
        mk['save1'] = len(t.words)
        t.w(m.sw(31, R(31), 29))
        t.w(m.addiu(1, 29, FRAME)); t.w(m.sw(1, R(29), 29))
        t.w(m.sw(0, R(WREG_FLAG), 29))      # regs[67] = 0 as in the other shapes (a POST may read it)
        mk['save1_end'] = len(t.words)
        for k in range(4):                  # forward the caller's stack args (0..12(caller sp)) to our arg area
            t.w(m.lw(1, FRAME + 4 * k, 29)); t.w(m.sw(1, 4 * k, 29))
        mk['orig'] = len(t.words)
        t.jump(3, xt, 0, segv); t.w(m.NOP)
    else:
        mk['save1'] = len(t.words)
        save(False)
        t.w(m.addiu(1, 29, FRAME)); t.w(m.sw(1, R(29), 29))
        t.w(m.sw(0, R(WREG_FLAG), 29))
        mk['save1_end'] = len(t.words)
        t.w(m.addiu(4, 29, 16)); mk['pre'] = len(t.words); t.jump(3, pre, 2, segv); t.w(m.NOP)
        if post is not None:
            for k in range(4):              # forward the caller's stack args (0..12(caller sp)) to our arg area
                t.w(m.lw(8 + k, FRAME + 4 * k, 29))
            for k in range(4):
                t.w(m.sw(8 + k, 4 * k, 29))
        mk['rest1'] = len(t.words)
        restore(True)                       # all but $1
        mk['rest1_end'] = len(t.words)
        t.w(m.lw(1, R(WREG_FLAG), 29))
        bi = len(t.words)
        t.w(0)                              # bne $1,$0,Lpost / Lret  (patched below)
        t.w(m.lw(1, R(1), 29))              # delay slot: $1 restored on both paths
        if post is None:
            # PRE only: the second save/restore would restore exactly what the original left, so the frame is popped
            # and the original is entered by a plain jump with the caller's own ra and sp, as the unwrapped call;
            # it returns straight to the caller. Skipped (regs[67]): return to the caller with PRE's results.
            mk['tail'] = len(t.words)
            t.jump(2, xt, 0, segv)
            t.w(m.addiu(29, 29, FRAME))     # delay slot: the original sees the caller's sp
            t.words[bi] = (5 << 26) | (1 << 21) | (0 << 16) | ((len(t.words) - (bi + 1)) & 0xffff)
            mk['lret'] = len(t.words)
            t.w((31 << 21) | 8)             # jr $31
            t.w(m.addiu(29, 29, FRAME))     # delay slot
            return t, mk, xt
        mk['orig'] = len(t.words)
        t.jump(3, xt, 0, segv); t.w(m.NOP)
        lpost = len(t.words)
        t.words[bi] = (5 << 26) | (1 << 21) | (0 << 16) | ((lpost - (bi + 1)) & 0xffff)
    mk['save2'] = len(t.words)
    save(True)
    mk['save2_end'] = len(t.words)
    t.w(m.addiu(4, 29, 16)); mk['post'] = len(t.words); t.jump(3, post, 2, segv); t.w(m.NOP)
    mk['rest2'] = len(t.words)
    restore(False)
    mk['rest2_end'] = len(t.words)
    t.w((31 << 21) | 8)                     # jr $31
    t.w(m.addiu(29, 29, FRAME))             # delay slot
    return t, mk, xt


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--in', dest='inp', required=True, help='input BOOT.BIN (a COPY)')
    ap.add_argument('--src', action='append', required=True, help='blob source: one armips .asm, or any number of .c/.S')
    ap.add_argument('--hook', action='append', default=[], help='ADDR=SYMBOL trampoline hook (module-relative address, hex)')
    ap.add_argument('--jal', action='append', default=[], help='ADDR=SYMBOL: retarget the existing jal at ADDR')
    ap.add_argument('--wrap', action='append', default=[], help='ADDR=PRE,POST: ABI-safe wrapper of the existing jal at ADDR (- = none)')
    ap.add_argument('--word', action='append', default=[], help='ADDR=SYMBOL: repoint the data pointer at ADDR')
    ap.add_argument('--replace', action='append', default=[], help='ADDR=SYMBOL: j SYMBOL;nop over the function at ADDR')
    ap.add_argument('--move', action='append', default=[], help='ADDR:SIZE=SYMBOL: retarget every relocated reference into [ADDR,ADDR+SIZE) to SYMBOL')
    ap.add_argument('-I', dest='incs', action='append', default=[], help='extra include dir for C')
    ap.add_argument('--syms', help='game_syms.txt (name addr)')
    ap.add_argument('--out', default=None, help='output dir (default: <in dir>\\..\\out)')
    a = ap.parse_args()
    out_dir = a.out or os.path.join(os.path.dirname(os.path.abspath(a.inp)), '..', 'out')
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    if os.path.abspath(a.inp).startswith(os.path.abspath(os.path.join(HERE, '..', 'PSP_UNPACKED_BACKUP'))):
        die('refusing to use the pristine backup as input; use a copy')
    gsyms = load_game_syms(a.syms)

    orig = open(a.inp, 'rb').read()
    info = pspelf.parse(orig)
    eh, ph, sh = info['eh'], info['ph'], info['sh']
    if eh['type'] != 0xffa0 or len(ph) != 2:
        die('input is not the expected 2-segment PRX (already injected?)')
    for k in (58, 59, 60):
        if sh[k]['type'] != 0 or sh[k]['size'] != 0:
            die('section header slot %d not free' % k)
    seg1_end = ph[1]['vaddr'] + ph[1]['memsz']
    seg2v = align(seg1_end, 0x100)
    segv = {0: ph[0]['vaddr'], 1: ph[1]['vaddr'], 2: seg2v}
    text_end = sh[1]['size']

    # ---- build (real + probe)
    wd = os.path.join(out_dir, 'build')
    os.makedirs(wd, exist_ok=True)
    cmode = any(x.lower().endswith(('.c', '.s')) for x in a.src)
    if cmode:
        if any(x.lower().endswith('.asm') for x in a.src):
            die('cannot mix armips .asm with C/.S sources')
        roots = [h.split('=')[1] for h in a.hook + a.jal + a.word + a.replace + a.move] + [x for h in a.wrap for x in h.split('=')[1].split('@')[0].split(',') if x != '-'] \
            + [h.split('@')[1].split(':')[1] for h in a.wrap if '@' in h]
        objs = compile_c(a.src, wd, a.incs)
        build = lambda base, gs, tag: link_c(objs, base, gs, roots, tag, wd)
    else:
        if len(a.src) != 1:
            die('armips mode takes exactly one --src')
        build = lambda base, gs, tag: run_armips(a.src[0], base, gs, tag, wd) + ((0, 0),)
    A_, symsA, text_rng = build(seg2v, gsyms, 'real')
    pg = {k: v + D_SEG[0 if v < segv[1] else 1] for k, v in gsyms.items()}
    B_, _, _ = build(seg2v + D_SEG[2], pg, 'probe')
    blob, brel = probe_relocs(A_, B_, seg2v, segv)
    if cmode:
        bad = allegrex_check.scan(struct.unpack('<%dI' % ((text_rng[1] - text_rng[0]) // 4), blob[text_rng[0]:text_rng[1]]), seg2v + text_rng[0])
        for ad, w, why in bad:
            print('  UNSUPPORTED opcode at 0x%x: %08x %s  (%s)' % (ad, w, m.dis(w, ad), why))
        if bad:
            die('compiler output uses opcodes the Allegrex lacks (%d, see above)' % len(bad))
        odd = [4 * i + text_rng[0] for i in range((text_rng[1] - text_rng[0]) // 4)
               if u32(blob, text_rng[0] + 4 * i) >> 16 == 0x27bd and u32(blob, text_rng[0] + 4 * i) & 15]
        if odd:                                  # addiu sp, sp, N: every frame, ours in C and in .S, keeps sp 16-aligned
            die('stack frame that is not a multiple of 16 at blob+0x%x (%d in all)' % (odd[0], len(odd)))
        gp = [(text_rng[0] + 4 * i) for i in range((text_rng[1] - text_rng[0]) // 4) if uses_gp(struct.unpack_from('<I', blob, text_rng[0] + 4 * i)[0])]
        if gp:
            die('compiled code touches $gp at blob+0x%x ... (gp must never be used/clobbered; -G0 -mno-abicalls expected)' % gp[0])
        print('allegrex_check: %d code words in .text, all supported' % ((text_rng[1] - text_rng[0]) // 4))
    blob = blob + b'\0' * (align(len(blob), 16) - len(blob))
    print('blob: %d bytes at vaddr 0x%x, %d relocs (R26=%d HI16=%d LO16=%d R32=%d)' % (
        len(blob), seg2v, len(brel), *[sum(1 for r in brel if r[1] == t) for t in (R26, HI16, LO16, R32)]))

    # ---- hooks
    out = bytearray(orig)
    text_words = [u32(orig, ph[0]['off'] + o) for o in range(0, text_end, 4)]
    reloc_offs_text = {r['off'] for r in info['relocs'] if r['sec'] == 2}
    data_ptrs = {u32(orig, ph[r['ofs_seg']]['off'] + r['off']) for r in info['relocs'] if r['type'] == R32 and r['ofs_seg'] == 0}
    tramps, hook_relocs, hooks = [], [], []
    payload = bytearray(blob)
    for h in a.hook:
        s_addr, sym = h.split('=')
        A = int(s_addr, 0)
        if sym not in symsA:
            die('hook symbol %s not found in blob' % sym)
        if A % 4 or A + 8 > text_end:
            die('bad hook address 0x%x' % A)
        d0, d1 = text_words[A // 4], text_words[A // 4 + 1]
        for nm, w in (('first', d0), ('second', d1)):
            if m.is_branch_or_jump(w) or (w >> 26) == 0x10 or w == 0x0000000c:
                die('displaced %s instruction %08x (%s) is branch/jump/special, not relocatable' % (nm, w, m.dis(w, A)))
        if A >= 4 and m.is_branch_or_jump(text_words[A // 4 - 1]):
            die('hook site 0x%x is in a branch delay slot' % A)
        if reloc_offs_text & {A, A + 4}:
            die('displaced instruction at 0x%x carries a relocation (HI16/LO16/J26); hook elsewhere' % A)
        for k, w in enumerate(text_words):
            t = m.branch_target(w, 4 * k)
            if t == A + 4 and 4 * k != A:
                die('0x%x is a branch/jump target (from 0x%x); cannot hook at 0x%x' % (A + 4, 4 * k, A))
        if (A + 4) in data_ptrs:
            die('0x%x is referenced by a data pointer' % (A + 4))
        toff = len(payload)
        t = build_tramp(A, d0, d1, symsA[sym], seg2v, segv)
        for wd_ in t.words: payload += struct.pack('<I', wd_)
        for idx, typ, seg, target in t.relocs:
            brel.append((toff + 4 * idx, typ, seg))
        # patch hook site
        jfield = ((seg2v + toff - seg2v) >> 2) & 0x3ffffff
        o = ph[0]['off'] + A
        out[o:o + 4] = struct.pack('<I', (2 << 26) | jfield)
        out[o + 4:o + 8] = struct.pack('<I', 0)
        hook_relocs.append((A, R26, 2))
        hooks.append((A, sym, symsA[sym], seg2v + toff, len(t.words), d0, d1))
    edits = []     # (kind, addr, sym, sym link addr, reloc entry file offset or None, original)

    def sym_addr(sym):
        if sym not in symsA:
            die('symbol %s not found in blob' % sym)
        return symsA[sym]

    def find_reloc(typ, seg, off):
        r = [x for x in info['relocs'] if x['off'] == off and x['ofs_seg'] == seg and x['type'] == typ and x['sec'] not in (59, 60)]
        return r[0] if r else None

    for h in a.jal:
        s_addr, sym = h.split('=')
        A = int(s_addr, 0); sa = sym_addr(sym)
        w = text_words[A // 4] if A % 4 == 0 and A < text_end else 0
        if (w >> 26) != 3:
            die('--jal 0x%x: word is %08x (%s), not a jal' % (A, w, m.dis(w, A)))
        r = find_reloc(R26, 0, A)
        if not r:
            die('--jal 0x%x: no existing R_MIPS_26 relocation entry for this jal' % A)
        o = ph[0]['off'] + A
        out[o:o + 4] = struct.pack('<I', (3 << 26) | (((sa - seg2v) >> 2) & 0x3ffffff))
        struct.pack_into('<I', out, r['entoff'] + 4, R26 | (0 << 8) | (2 << 16))
        edits.append(('jal', A, sym, sa, r['entoff'], w))
    wraps = []
    for h in a.wrap:
        s_addr, names = h.split('=')
        A = int(s_addr, 0)
        names, _, gspec = names.partition('@')
        pre_n, post_n = (names.split(',') + ['-'])[:2]
        gate = None
        if gspec:                           # @word:SYM  or  @area:TABLE:MASK (see --wrap)
            gk = gspec.split(':')
            if gk[0] == 'word' and len(gk) == 2:
                gate = ('word', sym_addr(gk[1]), 2)
            elif gk[0] == 'area' and len(gk) == 3:
                if 'GAME_cur_area' not in gsyms: die('--wrap 0x%x: @area needs game symbol GAME_cur_area' % A)
                pa = gsyms['GAME_cur_area']
                gate = ('area', pa, 0 if pa < segv[1] else 1, sym_addr(gk[1]), int(gk[2], 0))
                if not 0 < gate[4] <= 0xff: die('--wrap 0x%x: @area mask must be 1..0xff' % A)
            else:
                die('--wrap 0x%x: bad gate %r' % (A, gspec))
        if pre_n == '-' and post_n == '-':
            die('--wrap 0x%x: PRE and POST are both empty' % A)
        w = text_words[A // 4] if A % 4 == 0 and A < text_end else 0
        if (w >> 26) != 3:
            die('--wrap 0x%x: word is %08x (%s), not a jal' % (A, w, m.dis(w, A)))
        r = find_reloc(R26, 0, A)
        if not r:
            die('--wrap 0x%x: no existing R_MIPS_26 relocation entry for this jal' % A)
        pre = None if pre_n == '-' else sym_addr(pre_n)
        post = None if post_n == '-' else sym_addr(post_n)
        toff = len(payload)
        t, mk, xt = build_wrap(A, w, pre, post, seg2v, segv, gate)
        for wd_ in t.words: payload += struct.pack('<I', wd_)
        for idx, typ, seg, target in t.relocs:
            brel.append((toff + 4 * idx, typ, seg))
        o = ph[0]['off'] + A
        out[o:o + 4] = struct.pack('<I', (3 << 26) | ((toff >> 2) & 0x3ffffff))
        struct.pack_into('<I', out, r['entoff'] + 4, R26 | (0 << 8) | (2 << 16))
        edits.append(('jal', A, 'wrap(%s,%s)' % (pre_n, post_n), seg2v + toff, r['entoff'], w))
        wraps.append((A, pre_n, pre, post_n, post, seg2v + toff, len(t.words), xt, mk))
    for h in a.word:
        s_addr, sym = h.split('=')
        A = int(s_addr, 0); sa = sym_addr(sym)
        seg = 0 if A < segv[1] else 1
        so = A - segv[seg]
        if A % 4 or so + 4 > ph[seg]['filesz']:
            die('--word 0x%x: not a file-backed aligned address' % A)
        r = find_reloc(R32, seg, so)
        if not r:
            die('--word 0x%x: no existing R_MIPS_32 relocation entry (not a relocated pointer)' % A)
        o = ph[seg]['off'] + so
        old = u32(orig, o)
        out[o:o + 4] = struct.pack('<I', sa - seg2v)
        struct.pack_into('<I', out, r['entoff'] + 4, R32 | (seg << 8) | (2 << 16))
        edits.append(('word', A, sym, sa, r['entoff'], old))
    # --move: pairs come from the CODE (the lui that feeds each relocated LO16), not from table order: the table
    # is not strictly grouped (a LO16 entry can sit after an unrelated HI16).  The PSP loader (and PPSSPP) relocates
    # a LO16 on its own (low 16 + segment base) and takes a HI16's carry from the NEXT LO16 entry in the table, so
    # that "carry source" must stay a LO16 of the same pair (checked below for every HI16, moved or not).
    MOVE_INFO['pair'] = {}; MOVE_INFO['carry'] = {}; MOVE_INFO['entoffs'] = set()
    if a.move:
        R = [r for r in info['relocs'] if r['sec'] not in (59, 60)]
        def rw(r, o=None): return u32(orig, ph[r['ofs_seg']]['off'] + (r['off'] if o is None else o))
        hi_at = {(r['ofs_seg'], r['off']): r for r in R if r['type'] == HI16}
        tprev = {}                                 # LO16 entoff -> nearest preceding HI16 entry in table order
        last = None
        for r in R:
            if r['type'] == HI16: last = r
            elif r['type'] == LO16: tprev[r['entoff']] = last
        def uncond(w):                             # b / j / jr: execution does not fall through
            return (w >> 26) == 2 or ((w >> 26) == 4 and (w >> 16) & 0x3ff == 0) or (w >> 26 == 0 and w & 0x3f == 8)
        def code_hi(lo):
            # nearest preceding lui of the base register that falls through to the LO16; if an unconditional jump
            # lies in between, the LO16 is reached by a branch: use the table's preceding HI16 if it loads that reg
            rs = (rw(lo) >> 21) & 31; blocked = False
            for back in range(1, 400):
                o = lo['off'] - 4 * back
                if o < 0: break
                w = rw(lo, o)
                if back >= 2 and uncond(w): blocked = True
                if (w >> 26) == 0xf and ((w >> 16) & 31) == rs:
                    if not blocked: return hi_at.get((lo['ofs_seg'], o))
                    break
            t = tprev.get(lo['entoff'])
            if t is not None and t['ofs_seg'] == lo['ofs_seg'] and ((rw(t) >> 16) & 31) == rs and t['off'] < lo['off']: return t
            return None
        los_of = {}                                # HI16 entoff -> its LO16 entries (code pairing)
        hi_of = {}                                 # LO16 entoff -> HI16 entry
        for r in R:
            if r['type'] == LO16:
                h = code_hi(r)
                if h is not None and h['addr_seg'] == r['addr_seg']:
                    hi_of[r['entoff']] = h; los_of.setdefault(h['entoff'], []).append(r)
        carry = {}                                 # HI16 entoff -> next LO16 entry in table order (loader's carry source)
        nxt = None
        for r in reversed(R):
            if r['type'] == HI16: carry[r['entoff']] = nxt
            elif r['type'] == LO16: nxt = r
        moved_lo = {}                              # LO16 entoff -> new immediate (segment-2 relative target)
    for h in a.move:
        rng, sym = h.split('=')
        s_addr, s_size = rng.split(':')
        MA, MS = int(s_addr, 0), int(s_size, 0); sa = sym_addr(sym)
        mseg = 0 if MA < segv[1] else 1
        lo_t, hi_t = MA - segv[mseg], MA - segv[mseg] + MS          # immediates are segment-relative
        nmoved = 0
        for hent, los in los_of.items():
            hr = hi_of[los[0]["entoff"]]
            if hr['addr_seg'] != mseg: continue
            hw = rw(hr)
            tg = [((hw & 0xffff) << 16) + s16(rw(lo) & 0xffff) for lo in los]
            inside = [lo_t <= t < hi_t for t in tg]
            if not any(inside): continue
            if not all(inside): die('--move 0x%x: lui at seg%d+0x%x feeds LO16s inside and outside the range' % (MA, hr['ofs_seg'], hr['off']))
            new_t = [sa - seg2v + (t - lo_t) for t in tg]
            if len({(v + 0x8000) >> 16 for v in new_t}) != 1:
                die('--move 0x%x: LO16s of lui at 0x%x need different new HI values' % (MA, hr['off']))
            o = ph[hr['ofs_seg']]['off'] + hr['off']
            out[o:o + 4] = struct.pack('<I', (hw & 0xffff0000) | (((new_t[0] + 0x8000) >> 16) & 0xffff))
            struct.pack_into('<I', out, hr['entoff'] + 4, HI16 | (hr['ofs_seg'] << 8) | (2 << 16))
            edits.append(('imm', hr['ofs_seg'] * 0x10000000 + hr['off'], sym, sa + (tg[0] - lo_t), hr['entoff'], hw))
            MOVE_INFO['entoffs'].add(hr['entoff'])
            for lo, v, t in zip(los, new_t, tg):
                ol = ph[lo['ofs_seg']]['off'] + lo['off']; lw = rw(lo)
                out[ol:ol + 4] = struct.pack('<I', (lw & 0xffff0000) | (v & 0xffff))
                struct.pack_into('<I', out, lo['entoff'] + 4, LO16 | (lo['ofs_seg'] << 8) | (2 << 16))
                edits.append(('imm', lo['ofs_seg'] * 0x10000000 + lo['off'], sym, sa + (t - lo_t), lo['entoff'], lw))
                MOVE_INFO['pair'][lo['entoff']] = hr; MOVE_INFO['entoffs'].add(lo['entoff'])
                moved_lo[lo['entoff']] = v
            MOVE_INFO['carry'][hr['entoff']] = carry[hr['entoff']]
            nmoved += 1
        for r in R:
            if r['type'] == R32 and r['addr_seg'] == mseg:
                o = ph[r['ofs_seg']]['off'] + r['off']; v = u32(orig, o)
                if lo_t <= v < hi_t:
                    out[o:o + 4] = struct.pack('<I', sa - seg2v + (v - lo_t))
                    struct.pack_into('<I', out, r['entoff'] + 4, R32 | (r['ofs_seg'] << 8) | (2 << 16))
                    edits.append(('imm32', r['ofs_seg'] * 0x10000000 + r['off'], sym, sa + (v - lo_t), r['entoff'], v))
                    MOVE_INFO['entoffs'].add(r['entoff'])
                    nmoved += 1
        if not nmoved: die('--move 0x%x: no relocated reference into the range' % MA)
        print('MOVE 0x%x..0x%x -> %s (0x%x): %d references retargeted' % (MA, MA + MS, sym, sa, nmoved))
    if a.move:
        # loader carry check: every HI16 takes its carry from the next LO16 entry in the table
        for hent, c in carry.items():
            if c is None: continue
            mh = hent in MOVE_INFO['carry']; mc = c['entoff'] in moved_lo
            if mh and not (c['entoff'] in moved_lo and hi_of.get(c['entoff']) is not None and hi_of[c['entoff']]['entoff'] == hent):
                die('--move: moved HI16 (entry @0x%x) takes its carry from LO16 seg%d+0x%x that is not its own pair' % (hent, c['ofs_seg'], c['off']))
            if not mh and mc:
                die('--move: unmoved HI16 (entry @0x%x) takes its carry from moved LO16 seg%d+0x%x' % (hent, c['ofs_seg'], c['off']))
    for h in a.replace:
        s_addr, sym = h.split('=')
        A = int(s_addr, 0); sa = sym_addr(sym)
        if A % 4 or A + 8 > text_end:
            die('bad --replace address 0x%x' % A)
        if reloc_offs_text & {A, A + 4}:
            die('--replace 0x%x: first two instructions carry relocations' % A)
        for k, w in enumerate(text_words):
            t = m.branch_target(w, 4 * k)
            if t == A + 4 and 4 * k != A:
                die('0x%x is a branch/jump target (from 0x%x)' % (A + 4, 4 * k))
        d0, d1 = text_words[A // 4], text_words[A // 4 + 1]
        o = ph[0]['off'] + A
        out[o:o + 4] = struct.pack('<I', (2 << 26) | (((sa - seg2v) >> 2) & 0x3ffffff))
        out[o + 4:o + 8] = struct.pack('<I', 0)
        hook_relocs.append((A, R26, 2))
        edits.append(('replace', A, sym, sa, None, (d0, d1)))
    payload += b'\0' * (align(len(payload), 16) - len(payload))

    # ---- append payload, rel tables, shstrtab, phdrs
    def pad(x):
        out.extend(b'\0' * (align(len(out), x) - len(out)))
    pad(16)
    seg2_off = len(out)
    out += payload
    pad(8)

    def rel_table(entries, ofs_seg):
        b = bytearray()
        for off, typ, aseg in entries:
            b += struct.pack('<II', off, typ | (ofs_seg << 8) | (aseg << 16))
        return b

    # entries stay in emission order: every HI16 is immediately followed by its LO16(s), like the original table
    rel_inj_off = len(out); rel_inj = rel_table(brel, 2); out += rel_inj; pad(8)
    rel_txt_off = len(out); rel_txt = rel_table(hook_relocs, 0); out += rel_txt; pad(8)
    # new shstrtab
    s = sh[64]
    oldstr = orig[s['off']:s['off'] + s['size']]
    newstr = bytearray(oldstr)
    names = {}
    for nm in ('.inject', '.rel.inject', '.rel.text.inj'):
        names[nm] = len(newstr); newstr += nm.encode() + b'\0'
    shstr_off = len(out); out += newstr; pad(4)
    # new program header table
    pad(16)
    ph_off = len(out)
    for p in ph:
        out += struct.pack('<IIIIIIII', p['type'], p['off'], p['vaddr'], p['paddr'], p['filesz'], p['memsz'], p['flags'], p['align'])
    out += struct.pack('<IIIIIIII', 1, seg2_off, seg2v, 0, len(payload), len(payload), 7, 16)
    # header edits
    struct.pack_into('<I', out, 28, ph_off)      # e_phoff
    struct.pack_into('<H', out, 44, 3)           # e_phnum
    shoff = eh['shoff']

    def set_sh(idx, name, typ, flags, addr, off, size, link, inf, al, es):
        struct.pack_into('<IIIIIIIIII', out, shoff + 40 * idx, name, typ, flags, addr, off, size, link, inf, al, es)
    set_sh(58, names['.inject'], 1, 7, seg2v, seg2_off, len(payload), 0, 0, 16, 0)
    set_sh(59, names['.rel.inject'], SHT_SCE_REL, 0, 0, rel_inj_off, len(rel_inj), 62, 58, 4, 8)
    set_sh(60, names['.rel.text.inj'], SHT_SCE_REL, 0, 0, rel_txt_off, len(rel_txt), 62, 1, 4, 8)
    set_sh(64, s['name_off'], s['type'], s['flags'], 0, shstr_off, len(newstr), 0, 0, 1, 0)

    for nm in ('BOOT.BIN', 'EBOOT.BIN'):
        open(os.path.join(out_dir, nm), 'wb').write(out)
    open(os.path.join(out_dir, 'blob_symbols.txt'), 'w').write(
        ''.join('%08x %s\n' % (v, k) for k, v in sorted(symsA.items(), key=lambda kv: kv[1])))
    print('wrote %s\\BOOT.BIN and EBOOT.BIN (%d bytes, original %d)' % (out_dir, len(out), len(orig)))

    verify(os.path.join(out_dir, 'BOOT.BIN'), orig, a, gsyms, hooks, seg2v, segv, len(blob), build, edits, text_rng, cmode, wraps)


# ---------------------------------------------------------------- verification
MOVE_INFO = {'pair': {}, 'carry': {}, 'entoffs': set()}


def verify(path, orig, args, gsyms, hooks, seg2v, segv, blob_len, build, edits, text_rng, cmode, wraps=()):
    d = open(path, 'rb').read()
    info = pspelf.parse(d)
    ph, sh = info['ph'], info['sh']
    fail = []
    print('\n=== VERIFY (re-parse of %s) ===' % path)
    print('ELF type 0x%x, phnum %d, phoff 0x%x' % (info['eh']['type'], len(ph), info['eh']['phoff']))
    for p in ph:
        print('  ph[%d] type=%d off=0x%x vaddr=0x%x filesz=0x%x memsz=0x%x flags=%d' % (p['idx'], p['type'], p['off'], p['vaddr'], p['filesz'], p['memsz'], p['flags']))
    for k in (58, 59, 60, 64):
        s = sh[k]; print('  sec[%d] %-14s type=0x%x addr=0x%x off=0x%x size=0x%x link=%d info=%d' % (k, s.get('name', ''), s['type'], s['addr'], s['off'], s['size'], s['link'], s['info']))
    # 1. original bytes identical except known edits
    diffs = []
    i = 0
    n = len(orig)
    while i < n:
        if d[i] != orig[i]:
            j = i
            while j < n and d[j] != orig[j]: j += 1
            diffs.append((i, j)); i = j
        else:
            i += 1
    print('  changed ranges inside original file extent:')
    allowed = [(28, 32), (44, 46)] + [(info['eh']['shoff'] + 40 * k, info['eh']['shoff'] + 40 * k + 40) for k in (58, 59, 60, 64)] + [(ph[0]['off'] + h[0], ph[0]['off'] + h[0] + 8) for h in hooks]
    for e in edits:
        if e[0] == 'jal': allowed.append((ph[0]['off'] + e[1], ph[0]['off'] + e[1] + 4))
        if e[0] == 'replace': allowed.append((ph[0]['off'] + e[1], ph[0]['off'] + e[1] + 8))
        if e[0] == 'word':
            sg = 0 if e[1] < segv[1] else 1
            allowed.append((ph[sg]['off'] + e[1] - segv[sg], ph[sg]['off'] + e[1] - segv[sg] + 4))
        if e[0] in ('imm', 'imm32'):
            sg, of = e[1] >> 28, e[1] & 0xfffffff
            allowed.append((ph[sg]['off'] + of, ph[sg]['off'] + of + 4))
        if e[4]: allowed.append((e[4] + 4, e[4] + 8))
    allowed.sort()                      # coalesce touching/adjacent windows (e.g. two hooks at ADDR and ADDR+8)
    merged = []
    for x, y in allowed:
        if merged and x <= merged[-1][1]: merged[-1] = (merged[-1][0], max(merged[-1][1], y))
        else: merged.append((x, y))
    allowed = merged
    for a_, b_ in diffs:
        ok = any(a_ >= x and b_ <= y for x, y in allowed)
        print('    0x%07x-0x%07x %s' % (a_, b_, 'ok (expected)' if ok else 'UNEXPECTED'))
        if not ok: fail.append('unexpected change at 0x%x' % a_)
    print('  appended: %d bytes after original EOF' % (len(d) - n))
    # 2. simulate loader
    base = {0: LOADBASE + segv[0], 1: LOADBASE + segv[1], 2: LOADBASE + segv[2]}
    mem = {}      # (seg, off) words we care about
    s2 = ph[2]
    new = [r for r in info['relocs'] if (r['sec'] in (59, 60) or r['addr_seg'] == 2) and r['entoff'] not in MOVE_INFO['entoffs']]
    img = {0: {}, 1: {}, 2: bytearray(d[s2['off']:s2['off'] + s2['filesz']])}

    def get(seg, off):
        if seg == 2: return struct.unpack_from('<I', img[2], off)[0]
        return img[seg].get(off, u32(d, ph[seg]['off'] + off))

    def put(seg, off, v):
        if seg == 2: struct.pack_into('<I', img[2], off, v & 0xffffffff)
        else: img[seg][off] = v & 0xffffffff
    k = 0
    while k < len(new):
        r = new[k]
        if r['type'] == R26:
            w = get(r['ofs_seg'], r['off'])
            put(r['ofs_seg'], r['off'], (w & 0xfc000000) | (((w & 0x3ffffff) + (base[r['addr_seg']] >> 2)) & 0x3ffffff)); k += 1
        elif r['type'] == R32:
            put(r['ofs_seg'], r['off'], get(r['ofs_seg'], r['off']) + base[r['addr_seg']]); k += 1
        elif r['type'] == HI16:
            hi = r; los = []
            k += 1
            while k < len(new) and new[k]['type'] == LO16:
                los.append(new[k]); k += 1
            if not los: fail.append('HI16 without LO16 at 0x%x' % hi['off']); continue
            hw = get(hi['ofs_seg'], hi['off'])
            addb = base[hi['addr_seg']]
            first = ((hw & 0xffff) << 16) + s16(get(los[0]['ofs_seg'], los[0]['off']) & 0xffff) + addb
            put(hi['ofs_seg'], hi['off'], (hw & 0xffff0000) | (((first + 0x8000) >> 16) & 0xffff))
            for lo in los:
                lw = get(lo['ofs_seg'], lo['off'])
                full = ((hw & 0xffff) << 16) + s16(lw & 0xffff) + addb
                put(lo['ofs_seg'], lo['off'], (lw & 0xffff0000) | (full & 0xffff))
        else:
            fail.append('unknown reloc type %d' % r['type']); k += 1
    print('  simulated PSP loader at module base 0x%08x: applied %d new relocation entries' % (LOADBASE, len(new)))
    # 3. blob equals direct assembly at the runtime address
    rg = {kk: v + LOADBASE for kk, v in gsyms.items()}
    wd = os.path.join(os.path.dirname(path), 'build')
    C, vsyms, _ = build(base[2], rg, 'verify')
    got = bytes(img[2][:blob_len])
    if got[:len(C)] == C and len(C) <= blob_len:
        print('  blob after relocation == %s at 0x%08x: IDENTICAL (%d bytes)' % ('C relink' if cmode else 'armips assembly', base[2], len(C)))
    else:
        bad = [i for i in range(0, min(len(C), blob_len), 4) if got[i:i + 4] != C[i:i + 4]]
        fail.append('relocated blob differs from direct assembly at %s' % [hex(b) for b in bad[:8]])
    # 4. hooks
    for (A, sym, saddr, taddr, nw, d0, d1) in hooks:
        print('\n  HOOK 0x%x -> %s (handler link-addr 0x%x), trampoline at 0x%x (%d words)' % (A, sym, saddr, taddr, nw))
        w0 = u32(d, ph[0]['off'] + A)   # as stored
        r0 = get(0, A)
        print('   original : %08x %-28s | %08x %s' % (d0, m.dis(d0, A), d1, m.dis(d1, A + 4)))
        print('   in file  : %08x %-28s | %08x %s   [stored seg-relative, reloc R_MIPS_26 addr_seg=2]' % (w0, m.dis(w0, A), u32(d, ph[0]['off'] + A + 4), 'nop'))
        tgt = m.branch_target(r0, base[0] + A)
        print('   at runtime (base 0x%08x): %08x  %s' % (LOADBASE, r0, m.dis(r0, base[0] + A)))
        if tgt != base[2] + (taddr - seg2v): fail.append('hook j does not reach trampoline')
        toff = taddr - seg2v
        tw = [struct.unpack_from('<I', img[2], toff + 4 * q)[0] for q in range(nw)]
        lines = ['     %08x: %08x  %s' % (base[2] + toff + 4 * q, w, m.dis(w, base[2] + toff + 4 * q)) for q, w in enumerate(tw)]
        # print abbreviated: first 4, the call, last ~12
        ci = [q for q, w in enumerate(tw) if w >> 26 == 3][0]
        show = list(range(0, 4)) + list(range(ci - 3, ci + 3)) + list(range(nw - 8, nw))
        last = -2
        for q in sorted(set(show)):
            if q != last + 1: print('     ...')
            print(lines[q]); last = q
        if tw[ci] >> 26 != 3 or m.branch_target(tw[ci], 0) != base[2] + (saddr - seg2v):
            fail.append('trampoline jal does not reach handler')
        if tw[nw - 2] >> 26 != 2 or m.branch_target(tw[nw - 2], 0) != base[0] + A + 8:
            fail.append('trampoline j does not return to A+8')
        stores = {w & 0xffff for w in tw[:nw - 3] if (w >> 26) in (0x2b, 0x39) and ((w >> 21) & 31) == 29}
        loads = {w & 0xffff for w in tw[:nw - 3] if (w >> 26) in (0x23, 0x31) and ((w >> 21) & 31) == 29}
        want = {16 + 4 * i for i in range(NREGS) if i not in (0, 29)}
        want_l = want - {16 + 4 * 32, 16 + 4 * 33, 16 + 4 * 66} | {16 + 4 * 32, 16 + 4 * 33, 16 + 4 * 66}
        if stores != want | {16 + 4 * 29} or loads != want_l:
            fail.append('trampoline save/restore slots differ: missing st %s ld %s' % (sorted((want | {16 + 4 * 29}) - stores), sorted(want_l - loads)))
        else:
            print('   trampoline saves+restores regs[1..28,30,31], hi, lo, $f0-$f31, fcr31 (%d slots, frame %d)' % (len(want), FRAME))
        if tw[nw - 3] != d0 or tw[nw - 1] != d1:
            fail.append('displaced instructions not preserved')
    # 4b. wrap trampolines
    for (A, pre_n, pre, post_n, post, taddr, nw, xt, mk) in wraps:
        toff = taddr - seg2v
        tw = [struct.unpack_from('<I', img[2], toff + 4 * q)[0] for q in range(nw)]
        print('\n  WRAP 0x%x: PRE=%s POST=%s, trampoline at 0x%x (%d words), original callee 0x%x' % (A, pre_n, post_n, taddr, nw, xt))
        orig_w = u32(orig, ph[0]['off'] + A)
        print('   original site : %08x %s' % (orig_w, m.dis(orig_w, A)))
        r0 = get(0, A)
        print('   runtime site   : %08x %s   (expect jal 0x%x = trampoline)' % (r0, m.dis(r0, base[0] + A), base[2] + toff))
        if r0 >> 26 != 3 or m.branch_target(r0, base[0] + A) != base[2] + toff: fail.append('wrap site 0x%x does not reach trampoline' % A)
        calls = [q for q, w in enumerate(tw) if w >> 26 == 3]
        want_calls = [x for x in (mk.get('pre'), mk.get('orig'), mk.get('post')) if x is not None]
        if calls != want_calls: fail.append('wrap 0x%x: jal positions %s != %s' % (A, calls, want_calls))
        else:
            for q in calls:
                tg = m.branch_target(tw[q], base[2] + toff + 4 * q)
                nm = 'PRE' if q == mk.get('pre') else ('ORIGINAL' if q == mk.get('orig') else 'POST')
                exp = base[0] + xt if nm == 'ORIGINAL' else base[2] + ((pre if nm == 'PRE' else post) - seg2v)
                print('   jal @+0x%03x %-8s -> 0x%08x %s' % (4 * q, nm, tg, 'ok' if tg == exp else 'WRONG (expect 0x%08x)' % exp))
                if tg != exp: fail.append('wrap 0x%x %s jal target wrong' % (A, nm))
                if tw[q + 1] != 0: fail.append('wrap 0x%x: delay slot of jal @%d is not nop' % (A, q))
        sh = mk['shape']
        blocks = []
        if sh != 'post': blocks += [('save1', 'save1', 'save1_end', True, ()), ('restore1', 'rest1', 'rest1_end', False, (1,))]
        if sh != 'pre': blocks += [('save2', 'save2', 'save2_end', True, (31,)), ('restore2', 'rest2', 'rest2_end', False, ())]
        for tag, k0, k1, isst, skip in blocks:
            x0, x1 = mk[k0], mk[k1]
            ops = (0x2b, 0x39) if isst else (0x23, 0x31)
            got = {w & 0xffff for w in tw[x0:x1] if (w >> 26) in ops and ((w >> 21) & 31) == 29}
            want = {16 + 4 * i for i in range(NREGS) if i not in (0, 29) and i not in skip}
            if isst and tag == 'save1': want |= {16 + 4 * 29, 16 + 4 * WREG_FLAG}
            if got != want: fail.append('wrap 0x%x %s slots differ: missing %s extra %s' % (A, tag, sorted(want - got), sorted(got - want)))
        if sh == 'post':                    # the whole prologue, word for word: ra, regs[29], regs[67], the 4 stack words
            want_pro = [m.addiu(29, 29, -FRAME), m.sw(31, 16 + 4 * 31, 29), m.addiu(1, 29, FRAME), m.sw(1, 16 + 4 * 29, 29),
                        m.sw(0, 16 + 4 * WREG_FLAG, 29)]
            for k in range(4): want_pro += [m.lw(1, FRAME + 4 * k, 29), m.sw(1, 4 * k, 29)]
            if mk['gate'] == 'area': ok_ = tw[mk['gate_end']:mk['orig']] == want_pro[1:]      # frame made by the gate
            else: ok_ = tw[mk['body0']:mk['orig']] == want_pro
            if not ok_: fail.append('wrap 0x%x: post-only prologue differs' % A)
        if sh != 'post' and tw[mk['rest1_end'] + 2] != m.lw(1, 16 + 4 * 1, 29):
            fail.append('wrap 0x%x: $1 not restored in the skip branch delay slot' % A)
        if sh == 'pre':                     # tail: j original with the frame popped in its delay slot
            q = mk['tail']; tg = ((tw[q] & 0x3ffffff) << 2) | ((base[2] + toff + 4 * q) & 0xf0000000)
            if tw[q] >> 26 != 2 or tg != base[0] + xt or tw[q + 1] != m.addiu(29, 29, FRAME):
                fail.append('wrap 0x%x: tail jump wrong' % A)
            else:
                print('   j   @+0x%03x ORIGINAL -> 0x%08x ok (tail jump, frame popped, caller ra/sp)' % (4 * q, tg))
        bn = [q for q, w in enumerate(tw) if (w >> 26) == 5 and q >= mk['gate_end']]
        btg = {'both': mk.get('save2'), 'pre': mk.get('lret')}.get(sh)
        if sh == 'post':
            if bn: fail.append('wrap 0x%x: post-only has a branch' % A)
        elif len(bn) != 1 or ((tw[bn[0]] >> 21) & 31) != 1 or m.branch_target(tw[bn[0]], 4 * bn[0]) != 4 * btg:
            fail.append('wrap 0x%x: skip branch wrong' % A)
        if tw[nw - 2] != ((31 << 21) | 8) or tw[nw - 1] != m.addiu(29, 29, FRAME): fail.append('wrap 0x%x: bad epilogue' % A)
        if tw[mk['body0']] != m.addiu(29, 29, -FRAME): fail.append('wrap 0x%x: bad prologue' % A)
        if mk['gate']:                      # the gate, after relocation: what it reads and where it goes
            at = lambda q: base[2] + toff + 4 * q
            hl = lambda qh, ql: ((tw[qh] & 0xffff) << 16) + s16(tw[ql] & 0xffff)
            jx = lambda q: tw[q] >> 26 == 2 and ((tw[q] & 0x3ffffff) << 2) | (at(q) & 0xf0000000) == base[0] + xt
            g = mk['gate_info']; ok_ = True
            if mk['gate'] == 'word':
                ok_ = (tw[0] >> 16 == 0x3c01 and tw[1] >> 16 == 0x8c21 and hl(0, 1) == base[g[2]] + g[1] - segv[g[2]]
                       and tw[2] >> 16 == 0x1420 and m.branch_target(tw[2], 8) == 4 * mk['gate_end'] and tw[3] == 0
                       and mk['plain'] == 4 and jx(4) and tw[5] == 0 and mk['gate_end'] == 6)
                what = 'word 0x%08x' % hl(0, 1)
            else:
                pl = mk['plain']
                ok_ = (tw[0] == m.addiu(29, 29, -FRAME) and tw[1] == m.sw(24, 16 + 4 * 24, 29)
                       and tw[2] >> 16 == 0x3c01 and tw[3] >> 16 == 0x8c21 and hl(2, 3) == base[g[2]] + g[1] - segv[g[2]]
                       and tw[4] >> 16 == 0x1020 and m.branch_target(tw[4], 16) == 4 * pl and tw[5] == 0
                       and tw[6] == 0x8c21011c and tw[7] == 0x302103ff and tw[8] >> 16 == 0x3c18 and tw[9] == 0x00380821
                       and tw[10] >> 16 == 0x9021 and hl(8, 10) == base[2] + g[3] - seg2v and tw[11] == 0x30210000 | g[4]
                       and pl == 12 and tw[pl] == m.lw(24, 16 + 4 * 24, 29) and tw[pl + 1] >> 16 == 0x1420
                       and m.branch_target(tw[pl + 1], 4 * (pl + 1)) == 4 * mk['gate_end'] and tw[pl + 2] == 0
                       and jx(pl + 3) and tw[pl + 4] == m.addiu(29, 29, FRAME) and mk['gate_end'] == pl + 5)
                what = 'area table 0x%08x mask 0x%x (area ptr 0x%08x + 0x11c)' % (hl(8, 10), g[4], hl(2, 3))
            print('   gate: %s -> plain j 0x%08x %s' % (what, base[0] + xt, 'ok' if ok_ else 'WRONG'))
            if not ok_: fail.append('wrap 0x%x: gate wrong' % A)
        # the original jal must keep the SAME callee as the unpatched site
        if ((orig_w & 0x3ffffff) << 2) + segv[0] != xt: fail.append('wrap 0x%x: callee mismatch' % A)
        print('   %s wrap, frame %d (sp 8-byte aligned), %d words; slot sets verified; callee = original 0x%x' % (sh, FRAME, nw, xt))
        mid = list(range(mk['rest1_end'] - 1, mk['save2'] + 1)) if sh == 'both' else (list(range(mk['rest1_end'] - 1, nw)) if sh == 'pre' else list(range(mk['save1'], mk['orig'] + 2)))
        for q in sorted(set(list(range(0, 3)) + mid + list(range(nw - 4, nw)))):
            print('     %08x: %08x  %s' % (base[2] + toff + 4 * q, tw[q], m.dis(tw[q], base[2] + toff + 4 * q)))
    # 5. jal / word / replace edits
    for (kind, A, sym, sa, entoff, orig_v) in edits:
        tgt_rt = base[2] + (sa - seg2v)
        if kind == 'jal':
            r0 = get(0, A)
            print('\n  JAL-REDIRECT 0x%x -> %s: was %08x %s' % (A, sym, orig_v, m.dis(orig_v, A)))
            print('   reloc entry @file 0x%x now r_info=0x%08x (R_MIPS_26, ofs_seg 0, addr_seg 2); stored word %08x' % (entoff, u32(d, entoff + 4), u32(d, ph[0]['off'] + A)))
            print('   at runtime: %08x %s   (expect jal 0x%x)' % (r0, m.dis(r0, base[0] + A), tgt_rt))
            if r0 >> 26 != 3 or m.branch_target(r0, base[0] + A) != tgt_rt: fail.append('jal redirect at 0x%x wrong' % A)
        elif kind in ('imm', 'imm32'):
            # loader semantics: R32 adds the base; LO16 = low 16 of (imm + base); HI16 = carry from the NEXT LO16
            # entry in the table (its own pair, checked at build time).  Each LO16 is checked with its code HI16.
            sg, of = A >> 28, A & 0xfffffff
            w = u32(d, ph[sg]['off'] + of); b2 = base[2]
            if kind == 'imm32': ok = (w + b2) & 0xffffffff == tgt_rt & 0xffffffff
            elif (orig_v >> 26) == 0xf: ok = True
            else:
                hr = MOVE_INFO['pair'][entoff]; c = MOVE_INFO['carry'][hr['entoff']]
                hw = u32(d, ph[hr['ofs_seg']]['off'] + hr['off'])
                cw = u32(d, ph[c['ofs_seg']]['off'] + c['off'])
                rt_hi = ((((hw & 0xffff) << 16) + s16(cw & 0xffff) + b2 + 0x8000) >> 16) & 0xffff
                rt_lo = (w + b2) & 0xffff
                ok = ((rt_hi << 16) + s16(rt_lo)) & 0xffffffff == tgt_rt & 0xffffffff
                if u32(d, entoff + 4) >> 16 & 0xff != 2: ok = False
            if not ok: fail.append('moved reference at seg%d+0x%x wrong (expect 0x%08x)' % (sg, of, tgt_rt))
        elif kind == 'word':
            sg = 0 if A < segv[1] else 1
            r0 = get(sg, A - segv[sg])
            print('\n  WORD-REDIRECT 0x%x -> &%s: was 0x%08x (link-time vaddr)' % (A, sym, orig_v))
            print('   reloc entry @file 0x%x now r_info=0x%08x (R_MIPS_32, ofs_seg %d, addr_seg 2); stored 0x%x' % (entoff, u32(d, entoff + 4), sg, u32(d, ph[sg]['off'] + A - segv[sg])))
            print('   at runtime: 0x%08x   (expect 0x%08x)' % (r0, tgt_rt))
            if r0 != tgt_rt: fail.append('word redirect at 0x%x wrong' % A)
        else:
            r0 = get(0, A)
            print('\n  FUNC-REPLACE 0x%x -> %s: was %08x %s | %08x %s' % (A, sym, orig_v[0], m.dis(orig_v[0], A), orig_v[1], m.dis(orig_v[1], A + 4)))
            print('   at runtime: %08x %s | %08x %s   (expect j 0x%x)' % (r0, m.dis(r0, base[0] + A), get(0, A + 4), m.dis(get(0, A + 4), base[0] + A + 4), tgt_rt))
            if r0 >> 26 != 2 or m.branch_target(r0, base[0] + A) != tgt_rt or get(0, A + 4) != 0: fail.append('replace at 0x%x wrong' % A)
    # 6. whole blob: opcode check + disassembly of the relocated image
    nblob = blob_len
    allw = struct.unpack('<%dI' % (len(img[2]) // 4), bytes(img[2][:len(img[2]) // 4 * 4]))
    t0, t1 = (text_rng if cmode else (0, 0))
    code_end = len(img[2]) if not cmode else len(img[2])
    if cmode:
        bad = allegrex_check.scan(allw[t0 // 4:t1 // 4], base[2] + t0)
        bad += allegrex_check.scan(allw[blob_len // 4:], base[2] + blob_len)   # trampolines
        for ad, w, why in bad: fail.append('unsupported opcode %08x at 0x%x (%s)' % (w, ad, why))
        print('\n  allegrex_check over relocated .text (%d words) + trampolines: %d unsupported' % ((t1 - t0) // 4, len(bad)))
    print('\n  blob symbols (link addresses):')
    for kk, v in sorted(vsyms.items(), key=lambda kv: kv[1]):
        print('     %08x %s' % (v, kk))
    print('  blob %s (runtime addresses, relocated):' % ('.text' if cmode else 'code'))
    lo, hi = (t0 // 4, t1 // 4) if cmode else (0, min(blob_len, 0x40) // 4)
    for q in range(lo, hi):
        w = allw[q]
        print('     %08x: %08x  %s' % (base[2] + 4 * q, w, m.dis(w, base[2] + 4 * q)))
    if cmode:
        print('  blob data (.rodata/.data/.bss, relocated words):')
        for q in range(hi, blob_len // 4):
            if allw[q]: print('     %08x: %08x' % (base[2] + 4 * q, allw[q]))
    print('\nRESULT: ' + ('FAIL: ' + '; '.join(fail) if fail else 'all checks passed'))
    if fail: sys.exit(2)


if __name__ == '__main__':
    main()
