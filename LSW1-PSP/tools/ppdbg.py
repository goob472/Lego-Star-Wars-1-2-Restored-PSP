"""Tiny PPSSPP WebSocket-debugger client.  usage:
  ppdbg.py status | shot out.png | press cross [frames] | seq "start:30 wait:60 cross" | log"""
import sys,json,base64,time,websocket
URL='ws://127.0.0.1:45123/debugger'
def conn(): return websocket.create_connection(URL,timeout=20)
def call(ws,ev,**kw):
    t=str(time.time()); ws.send(json.dumps(dict(event=ev,ticket=t,**kw)))
    while True:
        r=json.loads(ws.recv())
        if r.get('ticket')==t or r.get('event') in ('error',ev): return r
def shot(ws,path):
    call(ws,'cpu.stepping'); time.sleep(0.2)
    r=call(ws,'gpu.buffer.screenshot',type='base64')
    call(ws,'cpu.resume')
    if 'base64' in r: open(path,'wb').write(base64.b64decode(r['base64'])); return path
    return r
def press(ws,b,frames=6): return call(ws,'input.buttons.press',button=b,duration=frames)
if __name__=='__main__':
    ws=conn(); c=sys.argv[1]
    if c=='status': print(call(ws,'game.status'))
    elif c=='shot': print(shot(ws,sys.argv[2]))
    elif c=='press': print(press(ws,sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else 6))
    elif c=='seq':
        for tok in sys.argv[2].split():
            k,_,v=tok.partition(':')
            if k=='wait': time.sleep(float(v or 1))
            elif k=='shot': shot(ws,v)
            elif k=='stick':   # stick:x,y,seconds
                x,y,t=[float(q) for q in v.split(',')]
                call(ws,'input.analog.send',stick='left',x=x,y=y); time.sleep(t); call(ws,'input.analog.send',stick='left',x=0,y=0)
            elif k=='hold':    # hold:x,y  (left stick stays deflected)
                x,y=[float(q) for q in v.split(',')]; call(ws,'input.analog.send',stick='left',x=x,y=y)
            else: press(ws,k,int(v) if v else 6); time.sleep(0.4)
        print('ok')
