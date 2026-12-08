import struct
B=open('work/lsw2_psp_boot.bin','rb').read()
shoff,=struct.unpack_from('<I',B,0x20); shn,shstr=struct.unpack_from('<HH',B,0x30)
SECS=[struct.unpack_from('<IIIIIIIIII',B,shoff+i*40) for i in range(shn)]
st=SECS[shstr]
def nm(s): return B[st[4]+s[0]:B.index(b'\0',st[4]+s[0])].decode()
def o2v(o):
    for s in SECS:
        if s[1]!=8 and s[4]<=o<s[4]+s[5] and s[3] or (s[1]!=8 and s[4]<=o<s[4]+s[5] and nm(s)=='.text'): return s[3]+o-s[4],nm(s)
def v2o(v):
    for s in SECS:
        if s[1]!=8 and s[5] and s[3]<=v<s[3]+s[5] and (s[3] or nm(s)=='.text'): return s[4]+v-s[3],nm(s)
