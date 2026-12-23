//! DoodleRunner: runs the chosen Gemma model on demand, entirely on this device.
//!
//! The model loads when a request arrives and unloads after the idle time set in Settings › AI, so it uses no
//! memory while unused. Inference is llama.cpp's llama-server (Vulkan GPU when there is one, else CPU); this
//! program only manages its lifetime, queues requests and streams replies through.
//!
//! Two doors, same OpenAI-style API (POST /v1/chat/completions with streaming, /v1/completions,
//! /v1/embeddings, GET /v1/models, GET /status):
//!   * 127.0.0.1:(doodled port + 1) for DoodleOS itself. Every request needs the session token.
//!   * $XDG_RUNTIME_DIR/doodle-ai/socket for apps (HTTP over a Unix socket). No token: the app is recognised
//!     from the other end of the socket (Flatpak id, DoodleOS SDK app id, or program), and the person is asked
//!     once per app (doodled shows the prompt). Flatpak apps reach it with --filesystem=xdg-run/doodle-ai.
//!
//! /v1/embeddings goes to a second, much smaller model (file search by meaning, services/doodled/filesearch.py), which
//! runs on the processor, listens on doodled port + 4 and goes away a minute after the last request.
//!
//! llama-server listens on doodled port + 2 with the session token, for this program only. It parses model
//! files and pictures, so it runs in a Landlock sandbox: it can read the system and the models, use the GPU,
//! and listen on its port; it can't read the person's files or connect anywhere.
use doodle_common::{http, landlock, paths, peer, settings, vault};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::os::unix::fs::PermissionsExt;
use std::os::unix::net::{UnixListener, UnixStream};
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicU64, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const MAX_BODY: usize = 64 << 20;

struct Model {
    child: Option<Child>,
    loaded: Option<(PathBuf, Option<PathBuf>)>,
}

struct Runner {
    embedder: Option<Arc<Runner>>, // the chat runner has one; the embedder itself doesn't
    token: String,
    backend_token: String,
    doodled: u16,
    backend: u16,
    run: PathBuf,
    model: Mutex<Model>,
    slot: Mutex<()>, // one generation at a time; others wait their turn
    active: AtomicUsize,
    last: AtomicU64,
}

fn new_backend_token() -> String {
    let mut b = [0u8; 32];
    if vault::random(&mut b).is_err() {
        log("failed to draw random bytes for backend key");
        std::process::exit(1);
    }
    b.iter().map(|x| format!("{x:02x}")).collect()
}

fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn log(msg: &str) {
    eprintln!("doodlerunner: {msg}");
}

fn wait_for_doodled(run: &Path) -> (u16, String) {
    for _ in 0..300 {
        let port = std::fs::read_to_string(run.join("port")).ok().and_then(|s| s.trim().parse().ok());
        let token = std::fs::read_to_string(run.join("token")).ok().map(|s| s.trim().to_string());
        if let (Some(p), Some(t)) = (port, token) {
            if !t.is_empty() {
                return (p, t);
            }
        }
        std::thread::sleep(Duration::from_millis(200));
    }
    log("doodled isn't running");
    std::process::exit(1);
}

fn server_bin() -> PathBuf {
    if let Some(p) = std::env::var_os("LLAMA_SERVER") {
        return PathBuf::from(p);
    }
    let p = PathBuf::from("/usr/lib/doodle/llama/llama-server");
    if p.exists() { p } else { PathBuf::from("/usr/bin/llama-server") }
}

fn mem_gb() -> f64 {
    std::fs::read_to_string("/proc/meminfo")
        .ok()
        .and_then(|s| s.lines().find(|l| l.starts_with("MemTotal:")).and_then(|l| l.split_whitespace().nth(1)?.parse::<f64>().ok()))
        .map(|kb| kb / 1048576.0)
        .unwrap_or(8.0)
}

fn ctx_size() -> String {
    if let Ok(v) = std::env::var("DOODLE_CTX") {
        return v;
    }
    let m = mem_gb();
    (if m >= 24.0 { "16384" } else if m >= 10.0 { "8192" } else { "4096" }).to_string()
}

