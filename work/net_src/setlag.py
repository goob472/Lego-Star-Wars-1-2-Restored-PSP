"""setlag.py ONEWAY_MS [JITTER_MS] [LOSS_PER_1000]: change the simulated network on both running test clients
(test-only lagsim build).  Round trip ~= 2 x ONEWAY.  Run: tools\venv\Scripts\python.exe work\net_src\setlag.py 35 10 0"""
import sys
sys.path.insert(0, r"C:\Users\User\Documents\Mod Projects\Lego Star Wars II\tools\harness")
from fast import Fast
S = r"C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work\inject\out_bh_lagsim\blob_symbols.txt"
syms = {l.split()[1]: int(l.split()[0], 16) for l in open(S) if len(l.split()) == 2}
v = [int(x) for x in sys.argv[1:4]] + [10, 0][len(sys.argv) - 2:] if len(sys.argv) > 1 else [35, 10, 0]
for port in (45001, 45002):
    f = Fast.attach(port)
    for k, x in zip(("lagsim_delay_ms", "lagsim_jitter_ms", "lagsim_loss_permille"), v): f.write_u32(syms[k], x)
    print(port, {k: f.read_u32(syms[k]) for k in ("lagsim_delay_ms", "lagsim_jitter_ms", "lagsim_loss_permille", "lagsim_sent")})
