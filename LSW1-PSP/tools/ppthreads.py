"""ppthreads.py : list PSP threads (name, status, pc, ra) via the PPSSPP debugger websocket."""
import json, websocket
ws = websocket.create_connection('ws://127.0.0.1:45123/debugger', timeout=20)
ws.send(json.dumps(dict(event='hle.thread.list')))
while True:
    q = json.loads(ws.recv())
    if q.get('event') in ('hle.thread.list', 'error'): break
for t in q.get('threads', [q]):
    pc = t.get('pc', 0)
    print(t.get('name'), t.get('status'), t.get('waitType'), hex(pc), hex(pc - 0x8804000) if pc else '',
          {k: v for k, v in t.items() if k not in ('name', 'status', 'pc')})
