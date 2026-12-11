import os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kits_diner.py'), encoding='utf-8').read()
exec(src[src.index('import os'):src.index('    R[\'found\']')].replace('os.path.abspath(__file__)', repr(os.path.abspath(__file__))) + """
    for i in range(18):
        c = f.read_u32(S['cam'] + 4 * i); q = f.read_u32(c + 8); n = f.read_u32(c) & 0xffff; print(i, hex(f.read_u32(c)), s(f.read_u32(c + 4)), [v3(q + 12 * j) for j in range(min(n, 4))])
    print('hub row0', hex(f.read_u32(0x252440)), [hex(f.read_u32(0x2523dc + 0x70 * i + 0x64)) for i in range(4)])
finally: __import__('killmine').killmine()
""")
