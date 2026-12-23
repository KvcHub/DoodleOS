import sys,os,subprocess,json,time,shutil
from pathlib import Path
R=str(Path(__file__).resolve().parents[2]/"services/doodled")
if len(sys.argv)>1:
    os.environ["DOODLE_DEV"]="1"; sys.path.insert(0,R); import store,builds,appstore,dstore; store.DEV=True; APPS=[]; MADE=[]; HIT=[]
    builds.hooks.update(apps=lambda:APPS,made=lambda:MADE,apply=lambda:HIT.append(1)); real=appstore.install
    def inst(i):
        if i=="org.bad.App": appstore._jobs[i]={"state":"error"}; return
        appstore._jobs[i]={"state":"running"}; import threading; threading.Timer(1.5,lambda:(APPS.append({"id":i,"name":i}),appstore._jobs.__setitem__(i,{"state":"done"}))).start()
    appstore.install=inst; dstore.install=lambda b: (dstore._jobs.__setitem__(b["id"],{"state":"done"}),MADE.append({"id":b["id"],"name":"x"}))
    for l in sys.stdin:
        try: r=eval(l)
        except Exception as e: r=f"{type(e).__name__}: {e}"
        print(json.dumps(r,default=str),flush=True)
    sys.exit()
class C:
    def __init__(s,n,fresh=True):
        s.h=f"/tmp/bld-{n}"; s.n=n
        if fresh: shutil.rmtree(s.h,ignore_errors=True); os.mkdir(s.h)
        s.p=subprocess.Popen([sys.executable,__file__,n],env={**os.environ,"DOODLE_HOME":s.h,"DOODLE_DEV":"1","DOODLE_NAME":n,"DOODLE_SYNC_PORT":"17177"},stdin=-1,stdout=-1,text=True)
    def __call__(s,x): s.p.stdin.write(x+"\n"); s.p.stdin.flush(); return json.loads(s.p.stdout.readline())
    def f(s,p,t=None):
        p=Path(s.h)/p
        if t is None: return p.read_bytes()
        p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(t)
    def wait(s,*w,n=400):
        for _ in range(n):
            j=s("builds._join")
            if j["state"] in (w or ("done","error","idle")): return j
            time.sleep(.1)
        return j
bad=0
def ok(n,v,x=""):
    global bad; print("ok  " if v else "FAIL",n,"" if v else x); bad+=not v
