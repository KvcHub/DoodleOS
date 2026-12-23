//! doodle-avd: Doodle Antivirus. Runs quietly for each person (a systemd user service); it has no window, only
//! Settings › Virus Protection and a notification when it acts.
//!
//! * Watches where threats arrive (Downloads, Desktop, Documents, autostart, app launchers) and checks each new
//!   or changed file as soon as it's written. Programs are also checked before doodle-open starts them.
//! * Two engines, each its own small program so a crash in one can't take this one down:
//!     doodle-avheur (C++)  DoodleOS's own rules: disguised programs, download-and-run scripts, booby-trapped
//!                          launchers and autostart entries, Office macros, PowerShell droppers…
//!     doodle-avscan (C)    ClamAV's engine and signatures (libclamav; definitions kept fresh by freshclam).
//!   The ClamAV engine needs about a gigabyte of memory with its signatures loaded, so it starts when there is
//!   something to check and stops after a few idle minutes, like the AI.
//! * A new computer has no ClamAV signatures until it has been online once. Checks made before that say so
//!   ("clamav": false), and when the signatures arrive everything is checked again with them, by itself.
//! * A threat is moved to quarantine (~/.local/share/doodle/quarantine): encrypted with its own key so it is inert,
//!   and the original is overwritten byte by byte before it's removed. From Settings the person can open it anyway
//!   (it's put back and trusted from then on) or erase it for good (key and data overwritten, see vault.rs).
//! * $XDG_RUNTIME_DIR/doodle/av.sock (JSON lines, this person only): status, check, scan-dir, scan-home, cancel,
//!   events, quarantine, restore, erase.
use doodle_common::{paths, read_json, settings, sha256_file, sha256_hex, vault, write_json};
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet, VecDeque};
use std::ffi::CString;
use std::io::{BufRead, BufReader, Write};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::{MetadataExt, PermissionsExt};
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const HEUR_BIN: &str = "/usr/lib/doodle/doodle-avheur";
const SCAN_BIN: &str = "/usr/lib/doodle/doodle-avscan";
const MAX_REALTIME: u64 = 1 << 30; // files bigger than this aren't checked as they arrive
const MAX_FULL: u64 = 256 << 20;
/// How long the ClamAV engine (about 1 GB with its signatures) stays loaded with nothing to check: a few minutes,
/// or half an hour on computers with 16 GB of memory or more, where it costs little and saves the 4 s reload.
fn clam_idle() -> Duration {
    let mem_kb: u64 = std::fs::read_to_string("/proc/meminfo")
        .ok()
        .and_then(|m| m.lines().find(|l| l.starts_with("MemTotal:")).and_then(|l| l.split_whitespace().nth(1)?.parse().ok()))
        .unwrap_or(0);
    Duration::from_secs(if mem_kb >= 15 * 1024 * 1024 { 1800 } else { 180 })
}
const PARTIAL: &[&str] = &[".part", ".crdownload", ".download", ".tmp", ".partial", ".opdownload"];

fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn log(m: &str) {
    eprintln!("doodle-avd: {m}");
}

fn bin(env: &str, default: &str) -> PathBuf {
    std::env::var_os(env).map(PathBuf::from).unwrap_or_else(|| PathBuf::from(default))
}

// ---------------------------------------------------------------- the engines
struct Engine {
    child: Child,
    input: ChildStdin,
    output: BufReader<ChildStdout>,
    used: Instant,
}

