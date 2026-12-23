"""Doodle Phone Connect in a browser, without one: a small WebRTC client made with the same library. Needs python3-aiortc."""
import asyncio,base64,hashlib,hmac,json,os,shutil,socket,struct,sys,threading,time,urllib.parse,zlib
from pathlib import Path
shutil.rmtree("/tmp/phwt",ignore_errors=True)
os.environ.update(DOODLE_DEV="1",DOODLE_HOME="/tmp/phwt",DOODLE_PHONE_PORT="27190",DOODLE_NAME="Doodle PC"); sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services/doodled"))
import store,apps,phone as P,phoneplus as Q,phoneweb as W
CMD=[]; apps.window_cmd=lambda l,*a:CMD.append(l); SAID=[]; store.broadcast=lambda d:SAID.append(d.get("text")) if d["type"]=="toast" else None
bad=0
def ok(n,v,x=""):
    global bad; print("ok  " if v else "FAIL",n,"" if v else x,flush=True); bad+=not v
def until(f,t=6):
    e=time.time()+t
    while time.time()<e:
        if (v:=f()): return v
        time.sleep(.05)
    return f()
if not W.ready(): sys.exit("python3-aiortc is missing")
from OpenSSL import SSL
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec,utils
import datetime as dt
class Up: role="controlling"
class Browser(W.Call):
    """The other side of everything: asks with STUN, calls with DTLS, opens the channel."""
    def __init__(s,key,cheat=None,ufrag=b"abcd"):
        s.key,s.cheat,s.got,s.bin,s.ch,s.hello=key,cheat,[],{},None,True; q=dict(urllib.parse.parse_qsl(W.link("127.0.0.1").split("#")[1])); s.f=base64.urlsafe_b64decode(q["f"]+"=").hex(); s.to=("127.0.0.1",int(q["p"])); s.uf=ufrag
        s.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.sock.bind(("127.0.0.1",0)); s.loop=asyncio.new_event_loop(); threading.Thread(target=s.loop.run_forever,daemon=True).start(); asyncio.run_coroutine_threadsafe(s.go(),s.loop)
        s.pub=key.public_key().public_bytes(ser.Encoding.DER,ser.PublicFormat.SubjectPublicKeyInfo); s.id=hashlib.sha256(s.pub).hexdigest()[:32]
    def ask(s,key=None):
        u=s.f[:8].encode()+b":"+s.uf; o=struct.pack("!HHI",1,0,W.COOKIE)+os.urandom(12)+struct.pack("!HH",6,len(u))+u+b"\0"*(-len(u)%4)+struct.pack("!HH",0x25,0)
        o=o[:2]+struct.pack("!H",len(o)-20+24)+o[4:]; o+=struct.pack("!HH",8,20)+hmac.new(key or s.f[8:40].encode(),o,"sha1").digest(); o=o[:2]+struct.pack("!H",len(o)-20+8)+o[4:]; return o+struct.pack("!HHI",0x8028,4,zlib.crc32(o)^0x5354554E)
    async def go(s):
        s.u,s.addr,s.who,s.last,s.state,s.transport,s.receiver,s.q,s.link,s.stun=s.sock,s.to,b"",time.time(),"new",Up,None,asyncio.Queue(),None,[]
        k=ec.generate_private_key(ec.SECP256R1()); n=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"WebRTC")]); now=dt.datetime.now(dt.timezone.utc); s.mine=x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(1).not_valid_before(now-dt.timedelta(1)).not_valid_after(now+dt.timedelta(9)).sign(k,hashes.SHA256())
        c=SSL.Context(SSL.DTLS_METHOD); c.set_verify(SSL.VERIFY_NONE,lambda *a:True); c.use_certificate(s.mine); c.use_privatekey(k); s.ssl=SSL.Connection(c); s.ssl.set_ciphertext_mtu(1200); s.ssl.set_connect_state()
        s.sock.setblocking(False); s.loop.add_reader(s.sock,s.read); s.put(s.ask()); asyncio.ensure_future(s.keep())
        while True:
            try: s.ssl.do_handshake(); break
            except SSL.WantReadError: s.flush(); await s.take()
        s.flush(); s.state="connected"; m=W._sctp(); t=m.RTCSctpTransport(s,5000)
        from aiortc.rtcdatachannel import RTCDataChannel,RTCDataChannelParameters
        await t.start(m.RTCSctpCapabilities(maxMessageSize=65536),5000); s.ch=RTCDataChannel(t,RTCDataChannelParameters(label="doodle")); s.ch.on("message",s.heard); s.t=""
        try:
            while True:
                for d in await s.take() or []:
                    if d and s.receiver: await s.receiver._handle_data(d)
        except ConnectionError: s.got.append(("gone",{},{}))
    async def keep(s):
        while s.state!="closed": await asyncio.sleep(2); s.put(s.ask())
    def read(s):
        while True:
            try: d=s.sock.recv(65536)
            except OSError: return
            if d[0]<4: s.stun.append(d)
            else: s.last=time.time(); s.q.put_nowait(d)
    def heard(s,m):
        if isinstance(m,bytes): s.bin.setdefault(int.from_bytes(m[:4],"big"),bytearray()).extend(m[4:]); return
        s.t+=m; *l,s.t=s.t.split("\n")
        for x in l:
            p=json.loads(x)
            if p["type"]=="doodle.identity":
                fp=s.mine.fingerprint(hashes.SHA256()).hex(); r,z=utils.decode_dss_signature(s.key.sign(f"doodle-web-1|{p['body']['nonce']}|{s.f}|{s.cheat or fp}".encode(),ec.ECDSA(hashes.SHA256())))
                s.ch.send(P.packet("identity",{"deviceId":s.id,"deviceName":"Test phone","deviceType":"phone","protocolVersion":1,"os":"web","pub":base64.b64encode(s.pub).decode(),"sig":base64.b64encode(r.to_bytes(32,"big")+z.to_bytes(32,"big")).decode(),"incomingCapabilities":["clipboard","stream","share.request"]}).decode())
            s.got.append((p["type"][7:],p["body"],p))
    def say(s,k,body,**m): s.loop.call_soon_threadsafe(s.ch.send,P.packet(k,body,**m).decode())
    def lately(s,k,t=6): return until(lambda:next((b for n,b,_ in reversed(s.got) if n==k),None),t)
