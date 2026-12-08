import os,collections
exec(open('_chars.py').read().split("out=[]")[0])
folders=['bobafett','bobafett_boy','jangofett','ig88','4lom','greedo','hanincarbonite','r2d2','benkenobi','chewbacca','princessleia','admiralackbar','yoda','protocoldroids','landocalrissian','lukeskywalker','hansolo','slave1','weirdo']
for f in folders:
    a=GA[f];b=GB[f]
    sa=set(a);sb=set(b)
    same=0;dif=[]
    for k in sa&sb:
        if k.endswith(('.an3','.bsa','.txt')):
            if a[k][0][1]==b[k][0][1]: same+=1
            else: dif.append((k.split('/',2)[2],a[k][0][1],b[k][0][1]))
    ps2o=[x.split('/',2)[2] for x in sorted(sa-sb)]
    pspo=[x.split('/',2)[2] for x in sorted(sb-sa)]
    models_a=[(k.split('/',2)[2],a[k][0][1]) for k in sorted(a) if k.endswith('.MODEL')]
    models_b=[(k.split('/',2)[2],b[k][0][1]) for k in sorted(b) if k.endswith('.MODEL')]
    print(f"{f}: files ps2={sum(len(v) for v in a.values())} psp={sum(len(v) for v in b.values())} anim/txt same-size={same} diff={dif} ps2only={ps2o} pspOnly={pspo}")
    print('   models ps2',models_a,'psp',models_b)
