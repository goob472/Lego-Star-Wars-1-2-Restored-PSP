"""Remove every PPSSPP CPU breakpoint (left behind by an interrupted ppbreak.py)."""
import json, websocket
ws = websocket.create_connection('ws://127.0.0.1:45123/debugger', timeout=10)
def call(ev, **kw):
    ws.send(json.dumps(dict(event=ev, ticket='t', **kw)))
    while True:
        q = json.loads(ws.recv())
        if q.get('ticket') == 't' or q.get('event') == 'error': return q
for b in call('cpu.breakpoint.list')['breakpoints']: call('cpu.breakpoint.remove', address=b['address'])
print('cleared', call('cpu.breakpoint.list')['breakpoints'])
