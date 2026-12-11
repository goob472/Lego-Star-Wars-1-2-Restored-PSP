"""import before check_level_end.start(): puts the clean (0 %) save back on the test memory stick; tests that unlock things save them."""
import os, shutil
H = os.path.dirname(os.path.abspath(__file__)); N = 'ULUS10155USER  0'
A = os.path.join(H, 'save_backup', N); B = os.path.join(H, '..', '..', '..', '..', 'PPSSPP', 'memstick', 'PSP', 'SAVEDATA', N)
for n in os.listdir(A): shutil.copy2(os.path.join(A, n), os.path.join(B, n))
# NO_SAVE=1: no save at all (a real first start); the folder is set aside as `_aside` and put back by the caller
if os.environ.get('NO_SAVE') == '1' and os.path.isdir(B): shutil.rmtree(B + '_aside', ignore_errors=True); os.rename(B, B + '_aside')