/// (model file, vision file) that Settings asks for, or words to show the person.
fn want() -> Result<(PathBuf, Option<PathBuf>), String> {
    let ai = settings("ai");
    if ai.get("enabled").and_then(|v| v.as_bool()) == Some(false) {
        return Err("The AI is turned off. You can turn it on in Settings → AI.".into());
    }
    let none = || "No AI model yet. Choose one in Settings → AI.".to_string();
    let id = ai.get("model").and_then(|v| v.as_str()).ok_or_else(none)?;
    if id.is_empty() || !id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '.' || c == '_') || id.starts_with('.') {
        return Err(none());
    }
    let dir = paths::data().join("models").join(id);
    let mut model = None;
    let mut vision = None;
    for e in std::fs::read_dir(&dir).map_err(|_| none())?.flatten() {
        let name = e.file_name().to_string_lossy().into_owned();
        if !name.ends_with(".gguf") || !e.path().is_file() {
            continue;
        }
        if name.starts_with("mmproj") {
            vision = Some(e.path());
        } else {
            model = Some(e.path());
        }
    }
    let model = model.ok_or_else(none)?;
    let vision = if ai.get("vision").and_then(|v| v.as_bool()).unwrap_or(true) { vision } else { None };
    Ok((model, vision))
}

/// The small model that turns text into numbers, downloaded when file search by meaning is turned on.
fn want_embedder() -> Result<(PathBuf, Option<PathBuf>), String> {
    let dir = paths::data().join("models").join("search");
    std::fs::read_dir(&dir)
        .ok()
        .and_then(|d| d.flatten().map(|e| e.path()).find(|p| p.extension().is_some_and(|x| x == "gguf") && p.is_file()))
        .map(|p| (p, None))
        .ok_or_else(|| "The model for file search isn't downloaded. Turn it on in Settings → File Search.".to_string())
}

impl Runner {
    fn scratch_dir(&self) -> PathBuf {
        self.run.join(if self.embedder.is_none() { "embed-tmp" } else { "llama-tmp" })
    }

    fn healthy(&self) -> bool {
        let Ok(mut s) = TcpStream::connect_timeout(&([127, 0, 0, 1], self.backend).into(), Duration::from_secs(1)) else {
            return false;
        };
        let _ = s.set_read_timeout(Some(Duration::from_secs(2)));
        if write!(s, "GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {}\r\nConnection: close\r\n\r\n", self.backend_token).is_err() {
            return false;
        }
        let mut r = BufReader::new(s);
        matches!(http::read_response_head(&mut r), Ok(h) if h.status == 200)
    }

    /// The sandbox for llama-server, prepared here so the child only has to apply it.
    fn sandbox(&self, model: &Path, scratch: &Path) -> Option<landlock::Ruleset> {
        let mut rs = match landlock::Ruleset::new(true) {
            Ok(r) => r,
            Err(e) => {
                log(&format!("no Landlock sandbox for the model ({e})"));
                return None;
            }
        };
        let home = paths::home();
        let cache = home.join(".cache/mesa_shader_cache");
        let _ = std::fs::create_dir_all(&cache);
        let rules: Vec<(PathBuf, u64)> = vec![
            ("/usr".into(), landlock::READ_RUN),
            ("/etc".into(), landlock::READ),
            ("/proc".into(), landlock::READ),
            ("/sys".into(), landlock::READ),
            ("/dev".into(), landlock::READ | landlock::WRITE_FILE | landlock::IOCTL_DEV),
            (model.parent().map(Path::to_path_buf).unwrap_or_default(), landlock::READ),
            (home.join(".local/share/vulkan"), landlock::READ),
            (cache, landlock::ALL),
            (scratch.to_path_buf(), landlock::ALL),
        ];
        for (p, a) in rules {
            if let Err(e) = rs.allow(&p, a) {
                log(&format!("sandbox rule for {}: {e}", p.display()));
                return None;
            }
        }
        if rs.allow_port(self.backend, landlock::NET_BIND_TCP).is_err() {
            return None;
        }
        Some(rs)
    }

