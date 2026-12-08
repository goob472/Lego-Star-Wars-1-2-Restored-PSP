import os,hashlib,collections
def walk(r):
    d={}
    for dp,_,fs in os.walk(r):
        for f in fs:
            p=os.path.join(dp,f); d[os.path.relpath(p,r).replace(chr(92),'/')]=p
    return d
A=walk('ps2_extract');B=walk('psp_extract')
print(len(A),len(B))
common=set(A)&set(B)
h=lambda p:hashlib.md5(open(p,'rb').read()).hexdigest()
diff=[k for k in sorted(common) if h(A[k])!=h(B[k])]
print('common',len(common),'differ',len(diff))
for k in diff: print('DIFF',k)
print('ONLY PS2:')
for k in sorted(set(A)-set(B)): print(' ',k)
print('ONLY PSP:')
for k in sorted(set(B)-set(A)): print(' ',k)