impl Engine {
    fn start(prog: &Path) -> Result<(Engine, Value), String> {
        let mut child = Command::new(prog)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|e| format!("{}: {e}", prog.display()))?;
        let input = child.stdin.take().ok_or("no stdin")?;
        let mut output = BufReader::new(child.stdout.take().ok_or("no stdout")?);
        let mut first = String::new();
        output.read_line(&mut first).map_err(|e| e.to_string())?;
        let hello: Value = serde_json::from_str(&first).unwrap_or(json!({"error": "no answer"}));
        if hello.get("ready").and_then(Value::as_bool) != Some(true) {
            let _ = child.kill();
            let _ = child.wait();
            return Err(hello.get("error").and_then(Value::as_str).unwrap_or("didn't start").to_string());
        }
        Ok((Engine { child, input, output, used: Instant::now() }, hello))
    }

    fn ask(&mut self, path: &Path) -> Option<Value> {
        self.used = Instant::now();
        let mut rec = path.as_os_str().as_bytes().to_vec();
        rec.push(0);
        self.input.write_all(&rec).ok()?;
        self.input.flush().ok()?;
        let mut line = String::new();
        if self.output.read_line(&mut line).ok()? == 0 {
            return None;
        }
        serde_json::from_str(&line).ok()
    }

    fn stop(mut self) {
        drop(self.input); // end of input: it exits by itself
        let deadline = Instant::now() + Duration::from_secs(5);
        while Instant::now() < deadline {
            if !matches!(self.child.try_wait(), Ok(None)) {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

#[derive(Default)]
struct Engines {
    heur: Option<Engine>,
    clam: Option<Engine>,
    clam_info: Value,
    clam_error: Option<String>,
    clam_tried: Option<Instant>,
    /// Whether ClamAV had a look at the last file checked, or only DoodleOS's own rules did.
    clam_looked: bool,
}

#[derive(Clone, Debug, PartialEq)]
enum Verdict {
    Clean,
    Suspicious(String, Vec<String>),
    Threat(String, String), // name, engine
    Unreadable,
}

impl Engines {
    fn heuristics(&mut self, p: &Path) -> Option<Value> {
        if self.heur.is_none() {
            match Engine::start(&bin("DOODLE_AVHEUR", HEUR_BIN)) {
                Ok((e, _)) => self.heur = Some(e),
                Err(e) => {
                    log(&format!("heuristics engine: {e}"));
                    return None;
                }
            }
        }
        let r = self.heur.as_mut()?.ask(p);
        if r.is_none() {
            if let Some(e) = self.heur.take() {
                e.stop();
            }
        }
        r
    }

    fn clamav(&mut self, p: &Path) -> Option<Value> {
        if self.clam.is_none() {
            // Without definitions (a new computer, offline), try again every ten minutes, not for every file.
            if self.clam_error.is_some() && self.clam_tried.map(|t| t.elapsed() < Duration::from_secs(600)).unwrap_or(false) {
                return None;
            }
            self.clam_tried = Some(Instant::now());
            match Engine::start(&bin("DOODLE_AVSCAN", SCAN_BIN)) {
                Ok((e, hello)) => {
                    self.clam = Some(e);
                    self.clam_info = hello;
                    self.clam_error = None;
                }
                Err(e) => {
                    self.clam_error = Some(e);
                    return None;
                }
            }
        }
        let r = self.clam.as_mut()?.ask(p);
        if r.is_none() {
            if let Some(e) = self.clam.take() {
                e.stop();
            }
        }
        r
    }

    fn check(&mut self, p: &Path) -> Verdict {
        self.clam_looked = false;
        if std::fs::File::open(p).is_err() {
            return Verdict::Unreadable;
        }
        let mut suspicious = None;
        if let Some(h) = self.heuristics(p) {
            let reasons: Vec<String> = h.get("reasons").and_then(Value::as_array).map(|a| a.iter().filter_map(|r| r.as_str().map(String::from)).collect()).unwrap_or_default();
            match h.get("level").and_then(Value::as_str) {
                Some("high") => {
                    let name = h.get("name").and_then(Value::as_str).unwrap_or("Doodle.Heuristic.Threat").to_string();
                    return Verdict::Threat(name, "DoodleOS heuristics".into());
                }
                Some("medium") => suspicious = Some(Verdict::Suspicious(h.get("name").and_then(Value::as_str).unwrap_or("Doodle.Heuristic.Suspicious").to_string(), reasons)),
                _ => {}
            }
        }
        if let Some(c) = self.clamav(p) {
            self.clam_looked = true;
            if c.get("result").and_then(Value::as_str) == Some("virus") {
                let name = c.get("name").and_then(Value::as_str).unwrap_or("Unknown threat").to_string();
                return Verdict::Threat(name, "ClamAV".into());
            }
        }
        suspicious.unwrap_or(Verdict::Clean)
    }

    fn idle(&mut self) {
        if self.clam.as_ref().map(|e| e.used.elapsed() > clam_idle()).unwrap_or(false) {
            if let Some(e) = self.clam.take() {
                e.stop();
            }
        }
        if self.heur.as_ref().map(|e| e.used.elapsed() > Duration::from_secs(120)).unwrap_or(false) {
            if let Some(e) = self.heur.take() {
                e.stop();
            }
        }
    }
}

// ---------------------------------------------------------------- state: events, quarantine, trusted files
struct Av {
    engines: Mutex<Engines>,
    state_file: PathBuf,
    quarantine: PathBuf,
    state: Mutex<Value>,
    save_lock: Mutex<()>,
    scanning: AtomicBool,
    cancel: AtomicBool,
    done: AtomicU64,
    total: AtomicU64,
    found: AtomicU64,
    current: Mutex<String>,
    /// What the engines last said about themselves, so asking for the status never waits on a scan.
    engine_info: Mutex<Value>,
}

impl Av {
    fn save(&self, st: &Value) {
        let _g = self.save_lock.lock().unwrap();
        let _ = write_json(&self.state_file, st);
    }

    fn event(&self, kind: &str, path: &Path, name: &str, extra: Value) {
        let mut st = self.state.lock().unwrap();
        let ev = st.as_object_mut().unwrap().entry("events").or_insert(json!([]));
        if let Some(a) = ev.as_array_mut() {
            a.insert(0, json!({"at": now(), "kind": kind, "path": path.to_string_lossy(), "name": name, "extra": extra}));
            a.truncate(100);
        }
        let snapshot = st.clone();
        drop(st);
        self.save(&snapshot);
    }

    fn trusted(&self, hash: &str) -> bool {
        self.state.lock().unwrap().get("trusted").and_then(Value::as_array).map(|a| a.iter().any(|h| h.as_str() == Some(hash))).unwrap_or(false)
    }

    fn file_hash(p: &Path) -> Option<String> {
        sha256_file(p).ok()
    }

    /// Check one file and act on the verdict. Returns (verdict, quarantine id).
    fn handle(&self, p: &Path, tell: bool, quarantine: bool) -> (Verdict, Option<String>) {
        let (v, id, _) = self.handle_full(p, tell, quarantine);
        (v, id)
    }

    /// The same, and whether ClamAV looked at it too.
    fn handle_full(&self, p: &Path, tell: bool, quarantine: bool) -> (Verdict, Option<String>, bool) {
        let (v, looked) = {
            let mut e = self.engines.lock().unwrap();
            let v = e.check(p);
            (v, e.clam_looked)
        };
        if !looked && matches!(v, Verdict::Clean | Verdict::Suspicious(..)) && !definitions_ready() {
            self.set_recheck(true);
        }
        let (v, id) = self.act(p, v, tell, quarantine);
        (v, id, looked)
    }

    /// Remembers (over restarts too) that files were checked before there were any ClamAV signatures.
    fn set_recheck(&self, on: bool) {
        let mut st = self.state.lock().unwrap();
        if st.get("recheck").and_then(Value::as_bool).unwrap_or(false) == on {
            return;
        }
        st.as_object_mut().unwrap().insert("recheck".into(), json!(on));
        let snap = st.clone();
        drop(st);
        self.save(&snap);
    }

    /// The signatures have arrived: check everything again, now with them.
    fn recheck_if_due(self: &Arc<Self>) {
        let due = self.state.lock().unwrap().get("recheck").and_then(Value::as_bool).unwrap_or(false);
        if !due || !realtime_on() || self.scanning.load(Ordering::SeqCst) || !definitions_ready() {
            return;
        }
        {
            let mut e = self.engines.lock().unwrap();
            e.clam_error = None; // don't wait out the ten minutes
            e.clam_tried = None;
        }
        log("ClamAV's signatures have arrived: checking everything again");
        self.scan_home(true);
    }

    fn act(&self, p: &Path, v: Verdict, tell: bool, quarantine: bool) -> (Verdict, Option<String>) {
        match &v {
            Verdict::Threat(name, engine) => {
                if let Some(h) = Self::file_hash(p) {
                    if self.trusted(&h) {
                        return (Verdict::Clean, None); // the person chose to open this exact file anyway
                    }
                }
                if !quarantine {
                    self.event("found", p, name, json!({"engine": engine}));
                    return (v, None);
                }
                match self.isolate(p, name, engine) {
                    Ok(id) => {
                        self.event("quarantined", p, name, json!({"engine": engine, "id": id}));
                        if tell {
                            notify(1, "Threat removed",
                                   &format!("Doodle Antivirus found {name} in “{}” and moved it to quarantine. See Settings › Virus Protection.", file_name(p)));
                        }
                        (v, Some(id))
                    }
                    Err(e) => {
                        self.event("found", p, name, json!({"engine": engine, "error": e}));
                        if tell {
                            notify(2, "Threat found", &format!("“{}” contains {name}, but it couldn't be moved ({e}). Delete it.", file_name(p)));
                        }
                        (v, None)
                    }
                }
            }
            Verdict::Suspicious(name, reasons) => {
                self.event("suspicious", p, name, json!({"reasons": reasons}));
                if tell {
                    notify(1, "Be careful with this file",
                           &format!("“{}” looks suspicious: {}. Open it only if you trust where it came from.", file_name(p), reasons.first().cloned().unwrap_or_default()));
                }
                (v, None)
            }
            _ => (v, None),
        }
    }

    /// Moves a file into quarantine: sealed with its own key in a folder only this person can open, with a note of
    /// where it came from. The original is overwritten with random bytes before it's removed.
    fn isolate(&self, p: &Path, name: &str, engine: &str) -> Result<String, String> {
        let id = format!("{}-{}", now(), &sha256_hex(p.as_os_str().as_bytes())[..8]);
        let dir = self.quarantine.join(&id);
        std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
        let _ = std::fs::set_permissions(&self.quarantine, std::fs::Permissions::from_mode(0o700));
        let _ = std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o700));
        let lmeta = std::fs::symlink_metadata(p).ok();
        let is_link = lmeta.as_ref().map(|m| m.file_type().is_symlink()).unwrap_or(false);
        let real = if is_link { std::fs::canonicalize(p).ok() } else { None };
        let src = real.as_deref().unwrap_or(p);
        let mode = std::fs::metadata(src).map(|m| m.mode() & 0o777).unwrap_or(0o644);
        let (size, sum) = match vault::seal(src, &dir) {
            Ok(r) => r,
            Err(e) => {
                let _ = vault::erase(&dir);
                return Err(e.to_string());
            }
        };
        if is_link {
            let _ = std::fs::remove_file(p);
            if let Some(ref target) = real {
                let my_uid = unsafe { libc::geteuid() };
                if std::fs::symlink_metadata(target).map(|m| m.uid() == my_uid && m.file_type().is_file()).unwrap_or(false) {
                    let _ = vault::shred(target, false);
                }
            }
        } else if let Err(e) = vault::shred(p, false) {
            let _ = vault::erase(&dir);
            return Err(e.to_string());
        }
        let meta = json!({"id": id, "path": p.to_string_lossy(), "name": file_name(p), "threat": name, "engine": engine,
                          "at": now(), "size": size, "sha256": sum, "mode": mode});
        write_json(&dir.join("meta.json"), &meta).map_err(|e| e.to_string())?;
        Ok(id)
    }

    fn quarantine_list(&self) -> Vec<Value> {
        let mut out: Vec<Value> = std::fs::read_dir(&self.quarantine)
            .into_iter()
            .flatten()
            .flatten()
            .map(|e| read_json(&e.path().join("meta.json")))
            .filter(|m| m.get("id").is_some())
            .collect();
        out.sort_by_key(|m| std::cmp::Reverse(m.get("at").and_then(Value::as_u64).unwrap_or(0)));
        out
    }

    fn q_dir(&self, id: &str) -> Result<PathBuf, String> {
        if id.is_empty() || !id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-') {
            return Err("bad id".into());
        }
        let d = self.quarantine.join(id);
        if d.join("meta.json").is_file() { Ok(d) } else { Err("That file isn't in quarantine any more.".into()) }
    }

    /// "Open anyway": puts the file back where it was (or beside it), exactly as it was, and trusts it from now on.
    fn restore(&self, id: &str) -> Result<String, String> {
        let d = self.q_dir(id)?;
        let meta = read_json(&d.join("meta.json"));
        let orig = PathBuf::from(meta.get("path").and_then(Value::as_str).ok_or("no original place")?);
        let mut dest = orig.clone();
        let mut n = 2;
        while dest.symlink_metadata().is_ok() {
            let stem = orig.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
            let ext = orig.extension().map(|e| format!(".{}", e.to_string_lossy())).unwrap_or_default();
            dest = orig.with_file_name(format!("{stem} ({n}){ext}"));
            n += 1;
        }
        if let Some(parent) = dest.parent() {
            std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
        }
        let mode = meta.get("mode").and_then(Value::as_u64).unwrap_or(0o644) as u32;
        let sum = vault::unseal(&d, &dest, mode).map_err(|e| e.to_string())?;
        if meta.get("sha256").and_then(Value::as_str).map(|s| s != sum).unwrap_or(false) {
            let _ = std::fs::remove_file(&dest);
            return Err("The quarantined copy is damaged, so it wasn't put back.".into());
        }
        {
            let mut st = self.state.lock().unwrap();
            let t = st.as_object_mut().unwrap().entry("trusted").or_insert(json!([]));
            if let Some(a) = t.as_array_mut() {
                a.push(json!(sum));
            }
            let snap = st.clone();
            drop(st);
            self.save(&snap);
        }
        vault::erase(&d).map_err(|e| e.to_string())?;
        self.event("restored", &dest, meta.get("threat").and_then(Value::as_str).unwrap_or(""), json!({}));
        Ok(dest.to_string_lossy().into_owned())
    }

    /// "Erase for good": the key and the data are overwritten with random bytes and flushed before removal.
    fn erase(&self, id: &str) -> Result<(), String> {
        let d = self.q_dir(id)?;
        let meta = read_json(&d.join("meta.json"));
        vault::erase(&d).map_err(|e| e.to_string())?;
        self.event("erased", Path::new(meta.get("path").and_then(Value::as_str).unwrap_or("")), meta.get("threat").and_then(Value::as_str).unwrap_or(""), json!({}));
        Ok(())
    }

    /// Checks every file in a folder (an app being installed): returns what was found; quarantines if asked.
    fn scan_dir(&self, root: &Path, quarantine: bool) -> Value {
        let mut files = Vec::new();
        walk(root, root, &mut files, 0);
        let mut threats = Vec::new();
        let mut warnings = Vec::new();
        for f in &files {
            match self.handle(f, false, quarantine) {
                (Verdict::Threat(name, engine), id) => threats.push(json!({"path": f.to_string_lossy(), "name": name, "engine": engine, "quarantine": id})),
                (Verdict::Suspicious(name, reasons), _) => warnings.push(json!({"path": f.to_string_lossy(), "name": name, "reasons": reasons})),
                _ => {}
            }
        }
        json!({"files": files.len(), "threats": threats, "warnings": warnings})
    }

    fn status(&self) -> Value {
        let defs = definitions_date();
        let engine = match self.engines.try_lock() {
            Ok(e) => {
                let v = json!({"clamav": e.clam_info, "clamav_error": e.clam_error, "loaded": e.clam.is_some(), "busy": false});
                *self.engine_info.lock().unwrap() = v.clone();
                v
            }
            Err(_) => {
                let mut v = self.engine_info.lock().unwrap().clone();
                v["busy"] = json!(true);
                v
            }
        };
        let mut engine = engine;
        engine["definitions_at"] = json!(defs);
        let st = self.state.lock().unwrap();
        json!({
            "realtime": realtime_on(),
            "engine": engine,
            "scan": {"running": self.scanning.load(Ordering::SeqCst), "done": self.done.load(Ordering::SeqCst),
                     "total": self.total.load(Ordering::SeqCst), "found": self.found.load(Ordering::SeqCst),
                     "current": self.current.lock().unwrap().clone()},
            "last_scan": st.get("last_scan").cloned().unwrap_or(Value::Null),
            "quarantine": self.quarantine.read_dir().map(|d| d.count()).unwrap_or(0),
        })
    }

    /// `again`: not asked for, but because the signatures have just arrived.
    fn scan_home(self: &Arc<Self>, again: bool) -> bool {
        if self.scanning.swap(true, Ordering::SeqCst) {
            return false;
        }
        self.cancel.store(false, Ordering::SeqCst);
        let av = self.clone();
        std::thread::spawn(move || {
            let home = paths::home();
            let mut files = Vec::new();
            walk(&home, &home, &mut files, 0);
            av.total.store(files.len() as u64, Ordering::SeqCst);
            av.done.store(0, Ordering::SeqCst);
            av.found.store(0, Ordering::SeqCst);
            let started = now();
            for f in files {
                if av.cancel.load(Ordering::SeqCst) {
                    break;
                }
                *av.current.lock().unwrap() = file_name(&f);
                if let (Verdict::Threat(..), _) = av.handle(&f, false, true) {
                    av.found.fetch_add(1, Ordering::SeqCst);
                }
                av.done.fetch_add(1, Ordering::SeqCst);
            }
            let found = av.found.load(Ordering::SeqCst);
            let finished = !av.cancel.load(Ordering::SeqCst);
            {
                let mut st = av.state.lock().unwrap();
                st.as_object_mut().unwrap().insert("last_scan".into(), json!({"at": now(), "started": started, "files": av.done.load(Ordering::SeqCst), "found": found, "finished": finished}));
                let snap = st.clone();
                drop(st);
                av.save(&snap);
            }
            av.current.lock().unwrap().clear();
            if definitions_ready() {
                av.set_recheck(false); // done, or the person stopped it: don't start it again by itself
            }
            av.scanning.store(false, Ordering::SeqCst);
            if finished && again {
                let what = "The virus list has arrived, so Doodle Antivirus checked your files again.";
                if found > 0 {
                    notify(1, "Threats removed", &format!("{what} It moved {found} threat{} to quarantine. See Settings › Virus Protection.", if found == 1 { "" } else { "s" }));
                } else {
                    notify(0, "Virus protection is up to date", &format!("{what} No threats found."));
                }
            } else if finished {
                if found > 0 {
                    notify(1, "Scan finished", &format!("Doodle Antivirus moved {found} threat{} to quarantine.", if found == 1 { "" } else { "s" }));
                } else {
                    notify(0, "Scan finished", "No threats found.");
                }
            }
        });
        true
    }
}

