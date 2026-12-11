"""obs_dump.py AREA...: every obstacle of an area that has a surface number, or all with ALL=1"""
import sys,os,struct; sys.path.insert(0,r'../../tools'); import check_level_end as C,time
lt=C.lt; f=C.start(); U=f.read_u32
for aid in map(int,sys.argv[1:]):
    t=time.time()
    while time.time()-t<60 and U(lt.NEXT_LEVEL)!=0xffffffff: time.sleep(.4)
    f.write_u32(lt.NEXT_LEVEL,aid); t=time.time()
    while time.time()-t<90 and not(lt.area(f)==aid and U(lt.NEXT_LEVEL)==0xffffffff): time.sleep(.4)
    time.sleep(4); a=U(lt.CUR_AREA); n=U(a+0x1cc); L=U(a+0x250); print('area',lt.area(f),'obstacles',n)
    for i in range(n):
        o=U(L+4*i); b=f.read(o,0xa0); g=struct.unpack_from('<I',b,0x20)[0]
        if b[0x86]==0xff and not os.environ.get('ALL'): continue
        print(i,hex(o),'pos',[round(v,2) for v in struct.unpack_from('<3f',b,0x10)],'range2',round(struct.unpack_from('<f',b,0x40)[0],2),'state',struct.unpack_from('<I',b,0x24)[0],'flags',hex(struct.unpack_from('<I',b,0x70)[0]),'b76',b[0x76],'b77',b[0x77],'ter',struct.unpack_from('b',b,0x86)[0],'8b',hex(b[0x8b]))
__import__('killmine').killmine()