    fn ensure_loaded(&self) -> Result<(), String> {
        let embed = self.embedder.is_none();
        let target = if embed { want_embedder()? } else { want()? };
        {
            let mut m = self.model.lock().unwrap();
            let running = m.child.as_mut().map(|c| matches!(c.try_wait(), Ok(None))).unwrap_or(false);
            if running && m.loaded.as_ref() == Some(&target) {
                return Ok(());
            }
            stop(&mut m);
            if TcpStream::connect_timeout(&([127, 0, 0, 1], self.backend).into(), Duration::from_millis(150)).is_ok() {
                return Err("The AI couldn’t start because its local port is busy. Try again in a moment.".into());
            }
            let scratch = self.scratch_dir();
            let _ = std::fs::create_dir_all(&scratch);
            let _ = std::fs::set_permissions(&scratch, std::fs::Permissions::from_mode(0o700));
            let mut cmd = Command::new(server_bin());
            cmd.env("TMPDIR", &scratch)
                .arg("-m").arg(&target.0)
                .args(["--host", "127.0.0.1", "--port", &self.backend.to_string(), "--api-key", &self.backend_token, "--no-webui"]);
            if embed {
                // Eight texts of up to 512 tokens at a time, on half of the processor so the desktop stays quick.
                let threads = std::thread::available_parallelism().map(|n| (n.get() / 2).clamp(1, 8)).unwrap_or(2).to_string();
                cmd.args(["--embedding", "-ngl", "0", "-c", "4096", "-b", "4096", "-ub", "4096", "--parallel", "8", "-t", &threads, "-tb", &threads]);
            } else {
                cmd.args(["-c", &ctx_size(), "-ngl", &std::env::var("DOODLE_NGL").unwrap_or_else(|_| "999".into()), "--parallel", "1", "--jinja"]);
            }
            if let Some(v) = &target.1 {
                cmd.arg("--mmproj").arg(v);
            }
            let logf = std::fs::OpenOptions::new().create(true).append(true).open(self.run.join("runner.log")).map_err(|e| e.to_string())?;
            cmd.stdout(Stdio::from(logf.try_clone().map_err(|e| e.to_string())?)).stderr(Stdio::from(logf)).stdin(Stdio::null());
            let sandbox = self.sandbox(&target.0, &scratch);
            if let Some(rs) = &sandbox {
                let fd = rs.raw_fd();
                // SAFETY: only system calls between fork and exec.
                unsafe {
                    cmd.pre_exec(move || {
                        if landlock::restrict_self(fd) != 0 {
                            return Err(std::io::Error::last_os_error());
                        }
                        Ok(())
                    });
                }
            }
            let child = cmd.spawn().map_err(|_| "The AI engine is missing. Reinstall DoodleOS's AI package.".to_string())?;
            drop(sandbox);
            m.child = Some(child);
            m.loaded = Some(target);
        }
        let deadline = Instant::now() + Duration::from_secs(180);
        while Instant::now() < deadline {
            {
                let mut m = self.model.lock().unwrap();
                if let Some(c) = m.child.as_mut() {
                    if !matches!(c.try_wait(), Ok(None)) {
                        stop(&mut m);
                        return Err("The AI model couldn’t start. It may need more memory than is free right now.".into());
                    }
                }
            }
            if self.healthy() {
                return Ok(());
            }
            std::thread::sleep(Duration::from_millis(250));
        }
        Err("The AI model took too long to load.".into())
    }

    fn idle_watch(self: Arc<Self>) {
        loop {
            std::thread::sleep(Duration::from_secs(5));
            let idle = if self.embedder.is_none() { 60 } else { settings("ai").get("idle_unload").and_then(|v| v.as_u64()).unwrap_or(120) };
            if self.active.load(Ordering::SeqCst) == 0 && now().saturating_sub(self.last.load(Ordering::SeqCst)) > idle {
                let mut m = self.model.lock().unwrap();
                if m.child.is_some() {
                    stop(&mut m);
                }
            }
        }
    }

