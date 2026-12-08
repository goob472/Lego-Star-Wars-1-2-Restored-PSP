import sys,math,json,os
sys.path.insert(0,'/tmp/bp/scripts')
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import extract, render
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
def font(s):
    try: return ImageFont.truetype(FONT,s)
    except: return ImageFont.load_default()
def make(gsc,pattern,title,sub,out,W=640,H=420):
    meshes,names=extract.gather(gsc,pattern)
    if not meshes: print('NONE',title); return None
    P=np.concatenate([m['P'].reshape(-1,3) for m in meshes])
    mn,mx=P.min(0),P.max(0); c=(mn+mx)/2
    # principal horizontal axis
    xz=P[:,[0,2]]-c[[0,2]]; ev,evec=np.linalg.eigh(np.cov(xz.T)); a=evec[:,-1]; ang=math.atan2(a[1],a[0])
    R=np.array([[math.cos(-ang),0,-math.sin(-ang)],[0,1,0],[math.sin(-ang),0,math.cos(-ang)]])
    R=np.array([[a[0],0,a[1]],[0,1,0],[-a[1],0,a[0]]])
    for m in meshes: m['P']=(m['P']-c)@R.T
    P=np.concatenate([m['P'].reshape(-1,3) for m in meshes]); mn,mx=P.min(0),P.max(0)
    size=mx-mn; L,Hh,Wd=size
    for m in meshes: m['P'][...,1]-=mn[1]
    mx1=mx.copy(); mx1[1]-=mn[1]; mn1=mn.copy(); mn1[1]=0
    rad=0.5*np.linalg.norm(size); d=rad/math.tan(math.radians(20))*1.15
    tgt=np.array([0,Hh*0.4,0])
    step=0.25 if rad<2 else (0.5 if rad<5 else 1.0)
    pad=max(rad*0.6,0.5)
    ground=(-0.001,(mn1[0]-pad,mx1[0]+pad,mn1[2]-pad,mx1[2]+pad),step)
    views=[('3/4 view',(0.75,0.55,0.9)),('side view',(0.0,0.08,1.0)),('top view',(0.02,1.0,0.001)),('low 3/4, other end',(-0.8,0.25,-0.7))]
    tiles=[]
    for lab,dv in views:
        dv=np.array(dv,float); dv/=np.linalg.norm(dv)
        im,_=render.render([dict(m) for m in meshes],tgt+dv*d,tgt,W,H,ground=ground)
        dr=ImageDraw.Draw(im); dr.rectangle((0,0,W,26),fill=(30,30,30)); dr.text((8,4),lab,fill=(255,255,255),font=font(16))
        tiles.append(im)
    sheet=Image.new('RGB',(W*2,H*2+96),(250,250,250))
    for i,t in enumerate(tiles): sheet.paste(t,((i%2)*W,96+(i//2)*H))
    dr=ImageDraw.Draw(sheet)
    dr.text((12,8),title,fill=(0,0,0),font=font(26))
    dims=f'Size: {L:.2f} long x {Wd:.2f} wide x {Hh:.2f} tall (game units)   |   floor squares = {step:g} unit'
    dr.text((12,42),sub,fill=(60,60,60),font=font(15)); dr.text((12,66),dims,fill=(0,70,140),font=font(15))
    sheet.save(out); print('saved',out,names,size)
    return dict(title=title,out=out,names=names,size=[round(float(x),2) for x in (L,Wd,Hh)])
