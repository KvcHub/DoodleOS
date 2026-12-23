import os,sys,json,time,ssl,socket,shutil,threading,datetime as dt,uuid,hashlib,subprocess
from pathlib import Path
shutil.rmtree("/tmp/phx",ignore_errors=True)
os.environ.update(DOODLE_DEV="1",DOODLE_HOME="/tmp/phx",DOODLE_PHONE_PORT="27160",DOODLE_NAME="Doodle; PC!"); sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services/doodled"))
import store,apps,phone as P
CMD=[]; apps.window_cmd=lambda l,*a:CMD.append(l); SAID=[]; store.broadcast=lambda d:SAID.append(d.get("text")) if d["type"]=="toast" else None
bad=0
def ok(n,v,x=""):
    global bad; print("ok  " if v else "FAIL",n,"" if v else x,flush=True); bad+=not v
def until(f,t=5):
    e=time.time()+t
    while time.time()<e:
        if (v:=f()): return v
        time.sleep(.05)
    return f()
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec,rsa
def cert(i,kind="ec",days=0):
    k=ec.generate_private_key(ec.SECP256R1()) if kind=="ec" else rsa.generate_private_key(65537,2048); n=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,i)]); now=dt.datetime.now(dt.timezone.utc)
    c=x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(1).not_valid_before(now-dt.timedelta(365)).not_valid_after(now+dt.timedelta(3650)).sign(k,hashes.SHA512())
    f=f"/tmp/phx-{uuid.uuid4().hex}.pem"; Path(f).write_bytes(k.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,ser.NoEncryption())+c.public_bytes(ser.Encoding.PEM)); return f,P._pub(c)
class Phone:
    def __init__(s,i=None,c=None,v=1,typ="phone",name="Ada's Pixel",lie=None):
        s.id=i or uuid.uuid4().hex; s.c=c or cert(s.id); s.v=v; s.ident={"deviceId":s.id,"deviceName":name,"protocolVersion":v,"deviceType":typ,"tcpPort":1816,"incomingCapabilities":["findmyphone.request"],"outgoingCapabilities":[]}
        s.got=[]; s.s=None
        r=socket.create_connection(("127.0.0.1",P._srv["port"]),5); r.sendall(P.packet("identity",s.ident))
        x=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); x.load_cert_chain(s.c[0])
        try:
            s.s=x.wrap_socket(r,server_side=True); s.f=s.s.makefile("rb")
            if v>=1:
                s.s.sendall(P.packet("identity",{**s.ident,**(lie or {})})); s.other=json.loads(s.f.readline())
            s.s.settimeout(None)
            threading.Thread(target=s.read,daemon=True).start()
        except (OSError,ValueError) as e: s.s=None; s.why=e
    def read(s):
        try:
            for l in s.f: p=json.loads(l); s.got.append((p["type"][7:],p["body"],p))
        except (OSError,ValueError): pass
        s.got.append(("gone",{},{}))
    def say(s,k,**b): s.s.sendall(P.packet(k,b))
    def last(s,k,t=5): return until(lambda: next((b for n,b,_ in reversed(s.got) if n==k),None),t)
    def serve(s,data,c=None):
        srv=socket.create_server(("127.0.0.1",0))
        def go():
            r,_=srv.accept(); x=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); x.load_cert_chain((c or s.c)[0])
            try:
                with x.wrap_socket(r,server_side=True) as t: t.sendall(data)
            except OSError: pass
        threading.Thread(target=go,daemon=True).start(); return srv.getsockname()[1]
