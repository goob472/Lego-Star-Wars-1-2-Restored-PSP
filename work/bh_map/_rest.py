import os,collections
exec(open('_chars.py').read().split("norm=")[0])
norm={'ghg':'M','phg':'M','pnt':'T','ppt':'T','gsc':'S','psc':'S'}
def N(k):
    s,e=os.path.splitext(k); e=e[1:]
    return s+'.'+norm.get(e,e)
A2={N(k):v for k,v in A.items()};B2={N(k):v for k,v in B.items()}
for top in ['ats','cut','scripts','stuff','levels','movies','audio','']:
    pass
def show(prefix):
    a=sorted(k for k in A2 if k.startswith(prefix) and k not in B2)
    b=sorted(k for k in B2 if k.startswith(prefix) and k not in A2)
    print('###',prefix,'PS2only',len(a),'PSPonly',len(b))
    return a,b
for pr in ['ats/','cut/','scripts/','stuff/','levels/','movies/','audio/']:
    a,b=show(pr)
    if pr in('audio/',): 
        import collections
        print(' PS2only audio sample:',[x for x in a if not x.startswith('audio/_music') and not x.startswith('audio/_cutscenes')][:60])
        print(' PSPonly audio non-music sample:',[x for x in b if not x.startswith('audio/_music') ][:60]); continue
    print(' PS2only:',a[:80]); print(' PSPonly:',b[:80])
