# the real doodle-open with a stand-in for DoodleOS that answers the questions: does each thing wait, ask once, and get the answer?
import http.server, json, os, subprocess, sys, threading, time, hashlib, shutil, socket
from pathlib import Path
BIN = sys.argv[1]; H = Path.home() / "gt-home"; shutil.rmtree(H, ignore_errors=True); (H / "Documents").mkdir(parents=True); (H / "Documents/letter.txt").write_text("dear ada"); R = Path("/tmp/gt-run"); shutil.rmtree(R, ignore_errors=True); (R / "doodle").mkdir(parents=True)
answers, asked = {}, []
class D(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); assert self.headers["Authorization"] == "Bearer tok" and self.path == "/api/open/app-ask"
        asked.append(b); time.sleep(0.4); r = json.dumps({"allow": answers.get(b["perm"])}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(r))); self.end_headers(); self.wfile.write(r)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), D); threading.Thread(target=srv.serve_forever, daemon=True).start()
(R / "doodle/port").write_text(str(srv.server_port)); (R / "doodle/token").write_text("tok")
class Web(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"hi")
secret = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web); threading.Thread(target=secret.serve_forever, daemon=True).start()   # something private on this computer
ENV = {"PATH": os.environ["PATH"], "HOME": str(H), "XDG_RUNTIME_DIR": str(R), "LANG": "C.UTF-8"}
def run(code, *flags, name="prog", where=None, timeout=40, shell="#!/usr/bin/python3\n"):
    f = Path(where or H / "Downloads") / name; f.parent.mkdir(exist_ok=True); f.write_text(shell + code); f.chmod(0o755)
    t = time.time(); r = subprocess.run([BIN, "--allowed", *flags, str(f)], env=ENV, capture_output=True, text=True, timeout=timeout); return r.stdout.strip(), r.returncode, r.stderr.strip()[-600:], time.time() - t
bad = 0
def ok(n, v, x=""):
    global bad; print("ok  " if v else "FAIL", n, "" if v else x, flush=True); bad += not v
def case(n, a, code, want, asks, *flags, rc=0, **k):
    answers.clear(); answers.update(a); asked.clear(); r = run(code, *flags, **k)
    ok(n, r[0] == want and [x["perm"] for x in asked] == asks and r[1] == rc, (r, [x["perm"] for x in asked])); return r
