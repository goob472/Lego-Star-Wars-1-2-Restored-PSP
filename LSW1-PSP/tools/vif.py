"""Minimal PS2 VIF command stream parser (for TT OBJ0 geometry packets)."""
import struct
UNP={0:('S-32',4,1),1:('S-16',2,1),2:('S-8',1,1),4:('V2-32',8,2),5:('V2-16',4,2),6:('V2-8',2,2),
     8:('V3-32',12,3),9:('V3-16',6,3),10:('V3-8',3,3),12:('V4-32',16,4),13:('V4-16',8,4),14:('V4-8',4,4),15:('V4-5',2,4)}
def parse(b,p,end):
    """yield (offset, cmdname, info, payload)"""
    end=min(end,len(b))
    while p+4<=end:
        imm,num,cmd=struct.unpack_from('<HBB',b,p); c=cmd&0x7f; p0=p; p+=4
        if c>=0x60:
            vn,vl=(c>>2)&3,c&3; key=(vn<<2)|vl
            name,sz,comp=UNP.get(key,('?',4,1)); n=num or 256
            ln=(n*sz+3)&~3
            yield p0,'UNPACK',dict(fmt=name,num=n,addr=imm&0x3ff,usn=(imm>>14)&1,flg=(imm>>15)&1,mask=(cmd>>4)&1),b[p:p+ln]; p+=ln
        elif c==0x30: yield p0,'STROW',None,b[p:p+16]; p+=16
        elif c==0x31: yield p0,'STCOL',None,b[p:p+16]; p+=16
        elif c==0x20: yield p0,'STMASK',None,b[p:p+4]; p+=4
        elif c==0x50 or c==0x51:
            n=(imm or 65536)*16; yield p0,'DIRECT',None,b[p:p+n]; p+=n
        elif c==0x4a:
            n=(num or 256)*8; yield p0,'MPG',None,b[p:p+n]; p+=n
        else:
            names={0:'NOP',1:'STCYCL',2:'OFFSET',3:'BASE',4:'ITOP',5:'STMOD',6:'MSKPATH3',7:'MARK',0x10:'FLUSHE',0x11:'FLUSH',0x13:'FLUSHA',0x14:'MSCAL',0x15:'MSCALF',0x17:'MSCNT'}
            yield p0,names.get(c,'?%02x'%c),dict(imm=imm,num=num),b''