threading.Thread(target=P.watcher,daemon=True).start()
st=lambda:P.state(); act=lambda a,**b:P.act(a,b)
ok("off at first",not P._srv["udp"]); act("add"); ok("adding",st()["adding"] and st()["me"]=="Doodle PC",st()["me"])
a=Phone(); ok("phone shows up",until(lambda:len(st()["found"])==1),st()); ok("our name on the line",a.other["body"]["deviceName"]=="Doodle PC" and a.other["body"]["deviceType"]=="desktop")
ok("a computer is left out",Phone(typ="desktop").s is None or not until(lambda:len(st()["found"])>1,1))
ok("liar's id refused",not until(lambda:len(st()["found"])>1,0.1) and (Phone(lie={"deviceId":"b"*32}),time.sleep(.4),len(st()["found"])==1)[2])
w=Phone(i="c"*32,c=cert("d"*32)); time.sleep(.4); ok("certificate for another id refused",len(st()["found"])==1)
a.say("notification",id="1",appName="X",title="no",text="no"); a.say("mousepad.request",dx=5,dy=5); time.sleep(.4); ok("unpaired phone can do nothing",not CMD and not st()["phones"])
now=int(time.time()); a.say("pair",pair=True,timestamp=now-7200); ok("wrong clock refused",a.last("pair")=={"pair":False} and "clocks" in st()["error"])
a.got.clear(); now=int(time.time()); a.say("pair",pair=True,timestamp=now); q=until(lambda:st()["found"][0]["ask"]); k=hashlib.sha256(max(a.c[1],P.me()["pub"])+min(a.c[1],P.me()["pub"])+str(now).encode()).hexdigest()[:8].upper(); ok("same letters",q["key"]==k)
act("answer",id=a.id,yes=True); ok("phone hears yes",a.last("pair")=={"pair":True}); ok("linked",len(st()["phones"])==1 and not st()["adding"]); ok("asks for notifications",a.last("notification.request")=={"request":True})
ok("private files",oct((P.DIR/"identity.pem").stat().st_mode)[-3:]=="600" and oct((P.DIR/"phones.json").stat().st_mode)[-3:]=="600")
a.say("battery",currentCharge=14,isCharging=False,thresholdEvent=1); ok("battery",until(lambda:(st()["phones"][0]["battery"] or {}).get("charge")==14)); ok("low battery is said",until(lambda:any("14%" in x for x in SAID)))
ms=lambda d=0:str(int((time.time()+d)*1000))
png=b"\x89PNG\r\n\x1a\n"+os.urandom(300); h=hashlib.md5(png).hexdigest()
a.s.sendall(P.packet("notification",{"id":"n1","appName":"Signal","title":"Grace","text":"<b>Lunch?</b>","time":ms(),"isClearable":True,"requestReplyId":"r-1","silent":False,"actions":["Mark read"],"payloadHash":h},payloadSize=len(png),payloadTransferInfo={"port":a.serve(png)}))
n=until(lambda:next((x for x in st()["phones"][0]["notes"] if x["icon"]),None)); ok("notification with icon",n and n["title"]=="Grace" and P.icon_file({"h":n["icon"]}),st()["phones"][0]["notes"]); ok("shown",until(lambda:"Signal: Grace" in SAID),SAID)
SAID.clear(); a.say("notification",id="n2",appName="Old",title="Old one",text="x",time=ms(-900),silent=False,isClearable=True); a.say("notification",id="n3",appName="Quiet",title="q",text="x",time=ms(),silent=True,isClearable=False); until(lambda:len(st()["phones"][0]["notes"])==3); time.sleep(.2); ok("old and silent ones are only listed",not SAID and len(st()["phones"][0]["notes"])==3,SAID)
act("reply",id=a.id,note="n1",text="Yes!"); ok("answer sent",a.last("notification.reply")=={"requestReplyId":"r-1","message":"Yes!"})
try: act("reply",id=a.id,note="n2",text="x"); ok("no answer where none is possible",False)
except ValueError: ok("no answer where none is possible",True)
act("do",id=a.id,note="n1",name="Mark read"); ok("action",a.last("notification.action")=={"key":"n1","action":"Mark read"}); act("dismiss",id=a.id,note="n2"); ok("dismissed there too",until(lambda:a.last("notification.request")=={"cancel":"n2"})); a.say("notification",id="n1",isCancel=True); ok("gone here when gone there",until(lambda:[x["id"] for x in st()["phones"][0]["notes"]]==["n3"]))
CMD.clear()
for d in [dict(dx=3.5,dy=-2),dict(dx=0,dy=10,scroll=True),dict(singleclick=True),dict(rightclick=True),dict(singlehold=True),dict(singlerelease=True),dict(dx=float(9e9),dy=0)]: a.say("mousepad.request",**d)
until(lambda:len(CMD)>=9); ok("trackpad",CMD==["nudge 3.50 -2.00","scroll -0 -15","button 272 1","button 272 0","button 273 1","button 273 0","button 272 1","button 272 0","nudge 2000.00 0.00"],CMD)
ok("keys",P.type_args({"key":"-x ü"})==["--","-x ü"] and P.type_args({"key":"c","ctrl":True})==["-M","ctrl","-k","c","-m","ctrl"] and P.type_args({"specialKey":32,"alt":True})==["-M","alt","-k","F12","-m","alt"] and P.type_args({"specialKey":20,"super":True})==["-k","Super_L"] and P.type_args({}) is None,P.type_args({"specialKey":20,"super":True}))
act("set",key="input",on=False); CMD.clear(); a.say("mousepad.request",dx=1,dy=1); time.sleep(.3); ok("trackpad off",not CMD)
SAID.clear(); a.say("telephony",event="ringing",contactName="Grace",phoneNumber="+1"); ok("call",until(lambda:any("Grace is calling" in x for x in SAID))); a.say("telephony",event="missedCall",contactName="Grace"); ok("missed call",until(lambda:any("Missed" in x for x in SAID)))
P.copied({"kind":"text","text":"to the phone"}); ok("clipboard out",a.last("clipboard")=={"content":"to the phone"}); a.say("clipboard",content="from the phone"); until(lambda:P._last_copy["text"]=="from the phone"); n=len([1 for g in a.got if g[0]=="clipboard"]); P.copied({"kind":"text","text":"from the phone"}); time.sleep(.2); ok("no echo",n==len([1 for g in a.got if g[0]=="clipboard"]))
import io as _io
a.say("clipboard",content="old on the phone",age=500); time.sleep(.3); ok("an older copy doesn't replace a newer one",P._last_copy["text"]!="old on the phone",P._last_copy)
a.got.clear(); P.copied({"kind":"text","text":"from the phone 2"}); a.say("clipboard",content="echo me"); until(lambda:P._last_copy["text"]=="echo me"); P.copied({"kind":"text","text":"echo me"}); time.sleep(.2); ok("no ping-pong",[g[1]["content"] for g in a.got if g[0]=="clipboard"]==["from the phone 2"],a.got)
pic=b"\x89PNG\r\n\x1a\n"+os.urandom(90000); pid=hashlib.sha256(pic).hexdigest()[:20]; a.s.sendall(P.packet("share.request",{"filename":"Clip 1.png","to":"clipboard","age":0},payloadSize=len(pic),payloadTransferInfo={"port":a.serve(pic)})); ok("a picture copied on the phone",until(lambda:P._last_copy["pic"]==pid) and not any("Clip 1" in f["name"] for f in st()["files"]),P._last_copy)
bad_pic=b"MZ"+pic; a.s.sendall(P.packet("share.request",{"filename":"x.png","to":"clipboard"},payloadSize=len(bad_pic),payloadTransferInfo={"port":a.serve(bad_pic)})); time.sleep(.5); ok("only real pictures",P._last_copy["pic"]==pid)
P._links[a.id].info["can"].append("clipboard.image"); a.got.clear(); P.copied({"kind":"image","id":"z"*20,"mime":"image/png","size":len(pic),"data":pic}); p=until(lambda:next((g for g in a.got if g[0]=="share.request"),None)); ok("a picture to the phone's clipboard",p and p[1]["to"]=="clipboard" and p[1]["filename"]=="Clipboard.png"); CLIPPIC=(p,pic)
act("set",key="clipboard",on=False); a.say("clipboard",content="nope"); a.got.clear(); P.copied({"kind":"text","text":"nope2"}); time.sleep(.3); ok("clipboard off, both ways",P._last_copy["text"]!="nope" and not [g for g in a.got if g[0]=="clipboard"]); act("set",key="clipboard",on=True)
act("ring",id=a.id); ok("ring",a.last("findmyphone.request")=={}); SAID.clear(); a.say("findmyphone.request"); ok("phone finds the computer",until(lambda:any("looking for" in x for x in SAID)))
def share(name,data,size=None,c=None): a.s.sendall(P.packet("share.request",{"filename":name,"lastModified":1700000000000,"numberOfFiles":1},payloadSize=len(data) if size is None else size,payloadTransferInfo={"port":a.serve(data,c)}))
D=Path("/tmp/phx/Downloads"); big=os.urandom(5_000_003); share("../../.bashrc",b"evil"); ok("a path in the name stays a name",until(lambda:(D/"bashrc").exists()) and not Path("/tmp/.bashrc").exists(),list(D.iterdir()) if D.exists() else 0)
share("IMG 1.jpg",big); ok("file in",until(lambda:(D/"IMG 1.jpg").exists()) and (D/"IMG 1.jpg").read_bytes()==big); share("IMG 1.jpg",b"two"); ok("same name twice",until(lambda:(D/"IMG 1 (2).jpg").exists())); ok("its date",int((D/"IMG 1.jpg").stat().st_mtime)==1700000000)
share("half.bin",b"12345",size=50); ok("half a file is no file",until(lambda:any(f["state"]=="error" and f["name"]=="half.bin" for f in st()["files"])) and not (D/"half.bin").exists()); share("fake.bin",b"12345",c=cert(a.id)); ok("a file from somebody else's certificate",until(lambda:any(f["state"]=="error" and f["name"]=="fake.bin" for f in st()["files"])) and not (D/"fake.bin").exists()); ok("nothing half left",not list(D.glob(".*part")),list(D.glob(".*")))
def take(port,c):
    x=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); x.check_hostname=False; x.verify_mode=ssl.CERT_NONE
    if c: x.load_cert_chain(c[0])
    with x.wrap_socket(socket.create_connection(("127.0.0.1",port),5)) as t:
        o=b""
        while (b:=t.recv(65536)): o+=b
        return o
