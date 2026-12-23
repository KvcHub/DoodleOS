//! doodle-open: opens any program file. Linux programs run directly, Windows programs through Wine, Mac apps
//! through Darling (experimental). Programs run in a bubblewrap sandbox that only gets what the person allowed.
//!
//!   doodle-open [--allow-net] [--allow-docs] [--allow-devices] [--allow-mic] [--allow-x11] FILE [ARGS…]
//!   doodle-open --box NAME SHORTCUT   starts a Windows program that an installer put into its private home (winapps.py)
//!   doodle-open --detect FILE      prints linux|appimage|windows|mac|flatpak|deb|unknown
//!
//! Each program gets its own private home folder, keyed by the exact file (its full path), so two different
//! "setup.exe" files never share one. What the person allowed is remembered by DoodleOS (Settings › Privacy);
//! started without any --allow flags (from a terminal, say), the program gets those same saved permissions.
//! What it has no answer for yet is asked the moment the program needs it (guard.rs).
//! Before a program starts, Doodle Antivirus checks it; a program it finds harmful doesn't start.
//! App Check: started any other way than by DoodleOS itself (which checks first and passes --allowed), a program opens only if the person chose Open Anyway for this exact file in Settings › Privacy &
//! Security; otherwise it's put on that list and the person is told where to allow it.
//! Translators aren't part of the base system: they're installed the first time they're needed.
mod guard;
mod sound;

use doodle_common::{paths, read_json, sha256_hex};
use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::fs::{MetadataExt, PermissionsExt};
use std::os::unix::net::UnixStream;
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

#[derive(Default, Clone, Copy)]
struct Allow {
    net: bool,
    docs: bool,
    devices: bool, // the camera
    mic: bool,
    x11: bool,
}

fn notify(msg: &str) {
    let shown = Command::new("notify-send").args(["-a", "DoodleOS", "Open app", msg]).status().map(|s| s.success()).unwrap_or(false);
    if !shown {
        eprintln!("{msg}");
    }
}

fn magic(f: &Path, n: usize, off: u64) -> Vec<u8> {
    let mut buf = vec![0u8; n];
    let Ok(mut file) = std::fs::File::open(f) else { return Vec::new() };
    use std::io::Seek;
    if file.seek(std::io::SeekFrom::Start(off)).is_err() {
        return Vec::new();
    }
    let got = file.read(&mut buf).unwrap_or(0);
    buf.truncate(got);
    buf
}

fn detect(f: &Path) -> &'static str {
    let name = f.to_string_lossy();
    if f.is_dir() {
        return if name.trim_end_matches('/').ends_with(".app") { "mac" } else { "unknown" };
    }
    if !f.is_file() {
        return "unknown";
    }
    if name.ends_with(".flatpakref") || name.ends_with(".flatpak") {
        return "flatpak";
    }
    if name.ends_with(".deb") {
        return "deb";
    }
    let m = magic(f, 4, 0);
    match m.as_slice() {
        [0x7f, b'E', b'L', b'F'] => {
            return if magic(f, 3, 8) == [0x41, 0x49, 0x02] { "appimage" } else { "linux" };
        }
        [0xfe, 0xed, 0xfa, 0xce] | [0xfe, 0xed, 0xfa, 0xcf] | [0xce, 0xfa, 0xed, 0xfe] | [0xcf, 0xfa, 0xed, 0xfe] => return "mac",
        [0xca, 0xfe, 0xba, 0xbe] => {
            // fat Mach-O; a Java class file shares this magic but has a large second word
            let w = magic(f, 4, 4);
            let n = if w.len() == 4 { u32::from_be_bytes([w[0], w[1], w[2], w[3]]) } else { 0 };
            return if n > 0 && n < 30 { "mac" } else { "unknown" };
        }
        _ => {}
    }
    if m.starts_with(b"#!") {
        return "linux";
    }
    if m.starts_with(b"MZ") || (m == [0xd0, 0xcf, 0x11, 0xe0] && name.to_lowercase().ends_with(".msi")) {
        return "windows";
    }
    "unknown"
}

/// DoodleOS's key for "this exact file" (doodled's perms.py): path, device, inode, size, change time in ns.
fn perm_key(abs: &Path) -> Option<String> {
    let real = std::fs::canonicalize(abs).ok()?;
    let st = std::fs::metadata(&real).ok()?;
    let ns = st.mtime() as i128 * 1_000_000_000 + st.mtime_nsec() as i128;
    let s = format!("{}:{}:{}:{}:{}", real.display(), st.dev(), st.ino(), st.size(), ns);
    Some(sha256_hex(s.as_bytes())[..24].to_string())
}

