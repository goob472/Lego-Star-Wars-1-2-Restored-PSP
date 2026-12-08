import sys,os; sys.path.insert(0,os.path.dirname(__file__))
from ttdat import TTDat
d=TTDat(sys.argv[1]); out=sys.argv[2]; bad=0
for name,i in sorted(d.files.items()):
    p=os.path.join(out,*name.split('/')); os.makedirs(os.path.dirname(p),exist_ok=True)
    if os.path.exists(p): continue
    try: open(p,'wb').write(d.read(i))
    except Exception as e: bad+=1; print('FAIL',name,e)
print('done',len(d.files),'fail',bad)
