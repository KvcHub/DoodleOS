import sys,os,shutil,json,time
from pathlib import Path
H=Path("/tmp/gmt"); shutil.rmtree(H,ignore_errors=True); os.environ.update(DOODLE_DEV="1",DOODLE_HOME=str(H)); sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services/doodled"))
import gaming as g,store,apps,focus
bad=0
def ok(n,v,x=""):
    global bad; print("ok  " if v else "FAIL",n,"" if v else x); bad+=not v
S=g._steam_dir(); (S/"steamapps").mkdir(parents=True); (S/"config").mkdir(); L=H/"disk2"; (L/"steamapps").mkdir(parents=True)
(S/"steamapps/libraryfolders.vdf").write_text('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t\t"apps"\n\t\t{\n\t\t\t"620"\t\t"1"\n\t\t}\n\t}\n}\n'%(S,L))
def man(d,i,n,f=4,p=0): (d/f"steamapps/appmanifest_{i}.acf").write_text(f'"AppState"\n{{\n\t"appid"\t\t"{i}"\n\t"name"\t\t"{n}"\n\t"StateFlags"\t\t"{f}"\n\t"LastPlayed"\t\t"{p}"\n\t"SizeOnDisk"\t\t"1000"\n}}\n')
man(S,1245620,"ELDEN RING",4,50); man(S,1172470,"Apex Legends"); man(L,620,"Portal 2",1026,99); man(S,1493710,"Proton Experimental"); man(S,1628350,"Steam Linux Runtime 3.0 (sniper)"); (S/"steamapps/appmanifest_9.acf").write_text('"AppState"\n{ broken')
l=g.library(); ok("games, newest first, no tools",[x["name"] for x in l]==["Portal 2","ELDEN RING","Apex Legends"],l); ok("badges",[x["works"] for x in l]==["unknown","yes","no"],l); ok("still downloading",not l[0]["ready"] and l[1]["ready"])
C='"InstallConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n\t\t\t\t"Path"\t\t"C:\\\\x \\"q\\""\n\t\t\t\t"Accounts"\n\t\t\t\t{\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n'; f=S/"config/config.vdf"; f.write_text(C)
ok("round trip",g.vdf_text(g.vdf(C))==C,g.vdf_text(g.vdf(C))); ok("proton on",g.proton_everywhere() and g._ci(g.vdf(f.read_text()),"InstallConfigStore","Software","Valve","Steam","CompatToolMapping","0","name")=="proton_experimental"); ok("rest untouched",g.vdf(C)["InstallConfigStore"]["Software"]["Valve"]["Steam"]["Path"]==g.vdf(f.read_text())["InstallConfigStore"]["Software"]["Valve"]["Steam"]["Path"]); b=f.read_text(); g.proton_everywhere(); ok("only once",f.read_text()==b)
ok("no Windows","no" if g.windows_entry("BootCurrent: 0001\nBoot0001* doodleos\tHD()\n") is None else 0); ok("Windows",g.windows_entry("Boot0000* debian\nBoot001A* Windows Boot Manager\tHD(1)/x")=="001A"); ok("asks by part",g.check({"q":"elden"})["games"][0]["works"]=="yes"); ok("unknown game",g.check({"q":"zzqq"})["games"]==[])
W=[]; apps.windows=lambda:W; apps.get=lambda i:{"id":i,"name":"SuperTux","categories":["Game"]} if i=="tux.desktop" else {"id":i,"name":"x","categories":["Game"] if "Steam" in i else []}
ok("nothing plays",g.playing() is None); W.append({"app":"com.valvesoftware.Steam.desktop"}); ok("Steam itself isn't a game",g.playing() is None); W.append({"app_id":"steam_app_620","title":"Portal 2"}); ok("Steam game",g.playing()["name"]=="Portal 2"); g._begin(g.playing()); ok("focus on",store.get("focus")["active"]=="gaming" and g.busy()); W[:]=[{"app":"tux.desktop"}]; ok("other game",g.playing()["name"]=="SuperTux"); g._end(); ok("focus off again",store.get("focus")["active"] is None and not g.busy())
focus.switch("work") if focus.mode("work") else None; was=store.get("focus")["active"]; g._begin({"id":"1","name":"x"}); g._end(); ok("own focus mode stays",store.get("focus")["active"]==was); print("FAILED" if bad else "ALL OK",bad)