fn file_name(p: &Path) -> String {
    p.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()
}

/// Alert { 0: all is well, 1: something was handled (stays a little longer), 2: needs the person (stays until closed) }
fn notify(level: u8, title: &str, body: &str) {
    let (icon, urgency, ms) = match level {
        2 => ("security-low", "critical", "0"),
        1 => ("security-medium", "normal", "15000"),
        _ => ("security-high", "normal", "6000"),
    };
    let _ = Command::new("notify-send")
        .args(["-a", "Doodle Antivirus", "-i", icon, "-u", urgency, "-t", ms, title, body])
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map(|mut c| std::thread::spawn(move || c.wait()));
}

fn realtime_on() -> bool {
    settings("antivirus").get("realtime").and_then(Value::as_bool).unwrap_or(true)
}

fn definitions_dir() -> PathBuf {
    std::env::var_os("DOODLE_AV_DB").map(PathBuf::from).unwrap_or_else(|| "/var/lib/clamav".into())
}

/// Both of ClamAV's big signature files are there (freshclam fetches them one after the other).
fn definitions_ready() -> bool {
    let dir = definitions_dir();
    ["main", "daily"].iter().all(|n| ["cvd", "cld"].iter().any(|x| dir.join(format!("{n}.{x}")).exists()))
}

