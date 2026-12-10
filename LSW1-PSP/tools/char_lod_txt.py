"""LSW1 character LOD distances for the LSW2 PSP engine (character .txt lines).

Both engines pick a character's layer mask by its distance to the camera (LSW1 0x25b680, PSP BOOT 0x13583c):
    d > low  -> layers_low      else d > medium -> layers_medium      else layers_high
with the same defaults medium 2.75 / low 5.5 (LSW1 table 0x35c2e8 +0x3c/+0x40, PSP default record 0x2452f8
+0xb8/+0xbc). The keyword handlers differ:
    LSW1 0x2ab600  mediumres_swapdist=m : medium = |m|; if (low < |m|) low = |m|
    LSW1 0x2ab630  lowres_swapdist=l    : if (medium < l) medium = l          (it never writes `low`)
    PSP  0x1939d0 / 0x1939f0            : medium = |m| / low = |l|
The LSW1 keyword table (0x3699e0) is walked in table order (medium, then low), each keyword found by its first
occurrence in the text. So an LSW1 .txt copied as it is gives other distances on the PSP (falumpaset: LSW1 high
up to 5.5 m, then low; PSP verbatim: medium from 5 m, low from 12.5 m). fix() rewrites the two lines to the values
LSW1 ends up with, so the PSP engine switches at LSW1's distances by itself.
"""
import re

DEF_MEDIUM, DEF_LOW = 2.75, 5.5
_KEY = re.compile(r'(?im)^[ \t]*(mediumres_swapdist|lowres_swapdist)[ \t]*=[^\r\n]*\r?\n?')


def _val(text, key):
    """first occurrence of `key=` outside anim_start..anim_end (LSW1 0x2a32b8 keyword loop), as a float, or None"""
    low = text.lower(); p = 0
    while True:
        p = low.find(key + '=', p)
        if p < 0: return None
        a = low.rfind('anim_start', 0, p); b = low.rfind('anim_end', 0, p)
        if a >= 0 and b < a: p += 1; continue          # inside an animation block
        m = re.match(r'\s*([-+]?[0-9]*\.?[0-9]+)', text[p + len(key) + 1:])
        return float(m.group(1)) if m else 0.0


def lsw1_swapdists(text):
    """(medium, low) as LSW1 holds them after parsing `text`."""
    med, lo = DEF_MEDIUM, DEF_LOW
    m = _val(text, 'mediumres_swapdist')
    if m is not None:
        med = abs(m)
        if lo < med: lo = med
    l = _val(text, 'lowres_swapdist')
    if l is not None and med < l: med = l
    return med, lo


def psp_lines(text):
    med, lo = lsw1_swapdists(text)
    return ['mediumres_swapdist=%g' % med, 'lowres_swapdist=%g' % lo]


def fix(text):
    """LSW1 .txt (str) -> the same text with its swapdist lines replaced by LSW1's effective values (appended
    when it has none and the values are not the defaults - nothing is added to a plain character)."""
    med, lo = lsw1_swapdists(text)
    body = _KEY.sub('', text)
    if body == text and (med, lo) == (DEF_MEDIUM, DEF_LOW): return text
    nl = '\r\n' if '\r\n' in text else '\n'
    if not body.endswith(('\n', '\r')): body += nl
    return body + nl.join(psp_lines(text)) + nl


if __name__ == '__main__':
    import sys, glob, os
    for f in sorted(glob.glob(os.path.join(sys.argv[1], '**', '*.txt'), recursive=True)):
        t = open(f, 'rb').read().decode('latin-1')
        med, lo = lsw1_swapdists(t)
        raw = (_val(t, 'mediumres_swapdist'), _val(t, 'lowres_swapdist'))
        if raw != (None, None) or '-a' in sys.argv:
            psp_verbatim = (abs(raw[0]) if raw[0] is not None else DEF_MEDIUM, abs(raw[1]) if raw[1] is not None else DEF_LOW)
            print('%-34s txt medium=%s low=%s | LSW1 holds medium %g low %g | PSP reading the txt as it is: medium %g low %g%s' % (
                os.path.basename(f), raw[0], raw[1], med, lo, psp_verbatim[0], psp_verbatim[1], '' if psp_verbatim == (med, lo) else '  <-- differs'))
