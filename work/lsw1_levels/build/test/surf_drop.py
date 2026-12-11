"""surf_drop.py AREA...: put player 1 on every obstacle with a surface number; the obstacle must leave state 0; doors must come back"""
import sys,struct,time; sys.path.insert(0,r'../../tools'); import check_level_end as C, os
lt=C.lt; f=C.start(); U=f.read_u32; F=f.read_f32
def go(aid):
    t=time.time()
    while time.time()-t<60 and U(lt.NEXT_LEVEL)!=0xffffffff: time.sleep(.4)
    f.write_u32(lt.NEXT_LEVEL,aid); t=time.time()
    while time.time()-t<90 and not(lt.area(f)==aid and U(lt.NEXT_LEVEL)==0xffffffff and f.player()>0x08800000): time.sleep(.4)
    time.sleep(6)
for aid in map(int,sys.argv[1:]):
    go(aid); a=U(lt.CUR_AREA); n=U(a+0x1cc); L=U(a+0x250); obs=[U(L+4*i) for i in range(n)]
    for o in obs:
        ter=struct.unpack('b',f.read(o+0x86,1))[0]
        if ter<32: continue
        p0=lt.pos(f); x,y,z=struct.unpack('<3f',f.read(o+0x10,12)); hit=None
        for dy in (0.3,0.8,1.5,2.5):
            f.teleport(x,y+dy,z,hold=0.2); t=time.time(); seen=set()
            while time.time()-t<2.5:
                c=f.player(); seen.add((struct.unpack('b',f.read(c+0xd81,1))[0],f.read(c+0xf2e,1)[0],struct.unpack('b',f.read(c+0x690,1))[0])); st=U(o+0x24)
                if st: hit=(dy,st); break
                time.sleep(.05)
            if hit: break
        print(aid,hex(o),'ter',ter,'door' if f.read(o+0x76,1)[0] else 'once','at',[round(v,2) for v in (x,y,z)],'STARTED' if hit else 'no',hit,sorted(seen)[:6],lt.pos(f),flush=True)
        if hit and f.read(o+0x76,1)[0]:
            time.sleep(3); s1=U(o+0x24); f.teleport(*p0,hold=.3); t=time.time()
            while time.time()-t<12 and U(o+0x24): time.sleep(.2)
            print('   door: open state',s1,'-> after leaving',U(o+0x24),round(time.time()-t,1),flush=True)
__import__('killmine').killmine()