fn definitions_date() -> Value {
    let dir = definitions_dir();
    ["daily.cld", "daily.cvd"]
        .iter()
        .filter_map(|n| std::fs::metadata(dir.join(n)).ok())
        .map(|m| m.mtime())
        .max()
        .map(|t| json!(t))
        .unwrap_or(Value::Null)
}

/// Every file worth checking under home, skipping caches, app runtimes, AI models and the quarantine itself.
fn walk(home: &Path, dir: &Path, out: &mut Vec<PathBuf>, depth: usize) {
    if depth > 24 || out.len() > 2_000_000 {
        return;
    }
    const SKIP: &[&str] = &[".cache", ".local/share/flatpak", ".local/share/doodle/quarantine", ".local/share/doodle/models",
                            ".local/share/Trash", ".var", ".snapshots", ".git", "node_modules", ".rustup", ".cargo/registry"];
    let Ok(rd) = std::fs::read_dir(dir) else { return };
    for e in rd.flatten() {
        let p = e.path();
        let rel = p.strip_prefix(home).unwrap_or(&p).to_string_lossy().into_owned();
        if SKIP.iter().any(|s| rel == *s || rel.ends_with(&format!("/{s}")) || rel.starts_with(&format!("{s}/"))) {
            continue;
        }
        let Ok(t) = e.file_type() else { continue };
        if t.is_symlink() {
            continue;
        }
        if t.is_dir() {
            walk(home, &p, out, depth + 1);
        } else if t.is_file() && e.metadata().map(|m| m.len() > 0 && m.len() <= MAX_FULL).unwrap_or(false) {
            out.push(p);
        }
    }
}