ok("the picture arrives whole",take(CLIPPIC[0][2]["payloadTransferInfo"]["port"],a.c)==pic)
Path("/tmp/phx/send.bin").write_bytes(big); Path("/tmp/phx/b.txt").write_text("b"); a.got.clear(); t=time.time(); act("send",id=a.id,paths=["/tmp/phx/send.bin","/tmp/phx/b.txt"]); p=until(lambda:next((g for g in a.got if g[0]=="share.request"),None)); ok("says how many",a.last("share.request.update")=={"numberOfFiles":2,"totalPayloadSize":len(big)+1})
ok("file out",take(p[2]["payloadTransferInfo"]["port"],a.c)==big and p[1]["filename"]=="send.bin"); q=until(lambda:next((g for g in a.got if g[0]=="share.request" and g[1]["filename"]=="b.txt"),None)); ok("the next follows at once",q and time.time()-t<3 and take(q[2]["payloadTransferInfo"]["port"],a.c)==b"b",time.time()-t)
a.got.clear(); act("send",id=a.id,paths=["/tmp/phx/send.bin"]); p=until(lambda:next((g for g in a.got if g[0]=="share.request"),None))
try: r=take(p[2]["payloadTransferInfo"]["port"],cert(a.id))
except OSError as e: r=b""
ok("nobody else gets the file",r==b"",len(r)); time.sleep(.3)
for bad_ in ["/tmp/phx","/nope"]:
    try: act("send",id=a.id,paths=[bad_]); ok("refuses "+bad_,False)
    except ValueError: ok("refuses "+bad_,True)
