"""`action=` lines for LSW1 character .txt files installed natively (issue #68).

LSW1 loads every animation its class table names (SLUS 0x1fde40 walks the class table, entries {name, slot, flags},
and loads chars\\<folder>\\<name>.ani when it exists), so LSW1's .txt files only carry anim_start blocks for the
animations that need extra settings (footsteps, fpsec, cycle=off), and never an action line.
LSW2's engine loads only the animations a character's .txt declares: the .txt parser (BOOT 0x1958ac) adds an entry
for an anim_start block, and gives it the slot of its `action="..."` (looked up in the 142 action names at 0x253f34,
0x195bb0); a block without one keeps slot -1 and is dropped (0x195b7c, 0x195c48). Copied as it was, an LSW1 .txt
gave its character no animation at all: the Kaadu and the Falumpaset slid along in their bind pose.
TT met the same thing when it ported 74 LSW1 characters to LSW2: every animation got a block with its file name and
an LSW2 action, sometimes renamed (rungunout -> run2, gunout -> weaponout, zipup -> up, ...). tt_map() reads those
pairs from TT's own files; add() gives an LSW1 .txt the same blocks for the animations in its pack."""
import collections, os, re

_BLOCK = re.compile(r'(?is)anim_start\s*=\s*"([^"]*)"(.*?)(anim_end|$)')


def tt_map(lsw2_txts, lsw1_anims):
    """{LSW1 animation name: LSW2 action} from TT's ports. lsw2_txts: {folder: LSW2 .txt text} of TT's characters;
    lsw1_anims: {folder: set of LSW1 .ani names}. Returns (map, actions): the most frequent action TT gave each
    LSW1 animation name, and every action name TT's .txt files use (the engine's slot names)."""
    pairs = collections.defaultdict(collections.Counter); actions = set()
    for folder, txt in lsw2_txts.items():
        for m in _BLOCK.finditer(txt):
            a = re.search(r'(?im)^\s*action\s*=\s*"([^"]+)"', m.group(2))
            if not a: continue
            actions.add(a.group(1))
            name = m.group(1).lower()
            if name in lsw1_anims.get(folder, ()): pairs[name][a.group(1)] += 1
    return {n: c.most_common(1)[0][0] for n, c in pairs.items()}, actions


def action_for(name, amap, actions):
    """TT's action for an LSW1 animation name; else the name itself when it is one of the engine's actions"""
    n = name.lower()
    if n in amap: return amap[n]
    low = {a.lower(): a for a in sorted(actions)}
    return low.get(n)


# Animations LSW1's level scripts put on a character by name (OverrideAnimation "from=idle" "to=TiedUp", #182): PSP's
# command (0xd1cb0) looks the name up among the character's loaded animations (0xe1b20: name, +4 its action) and plays that
# action instead; a name the .txt does not declare finds nothing and the character keeps its own animation. TT gave these
# poses no action (LSW2 never names them), so they take one of the extra_ actions, which the engine plays for Grievous only.
EXTRA_SLOTS = ('extra_idle', 'extra_weaponidle', 'extra_tiptoe', 'extra_walk', 'extra_run', 'extra_fall', 'extra_jump',
               'extra_jump2', 'extra_land', 'extra_land2', 'extra_lunge', 'extra_lungeland', 'extra_weaponin',
               'extra_weaponout', 'extra_backflip')
_OVERRIDE = re.compile(r'(?im)^[ \t]*OverrideAnimation\b[^\r\n;]*"to=([^"]+)"')


def script_poses(levels_dir):
    """{lower name} of every animation LSW1's level scripts name in OverrideAnimation "to=<name>" (commented lines left out)"""
    out = set()
    for root, _, files in os.walk(levels_dir):
        for f in files:
            if f.lower().endswith('.scp'):
                out |= {m.group(1).lower() for m in _OVERRIDE.finditer(open(os.path.join(root, f), 'rb').read().decode('latin-1'))}
    return out


def declared(txt):
    """{lower action} the .txt's blocks already have"""
    return {m.group(1).lower() for m in re.finditer(r'(?im)^\s*action\s*=\s*"([^"]+)"', txt)}


def free_extra(used):
    """the first extra_ action not in `used` (lower names), else None"""
    return next((a for a in EXTRA_SLOTS if a not in used), None)


def add(txt, anims, amap, actions, poses=()):
    """txt with an action line in the block of every animation in `anims` (names, the pack's .an3 files): one added
    to an LSW1 block that has none, a new block (anim_start, action, anim_end) for an animation that has no block.
    An animation with no action of its own that LSW1's scripts name (`poses`, script_poses) takes a free extra_ action.
    Blocks for animations not in the pack are left as they are (the engine drops them, as before).
    Returns (new text, {animation: action}, [animations with no action])."""
    nl = '\r\n' if '\r\n' in txt else '\n'
    have = {n.lower() for n in anims}
    used = declared(txt) | {a.lower() for a in (action_for(n, amap, actions) for n in anims) if a}   # mapped first
    poses = {p.lower() for p in poses}

    def act_for(name):
        a = action_for(name, amap, actions)
        if not a and name.lower() in poses: a = free_extra(used)
        if a: used.add(a.lower())
        return a
    done, out, pos = {}, [], 0
    for m in _BLOCK.finditer(txt):
        name = m.group(1); key = name.lower()
        if key in have and key not in done and not re.search(r'(?im)^\s*action\s*=', m.group(2)):
            act = act_for(name)
            if act:
                end = txt.index('"', txt.index('"', m.start()) + 1) + 1        # end of anim_start="name"
                out.append(txt[pos:end] + nl + 'action="%s"' % act); pos = end; done[key] = act
                continue
        if key in have and re.search(r'(?im)^\s*action\s*=', m.group(2)): done[key] = None
    out.append(txt[pos:])
    new = ''.join(out); missing = []
    extra = []
    for n in sorted(anims, key=str.lower):
        if n.lower() in done: continue
        act = act_for(n)
        if not act: missing.append(n); continue
        extra.append('anim_start="%s"%saction="%s"%sanim_end%s' % (n, nl, act, nl, nl)); done[n.lower()] = act
    if extra:
        if not new.endswith(nl): new += nl
        new += nl + nl.join(extra)
    return new, {k: v for k, v in done.items() if v}, missing
