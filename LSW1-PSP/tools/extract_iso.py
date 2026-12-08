import sys,os,pycdlib
iso=pycdlib.PyCdlib(); iso.open(sys.argv[1]); out=sys.argv[2]
def walk(p):
    for c in iso.list_children(iso_path=p):
        n=c.file_identifier().decode()
        if n in('.','..'): continue
        fp=p.rstrip('/')+'/'+n; lp=os.path.join(out,*fp.split(';')[0].strip('/').split('/'))
        if c.is_dir(): os.makedirs(lp,exist_ok=True); walk(fp)
        else:
            if 'pspdat.dat' in fp.lower() and len(sys.argv)>3: continue
            with iso.open_file_from_iso(iso_path=fp) as f, open(lp,'wb') as d:
                while (b:=f.read(16<<20)): d.write(b)
walk('/')