/// What the person allowed for this file before (Settings › Privacy › Programs you allowed).
fn saved_allow(abs: &Path) -> Option<Allow> {
    saved_by_key(&perm_key(abs)?)
}

fn saved_by_key(key: &str) -> Option<Allow> {
    saved_list(key, "allow")
}

/// What the person said no to: it isn't asked again.
fn denied(key: &str) -> Allow {
    saved_list(key, "deny").unwrap_or_default()
}

/// Settings › Compatibility › Ask every time: answers from before don't count.
fn ask_every_time() -> bool {
    read_json(&paths::conf().join("settings.json")).get("compat").and_then(|c| c.get("ask_every_time")).and_then(|v| v.as_bool()).unwrap_or(false)
}

fn saved_list(key: &str, which: &str) -> Option<Allow> {
    if ask_every_time() {
        return None;
    }
    let d = read_json(&paths::conf().join("permissions.json"));
    let e = d.get(key)?;
    let list = e.get(which)?.as_array()?.clone();
    let has = |k: &str| list.iter().any(|v| v.as_str() == Some(k));
    // Before 2.0 the microphone and the camera were one answer
    let old = which == "allow" && e.get("deny").is_none() && has("devices");
    Some(Allow { net: has("net"), docs: has("docs"), devices: has("devices"), mic: has("mic") || old, x11: has("x11") })
}

/// Doodle Antivirus's verdict. True = may run. If the antivirus isn't running, the program runs.
fn antivirus_ok(abs: &Path) -> bool {
    let sock = paths::runtime().join("doodle/av.sock");
    let Ok(mut s) = UnixStream::connect(&sock) else { return true };
    let _ = s.set_read_timeout(Some(Duration::from_secs(90)));
    let req = serde_json::json!({"m": "check", "path": abs.to_string_lossy()}).to_string() + "\n";
    if s.write_all(req.as_bytes()).is_err() {
        return true;
    }
    let mut line = String::new();
    if BufReader::new(&s).read_line(&mut line).is_err() {
        return true;
    }
    let v: serde_json::Value = serde_json::from_str(&line).unwrap_or_default();
    if v.get("verdict").and_then(|x| x.as_str()) == Some("threat") {
        let what = v.get("name").and_then(|x| x.as_str()).unwrap_or("a threat");
        notify(&format!("{} wasn't opened: Doodle Antivirus found {what} in it and moved it to quarantine.",
                        abs.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()));
        return false;
    }
    true
}

/// App Check's memory (shared with doodlepkg.py, which takes the same lock).
fn app_check_ok(abs: &Path, kind: &str) -> bool {
    let Some(key) = perm_key(abs).map(|k| format!("file:{k}")) else { return false };
    let conf = paths::conf();
    let _ = std::fs::create_dir_all(&conf);
    let lock = std::fs::OpenOptions::new().create(true).write(true).open(conf.join(".app-check.json.lock"));
    if let Ok(l) = &lock {
        use std::os::fd::AsRawFd;
        unsafe { libc::flock(l.as_raw_fd(), libc::LOCK_EX) };
    }
    let file = conf.join("app-check.json");
    let mut d = read_json(&file);
    if d.get("allowed").and_then(|a| a.get(&key)).is_some() {
        return true;
    }
    let name = abs.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|t| t.as_secs()).unwrap_or(0);
    if !d.is_object() {
        d = serde_json::json!({});
    }
    let obj = d.as_object_mut().unwrap();
    let blocked = obj.entry("blocked").or_insert_with(|| serde_json::json!({}));
    if !blocked.is_object() {
        *blocked = serde_json::json!({});
    }
    blocked[&key] = serde_json::json!({"name": name, "kind": kind, "path": abs.to_string_lossy(), "at": now});
    obj.entry("allowed").or_insert_with(|| serde_json::json!({}));
    let _ = doodle_common::write_json(&file, &d);
    notify(&format!("“{name}” can't be opened yet: DoodleOS can't check who made it. If you trust it, choose Open Anyway in Settings › Privacy & Security."));
    false
}

