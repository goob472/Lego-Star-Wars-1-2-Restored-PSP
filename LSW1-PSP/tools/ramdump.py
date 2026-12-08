"""ramdump.py <out.bin> [start_hex] [size_hex] : dump PSP user RAM from the running PPSSPP via the debugger."""
import sys,json,base64,websocket
ws=websocket.create_connection('ws://127.0.0.1:45123/debugger',timeout=60)
start=int(sys.argv[2],16) if len(sys.argv)>2 else 0x08800000
size=int(sys.argv[3],16) if len(sys.argv)>3 else 0x01800000
out=open(sys.argv[1],'wb'); a=start; step=0x100000
while a<start+size:
    ws.send(json.dumps(dict(event='memory.read',address=a,size=step,ticket=str(a))))
    while True:
        r=json.loads(ws.recv())
        if r.get('ticket')==str(a): break
    out.write(base64.b64decode(r['base64']) if 'base64' in r else bytes(step)); a+=step
print('dumped',hex(start),hex(size))