// ---------------------------------------------------------------- watching folders (inotify)
const WATCH_MASK: u32 = libc::IN_CLOSE_WRITE | libc::IN_MOVED_TO | libc::IN_CREATE;

fn watched_roots() -> Vec<(PathBuf, bool)> {
    let h = paths::home();
    let mut v = vec![(h.join("Downloads"), true), (h.join("Desktop"), true), (h.join("Documents"), false),
                     (h.join(".config/autostart"), false), (h.join(".local/share/applications"), false), (h.join(".local/bin"), false)];
    if let Ok(extra) = std::env::var("DOODLE_AV_WATCH") {
        v.extend(extra.split(':').filter(|s| !s.is_empty()).map(|s| (PathBuf::from(s), true)));
    }
    v
}

fn add_watch(fd: i32, dir: &Path, wds: &mut HashMap<i32, (PathBuf, bool)>, recursive: bool, depth: usize) {
    if wds.len() > 4000 || depth > 4 {
        return;
    }
    let Ok(c) = CString::new(dir.as_os_str().as_bytes()) else { return };
    let wd = unsafe { libc::inotify_add_watch(fd, c.as_ptr(), WATCH_MASK | libc::IN_ONLYDIR) };
    if wd < 0 {
        return;
    }
    wds.insert(wd, (dir.to_path_buf(), recursive));
    if recursive {
        for e in std::fs::read_dir(dir).into_iter().flatten().flatten() {
            if e.file_type().map(|t| t.is_dir()).unwrap_or(false) && !e.file_name().to_string_lossy().starts_with('.') {
                add_watch(fd, &e.path(), wds, true, depth + 1);
            }
        }
    }
}

