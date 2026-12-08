"""Align PS2 OBJ0 parts to PSP DISP meshes (same order, PSP may drop parts) by normalized bounding boxes."""
import sys,os,struct; sys.path.insert(0,os.path.dirname(__file__))
import geom,disp
from nu20 import chunks
def part_box(ob,p,raw=False):
    pts=[v for b in p['batches'] for v in b['v']]
    if not pts: return None
    if raw: return [min(v[i] for v in pts) for i in range(3)]+[max(v[i] for v in pts) for i in range(3)]
    bd=ob.get('bounds') or [-1,-1,-1,1,1,1]
    S=[max(abs(bd[i]),abs(bd[i+3])) or 1 for i in range(3)]
    return [min(v[i] for v in pts)/S[i] for i in range(3)]+[max(v[i] for v in pts)/S[i] for i in range(3)]
def mesh_box(m):
    pts=[v for pr,vs in m['strips'] for v in vs]
    if not pts: return None
    k=1 if m['posf'] else 1/32443
    return [min(v[i] for v in pts)*k for i in range(3)]+[max(v[i] for v in pts)*k for i in range(3)]
def cost(a,b):
    if a is None or b is None: return 0.5
    return sum(abs(x-y) for x,y in zip(a,b))/6
def align(gsc,psc):
    gb=open(gsc,'rb').read(); c,_=chunks(gb); pp,s=[(x[1],x[2]) for x in c if x[0]=='OBJ0'][0]
    objs=geom.ps2_objects(gb[pp:pp+s],pp); P=[(ob,p) for ob in objs for p in ob['parts']]
    b,cm,dp,d=disp.load(psc); M=[disp.decode_mesh(d,m) for m in sorted(disp.mesh_origins(d))]
    fl=sum(1 for x in M if x['posf'])>len(M)/2
    A=[part_box(ob,p,raw=fl) for ob,p in P]; B=[mesh_box(m) for m in M]
    n,m=len(A),len(B); INF=1e9; SKIP=0.6
    # DP: dp[i][j] = cost aligning first i parts with first j meshes; parts may be skipped
    import array
    dp_=[[INF]*(m+1) for _ in range(n+1)]; bt=[[0]*(m+1) for _ in range(n+1)]; dp_[0][0]=0
    for i in range(n+1):
        for j in range(m+1):
            v=dp_[i][j]
            if v>=INF: continue
            if i<n and j<m and v+cost(A[i],B[j])<dp_[i+1][j+1]: dp_[i+1][j+1]=v+cost(A[i],B[j]); bt[i+1][j+1]=1
            if i<n and v+SKIP<dp_[i+1][j]: dp_[i+1][j]=v+SKIP; bt[i+1][j]=2
    i,j=n,m; pairs=[]
    while i>0:
        if bt[i][j]==1: pairs.append((i-1,j-1)); i-=1; j-=1
        else: i-=1
    pairs.reverse()
    return P,M,pairs,[cost(A[a],B[b]) for a,b in pairs],objs,(b,cm,dp,d)
if __name__=='__main__':
    P,M,pairs,errs,_,_=align(sys.argv[1],sys.argv[2])
    import statistics
    print('parts',len(P),'meshes',len(M),'matched',len(pairs),'median err',round(statistics.median(errs),4),'max',round(max(errs),3),'>0.05:',sum(e>0.05 for e in errs))
    print('skipped parts',[i for i in range(len(P)) if i not in {a for a,_ in pairs}])
