"""LSW1 save block right after New Game: unlock / bought / shop bits."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C
f = C.start(); S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
try:
    for n in ('lsw1_save_unl', 'lsw1_save_bought', 'lsw1_save_shop', 'lsw1_save_fp'): print(n, hex(S[n]), f.read(S[n], 24).hex())
    print('studs', f.read_u32(0x36ec4c), 'lsw2 bits', f.read(0x36ec20, 32).hex())
finally: __import__('killmine').killmine()