fn sandbox_home(abs: &Path) -> PathBuf {
    let name = abs.file_stem().map(|n| n.to_string_lossy().into_owned()).unwrap_or_else(|| "app".into());
    let safe: String = name.chars().map(|c| if c.is_ascii_alphanumeric() || "._-".contains(c) { c } else { '_' }).take(60).collect();
    let real = std::fs::canonicalize(abs).unwrap_or_else(|_| abs.to_path_buf());
    let tag = &sha256_hex(real.to_string_lossy().as_bytes())[..12];
    paths::data().join("sandboxes").join(format!("{safe}-{tag}"))
}

fn ensure_wine() {
    if which("wine") {
        return;
    }
    notify("Getting the Windows translator (one time only)…");
    let ok = Command::new("pkexec").args(["/usr/lib/doodle/doodle-admin", "install-wine"]).status().map(|s| s.success()).unwrap_or(false);
    if !ok || !which("wine") {
        notify("Couldn't get the Windows translator. Check the internet connection, then open the program again.");
        std::process::exit(1);
    }
}

fn which(cmd: &str) -> bool {
    std::env::var_os("PATH")
        .map(|p| std::env::split_paths(&p).any(|d| d.join(cmd).is_file()))
        .unwrap_or(false)
}

fn sandbox(abs: &Path, kind: &str, allow: Allow, setenv: &[(&str, &str)], program: &[String]) -> ! {
    let boxdir = sandbox_home(abs);
    let _ = std::fs::create_dir_all(&boxdir);
    // What --box needs later, when the installer itself is long gone
    let key = perm_key(abs).unwrap_or_default();
    let _ = doodle_common::write_json(&boxdir.join("box.json"), &serde_json::json!({"path": abs.to_string_lossy(), "key": key}));
    sandbox_in(&boxdir, abs, &key, kind, allow, setenv, program)
}