a.s.sendall(b'{"type":5}\n[1]\nnot json\n'+P.packet("battery",{"currentCharge":"x"})+P.packet("battery",{"currentCharge":55})); ok("junk is skipped",until(lambda:st()["phones"][0]["battery"]["charge"]==55))
i=Phone(i=a.id,c=cert(a.id)); time.sleep(.5); ok("impostor with a new certificate",P._links[a.id].der==x509.load_pem_x509_certificate(Path(a.c[0]).read_bytes()).public_bytes(ser.Encoding.DER)); z=P._state(); z["phones"][a.id]["version"]=2; P._save(z); o=Phone(i=a.id,c=a.c); time.sleep(.4); ok("no going back to an older protocol",o.s is None); z["phones"][a.id]["version"]=1; P._save(z)
s_=Phone(); time.sleep(.4); ok("strangers are not let in when nothing is being added",len(P._links)==1)
P.copied({"kind":"text","text":"while away"}); b=Phone(i=a.id,c=a.c); ok("comes back by itself",until(lambda:P._links.get(a.id) and P._links[a.id].s.getpeername()==b.s.getsockname())); b.say("battery",currentCharge=60); ok("and works",until(lambda:st()["phones"][0]["battery"]["charge"]==60))
ok("gets what was copied meanwhile",(lambda c:c and c["content"]=="while away" and 0<=c["age"]<60)(b.last("clipboard")),b.got)
# ---- phoneplus: both sides ask each other things
import phoneplus as Q, help as H, base64, struct
DID=[]; Q.hooks.update(status=lambda:{"volume":.4,"brightness":None},power=lambda a:DID.append(a),volume=lambda v:DID.append(("vol",v)),shot=lambda:"/tmp/phx-shot.png",ai=lambda t,say:(say("4"),say("2"),"42")[2]); Path("/tmp/phx-shot.png").write_bytes(b"\x89PNG123")
REPLY={}
def replier():
    seen=set()
    while True:
        for k,bb,_ in list(b.got):
            if k=="ask" and bb["n"] not in seen and bb["what"] in REPLY:
                seen.add(bb["n"])
                v=REPLY[bb["what"]]; v=v(bb) if callable(v) else v
                try: b.say("answer",n=bb["n"],**v)
                except OSError: return
        time.sleep(.03)
