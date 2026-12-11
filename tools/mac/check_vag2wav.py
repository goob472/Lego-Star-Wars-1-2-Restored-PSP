"""vag2wav against FFmpeg on every LSW1 stereo pair: check_vag2wav.py VAG2WAV FFMPEG (run in the project folder)"""
import glob, hashlib, os, subprocess, sys, tempfile
V, FF = sys.argv[1:3]; bad = n = 0; diff = []
def data(p):
    b = open(p, 'rb').read(); i = 12
    while b[i:i + 4] != b'data': i += 8 + int.from_bytes(b[i + 4:i + 8], 'little')
    return b[i + 8:]
with tempfile.TemporaryDirectory() as t:
    a, b = os.path.join(t, 'a.wav'), os.path.join(t, 'b.wav')
    for d in ('audio/_cutscenes/pl2_ps2', 'audio/_music'):
        for l in sorted(glob.glob('LSW1-PSP/work/lsw1/%s/*_l.vag' % d)):
            r = l[:-6] + '_r.vag'
            if not os.path.exists(r): continue
            n += 1
            p = subprocess.run([V, l, r, a], capture_output=True, text=True)
            subprocess.run([FF, '-v', 'error', '-y', '-i', l, '-i', r, '-filter_complex', '[0:a][1:a]join=inputs=2:channel_layout=stereo[a]',
                            '-map', '[a]', '-ar', '44100', '-c:a', 'pcm_s16le', b], check=True)
            if p.returncode: bad += 1; diff.append((os.path.basename(l), p.stderr.strip())); continue
            x, y = data(a), data(b)
            if x != y:
                bad += 1; k = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), -1); diff.append((os.path.basename(l), len(x), len(y), 'first difference at', k))
print(n, 'pairs,', bad, 'different', diff[:12]); sys.exit(bool(bad))
