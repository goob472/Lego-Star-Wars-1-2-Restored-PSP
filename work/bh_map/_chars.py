import re,os,collections
def load(f):
    d={}
    for l in open(f,encoding='latin1'):
        p=l.split(None,4)
        if len(p)==5: d[p[4].strip()]=int(p[2])
    return d
A=load('ps2_list.txt');B=load('psp_list.txt')
norm={'ghg':'MODEL','phg':'MODEL','pnt':'TEX','ppt':'TEX','gsc':'SC','psc':'SC'}
def N(k):
    s,e=os.path.splitext(k); e=e[1:]
    return s+'.'+norm.get(e,e)
def grp(d):
    g=collections.defaultdict(dict)
    for k,v in d.items():
        if k.startswith('chars/'):
            f=k.split('/')[1]; g[f].setdefault(N(k),[]).append((k,v))
    return g
GA=grp(A);GB=grp(B)
out=[]
for f in sorted(set(GA)|set(GB)):
    a=set(GA.get(f,{}));b=set(GB.get(f,{}))
    o2=sorted(a-b);op=sorted(b-a)
    # drop fpk-only psp extras
    op2=[x for x in op if not x.endswith('.fpk')]
    if o2 or op2: print(f,'PS2only:',[x.split('/',2)[2] for x in o2],'PSPonly(non-fpk):',[x.split('/',2)[2] for x in op2])
