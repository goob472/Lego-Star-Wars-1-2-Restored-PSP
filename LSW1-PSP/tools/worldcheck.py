"""Decode a DISP to world-space bounds per instance: matrix list (0x83 target) x mesh (0x82 target)."""
import sys,os,struct; sys.path.insert(0,os.path.dirname(__file__)); import disp
def mtx(d,a):
    w=struct.unpack_from('<14I',d,a+8)   # 0x3a then 12 x 0x3b
    v=[struct.unpack('<f',struct.pack('<I',(x&0xffffff)<<8))[0] for x in w[1:13]]
    return [v[0:3],v[3:6],v[6:9],v[9:12]]
def world(d):
    R=disp.records(d); out=[]; cur=None
    for r in R:
        if r['type']==0x83: cur=r['tgt']
        elif r['type']==0x82 and cur:
            m=disp.decode_mesh(d,r['tgt']); M=mtx(d,cur); pts=[]
            sc=1 if m['posf'] else 1/32768
            for pr,vs in m['strips']:
                for v in vs:
                    x,y,z=v[0]*sc,v[1]*sc,v[2]*sc
                    pts.append([x*M[0][k]+y*M[1][k]+z*M[2][k]+M[3][k] for k in range(3)])
            if pts: out.append((cur,[round(min(p[i] for p in pts),2) for i in range(3)]+[round(max(p[i] for p in pts),2) for i in range(3)]))
    return out
if __name__=='__main__':
    b,cm,dp,d=disp.load(sys.argv[1]); W=world(d)
    for x in W[:int(sys.argv[2]) if len(sys.argv)>2 else 10]: print(x[1])