GET = "import urllib.request as u\ntry: print(u.urlopen('https://deb.debian.org/debian/README',timeout=15).status)\nexcept Exception as e: print('no',type(e).__name__)\n"
r = case("a program that needs nothing isn't asked about", {}, "print(2+2)", "4", []); print("     started and ended in %.2f s" % r[3])
case("exit code comes through", {}, "import sys; print('x'); sys.exit(7)", "x", [], rc=7); ok("  7", run("import sys; sys.exit(7)")[1] == 7)
case("internet: yes, and the waiting call goes on", {"net": True}, GET, "200", ["net"])
case("internet: no", {"net": False}, GET, "no URLError", ["net"])
case("internet: asked once, also for many at the same time", {"net": True}, "import urllib.request as u,concurrent.futures as c\nprint(sum(x.status for x in c.ThreadPoolExecutor(8).map(lambda i:u.urlopen('http://deb.debian.org/debian/README',timeout=15),range(16))))", "3200", ["net"])
case("after yes, this computer's own services stay out of reach", {"net": True}, GET + f"for h in ('127.0.0.1','10.0.2.2','169.254.53.53'):\n try: u.urlopen('http://'+h+':{secret.server_port}/',timeout=3); print('REACHED',h)\n except Exception: pass\n", "200", ["net"])
case("looks connected before asking (an address and a way out)", {}, "import subprocess; print(subprocess.run(['ip','-br','-4','a'],capture_output=True,text=True).stdout.count('/'), 'default' in subprocess.run(['ip','r'],capture_output=True,text=True).stdout)", "2 True", [])
case("UDP: asked too", {"net": False}, "import socket\ns=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)\ntry: s.sendto(b'x',('1.1.1.1',53)); s.settimeout(1); s.recv(9); print('got')\nexcept Exception as e: print('no')", "no", ["net"])
case("its own localhost needs no question", {}, "import socket,threading\ns=socket.create_server(('127.0.0.1',0)); c=socket.create_connection(s.getsockname()); print('ok')", "ok", [])
D_ = str(H / "Documents"); L = f"import os\ntry: print(sorted(os.listdir({D_!r})), open({D_ + '/letter.txt'!r}).read())\nexcept Exception as e: print('no', type(e).__name__)\n"
case("Documents: yes shows the real folder at once", {"docs": True}, L, "['letter.txt'] dear ada", ["docs"])
case("Documents: no shows an empty one", {"docs": False}, L, "no FileNotFoundError", ["docs"])
case("Documents through a link and a relative path", {"docs": True}, f"import os\nos.symlink({D_!r},'/tmp/l') ; os.chdir(os.path.expanduser('~')); os.path.exists('x') or os.symlink({D_!r},'x'); print(open('x/letter.txt').read())", "dear ada", ["docs"], name="prog2")
case("a new folder in Documents lands in the real one", {"docs": True}, f"import os; os.makedirs({D_ + '/My Game/saves'!r}); open({D_ + '/My Game/saves/1'!r},'w').write('s'); print('ok')", "ok", ["docs"]); ok("  it's really there", (H / "Documents/My Game/saves/1").exists())
case("looking at names only isn't asked about", {}, f"import os; print(os.path.isdir({D_!r}))", "True", [])
case("already allowed: no question", {}, L.replace("sorted(os.listdir", "'letter.txt' in (os.listdir"), "True dear ada", [], "--allow-docs")
case("already allowed internet: no question", {}, GET, "200", [], "--allow-net")
r = case("a program inside Documents runs, and can't change itself", {"docs": True}, f"import os\nos.listdir({D_!r})\ntry: open(__file__,'w'); print('CHANGED')\nexcept OSError: print('safe')", "safe", ["docs"], where=H / "Documents", name="indocs")
print("— as an attacker inside the sandbox")
PRE = "import ctypes,os,socket,subprocess\nl=ctypes.CDLL(None,use_errno=True)\n"
case("can't take the cover off Documents", {}, PRE + f"print(l.umount2({D_.encode()!r},2), os.path.exists({D_ + '/letter.txt'!r}))", "-1 False", [])
case("can't look under it from a sandbox of its own", {}, PRE + f"r=l.unshare(0x10000000|0x20000); x=l.umount2({D_.encode()!r},2); print(x, os.path.exists({D_ + '/letter.txt'!r}))", "-1 False", [])
case("can't change the network rule", {}, PRE + "print(subprocess.run(['/usr/sbin/nft','delete','table','inet','doodle'],capture_output=True).returncode!=0, subprocess.run(['/usr/sbin/nft','flush','ruleset'],capture_output=True).returncode!=0)", "True True", [])
case("no raw packets around it", {}, PRE + "try: socket.socket(socket.AF_PACKET,socket.SOCK_RAW,3); print('RAW')\nexcept PermissionError: print('no')", "no", [])
case("a fooled bell still gives nothing (io_uring isn't heard)", {"net": False}, PRE + "import errno\ns=socket.socket(); s.setblocking(False)\nprint(s.connect_ex(('1.1.1.1',80)) in (errno.ECONNREFUSED,errno.EINPROGRESS,errno.EHOSTUNREACH,errno.EPERM)); import time; time.sleep(.3); print(s.getsockopt(socket.SOL_SOCKET,socket.SO_ERROR)!=0 or s.connect_ex(('1.1.1.1',80))!=0)", "True\nTrue", ["net"])
case("can't see or stop the supervisor", {}, PRE + "print(any('doodle-open' in open(f'/proc/{p}/cmdline').read() and 'bwrap' not in open(f'/proc/{p}/cmdline').read() for p in os.listdir('/proc') if p.isdigit() and p!=str(os.getpid())))", "False", [])
case("no DoodleOS token or door in there", {}, f"import os; print(os.path.exists({str(R / 'doodle/token')!r}))", "False", [])
(R / "doodle/port").write_text("1"); answers.clear(); asked.clear(); r = run(GET); ok("DoodleOS not answering means no", r[0] == "no URLError", r); (R / "doodle/port").write_text(str(srv.server_port))
r = run("import time\nfor i in range(20000): open('/usr/bin/env').close()\n" + "print('ok')"); print("     20000 file opens: %.2f s" % r[3]); r2 = run("for i in range(20000): open('/usr/bin/env').close()\nprint('ok')", "--allow-net", "--allow-docs"); print("     the same with nothing left to ask: %.2f s" % r2[3])
time.sleep(1.5); left = subprocess.run("pgrep -af 'pasta|sleep infinity' | grep -v pgrep", shell=True, capture_output=True, text=True).stdout.strip(); ok("nothing keeps running afterwards", not left, left)
print("ALL OK" if not bad else f"{bad} BAD")
