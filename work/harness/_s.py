import sys; sys.path.insert(0,'tools/harness')
from fast import Fast
f=Fast.attach(45001)
f.shot("work/harness/shots/save100_a.png",960) if False else None
print(f.shot(sys.argv[1],960,method="internal") if len(sys.argv)>1 else '')