threading.Thread(target=replier,daemon=True).start()
def fails(f,w=""):
    try: f(); return False
    except ValueError as e: return w in str(e)
REPLY["sms.threads"]={"ok":True,"data":[{"id":"7","name":"Mum <b>","number":"+31 6 123","text":"Hi","at":"17","unread":1,"evil":"x"},"junk",{"id":8}]}
t=Q.page_ask({"what":"threads","id":a.id})["threads"]; ok("text threads, only what's expected",len(t)==2 and "evil" not in t[0] and t[0]["at"]==17,t)
REPLY["sms.send"]={"ok":True}; ok("sends a text",Q.page_ask({"what":"text","id":a.id,"to":"+31 6 123","text":"Hello"})=={"ok":True} and b.last("ask")["text"]=="Hello")
ok("no odd numbers",fails(lambda:Q.page_ask({"what":"text","id":a.id,"to":"x;y","text":"a"}),"number"))
REPLY["sms.send"]={"ok":False,"error":"No SIM"}; ok("the phone's own words",fails(lambda:Q.page_ask({"what":"text","id":a.id,"to":"123","text":"a"}),"No SIM"))
ok("an unknown question",fails(lambda:Q.page_ask({"what":"nope","id":a.id})))
act("set",key="messages",on=False); ok("messages off",fails(lambda:Q.page_ask({"what":"threads","id":a.id}),"switched off")); act("set",key="messages",on=True)
REPLY["photos"]={"ok":True,"data":[{"id":"1","name":"a.jpg","thumb":"<script>"},{"id":"2","name":"b.jpg","thumb":base64.b64encode(b"x").decode()}]}; t=Q.page_ask({"what":"photos","id":a.id})["photos"]; ok("thumbnails are only base64",[p["thumb"] for p in t]==["","eA=="],t)
def q(what,**k):
    n=uuid.uuid4().hex[:8]; b.say("ask",n=n,what=what,**k); return until(lambda:next((bb for kk,bb,_ in b.got if kk=="answer" and bb.get("n")==n),None),6)