a,b=C("laptop"),C("tower"); big=os.urandom(7_300_001)
a.f("Documents/letter.txt",b"hello"); a.f("Documents/Ä odd [name]*?.txt",b"odd"); a.f("Pictures/cat.jpg",big); a.f("Videos/empty.mp4",b""); a.f("Documents/both.txt",b"older one"); os.utime(a.h+"/Documents/both.txt",(1e9,1e9)); a.f(".var/app/org.x/data/save",b"lvl 9"); a.f(".var/app/org.x/cache/junk",b"x"); a.f(".ssh/id",b"secret"); a.f("Walls/me.jpg",b"pic"); a.f("Documents/run.sh",b"#!"); os.chmod(a.h+"/Documents/run.sh",0o755); os.symlink("/etc/passwd",a.h+"/Documents/link")
b.f("Documents/both.txt",b"newer here")
a("store.update('look',{'theme':'dark','wallpaper':'/tmp/bld-laptop/Walls/me.jpg'})"); a("store.update('dock',{'size':40})"); a("APPS.extend([{'id':'org.gimp.GIMP','name':'GIMP'},{'id':'org.bad.App','name':'Bad App'}])"); a("MADE.append({'id':'org.ada.Dice','name':'Dice'})")
r=a("builds.open_()"); print(str(r)[:300]); ok("open makes a backup",r.get("open") and len(r["builds"])==1 and len(r["key"])==19,r); k=r["key"]
ok("found nearby",{"laptop"}=={c["name"] for c in b("builds.look()")["computers"]},b("builds.look()"))
ok("short key refused","16 letters" in str(b("builds.join({'address':'127.0.0.1','key':'ABCD'})")))
ok("wrong key refused","no backup with this key" in str(b("builds.join({'address':'127.0.0.1','key':'0000-1111-2222-3333'})")))
ok("nobody there","doesn't answer" in str(b("builds.join({'address':'127.0.0.9','key':'0000-1111-2222-3333'})")) or sys.platform=="linux")
r=b(f"builds.join({{'address':'127.0.0.1','key':'{k.lower().replace('-',' ')}'}})"); ok("joins",isinstance(r,dict),r); time.sleep(.6)
ok("locked while copying","still copying" in str(a(f"builds.delete({{'key':'{k}'}})")),a("builds.state()")); ok("can't close while copying","still copying" in str(a("builds.close()")))
j=b.wait(); ok("done",j["state"]=="done",j); ok("files",b.f("Documents/letter.txt")==b"hello" and b.f("Pictures/cat.jpg")==big and b.f("Videos/empty.mp4")==b"" and b.f("Documents/Ä odd [name]*?.txt")==b"odd")
ok("newer file stays",b.f("Documents/both.txt")==b"newer here" and j["kept"]==1,j); ok("app data, no junk",b.f(".var/app/org.x/data/save")==b"lvl 9" and not os.path.exists(b.h+"/.var/app/org.x/cache")); ok("nothing hidden, no links",not os.path.exists(b.h+"/.ssh") and not os.path.lexists(b.h+"/Documents/link")); ok("runnable stays runnable",os.access(b.h+"/Documents/run.sh",os.X_OK) and os.stat(b.h+"/Documents/letter.txt").st_mode&0o777==0o644)
l=b("store.settings()"); ok("settings",l["look"]["theme"]=="dark" and l["dock"]["size"]==40 and l["look"]["wallpaper"]==b.h+"/Walls/me.jpg" and b.f("Walls/me.jpg")==b"pic",l["look"]); ok("apps",{x["id"] for x in b("APPS+MADE")}=={"org.gimp.GIMP","org.ada.Dice"} and j["missing"]==["Bad App"],(b("APPS"),j))
s=a("builds.state()"); ok("says who has it",s["builds"][0]["devices"][0]["name"]=="tower" and not s["builds"][0]["copying"],s)
a("builds.make()"); a("builds.make()"); ok("three at most","three is the most" in str(a("builds.make()"))); ok("delete makes space",len(a(f"builds.delete({{'key':'{k}'}})")["builds"])==2 and len(a("builds.make()")["builds"])==3); ok("copy not affected",b.f("Documents/letter.txt")==b"hello" and b("store.get('dock')['size']")==40)
ok("deleted key is dead","no backup with this key" in str(b(f"builds.join({{'address':'127.0.0.1','key':'{k}'}})")))
# broken off in the middle, then both come back
k=a("builds.state()")["builds"][0]["key"]; a.f("Videos/film.mkv",os.urandom(400_000_000)); b(f"builds.join({{'address':'127.0.0.1','key':'{k}'}})"); time.sleep(.5); m=b("builds._join"); b.p.kill(); b.p.wait(); ok("still locked after the other one vanished","still copying" in str(a(f"builds.delete({{'key':'{k}'}})")),m)
b=C("tower",False); b("APPS.extend([{'id':'org.gimp.GIMP','name':'GIMP'},{'id':'org.ada.Dice','name':'Dice'}])"); ok("goes on after a restart","state" in str(b("builds.again()"))); j=b.wait(); ok("finished after restart",j["state"]=="done" and os.path.getsize(b.h+"/Videos/film.mkv")==400_000_000,j); ok("no leftovers",not [f for f in Path(b.h).rglob("*.doodle-part") if not f.name.startswith(".film")],[str(f) for f in Path(b.h).rglob("*.doodle-part")]); ok("leftover of the crash gone too",not list(Path(b.h).rglob("*.doodle-part")))
# the old computer is switched off while the apps come
a("APPS.append({'id':'org.slow.App','name':'Slow'})"); a("builds.delete({'key':builds.state()['builds'][-1]['key']})"); k=a("builds.open_()")["key"]; b(f"builds.join({{'address':'127.0.0.1','key':'{k}'}})")
for _ in range(100):
    time.sleep(.05)
    if "apps)" in str(b("builds._join.get('what')")): break
a.p.kill(); a.p.wait(); b.p.kill(); b.p.wait(); b=C("tower",False); b("APPS.extend([{'id':'org.gimp.GIMP','name':'GIMP'},{'id':'org.ada.Dice','name':'Dice'}])"); b("builds.again()"); j=b.wait(); ok("apps come without the old computer",j["state"]=="done" and "org.slow.App" in str(b("APPS")),j)
a=C("laptop",False); a("builds.open_({'key':'%s'})"%k); a.f("Videos/film3.mkv",b"x")
# stop
a.f("Videos/film2.mkv",os.urandom(600_000_000)); b(f"builds.join({{'address':'127.0.0.1','key':'{k}'}})"); time.sleep(.6); b("builds.stop()"); j=b.wait(); ok("stop",j["state"]=="idle",j); ok("stop frees the backup soon",a("builds.close()") is not None)
# somebody who doesn't know the key, and bytes on the wire
import socket,hashlib
a("builds._busy.clear()"); a("builds.open_({'key':'%s'})"%k); K=k.replace("-",""); s=socket.create_connection(("127.0.0.1",17177)); s.sendall(b"DOOD1"+bytes.fromhex(hashlib.sha256(b"doodle-build|"+K.encode()).hexdigest()[:32])+b"0"*16); s.recv(17); s.sendall(b"\0\0\0\x20"+b"z"*32); s.settimeout(5); ok("junk gets hung up",s.recv(9)==b""); ok("junk doesn't lock",not a("builds.state()")["builds"][0]["copying"])
a("builds._busy.clear()"); ok("closes",a("builds.close()")["open"] is False); ok("then nobody's there","doesn't answer" in str(b(f"builds.join({{'address':'127.0.0.1','key':'{k}'}})")))
a.p.kill(); b.p.kill(); [shutil.rmtree(x.h) for x in (a,b)]; print("FAILED" if bad else "ALL OK",bad)
