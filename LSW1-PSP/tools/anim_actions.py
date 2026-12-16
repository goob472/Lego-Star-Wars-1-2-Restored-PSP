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
    low = {a.lower(): a for a in actions}
    return low.get(n)


def add(txt, anims, amap, actions):
    """txt with an action line in the block of every animation in `anims` (names, the pack's .an3 files): one added
    to an LSW1 block that has none, a new block (anim_start, action, anim_end) for an animation that has no block.
    Blocks for animations not in the pack are left as they are (the engine drops them, as before).
    Returns (new text, {animation: action}, [animations with no action])."""
    nl = '\r\n' if '\r\n' in txt else '\n'
    have = {n.lower() for n in anims}
    done, out, pos = {}, [], 0
    for m in _BLOCK.finditer(txt):
        name = m.group(1); key = name.lower()
        if key in have and key not in done and not re.search(r'(?im)^\s*action\s*=', m.group(2)):
            act = action_for(name, amap, actions)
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
        act = action_for(n, amap, actions)
        if not act: missing.append(n); continue
        extra.append('anim_start="%s"%saction="%s"%sanim_end%s' % (n, nl, act, nl, nl)); done[n.lower()] = act
    if extra:
        if not new.endswith(nl): new += nl
        new += nl + nl.join(extra)
    return new, {k: v for k, v in done.items() if v}, missing