r=q("info"); ok("the computer says how it is",r["ok"] and r["data"]["volume"]==40 and r["data"]["name"]=="Doodle PC",r)
ok("volume",q("set",volume=500)["ok"] and ("vol",100) in DID,DID); q("do",do="lock"); ok("lock",until(lambda:"lock" in DID)); ok("only lock and sleep",not q("do",do="restart")["ok"])
ok("files are private until switched on",not q("files",path="")["ok"])
act("set",key="browse",on=True); h=store.HOME; (h/"Documents").mkdir(exist_ok=True); (h/"Documents/a.txt").write_text("hi"); (h/".secret").mkdir(exist_ok=True); (h/".secret/k").write_text("k"); (h/"Documents/out").symlink_to("/etc"); (h/"Documents/hid").symlink_to(h/".secret")
r=q("files",path="Documents"); ok("lists a folder, no ways out",[i["name"] for i in r["data"]["items"]]==["a.txt"],r)
ok("no way out",not any(q(w,path=p)["ok"] for w in ("files","get") for p in ("../..",".secret","Documents/out","Documents/hid",".secret/k","Documents/out/hosts",".config")))
b.got.clear(); q("get",path="Documents/a.txt"); ok("gets a file",until(lambda:b.last("share.request")["filename"]=="a.txt"))
c=Q.save_commands({"commands":[{"name":"Lights","run":"touch /tmp/x"}]})["commands"]; r=q("info")["data"]["commands"]; ok("commands by name, not what they run",r==[{"id":c[0]["id"],"name":"Lights"}],r); ok("runs a known one",q("run",id=c[0]["id"])["ok"]); ok("not any other",not q("run",id="rm -rf /")["ok"] and not q("run",run="ls")["ok"])
Q.save_commands({"commands":[]}); ok("commands can be deleted",Q.commands()==[])
r=q("ai",text="6*7?"); ok("AI answer",r["data"]["text"]=="42" and [bb["t"] for k,bb,_ in b.got if k=="event" and bb.get("what")=="ai"]==["4","2"],r)
lk=H.locked; H.locked=lambda:True; ok("locked: nothing but info and lock",q("info")["ok"] and q("do",do="lock")["ok"] and not any(q(w,**k)["ok"] for w,k in (("set",{"volume":1}),("shot",{}),("files",{}),("ai",{"text":"x"}),("run",{"id":"x"})))); H.locked=lk
for k in ("control","ai"): act("set",key=k,on=False)
ok("switches count",not q("do",do="lock")["ok"] and not q("ai",text="x")["ok"]); [act("set",key=k,on=True) for k in ("control","ai")]
d=b"photo"*1000; b.say("share.request") ; b.s.sendall(P.packet("share.request",{"filename":"IMG_1.jpg","to":"photos","n":"77"},payloadSize=len(d),payloadTransferInfo={"port":b.serve(d)}))
f=h/"Pictures"/"Adas Pixel"/"IMG_1.jpg"; ok("photos to their own folder",until(lambda:(list((h/"Pictures").rglob("IMG_1.jpg")) or None)) and until(lambda:any(k=="event" and bb.get("n")=="77" for k,bb,_ in b.got)),list((h/"Pictures").rglob("*")))
r=q("photos.have",photos=[{"n":1,"name":"IMG_1.jpg","size":len(d)},{"n":2,"name":"IMG_2.jpg","size":5}]); ok("only new photos",r["data"]["want"]==["2"],r)
jp=lambda n:b"\xff\xd8"+bytes([n])*200; fr=b"".join(struct.pack(">I",len(jp(n)))+jp(n) for n in range(1,4)); REPLY["screen.start"]={"ok":True}; Q.page_ask({"what":"mirror","id":a.id,"on":True}); b.s.sendall(P.packet("stream",{"what":"screen"},payloadSize=-1,payloadTransferInfo={"port":b.serve(fr+b"\x00\x00\x00\xc8")}))
time.sleep(.8); ok("a broken stream ends",until(lambda:Q._screen=={},5)); 
srv=socket.create_server(("127.0.0.1",0)); go=threading.Event()
def slow():
    rr,_=srv.accept(); xx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); xx.load_cert_chain(b.c[0])
    with xx.wrap_socket(rr,server_side=True) as tt: tt.sendall(fr); go.wait(8)
