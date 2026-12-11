import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
print(' '.join(k for i, k in sorted((v['id'], k) for k, v in C.AREA.items() if v['id'] >= 197 and not any(w in k.lower() for w in ('status', 'intro', 'outro')))))
