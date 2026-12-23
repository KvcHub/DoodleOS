import os,sys,json,time,base64,threading
from pathlib import Path
from urllib.parse import urlparse,parse_qs
os.environ.update(DOODLE_DEV="1",DOODLE_HOME="/tmp/he",DOODLE_HELP_PICTURE="/tmp/he.jpg")
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services/doodled"))
import store,cloud,apps,help as H
cloud.server=lambda:f"http://127.0.0.1:{RP}"; CMD=[]; apps.window_cmd=lambda l,*a:CMD.append(l)
from websockets.sync.client import connect
from websockets.sync.server import serve
Path("/tmp/he.jpg").write_bytes(b"\xff\xd8"+os.urandom(90000)); ROOMS={}
# a stand-in for the relay (services/cloud, class Room): passes everything on and can read none of it
def who(q): return urlparse(q.path).path.split("/")[-1],parse_qs(urlparse(q.path).query)["role"][0]
def door(c,q):
    r,w=who(q); R=ROOMS.setdefault(r,{})
    if w in R: return c.respond(409,"busy")
    if w=="viewer" and "host" not in R: return c.respond(404,"nobody")
def room(c):
    r,w=who(c.request); R=ROOMS[r]; o={"host":"viewer","viewer":"host"}[w]; R[w]=c
    if w=="viewer": R["host"].send('{"relay":"joined"}')
    try:
        for m in c:
            if o in R: R[o].send(m)
    except Exception: pass
    R.pop(w,None)
    if o in R:
        try:
            R[o].send('{"relay":"left"}')
            if w=="host": R[o].close()
        except Exception: pass
RELAY=serve(room,"127.0.0.1",0,process_request=door,max_size=900_000,compression=None); RP=RELAY.socket.getsockname()[1]; threading.Thread(target=RELAY.serve_forever,daemon=True).start()
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
bad=0
def ok(n,v,x=""):
    global bad; print("ok  " if v else "FAIL",n,"" if v else x); bad+=not v
class V:
    def __init__(s,room,secret,relay_mitm=False):
        s.room=room.replace(" ",""); s.ck=H.key_from(secret,s.room); s.ws=connect(f"ws://127.0.0.1:{RP}/v1/help/{s.room}?role=viewer",max_size=2**20,compression=None); s.box=None; s.no=None
        k=ec.generate_private_key(ec.SECP256R1()); v=k.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint)
        s.ws.send(json.dumps({"pub":base64.b64encode(v).decode()})); h=base64.b64decode(json.loads(s.ws.recv(10))["pub"]); s.ws.send(json.dumps({"proof":base64.b64encode(H.proof(s.ck,b"viewer",h,v)).decode()})); d=json.loads(s.ws.recv(10))
        if "no" in d: s.no=d["no"]; s.ws.close(); return
        s.good=base64.b64decode(d["proof"])==H.proof(s.ck,b"host",h,v); s.box=H.Box(k.exchange(ec.ECDH(),ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),h)),h,v,s.ck,host=False)
    def get(s,t=5): b=s.box.unlock(s.ws.recv(t)); return (b[:1],b[1:])
    def say(s,**d): s.ws.send(s.box.lock(b"J"+json.dumps(d).encode()))
    def frames(s,sec):
        n=0; e=time.time()+sec
        while time.time()<e:
            try: k,_=s.get(.5)
            except TimeoutError: continue
            if k==b"F": n+=1; s.say(t="ack")
        return n
    def msg(s):
        for _ in range(60):
            k,b=s.get()
            if k==b"J": return json.loads(b)
            s.say(t="ack")
st=H.start(); ok("code",len(st["code"])==7 and len(st["secret"])==9,st); ok("waiting",st["state"]=="waiting")
v=V(st["code"],"AAAA-AAAA"); ok("wrong letters refused","right code" in (v.no or ""),v.no); time.sleep(.5)
v=V(st["code"],st["secret"].lower()); ok("right letters",v.box and v.good); time.sleep(.3); ok("watching",H.state()["state"]=="watching")
try: connect(f"ws://127.0.0.1:{RP}/v1/help/{v.room}?role=viewer").close(); ok("second viewer refused",False)
except Exception as e: ok("second viewer refused","409" in str(e),e)
k,b=v.get(); ok("jpeg",k==b"F" and b[:2]==b"\xff\xd8",b[:10]); v.say(t="ack"); n=v.frames(3); ok(f"pictures keep coming ({n} in 3 s)",n>10)
time.sleep(.5); n2=0
v.say(t="move",x=10,y=10); time.sleep(.3); ok("no control before yes",not CMD,CMD)
v.say(t="want"); time.sleep(.3); ok("asked",H.state()["asked"]); H.act("allow",{"yes":False}); ok("told no",v.msg()=={"t":"control","on":False}); v.say(t="want"); ok("asking again at once: no",v.msg()["on"] is False and not H.state()["asked"]); H._s.not_now=0
v.say(t="want"); time.sleep(.4); H.act("allow",{"yes":True}); ok("told yes",v.msg()["on"] is True)
for d in [dict(t="move",x=99999,y=-4),dict(t="btn",b=0,down=True),dict(t="btn",b=2,down=False),dict(t="btn",b=9,down=True),dict(t="wheel",dx=0,dy=5000),dict(t="key",c=30,down=True)]: v.say(**d)
time.sleep(.4); ok("commands",CMD==["pointer 65535 0","button 272 1","button 273 0","scroll 0 200","key 30 1"],CMD); H.act("take",{}); ok("taken back",v.msg()["on"] is False and CMD[-1]=="release"); CMD.clear(); v.say(t="key",c=30,down=True); time.sleep(.3); ok("nothing after",not CMD)
ok("allow without a question does nothing",(H.act("allow",{"yes":True}),H.state()["control"])[1] is False)
v.ws.close(); time.sleep(.6); ok("helper gone: waiting again",H.state()["state"]=="waiting",H.state())
v=V(st["code"],st["secret"]); ok("helper may come back",bool(v.box)); v.ws.send(b"junk"*20); time.sleep(.8); ok("forged bytes end it",not H.state()["on"] and "broke" in H.state()["error"],H.state())
st=H.start(); [V(st["code"],"BBBBBBBB") or time.sleep(.2) for _ in range(5)]; time.sleep(.6); ok("five wrong codes: dead",not H.state()["on"] and "five times" in H.state()["error"],H.state())
st=H.start(); v=V(st["code"],st["secret"]); t=time.time(); H.stop(); ok("stop is quick",time.time()-t<2 and not H.state()["on"],time.time()-t)
try:
    while True: v.ws.recv(3)
except Exception as e: ok("helper's line closes","Closed" in type(e).__name__,repr(e))
print("ALL OK" if not bad else f"{bad} BAD")
os._exit(0)