threading.Thread(target=slow,daemon=True).start(); b.s.sendall(P.packet("stream",{"what":"screen"},payloadSize=-1,payloadTransferInfo={"port":srv.getsockname()[1]}))
until(lambda:Q._screen.get(a.id) and Q._screen[a.id]["n"]==3); ok("the newest picture",Q.frame({"id":a.id,"n":0})[:2]==(jp(3),"image/jpeg")); ok("state says so",st()["phones"][0]["screen"] is True); go.set(); ok("stops by itself",until(lambda:a.id not in Q._screen))
b.say("event",what="info",volume=30,free="12",wifi="Home\x07",bad=1); ok("phone's own news",until(lambda:(st()["phones"][0]["info"] or {}).get("wifi")=="Home") and "bad" not in st()["phones"][0]["info"])
act("add"); v=st()["invite"]; ok("no cloud: the code leads straight to this computer",v is None or v["code"] is None and v["link"].startswith("https://doodleos.kvchub.com/phone/#") and "p=27160" in v["link"],v)
act("done"); ok("and it's gone with the page",st()["invite"] is None)
DID.clear(); act("set",key="walk",on=True); Q._since[a.id]=time.time()-900; T0=threading.Timer; threading.Timer=lambda t,f,a=(),**k:T0(min(t,.3),f,a,**k); b.s.shutdown(2); ok("locks when the phone leaves",until(lambda:"lock" in DID,6)); threading.Timer=T0
b=Phone(i=a.id,c=a.c); until(lambda:a.id in P._links)
act("set",key="on",on=False); ok("switched off: nothing listens",until(lambda:not P._links and not P._srv["tcp"])); 
try: socket.create_connection(("127.0.0.1",27160),1); ok("port is shut",False)
except OSError: ok("port is shut",True)
act("set",key="on",on=True); until(lambda:P._srv["tcp"]); b=Phone(i=a.id,c=a.c); until(lambda:P._links); b.got.clear(); act("forget",id=a.id); ok("removed",b.last("pair")=={"pair":False} and not st()["phones"]); ok("and shut",until(lambda:not P._srv["tcp"]))
act("add"); ok("a phone without our protocol is refused",Phone(v=0).s is None)
r=Phone(); until(lambda:st()["found"]); act("pair",id=r.id); until(lambda:r.last("pair")); r.say("pair",pair=True); ok("paired from the computer",until(lambda:st()["phones"]),st()); r.say("pair",pair=False); ok("removed on the phone",until(lambda:not st()["phones"])); 
i="e"*32; act("add"); z=Phone(i=i,c=cert(i,"rsa")); until(lambda:st()["found"]); act("pair",id=i); z.say("pair",pair=False); ok("phone says no",until(lambda:"said no" in st()["error"]))
print("ALL OK" if not bad else f"{bad} BAD",flush=True); [f.unlink() for f in Path("/tmp").glob("phx-*.pem")]; os._exit(0)
