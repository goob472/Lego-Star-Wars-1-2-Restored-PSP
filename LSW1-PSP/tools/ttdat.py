"""Reader/writer for TT Games' old-style .DAT archive (LEGO Star Wars 1 PS2, LSW2 PS2/PSP).

Layout: u32 tableOff, u32 tableSize | file data (0x800-aligned) | table:
  u32 0xFFFFFFFF, u32 nFiles, nFiles*{u32 off,u32 packedSize,u32 size,u32 packed(RNC2)}
  u32 nNodes, nNodes*{s16 a, s16 prevSibling, u32 nameOff}, u32 namesSize, names
  Node: a>0 -> directory, a = index of its last direct child; a<=0 -> file, file index = -a.
"""
import struct,sys,os
class TTDat:
    def __init__(s,path,base=0):
        # base: byte offset of the archive inside `path` (e.g. GAME.DAT read in place from a disc image)
        s.path=path; s.base=base; s.f=open(path,'rb'); s.f.seek(base); off,sz=struct.unpack('<II',s.f.read(8)); s.f.seek(base+off); t=s.f.read(sz)
        n=struct.unpack_from('<I',t,4)[0]
        s.entries=[struct.unpack_from('<IIII',t,8+i*16) for i in range(n)]
        p=8+n*16; nn=struct.unpack_from('<I',t,p)[0]; p+=4
        s.nodes=[struct.unpack_from('<hhI',t,p+i*8) for i in range(nn)]; p+=nn*8
        nsz=struct.unpack_from('<I',t,p)[0]; s.namebytes=t[p+4:p+4+nsz]
        nm=lambda o: s.namebytes[o:s.namebytes.index(b'\0',o)].decode('latin1')
        s.nodename=[nm(o) for _,_,o in s.nodes]
        end={}
        def subend(i):
            a=s.nodes[i][0]
            if a<=0 and i!=0: return i
            if i not in end: end[i]=subend(a) if a>i else i
            return end[i]
        s.files={}; stack=[]
        for i,(a,b,o) in enumerate(s.nodes):
            while stack and i>stack[-1][0]: stack.pop()
            base='/'.join(x[1] for x in stack if x[1])
            if i==0 or a>0: stack.append((subend(i),s.nodename[i]))
            else: s.files[(base+'/'+s.nodename[i]).lstrip('/').lower()]=-a
        s.names={v:k for k,v in s.files.items()}
    def raw(s,i):
        off,zs,us,fl=s.entries[i]; s.f.seek(s.base+off); return s.f.read(zs)
    def read(s,name_or_idx):
        i=s.files[name_or_idx.lower()] if isinstance(name_or_idx,str) else name_or_idx
        d=s.raw(i); return d if not s.entries[i][3] else decompress(d,s.entries[i][2])
    def part(s,i):
        """entry i for write_dat: where its bytes lie, or the bytes when it is packed"""
        off,zs,us,fl=s.entries[i]; return s.read(i) if fl else (s.path,s.base+off,zs)
def decompress(d,us):
    from rnc import unpack
    return unpack(d)

def write_dat(out,files):
    """files: dict 'dir/sub/name.ext' -> bytes or (path, offset, size) of the bytes, copied without holding the whole
    archive in memory (stored uncompressed). Builds tree in the
    same order TT's tool does: within each dir, files (sorted) first, then subdirs (sorted)."""
    root={}
    for k,v in files.items():
        parts=k.lower().split('/'); d=root
        for q in parts[:-1]: d=d.setdefault(q+'/',{})
        d[parts[-1]]=v
    nodes=[]; names=bytearray(); data=[]
    def addname(n): o=len(names); names.extend(n.encode('latin1')+b'\0'); return o
    def emit(name,d,prev):
        idx=len(nodes); nodes.append([0,prev,addname(name)])
        fl=sorted((k for k in d if not k.endswith('/')),key=str.upper); dl=sorted((k for k in d if k.endswith('/')),key=str.upper)
        p=0; last=idx
        for k in fl:
            ni=len(nodes); nodes.append([-len(data),p,addname(k)]); data.append(d[k]); p=ni; last=ni
        for k in dl:
            ni=emit(k[:-1],d[k],p); p=ni; last=ni
        nodes[idx][0]=last; return idx
    emit('',root,0)
    with open(out,'wb') as f:
        f.write(b'\0'*0x800); ents=[]; src=(None,None); pos=0x800
        for j,b in enumerate(data):
            if isinstance(b,tuple):
                if src[0]!=b[0]:
                    if src[1]: src[1].close()
                    src=(b[0],open(b[0],'rb'))
                src[1].seek(b[1]); n=left=b[2]
                while left:
                    c=src[1].read(min(left,1<<23))
                    if not c: raise EOFError('%s ends too early'%b[0])
                    f.write(c); left-=len(c)
            else: n=len(b); f.write(b)
            ents.append((pos,n,n,0)); pos+=n
            if j<len(data)-1: f.write(b'\0'*(-pos%0x800)); pos+=-pos%0x800
        if src[1]: src[1].close()
        tab=bytearray(struct.pack('<II',0xFFFFFFFF,len(ents)))
        for e in ents: tab+=struct.pack('<IIII',*e)
        tab+=struct.pack('<I',len(nodes))
        for a,b,o in nodes: tab+=struct.pack('<hhI',a,b,o)
        tab+=struct.pack('<I',len(names))+names
        toff=pos; f.write(tab); f.seek(0); f.write(struct.pack('<II',toff,len(tab)))

if __name__=='__main__':
    d=TTDat(sys.argv[1]); print(len(d.files),'named of',len(d.entries))
    for k in sorted(d.files):
        e=d.entries[d.files[k]]; print(k,e[2],'Z' if e[3] else '')