threading.Thread(target=P.watcher,daemon=True).start(); st=P.state; act=lambda a,**b:P.act(a,b)
key=ec.generate_private_key(ec.SECP256R1())
act("add"); until(lambda:P._srv["udp"])
x=Browser(key,cheat="00"*32,ufrag=b"evil"); time.sleep(2); ok("a signature for another connection is refused",not st()["found"])
b=Browser(key); ok("a browser shows up",until(lambda:st()["found"]),st()); ok("it says what it is",P._links[b.id].info["os"]=="web" and P._links[b.id].info["asks"]==[] and "stream" not in P._links[b.id].info["can"])
z=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); z.settimeout(.6); z.sendto(b.ask(b"wrong"),b.to)
try: z.recv(99); ok("a wrong password gets no answer",False)
except TimeoutError: ok("a wrong password gets no answer",True)
for junk in (b"\0",b"\1\2\3",os.urandom(700),b"\x16"+os.urandom(300),b.ask()[:40],b"\0\1\0\x08"+b"\x21\x12\xa4\x42"+b"a"*12+b"\0\6\xff\xff1234"): z.sendto(junk,b.to)
now=int(time.time()); b.say("pair",{"pair":True,"timestamp":now}); q=until(lambda:st()["found"] and st()["found"][0]["ask"]); ok("same letters",q and q["key"]==P.key_for(bytes.fromhex(b.f),b.pub,now),q)
act("answer",id=b.id,yes=True); ok("linked",until(lambda:st()["phones"]) and b.lately("pair")=={"pair":True})
b.say("mousepad.request",{"dx":1,"dy":2}); ok("trackpad",until(lambda:CMD==["nudge 1.00 2.00"]),CMD)
t="ü"*30000+"✓"; P.copied({"kind":"text","text":t}); ok("a long clipboard text",(b.lately("clipboard") or {}).get("content")==t)
big=os.urandom(3_000_001); Path("/tmp/phwt/a.bin").write_bytes(big); act("send",paths=["/tmp/phwt/a.bin"]); p=until(lambda:next((g for g in b.got if g[0]=="share.request"),None)); ok("file to the phone",p and until(lambda:bytes(b.bin.get(p[2]["payloadTransferInfo"]["stream"],b""))==big,30))
b.say("share.request",{"filename":"../../x y.bin"},payloadSize=len(big),payloadTransferInfo={"stream":7})
def push():
    for i in range(0,len(big),16000): b.ch.send(b"\0\0\0\7"+big[i:i+16000])
b.loop.call_soon_threadsafe(push); f=Path("/tmp/phwt/Downloads/x y.bin"); ok("file from the phone",until(lambda:f.exists() and f.read_bytes()==big,30),st()["files"])
b.loop.call_soon_threadsafe(b.ssl.shutdown); b.loop.call_soon_threadsafe(b.flush); ok("it hangs up",until(lambda:b.id not in P._links,8))
c=Browser(key,ufrag=b"next"); ok("comes back by itself",until(lambda:b.id in P._links and not st()["adding"],8)); d=Browser(ec.generate_private_key(ec.SECP256R1()),ufrag=b"strn"); ok("strangers hear bye",d.lately("bye")=={"why":"new"} and len(P._links)==1,d.got)
import asyncio as _a; o=W._calls[b"next"]; W._loop["loop"].call_soon_threadsafe(lambda:(W._calls.pop(b"next"),o.task.cancel())); time.sleep(.3); c.stun.clear(); n=len(c.stun); c.say("ping",{}); time.sleep(.2); c.loop.call_soon_threadsafe(c.put,c.ask()); time.sleep(.4); c.say("ping",{}); time.sleep(.6); c.stun.clear(); c.loop.call_soon_threadsafe(c.put,c.ask()); time.sleep(.6); ok("a call from before a restart gets no more answers",b"next" in W._over and not c.stun,(W._over,c.stun))
e=Browser(key,ufrag=b"new2"); ok("and the browser gets in again",until(lambda:b.id in P._links and not P._links[b.id].dead.is_set() and P._links[b.id].call.who==b"new2",8)); W.bye(); ok("a goodbye when the service stops",until(lambda:("gone",{},{}) in e.got,3),e.got[-2:])
f=Browser(key,ufrag=b"new3"); until(lambda:b.id in P._links and P._links[b.id].call.who==b"new3",8)
act("set",key="on",on=False); ok("switched off",until(lambda:not P._links,8)); print("ALL OK" if not bad else f"{bad} FAILED",flush=True); os._exit(bool(bad))
