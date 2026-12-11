import sys,struct,time; sys.path.insert(0,r'../../tools'); import check_level_end as C, os
lt=C.lt; f=C.start(); U=f.read_u32; F=f.read_f32
t=time.time(); f.write_u32(lt.NEXT_LEVEL,276)
while time.time()-t<90 and not(lt.area(f)==276 and U(lt.NEXT_LEVEL)==0xffffffff and f.player()>0x08800000): time.sleep(.4)
time.sleep(6); a=U(lt.CUR_AREA); o=U(U(a+0x250)+4*6); print('partner',[hex(U(0x2498dc+4*i)) for i in range(8)])
f.teleport(2.45,-1.8,-17.71,hold=.2); t=time.time(); last=None
while time.time()-t<9:
    c=f.player(); g=U(o+0x20); e=U(g+0x14); inst=U(e+0xc)
    row=(U(o+0x24),struct.unpack('b',f.read(c+0xd81,1))[0],f.read(c+0x291,1)[0],f.read(c+0xf2e,1)[0],struct.unpack('b',f.read(c+0x690,1))[0])
    if row!=last: print(round(time.time()-t,2),row,'y',round(F(c+0x70),2),'xz',round(F(c+0x6c),2),round(F(c+0x74),2),'lx',[round(v,2) for v in struct.unpack('<3f',f.read(U(U(e+0x18)+0)+0,12))] if 0 else '','vel',round(F(c+0x78),2),round(F(c+0x80),2),'ground',round(F(c+0x22c),2),'anim',round(F(inst+0x4c),2) if inst else None,flush=True); last=row
    time.sleep(.05)
__import__('killmine').killmine()