fn sandbox_in(boxdir: &Path, abs: &Path, key: &str, kind: &str, allow: Allow, setenv: &[(&str, &str)], program: &[String]) -> ! {
    if !which("bwrap") {
        notify("The sandbox (bubblewrap) is missing, so the program wasn't started.");
        std::process::exit(1);
    }
    let home = paths::home();
    // Windows programs draw without the older display system, so they never have to ask for it
    let ask = if key.is_empty() { guard::Ask::default() } else { guard::what_to_ask(allow, denied(key), kind != "windows") };
    let _ = std::fs::create_dir_all(boxdir.join("home"));
    let _ = std::fs::set_permissions(boxdir, std::fs::Permissions::from_mode(0o700));
    let s = |p: &Path| p.to_string_lossy().into_owned();
    let mut a: Vec<String> = vec![
        "--die-with-parent", "--unshare-all", "--new-session", "--clearenv",
        "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc", "/etc",
        "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/sbin", "/sbin",
        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
        "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
    ].into_iter().map(String::from).collect();
    for k in ["LANG", "LC_ALL", "TERM", "USER", "LOGNAME", "XDG_DATA_DIRS", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE"] {
        if let Ok(v) = std::env::var(k) {
            a.extend(["--setenv".into(), k.into(), v]);
        }
    }
    a.extend(["--bind".into(), s(&boxdir.join("home")), s(&home), "--setenv".into(), "HOME".into(), s(&home)]);
    if Path::new("/dev/dri").exists() {
        a.extend(["--dev-bind", "/dev/dri", "/dev/dri"].map(String::from)); // GPU, needed for games
    }
    let rt = paths::runtime();
    if let Ok(wl) = std::env::var("WAYLAND_DISPLAY") {
        let sock = if Path::new(&wl).is_absolute() { PathBuf::from(&wl) } else { rt.join(&wl) };
        if sock.exists() {
            a.extend(["--ro-bind".into(), s(&sock), s(&sock), "--setenv".into(), "XDG_RUNTIME_DIR".into(), s(&rt), "--setenv".into(), "WAYLAND_DISPLAY".into(), wl]);
        }
    }
    if (allow.x11 || ask.x11) && Path::new("/tmp/.X11-unix").is_dir() {
        // The older display system: apps on it can see each other's windows and keys, so only when allowed.
        a.extend(["--ro-bind", "/tmp/.X11-unix", "/tmp/.X11-unix"].map(String::from));
        if ask.x11 {
            a.extend(["--tmpfs", "/tmp/.X11-unix"].map(String::from)); // covered until the person says yes (guard.rs)
            // Programs that can draw either way should pick the newer one, so most never ask
            for (k, v) in [("ELECTRON_OZONE_PLATFORM_HINT", "auto"), ("SDL_VIDEODRIVER", "wayland,x11"), ("QT_QPA_PLATFORM", "wayland;xcb"), ("GDK_BACKEND", "wayland,x11")] {
                a.extend(["--setenv", k, v].map(String::from));
            }
        }
        if let Ok(disp) = std::env::var("DISPLAY") {
            a.extend(["--setenv".into(), "DISPLAY".into(), disp]);
        }
    }
    let pw = rt.join("pipewire-0");
    if pw.exists() && allow.mic && allow.devices {
        a.extend(["--ro-bind".into(), s(&pw), s(&pw)]); // the whole sound system, which is also the camera
    }
    let no = denied(key);
    let mic: sound::Mic = if allow.mic || key.is_empty() || no.mic {
        std::sync::Arc::new(move || allow.mic)
    } else {
        let (key, file, kind, answer) = (key.to_string(), abs.to_path_buf(), kind.to_string(), std::sync::Mutex::new(None));
        std::sync::Arc::new(move || *answer.lock().unwrap().get_or_insert_with(|| guard::ask_person(&key, "mic", &file, &kind)))
    };
    let door = sound::door(mic);
    if let Some(d) = &door {
        let at = s(&rt.join("pulse/native"));
        a.extend(["--ro-bind".into(), s(&d.path), at.clone(), "--setenv".into(), "PULSE_SERVER".into(), format!("unix:{at}")]);
        // Programs that only know ALSA, the oldest way: through the same door
        let alsa = Path::new("/usr/share/alsa/alsa.conf.d/99-pipewire-default.conf");
        if alsa.exists() {
            let f = boxdir.join("alsa.conf");
            let _ = std::fs::write(&f, "pcm.!default { type pulse }\nctl.!default { type pulse }\n");
            a.extend(["--ro-bind".into(), s(&f), s(alsa)]);
        }
    }
    if allow.net {
        a.extend(["--share-net", "--ro-bind-try", "/run/systemd/resolve", "/run/systemd/resolve"].map(String::from));
    } else if ask.net {
        // Names are looked up through the sandbox's own network, once there is one (guard.rs)
        let f = boxdir.join("resolv.conf");
        let _ = std::fs::write(&f, format!("nameserver {}\n", guard::DNS));
        let at = std::fs::read_link("/etc/resolv.conf").map(|l| PathBuf::from("/etc").join(l)).unwrap_or_else(|_| "/etc/resolv.conf".into());
        let at = s(&at).replace("/etc/../", "/");
        a.extend(["--ro-bind".into(), s(&f), at]);
    }
    let docs = home.join("Documents");
    if allow.docs || ask.docs {
        let _ = std::fs::create_dir_all(&docs);
        a.extend(["--bind".into(), s(&docs), s(&docs)]);
        if ask.docs {
            // The real folder is there, covered by the program's own empty one until the person says yes (guard.rs)
            let own = boxdir.join("home/Documents");
            let _ = std::fs::create_dir_all(&own);
            a.extend(["--ro-bind-try".into(), s(abs), s(abs), "--bind".into(), s(&own), s(&docs)]);
        }
    }
    // Bound after ~/Documents so a program stored inside Documents cannot overwrite its own binary.
    a.extend(["--ro-bind-try".into(), s(abs), s(abs)]);
    if allow.mic && Path::new("/dev/snd").exists() {
        a.extend(["--dev-bind", "/dev/snd", "/dev/snd"].map(String::from));
    }
    if allow.devices {
        for d in std::fs::read_dir("/dev").into_iter().flatten().flatten() {
            if d.file_name().to_string_lossy().starts_with("video") {
                a.extend(["--dev-bind".into(), s(&d.path()), s(&d.path())]);
            }
        }
    } else if ask.devices {
        for d in guard::cameras() {
            a.extend(["--ro-bind".into(), s(&d), s(&d)]); // there to be seen, but it can't be opened: no --dev-bind
        }
    }
    for (k, v) in setenv {
        a.extend(["--setenv".into(), k.to_string(), v.to_string()]);
    }
    if ask.any() || door.is_some() {
        guard::run(a, program, ask, key, abs, kind, &docs, door);
    }
    a.push("--".into());
    a.extend(program.iter().cloned());
    let err = Command::new("bwrap").args(&a).exec();
    notify(&format!("The program couldn't start: {err}"));
    std::process::exit(1);
}

