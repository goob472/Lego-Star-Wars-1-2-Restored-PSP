import sys,pycdlib
iso=pycdlib.PyCdlib(); iso.open(sys.argv[1])
def walk(p,d=0):
    for c in iso.list_children(iso_path=p):
        n=c.file_identifier().decode()
        if n in('.','..'):continue
        fp=(p.rstrip('/')+'/'+n)
        if c.is_dir():
            print('  '*d+'['+n+']'); 
            if d<int(sys.argv[2] if len(sys.argv)>2 else 9): walk(fp,d+1)
        else: print('  '*d+n, c.data_length)
walk('/')
