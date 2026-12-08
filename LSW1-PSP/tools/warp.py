"""warp.py <area_index> : ask the running LSW2 PSP game to load an area (writes the next-area global gp-0x6448)."""
import sys,json,base64,struct,websocket
GP=0x8a66868
ws=websocket.create_connection('ws://127.0.0.1:45123/debugger',timeout=20)
ws.send(json.dumps(dict(event='memory.write',address=GP-0x6448,base64=base64.b64encode(struct.pack('<i',int(sys.argv[1]))).decode(),ticket='w')))
while json.loads(ws.recv()).get('ticket')!='w': pass
print('warp ->',sys.argv[1])