    /// Ask doodled whether this app may use the AI (it shows the prompt the first time). Waits for the answer.
    fn may_use(&self, app: &str, name: &str) -> (bool, Option<String>) {
        let body = serde_json::json!({"app": app, "name": name}).to_string();
        let ask = || -> std::io::Result<serde_json::Value> {
            let mut s = TcpStream::connect(("127.0.0.1", self.doodled))?;
            s.set_read_timeout(Some(Duration::from_secs(130)))?;
            write!(s, "POST /api/ai/app-ask HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                   self.token, body.len())?;
            let mut r = BufReader::new(s);
            let head = http::read_response_head(&mut r)?;
            let b = http::read_body(&mut r, &head, 1 << 20)?;
            Ok(serde_json::from_slice(&b).unwrap_or_default())
        };
        match ask() {
            Ok(v) => (v.get("allow").and_then(|a| a.as_bool()).unwrap_or(false), v.get("reason").and_then(|r| r.as_str()).map(String::from)),
            Err(_) => (false, None),
        }
    }

    fn handle<S: Read + Write>(&self, stream: S, app: Option<(String, String)>, is_app_door: bool) {
        let mut r = BufReader::new(stream);
        let req = match http::read_request(&mut r, MAX_BODY) {
            Ok(Some(req)) => req,
            Ok(None) => return,
            Err(e) => {
                let _ = http::error(r.get_mut(), 400, &e.to_string());
                return;
            }
        };
        let w = r.get_mut();
        if is_app_door {
            let deny = "This app isn't allowed to use the AI. You can change that in Settings › Privacy.";
            let Some((key, name)) = app else {
                let _ = http::error(w, 403, deny);
                return;
            };
            let (ok, reason) = self.may_use(&key, &name);
            if !ok {
                let _ = http::error(w, 403, reason.as_deref().unwrap_or(deny));
                return;
            }
        } else {
            let host = req.header("Host").unwrap_or("").split(':').next().unwrap_or("");
            let token_ok = req.header("Authorization").map(|a| constant_eq(a.as_bytes(), format!("Bearer {}", self.token).as_bytes())).unwrap_or(false);
            if !token_ok || !(host == "127.0.0.1" || host == "localhost") {
                let _ = http::error(w, 403, "forbidden");
                return;
            }
        }
        match (req.method.as_str(), req.path.as_str()) {
            ("GET", "/status") => {
                let mut m = self.model.lock().unwrap();
                let loaded = m.child.as_mut().map(|c| matches!(c.try_wait(), Ok(None))).unwrap_or(false);
                let model = if loaded { m.loaded.as_ref().map(|l| l.0.display().to_string()) } else { None };
                drop(m);
                let body = serde_json::json!({"loaded": loaded, "model": model, "busy": self.active.load(Ordering::SeqCst) > 0});
                let _ = http::respond(w, 200, "application/json", body.to_string().as_bytes());
            }
            ("GET", "/v1/models") => {
                let mid = settings("ai").get("model").cloned().unwrap_or_default();
                let data = if mid.is_string() { serde_json::json!([{"id": mid, "object": "model", "owned_by": "on-device"}]) } else { serde_json::json!([]) };
                let _ = http::respond(w, 200, "application/json", serde_json::json!({"object": "list", "data": data}).to_string().as_bytes());
            }
            ("POST", p @ ("/v1/chat/completions" | "/v1/completions" | "/v1/embeddings")) => {
                // Apps ask the model the person chose; only DoodleOS's own search uses the small one.
                let who = if p == "/v1/embeddings" && !is_app_door { self.embedder.as_deref().unwrap_or(self) } else { self };
                who.active.fetch_add(1, Ordering::SeqCst);
                let res = {
                    let _turn = who.slot.lock().unwrap();
                    who.ensure_loaded().and_then(|_| who.proxy(p, &req.body, w).map_err(|e| {
                        log(&format!("proxy error: {e}"));
                        "The AI stopped unexpectedly. Try asking again.".to_string()
                    }))
                };
                if let Err(msg) = res {
                    let _ = http::error(w, 503, &msg);
                }
                who.active.fetch_sub(1, Ordering::SeqCst);
                who.last.store(now(), Ordering::SeqCst);
            }
            _ => {
                let _ = http::error(w, 404, "not found");
            }
        }
    }

    /// Passes one request to llama-server and streams the reply back as it's made.
    fn proxy<W: Write>(&self, path: &str, body: &[u8], w: &mut W) -> std::io::Result<()> {
        let mut b = TcpStream::connect(("127.0.0.1", self.backend))?;
        b.set_read_timeout(Some(Duration::from_secs(900)))?;
        write!(b, "POST {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nAuthorization: Bearer {}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
               self.backend_token, body.len())?;
        b.write_all(body)?;
        let mut r = BufReader::new(b);
        let head = http::read_response_head(&mut r)?;
        let ctype = head.header("Content-Type").unwrap_or("application/json").to_string();
        let framing = if let Some(te) = head.header("Transfer-Encoding") {
            format!("Transfer-Encoding: {te}\r\n")
        } else if let Some(n) = head.header("Content-Length") {
            format!("Content-Length: {n}\r\n")
        } else {
            String::new()
        };
        write!(w, "HTTP/1.1 {} {}\r\nContent-Type: {ctype}\r\n{framing}Cache-Control: no-cache\r\nConnection: close\r\n\r\n", head.status, http::reason(head.status))?;
        w.flush()?;
        // Tokens go out as soon as they arrive.
        loop {
            let chunk = r.fill_buf()?;
            if chunk.is_empty() {
                break;
            }
            let n = chunk.len();
            if w.write_all(chunk).is_err() {
                break; // the person closed the window mid-answer
            }
            let _ = w.flush();
            r.consume(n);
        }
        Ok(())
    }
}

fn stop(m: &mut Model) {
    if let Some(mut c) = m.child.take() {
        unsafe { libc::kill(c.id() as i32, libc::SIGTERM) };
        let deadline = Instant::now() + Duration::from_secs(10);
        while Instant::now() < deadline {
            if !matches!(c.try_wait(), Ok(None)) {
                break;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        let _ = c.kill();
        let _ = c.wait();
    }
    m.loaded = None;
}

fn constant_eq(a: &[u8], b: &[u8]) -> bool {
    a.len() == b.len() && a.iter().zip(b).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

fn serve_apps(runner: Arc<Runner>) {
    let dir = paths::runtime().join("doodle-ai");
    let _ = std::fs::create_dir_all(&dir);
    let _ = std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o700));
    let sock = dir.join("socket");
    let _ = std::fs::remove_file(&sock);
    let l = match UnixListener::bind(&sock) {
        Ok(l) => l,
        Err(e) => {
            log(&format!("can't open the app socket: {e}"));
            return;
        }
    };
    let _ = std::fs::set_permissions(&sock, std::fs::Permissions::from_mode(0o600));
    for s in l.incoming().flatten() {
        let r = runner.clone();
        std::thread::spawn(move || {
            let app = peer::Peer::of(&s).ok().filter(|p| p.same_user()).and_then(|p| peer::identify(&p));
            r.handle::<UnixStream>(s, app, true);
        });
    }
}

fn main() {
    // SIGTERM/SIGINT go to the thread below (which stops the model first), not to whichever thread they hit.
    // Programs this one starts get a clean signal mask (the standard library resets it in the child).
    unsafe {
        let mut set: libc::sigset_t = std::mem::zeroed();
        libc::sigemptyset(&mut set);
        libc::sigaddset(&mut set, libc::SIGTERM);
        libc::sigaddset(&mut set, libc::SIGINT);
        libc::pthread_sigmask(libc::SIG_BLOCK, &set, std::ptr::null_mut());
    }
    let run = paths::runtime().join("doodle");
    let (doodled, token) = wait_for_doodled(&run);
    let embedder = Arc::new(Runner {
        embedder: None,
        token: token.clone(),
        backend_token: new_backend_token(),
        doodled,
        backend: doodled + 4,
        run: run.clone(),
        model: Mutex::new(Model { child: None, loaded: None }),
        slot: Mutex::new(()),
        active: AtomicUsize::new(0),
        last: AtomicU64::new(now()),
    });
    {
        let e = embedder.clone();
        std::thread::spawn(move || e.idle_watch());
    }
    let runner = Arc::new(Runner {
        embedder: Some(embedder),
        token,
        backend_token: new_backend_token(),
        doodled,
        backend: doodled + 2,
        run,
        model: Mutex::new(Model { child: None, loaded: None }),
        slot: Mutex::new(()),
        active: AtomicUsize::new(0),
        last: AtomicU64::new(now()),
    });
    {
        let r = runner.clone();
        std::thread::spawn(move || r.idle_watch());
    }
    {
        let r = runner.clone();
        std::thread::spawn(move || serve_apps(r));
    }
    let l = match TcpListener::bind(("127.0.0.1", doodled + 1)) {
        Ok(l) => l,
        Err(e) => {
            log(&format!("can't listen on 127.0.0.1:{}: {e}", doodled + 1));
            std::process::exit(1);
        }
    };
    // The model process goes when this one does.
    {
        let r = runner.clone();
        std::thread::spawn(move || {
            let mut set: libc::sigset_t = unsafe { std::mem::zeroed() };
            unsafe {
                libc::sigemptyset(&mut set);
                libc::sigaddset(&mut set, libc::SIGTERM);
                libc::sigaddset(&mut set, libc::SIGINT);
                let mut sig = 0;
                libc::sigwait(&set, &mut sig);
            }
            stop(&mut r.model.lock().unwrap());
            if let Some(e) = &r.embedder {
                stop(&mut e.model.lock().unwrap());
            }
            std::process::exit(0);
        });
    }
    for s in l.incoming().flatten() {
        let r = runner.clone();
        std::thread::spawn(move || r.handle::<TcpStream>(s, None, false));
    }
}
