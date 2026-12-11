import os,sys,time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap, subprocess
lt = C.lt; ini = os.path.join(lt.HERE, 'ptest.ini'); print(lt.EXE, lt.GAME)
p = subprocess.Popen([lt.EXE, '--appendconfig=' + ini, '--windowed', lt.GAME], cwd=os.path.dirname(lt.EXE))
D = os.environ.get('SHOTDIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shots'))
for k in range(3):
    time.sleep(7)
    try: wincap.grab(os.path.join(D, 'one%d.png' % k), 0.6)
    except Exception as e: print('cap', e)
    print(k, 'alive', p.poll())
p.kill()