fn watcher(tx: Sender<PathBuf>) {
    let fd = unsafe { libc::inotify_init1(libc::IN_CLOEXEC) };
    if fd < 0 {
        log("can't watch folders (inotify)");
        return;
    }
    let mut wds: HashMap<i32, (PathBuf, bool)> = HashMap::new();
    for (d, rec) in watched_roots() {
        let _ = std::fs::create_dir_all(&d);
        add_watch(fd, &d, &mut wds, rec, 0);
    }
    let mut buf = vec![0u8; 64 * 1024];
    loop {
        let n = unsafe { libc::read(fd, buf.as_mut_ptr() as *mut libc::c_void, buf.len()) };
        if n <= 0 {
            std::thread::sleep(Duration::from_millis(200));
            continue;
        }
        let mut off = 0usize;
        while off + std::mem::size_of::<libc::inotify_event>() <= n as usize {
            let ev = unsafe { std::ptr::read_unaligned(buf.as_ptr().add(off) as *const libc::inotify_event) };
            let name_start = off + std::mem::size_of::<libc::inotify_event>();
            let name_end = name_start + ev.len as usize;
            off = name_end;
            if name_end > n as usize {
                break;
            }
            let raw = &buf[name_start..name_end];
            let name = &raw[..raw.iter().position(|b| *b == 0).unwrap_or(raw.len())];
            let Some((dir, rec)) = wds.get(&ev.wd).cloned() else { continue };
            if name.is_empty() {
                continue;
            }
            let p = dir.join(std::ffi::OsStr::from_bytes(name));
            if ev.mask & libc::IN_ISDIR != 0 {
                if rec && ev.mask & (libc::IN_CREATE | libc::IN_MOVED_TO) != 0 {
                    add_watch(fd, &p, &mut wds, true, 1);
                }
                continue;
            }
            if ev.mask & (libc::IN_CLOSE_WRITE | libc::IN_MOVED_TO) != 0 {
                let _ = tx.send(p);
            }
        }
    }
}