/// The program inside a Mac .app bundle, named by CFBundleExecutable: a plain file name, inside Contents/MacOS.
fn mac_program(bundle: &Path) -> Option<PathBuf> {
    let plist = std::fs::read_to_string(bundle.join("Contents/Info.plist")).ok()?;
    let at = plist.find("<key>CFBundleExecutable</key>")?;
    let rest = &plist[at..];
    let start = rest.find("<string>")? + "<string>".len();
    let end = rest[start..].find("</string>")? + start;
    let exe = rest[start..end].trim();
    if exe.is_empty() || exe.contains('/') || exe.contains('\0') || exe == "." || exe == ".." {
        return None;
    }
    let dir = std::fs::canonicalize(bundle.join("Contents/MacOS")).ok()?;
    let p = std::fs::canonicalize(dir.join(exe)).ok()?;
    if p.parent() != Some(dir.as_path()) || !p.is_file() {
        return None; // a link out of the bundle
    }
    Some(p)
}

/// A Windows program that was installed inside a private home: same home, same permissions as its installer had.
fn start_in_box(name: &str, shortcut: &str) -> ! {
    let plain = !name.is_empty() && !name.starts_with('.') && name.chars().all(|c| c.is_ascii_alphanumeric() || "._-".contains(c));
    let dir = paths::data().join("sandboxes").join(name);
    let info = read_json(&dir.join("box.json"));
    let windows = shortcut.len() > 3 && shortcut.as_bytes()[0].is_ascii_alphabetic() && &shortcut[1..3] == ":\\";
    if !plain || !windows || !dir.join("home").is_dir() {
        notify("That program isn't there any more.");
        std::process::exit(1);
    }
    ensure_wine();
    let path = PathBuf::from(info.get("path").and_then(|v| v.as_str()).unwrap_or("/nonexistent"));
    let key = info.get("key").and_then(|v| v.as_str()).unwrap_or_default().to_string();
    let allow = saved_by_key(&key).unwrap_or_default();
    let prefix = paths::home().join(".wine").to_string_lossy().into_owned();
    sandbox_in(&dir, &path, &key, "windows", allow, &[("WINEPREFIX", &prefix), ("WINEDEBUG", "-all")], &["wine".into(), "start".into(), "/wait".into(), shortcut.into()])
}

