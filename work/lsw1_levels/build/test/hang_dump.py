import json, os, sys, time
sys.argv = [sys.argv[0], 'info']
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lt
out = os.path.join(lt.HERE, 'hang1'); os.makedirs(out, exist_ok=True)
f = lt.attach(); res = {}
def tr(name, fn):
    try: res[name] = fn()
    except Exception as e: res[name] = 'ERR %s' % e
tr('cpu_status_1', lambda: f.call('cpu.status'))
time.sleep(1.0)
tr('cpu_status_2', lambda: f.call('cpu.status'))
tr('area', lambda: lt.area(f)); tr('cur_area_ptr', lambda: hex(f.read_u32(lt.CUR_AREA)))
tr('next_level', lambda: hex(f.read_u32(lt.NEXT_LEVEL))); tr('player', lambda: hex(f.player())); tr('menu_depth', lambda: f.menu_depth())
tr('threads', lambda: f.call('hle.thread.list'))
tr('backtrace_cur', lambda: f.call('hle.backtrace'))
th = res.get('threads')
if isinstance(th, dict):
    for t in th.get('threads', []):
        tr('bt_%s_%s' % (t.get('id'), t.get('name')), lambda t=t: f.call('hle.backtrace', thread=t['id']))
tr('regs', lambda: f.call('cpu.getAllRegs'))
lt.shot(f, '../hang1/hang_screen')
json.dump(res, open(os.path.join(out, 'hang_dump.json'), 'w'), indent=1, default=str)
print(json.dumps({k: res[k] for k in ('cpu_status_1', 'cpu_status_2', 'area', 'cur_area_ptr', 'next_level', 'player', 'menu_depth')}, default=str))
if isinstance(th, dict):
    for t in th.get('threads', []): print(t.get('id'), t.get('name'), 'pc=%#x' % t.get('pc', 0), 'status', t.get('status'), 'wait', t.get('waitType'), t.get('waitID'))
