import numpy as np, math
from PIL import Image, ImageDraw, ImageFont
def look(eye,tgt,up=(0,1,0)):
    f=np.array(tgt,float)-eye; f/=np.linalg.norm(f); r=np.cross(f,up); r/=np.linalg.norm(r); u=np.cross(r,f)
    return r,u,f
def render(meshes,eye,tgt,W=900,H=600,fov=40,ss=2,ground=None,bg=((206,222,236),(240,236,228))):
    w,h=W*ss,H*ss
    img=np.zeros((h,w,3),float); z=np.full((h,w),np.inf)
    t=np.linspace(0,1,h)[:,None]; img[:]=(np.array(bg[0])*(1-t)+np.array(bg[1])*t)[:,None,:]/255 if False else 0
    for c in range(3): img[...,c]=(bg[0][c]*(1-t)+bg[1][c]*t)/255
    eye=np.array(eye,float); r,u,f=look(eye,tgt)
    fl=(h/2)/math.tan(math.radians(fov)/2)
    L=np.array([0.4,0.85,0.35]); L/=np.linalg.norm(L)
    def proj(P):
        d=P-eye; x=d@r; y=d@u; zz=d@f
        return np.stack([w/2+fl*x/zz, h/2-fl*y/zz, zz],-1)
    tris=[]
    if ground is not None:
        g,(x0,x1,z0,z1),step=ground
        xs=np.arange(math.floor(x0/step)*step,x1+step,step); zs=np.arange(math.floor(z0/step)*step,z1+step,step)
        for i in range(len(xs)-1):
            for j in range(len(zs)-1):
                q=[(xs[i],g,zs[j]),(xs[i+1],g,zs[j]),(xs[i+1],g,zs[j+1]),(xs[i],g,zs[j+1])]
                cc=0.80 if (i+j)%2 else 0.86
                for tri in ((q[0],q[1],q[2]),(q[0],q[2],q[3])):
                    tris.append((np.array(tri),None,None,np.array([[cc,cc*0.98,cc*0.94,1]]*3),True))
    for m in meshes:
        for k in range(len(m['P'])): tris.append((m['P'][k],m['UV'][k],m['tex'],m['C'][k],False))
    for P,UV,tex,C,isg in tris:
        S=proj(P)
        if (S[:,2]<0.05).any(): continue
        n=np.cross(P[1]-P[0],P[2]-P[0]); ln=np.linalg.norm(n)
        if ln<1e-12: continue
        n/=ln
        if n@(eye-P[0])<0: n=-n
        shade=1.0 if isg else 0.55+0.5*max(0.0,n@L)
        x0=max(int(S[:,0].min()),0); x1=min(int(S[:,0].max())+1,w-1); y0=max(int(S[:,1].min()),0); y1=min(int(S[:,1].max())+1,h-1)
        if x0>x1 or y0>y1: continue
        X,Y=np.meshgrid(np.arange(x0,x1+1)+0.5,np.arange(y0,y1+1)+0.5)
        (ax,ay,_),(bx,by,_),(cx,cy,_)=S
        den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
        if abs(den)<1e-9: continue
        l0=((by-cy)*(X-cx)+(cx-bx)*(Y-cy))/den; l1=((cy-ay)*(X-cx)+(ax-cx)*(Y-cy))/den; l2=1-l0-l1
        ins=(l0>=-1e-6)&(l1>=-1e-6)&(l2>=-1e-6)
        if not ins.any(): continue
        iz=1/S[:,2]; wz=l0*iz[0]+l1*iz[1]+l2*iz[2]; zz=1/wz
        if isg: zz=zz+0.0  # ground
        zb=z[y0:y1+1,x0:x1+1]; ok=ins&(zz<zb)
        if not ok.any(): continue
        p0,p1,p2=l0*iz[0]*zz,l1*iz[1]*zz,l2*iz[2]*zz
        col=(p0[...,None]*C[0]+p1[...,None]*C[1]+p2[...,None]*C[2])
        if tex is not None:
            uu=p0*UV[0,0]+p1*UV[1,0]+p2*UV[2,0]; vv=p0*UV[0,1]+p1*UV[1,1]+p2*UV[2,1]
            th,tw=tex.shape[:2]
            tx=(np.floor(uu*tw).astype(int))%tw; ty=(np.floor(vv*th).astype(int))%th
            tc=tex[ty,tx]/255.0; col=col*tc
        a=col[...,3]
        ok=ok&(a>0.25)
        rgb=np.clip(col[...,:3]*shade,0,1)
        sub=img[y0:y1+1,x0:x1+1]; sub[ok]=rgb[ok]; zb[ok]=zz[ok]
    im=Image.fromarray((img*255).astype(np.uint8)).resize((W,H),Image.LANCZOS)
    return im,proj