fn main() {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    let mut allow = Allow::default();
    let mut asked = false;
    let mut detect_only = false;
    while let Some(a) = args.first().cloned() {
        match a.as_str() {
            "--allow-net" => allow.net = true,
            "--allow-docs" => allow.docs = true,
            "--allow-devices" => allow.devices = true,
            "--allow-mic" => allow.mic = true,
            "--allow-x11" => allow.x11 = true,
            "--allowed" => asked = true, // doodled: these flags are the person's answer, even if there are none
            "--detect" => detect_only = true,
            "--box" if args.len() >= 3 => start_in_box(&args[1], &args[2]),
            "--guard" if args.len() >= 5 => guard::inside(args[1].parse().unwrap_or(-1), &args[2], &args[4..]), // only inside the sandbox
            "--" => {
                args.remove(0);
                break;
            }
            s if s.starts_with('-') => {
                eprintln!("doodle-open: unknown option {s}");
                std::process::exit(2);
            }
            _ => break,
        }
        args.remove(0);
        if a.starts_with("--allow-") {
            asked = true;
        }
    }
    if args.is_empty() {
        eprintln!("usage: doodle-open [--allow-net] [--allow-docs] [--allow-devices] [--allow-mic] [--allow-x11] FILE [ARGS…]");
        std::process::exit(2);
    }
    let file = PathBuf::from(args.remove(0));
    let abs = std::fs::canonicalize(&file)
        .or_else(|_| std::path::absolute(&file))
        .unwrap_or_else(|_| file.clone());
    let kind = detect(&abs);
    if detect_only {
        println!("{kind}");
        return;
    }
    if !asked {
        if let Some(saved) = saved_allow(&abs) {
            allow = saved; // what the person said yes to before
        }
    }
    if matches!(kind, "linux" | "appimage" | "windows" | "mac" | "flatpak" | "deb") && !antivirus_ok(&abs) {
        std::process::exit(5);
    }
    if !asked && matches!(kind, "linux" | "appimage" | "windows" | "mac" | "flatpak" | "deb") && !app_check_ok(&abs, kind) {
        std::process::exit(6);
    }
    let abs_s = abs.to_string_lossy().into_owned();
    let program = |p: Vec<String>| -> Vec<String> { let mut v = p; v.extend(args.iter().cloned()); v };
    match kind {
        "linux" => {
            let _ = std::fs::set_permissions(&abs, std::fs::Permissions::from_mode(std::fs::metadata(&abs).map(|m| m.mode() | 0o100).unwrap_or(0o755)));
            sandbox(&abs, kind, allow, &[], &program(vec![abs_s.clone()]))
        }
        "appimage" => {
            let _ = std::fs::set_permissions(&abs, std::fs::Permissions::from_mode(std::fs::metadata(&abs).map(|m| m.mode() | 0o100).unwrap_or(0o755)));
            sandbox(&abs, kind, allow, &[("APPIMAGE_EXTRACT_AND_RUN", "1")], &program(vec![abs_s.clone()]))
        }
        "windows" => {
            ensure_wine();
            let prefix = paths::home().join(".wine").to_string_lossy().into_owned();
            sandbox(&abs, kind, allow, &[("WINEPREFIX", &prefix), ("WINEDEBUG", "-all")], &program(if abs_s.to_lowercase().ends_with(".msi") { vec!["wine".into(), "msiexec".into(), "/i".into(), abs_s.clone()] } else { vec!["wine".into(), abs_s.clone()] }))
        }
        "mac" => {
            if !which("darling") {
                notify("Mac apps need the experimental Mac translator (Darling), which isn't installed. Most Mac apps with windows don't run yet.");
                std::process::exit(3);
            }
            // Darling can't run inside bubblewrap, so Mac apps run without the sandbox: the "Open …?" window says so.
            notify("The Mac translator is experimental, and Mac apps run outside the sandbox. This may not work.");
            let target = if abs.is_dir() {
                match mac_program(&abs) {
                    Some(p) => p,
                    None => {
                        notify("This .app has no program inside it that DoodleOS can start.");
                        std::process::exit(3);
                    }
                }
            } else {
                abs.clone()
            };
            let err = Command::new("darling").arg("shell").arg(format!("/Volumes/SystemRoot{}", target.display())).args(&args).exec();
            notify(&format!("The Mac translator couldn't start: {err}"));
            std::process::exit(1);
        }
        "flatpak" => {
            let err = Command::new("flatpak").args(["install", "--user", "-y"]).arg(&abs).exec();
            notify(&format!("Couldn't install it: {err}"));
            std::process::exit(1);
        }
        "deb" => {
            let err = Command::new("pkexec").args(["apt-get", "install", "-y"]).arg(&abs).exec();
            notify(&format!("Couldn't install it: {err}"));
            std::process::exit(1);
        }
        _ => {
            notify(&format!("DoodleOS doesn't know how to open {}.", file.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()));
            std::process::exit(4);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn different_files_get_different_homes() {
        let a = sandbox_home(Path::new("/home/x/Downloads/setup.exe"));
        let b = sandbox_home(Path::new("/home/x/Desktop/setup.exe"));
        assert_ne!(a, b);
        assert!(a.file_name().unwrap().to_string_lossy().starts_with("setup-"));
    }

    #[test]
    fn mac_bundles_cannot_point_outside() {
        let d = std::env::temp_dir().join(format!("doodle-open-test-{}", std::process::id()));
        std::fs::create_dir_all(d.join("A.app/Contents/MacOS")).unwrap();
        std::fs::write(d.join("A.app/Contents/MacOS/A"), b"x").unwrap();
        let plist = |exe: &str| format!("<plist><dict><key>CFBundleExecutable</key>\n<string>{exe}</string></dict></plist>");
        std::fs::write(d.join("A.app/Contents/Info.plist"), plist("A")).unwrap();
        assert!(mac_program(&d.join("A.app")).is_some());
        for bad in ["../../../bin/sh", "/bin/sh", "..", ""] {
            std::fs::write(d.join("A.app/Contents/Info.plist"), plist(bad)).unwrap();
            assert!(mac_program(&d.join("A.app")).is_none(), "{bad}");
        }
        std::fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn detects_kinds() {
        let d = std::env::temp_dir().join(format!("doodle-open-kinds-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join("a.exe"), b"MZ\x90\x00").unwrap();
        std::fs::write(d.join("b"), b"\x7fELF\x02\x01\x01\x00").unwrap();
        std::fs::write(d.join("c.txt"), b"hello").unwrap();
        assert_eq!(detect(&d.join("a.exe")), "windows");
        assert_eq!(detect(&d.join("b")), "linux");
        assert_eq!(detect(&d.join("c.txt")), "unknown");
        std::fs::remove_dir_all(&d).unwrap();
    }
}