/// Waits until a file has stopped changing for a moment, then checks it.
fn checker(av: Arc<Av>, rx: Receiver<PathBuf>) {
    let mut pending: VecDeque<(PathBuf, Instant)> = VecDeque::new();
    let mut queued: HashSet<PathBuf> = HashSet::new();
    let every = Duration::from_secs(std::env::var("DOODLE_AV_RECHECK").ok().and_then(|s| s.parse().ok()).unwrap_or(30));
    let mut looked = Instant::now();
    loop {
        if looked.elapsed() >= every {
            looked = Instant::now();
            av.recheck_if_due();
        }
        match rx.recv_timeout(Duration::from_millis(500)) {
            Ok(p) => {
                if queued.insert(p.clone()) {
                    pending.push_back((p, Instant::now()));
                } else if let Some(e) = pending.iter_mut().find(|(q, _)| *q == p) {
                    e.1 = Instant::now();
                }
            }
            Err(std::sync::mpsc::RecvTimeoutError::Timeout) => {}
            Err(_) => return,
        }
        while let Some((p, t)) = pending.front().cloned() {
            if t.elapsed() < Duration::from_secs(1) {
                break;
            }
            pending.pop_front();
            queued.remove(&p);
            let name = file_name(&p);
            if PARTIAL.iter().any(|s| name.ends_with(s)) || !realtime_on() {
                continue;
            }
            match std::fs::metadata(&p) {
                Ok(m) if m.is_file() && m.len() > 0 && m.len() <= MAX_REALTIME => {
                    av.handle(&p, true, true);
                }
                _ => {}
            }
        }
        av.engines.lock().unwrap().idle();
    }
}

// ---------------------------------------------------------------- the socket
fn reply(av: &Arc<Av>, req: &Value) -> Value {
    let m = req.get("m").and_then(Value::as_str).unwrap_or("");
    let ok_or = |r: Result<Value, String>| r.unwrap_or_else(|e| json!({"error": e}));
    match m {
        "status" => av.status(),
        "events" => av.state.lock().unwrap().get("events").cloned().unwrap_or(json!([])),
        "quarantine" => json!(av.quarantine_list()),
        "check" => {
            let Some(p) = req.get("path").and_then(Value::as_str) else { return json!({"error": "path?"}) };
            let p = PathBuf::from(p);
            if !p.is_absolute() {
                return json!({"error": "path must be absolute"});
            }
            let q = req.get("quarantine").and_then(Value::as_bool).unwrap_or(true);
            let (v, id, looked) = av.handle_full(&p, false, q);
            let mut r = match v {
                Verdict::Threat(name, engine) => json!({"verdict": "threat", "name": name, "engine": engine, "quarantine": id}),
                Verdict::Suspicious(name, reasons) => json!({"verdict": "suspicious", "name": name, "reasons": reasons}),
                Verdict::Unreadable => json!({"verdict": "unreadable"}),
                Verdict::Clean => json!({"verdict": "clean"}),
            };
            r["clamav"] = json!(looked);
            r["definitions"] = json!(definitions_ready());
            r
        }
        "scan-dir" => {
            let Some(p) = req.get("path").and_then(Value::as_str) else { return json!({"error": "path?"}) };
            let p = PathBuf::from(p);
            if !p.is_absolute() || !p.is_dir() {
                return json!({"error": "not a folder"});
            }
            av.scan_dir(&p, req.get("quarantine").and_then(Value::as_bool).unwrap_or(false))
        }
        "scan-home" => json!({"started": av.scan_home(false)}),
        "cancel" => {
            av.cancel.store(true, Ordering::SeqCst);
            json!({"ok": true})
        }
        "restore" => ok_or(av.restore(req.get("id").and_then(Value::as_str).unwrap_or("")).map(|p| json!({"ok": true, "path": p}))),
        "erase" | "delete" => ok_or(av.erase(req.get("id").and_then(Value::as_str).unwrap_or("")).map(|_| json!({"ok": true}))),
        _ => json!({"error": "unknown request"}),
    }
}

fn serve(av: Arc<Av>) {
    let dir = paths::runtime().join("doodle");
    let _ = std::fs::create_dir_all(&dir);
    let sock = dir.join("av.sock");
    let _ = std::fs::remove_file(&sock);
    let l = match UnixListener::bind(&sock) {
        Ok(l) => l,
        Err(e) => {
            log(&format!("can't open {}: {e}", sock.display()));
            return;
        }
    };
    let _ = std::fs::set_permissions(&sock, std::fs::Permissions::from_mode(0o600));
    for s in l.incoming().flatten() {
        let av = av.clone();
        std::thread::spawn(move || client(av, s));
    }
}

fn client(av: Arc<Av>, s: UnixStream) {
    match doodle_common::peer::Peer::of(&s) {
        Ok(p) if p.same_user() => {}
        _ => return,
    }
    let mut w = match s.try_clone() {
        Ok(w) => w,
        Err(_) => return,
    };
    for line in BufReader::new(s).lines() {
        let Ok(line) = line else { return };
        if line.len() > 65536 {
            return;
        }
        let req: Value = serde_json::from_str(&line).unwrap_or_default();
        let out = reply(&av, &req).to_string() + "\n";
        if w.write_all(out.as_bytes()).is_err() {
            return;
        }
    }
}

fn main() {
    let base = paths::data().join("antivirus");
    let _ = std::fs::create_dir_all(&base);
    let quarantine = paths::data().join("quarantine");
    let _ = std::fs::create_dir_all(&quarantine);
    let _ = std::fs::set_permissions(&quarantine, std::fs::Permissions::from_mode(0o700));
    let state_file = base.join("state.json");
    let mut state = read_json(&state_file);
    if !state.is_object() {
        state = json!({});
    }
    let av = Arc::new(Av {
        engines: Mutex::new(Engines::default()),
        state_file,
        quarantine,
        state: Mutex::new(state),
        save_lock: Mutex::new(()),
        scanning: AtomicBool::new(false),
        cancel: AtomicBool::new(false),
        done: AtomicU64::new(0),
        total: AtomicU64::new(0),
        found: AtomicU64::new(0),
        current: Mutex::new(String::new()),
        engine_info: Mutex::new(json!({})),
    });
    let (tx, rx) = channel();
    std::thread::spawn(move || watcher(tx));
    {
        let av = av.clone();
        std::thread::spawn(move || checker(av, rx));
    }
    serve(av);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn walk_skips_caches_and_quarantine() {
        let h = std::env::temp_dir().join(format!("avd-walk-{}", std::process::id()));
        for d in ["Documents", ".cache/x", ".local/share/doodle/quarantine/1", ".local/share/doodle/models/m"] {
            std::fs::create_dir_all(h.join(d)).unwrap();
        }
        for f in ["Documents/a.txt", ".cache/x/b", ".local/share/doodle/quarantine/1/file", ".local/share/doodle/models/m/x.gguf", "c.sh"] {
            std::fs::write(h.join(f), b"data").unwrap();
        }
        let mut out = Vec::new();
        walk(&h, &h, &mut out, 0);
        let mut got: Vec<String> = out.iter().map(|p| p.strip_prefix(&h).unwrap().to_string_lossy().into_owned()).collect();
        got.sort();
        assert_eq!(got, vec!["Documents/a.txt", "c.sh"]);
        std::fs::remove_dir_all(&h).unwrap();
    }
}
