//! How much each app sent and received (Settings › What Apps Did). The kernel counts, with two rules that sort every packet
//! by the group (cgroup) its program runs in; this only writes the sums down, a few times a minute.
//!
//! /run/doodle-net/UID.json     {"2026-12-14": {"flatpak:us.zoom.Zoom": [sent, received], …}, …}, readable for that person only
//! /run/doodle-net/system.json  the same for what isn't anybody's: updates, the clock
//! /var/lib/doodle/net/…        copies, for after a restart. Seven days, then it's gone.
//! What's in the packets and where they go isn't looked at.
use serde_json::{json, Map, Value};
use std::collections::HashMap;
use std::os::unix::fs::{MetadataExt, PermissionsExt};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

const RULES: &str = r#"table inet doodle_count
delete table inet doodle_count
table inet doodle_count {
  set up { type cgroupsv2; size 8192; flags dynamic,timeout; timeout 2h; counter; }
  set down { type cgroupsv2; size 8192; flags dynamic,timeout; timeout 2h; counter; }
  chain o { type filter hook output priority 200; policy accept; oifname "lo" return; update @up { socket cgroupv2 level 5 } return; update @up { socket cgroupv2 level 2 }; }
  chain i { type filter hook input priority 200; policy accept; iifname "lo" return; update @down { socket cgroupv2 level 5 } return; update @down { socket cgroupv2 level 2 }; }
}
"#;
const CG: &str = "/sys/fs/cgroup";
const DAYS: usize = 7;
const RUN: &str = "/run/doodle-net";
const KEPT: &str = "/var/lib/doodle/net";
const ASKED: &str = "/run/doodle-net/forget";
static STOP: AtomicBool = AtomicBool::new(false);

extern "C" fn stop(_: libc::c_int) {
    STOP.store(true, Ordering::SeqCst);
}

fn nft(args: &[&str], input: Option<&str>) -> Option<String> {
    let mut c = Command::new("/usr/sbin/nft").args(args).stdin(if input.is_some() { Stdio::piped() } else { Stdio::null() }).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().ok()?;
    if let (Some(t), Some(mut i)) = (input, c.stdin.take()) {
        use std::io::Write;
        i.write_all(t.as_bytes()).ok()?;
    }
    let o = c.wait_with_output().ok()?;
    o.status.success().then(|| String::from_utf8_lossy(&o.stdout).into_owned())
}

/// systemd writes odd characters in names as \x2d
fn plain(s: &str) -> String {
    let (b, mut out, mut i) = (s.as_bytes(), Vec::new(), 0);
    while i < b.len() {
        if b[i] == b'\\' && b.get(i + 1) == Some(&b'x') {
            if let Some(v) = s.get(i + 2..i + 4).and_then(|h| u8::from_str_radix(h, 16).ok()) {
                out.push(v);
                i += 4;
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// "app-flatpak-us.zoom.Zoom-4711.scope" → "flatpak:us.zoom.Zoom". The same app always gets the same name.
pub fn name_of(unit: &str) -> String {
    let u = [".scope", ".service", ".slice"].iter().find_map(|e| unit.strip_suffix(e)).unwrap_or(unit);
    let u = plain(u);
    if let Some((id, _)) = u.strip_prefix("app-flatpak-").and_then(|r| r.rsplit_once('-')) {
        return format!("flatpak:{id}");
    }
    if let Some((id, _)) = u.strip_prefix("app-doodle-").and_then(|r| r.rsplit_once('-')) {
        return format!("app:{id}");
    }
    let d = u.strip_prefix("app-").unwrap_or(&u);
    if let Some((_, id)) = d.strip_prefix("dbus-:").and_then(|r| r.split_once('-')) {
        return format!("dbus:{}", id.split('@').next().unwrap_or(id));
    }
    if let Some(r) = u.strip_suffix("@autostart") {
        return format!("auto:{}", r.strip_prefix("app-").unwrap_or(r));
    }
    if unit.ends_with(".slice") {
        if let Some(r) = u.strip_prefix("app-app-") {
            return format!("auto:{r}");
        }
    }
    format!("unit:{}", u.split('@').next().unwrap_or(&u))
}

/// Whose it is ("1000", or "system") and its name, from the path below /sys/fs/cgroup.
pub fn owner(path: &str) -> (String, String) {
    let p: Vec<&str> = path.trim_start_matches('/').split('/').collect();
    let uid = p.get(1).and_then(|s| s.strip_prefix("user-")).and_then(|s| s.strip_suffix(".slice")).filter(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()));
    match uid {
        Some(u) if p[0] == "user.slice" => (u.into(), p.get(4).map_or("unit:session".into(), |x| name_of(x))),
        _ => ("system".into(), name_of(p.get(1).or(p.first()).unwrap_or(&"other"))),
    }
}

/// Which number the kernel gave to which group. Remembered, because an app may be closed when its sum is read.
fn look(seen: &mut HashMap<u64, String>) {
    let ls = |p: &Path| -> Vec<PathBuf> { std::fs::read_dir(p).map(|d| d.flatten().filter(|e| e.file_type().is_ok_and(|t| t.is_dir())).map(|e| e.path()).collect()).unwrap_or_default() };
    let mut all = ls(&Path::new(CG).join("system.slice"));
    for user in ls(&Path::new(CG).join("user.slice")) {
        for mgr in ls(&user) {
            for slice in ls(&mgr) {
                all.extend(ls(&slice));
            }
        }
        all.push(user);
    }
    for p in all {
        if let Ok(m) = std::fs::metadata(&p) {
            let s = p.strip_prefix(CG).map(|x| x.to_string_lossy().into_owned()).unwrap_or_default();
            seen.insert(m.ino(), s);
        }
    }
}

/// [(group, bytes)] of one of the two sets.
fn read(set: &str) -> Option<Vec<(String, u64)>> {
    let v: Value = serde_json::from_str(&nft(&["-j", "list", "set", "inet", "doodle_count", set], None)?).ok()?;
    let el = v["nftables"].as_array()?.iter().find_map(|x| x["set"].as_object())?.get("elem").and_then(Value::as_array).cloned().unwrap_or_default();
    Some(el.iter().filter_map(|e| Some((e["elem"]["val"].as_str().map(String::from).or_else(|| e["elem"]["val"].as_u64().map(|n| n.to_string()))?, e["elem"]["counter"]["bytes"].as_u64()?))).collect())
}

fn today() -> String {
    unsafe {
        let (t, mut tm) = (libc::time(std::ptr::null_mut()), std::mem::zeroed::<libc::tm>());
        libc::localtime_r(&t, &mut tm);
        format!("{:04}-{:02}-{:02}", tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday)
    }
}

type Sums = HashMap<String, Map<String, Value>>;

fn add(sums: &mut Sums, day: &str, who: &str, app: &str, i: usize, n: u64) {
    let days = sums.entry(who.into()).or_default();
    let apps = days.entry(day).or_insert_with(|| json!({}));
    let a = apps.as_object_mut().unwrap().entry(app).or_insert_with(|| json!([0, 0]));
    a[i] = json!(a[i].as_u64().unwrap_or(0) + n);
    while days.len() > DAYS {
        let Some(first) = days.keys().min().cloned() else { break };
        days.remove(&first);
    }
}

fn write(dir: &str, sums: &Sums) {
    for (who, v) in sums {
        let (f, t) = (format!("{dir}/{who}.json"), format!("{dir}/.{who}.new"));
        let uid = who.parse::<u32>().ok();
        let _ = std::fs::remove_file(&t);
        if std::fs::write(&t, Value::Object(v.clone()).to_string()).is_ok() {
            let _ = std::fs::set_permissions(&t, PermissionsExt::from_mode(if uid.is_some() { 0o400 } else { 0o444 }));
            if let Some(u) = uid {
                let _ = std::os::unix::fs::chown(&t, Some(u), None);
            }
            let _ = std::fs::rename(&t, &f);
        }
    }
}

/// "Forget" in Settings leaves a file in a folder everybody can write to. Whose file it is says whose sums go.
fn forget(sums: &mut Sums) {
    for f in std::fs::read_dir(ASKED).into_iter().flatten().flatten() {
        let p = f.path();
        if let Ok(m) = std::fs::symlink_metadata(&p) {
            if m.file_type().is_file() && m.nlink() == 1 {
                let who = m.uid().to_string();
                if sums.remove(&who).is_some() {
                    for d in [RUN, KEPT] {
                        let _ = std::fs::remove_file(format!("{d}/{who}.json"));
                    }
                }
            }
        }
        let _ = std::fs::remove_file(&p).or_else(|_| std::fs::remove_dir_all(&p));
    }
}

pub fn main() {
    unsafe {
        libc::umask(0o077);
        libc::signal(libc::SIGTERM, stop as *const () as libc::sighandler_t);
        libc::signal(libc::SIGINT, stop as *const () as libc::sighandler_t);
    }
    for (d, m) in [(RUN, 0o755), ("/var/lib/doodle", 0o755), (KEPT, 0o711), (ASKED, 0o1733)] {
        let _ = std::fs::create_dir_all(d);
        let _ = std::fs::set_permissions(d, PermissionsExt::from_mode(m));
    }
    let mut sums: Sums = HashMap::new();
    for f in std::fs::read_dir(KEPT).into_iter().flatten().flatten() {
        let n = f.file_name().to_string_lossy().into_owned();
        if let (Some(who), Ok(Value::Object(m))) = (n.strip_suffix(".json"), serde_json::from_slice(&std::fs::read(f.path()).unwrap_or_default())) {
            sums.insert(who.into(), m);
        }
    }
    if nft(&["-f", "-"], Some(RULES)).is_none() {
        eprintln!("this kernel can't count per app");
        return;
    }
    let (mut seen, mut was, mut kept) = (HashMap::new(), [HashMap::new(), HashMap::new()], Instant::now());
    write(RUN, &sums);
    let bell = unsafe {
        let fd = libc::inotify_init1(libc::IN_CLOEXEC | libc::IN_NONBLOCK);
        libc::inotify_add_watch(fd, c"/run/doodle-net/forget".as_ptr(), libc::IN_CREATE);
        fd
    };
    loop {
        let last = STOP.load(Ordering::SeqCst);
        forget(&mut sums);
        look(&mut seen);
        let (day, mut new) = (today(), false);
        for (i, set) in ["up", "down"].iter().enumerate() {
            let Some(now) = read(set) else {
                let _ = nft(&["-f", "-"], Some(RULES)); // somebody emptied the kernel's tables: from the start
                was = [HashMap::new(), HashMap::new()];
                break;
            };
            let mut next = HashMap::new();
            for (group, n) in now {
                // A closed app only has its number left; the kernel's counters go on from what was there
                let id = group.parse::<u64>().ok();
                let path = id.map_or(group.clone(), |i| seen.get(&i).cloned().unwrap_or_default());
                let key = id.or_else(|| seen.iter().find(|(_, p)| **p == group).map(|(i, _)| *i)).map_or(group, |i| i.to_string());
                let before = was[i].get(&key).copied().unwrap_or(0);
                let more = if n >= before { n - before } else { n };
                if more > 0 {
                    let (who, app) = if path.is_empty() { ("system".into(), "unit:brief".into()) } else { owner(&path) };
                    add(&mut sums, &day, &who, &app, i, more);
                    new = true;
                }
                next.insert(key, n);
            }
            was[i] = next;
        }
        if seen.len() > 4000 {
            seen.clear();
        }
        if new {
            write(RUN, &sums);
        }
        if last || kept.elapsed() > Duration::from_secs(600) {
            write(KEPT, &sums);
            kept = Instant::now();
        }
        if last {
            let _ = nft(&["delete", "table", "inet", "doodle_count"], None);
            return;
        }
        // 15 seconds, or until "Forget" was pressed or the computer is switched off
        unsafe {
            let mut p = libc::pollfd { fd: bell, events: libc::POLLIN, revents: 0 };
            if libc::poll(&mut p, 1, 15_000) > 0 {
                let mut b = [0u8; 4096];
                libc::read(bell, b.as_mut_ptr().cast(), b.len());
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn names() {
        for (u, n) in [("app-flatpak-us.zoom.Zoom-4711.scope", "flatpak:us.zoom.Zoom"), ("app-doodle-org.gnome.Text\\x2dEditor.desktop-1f.scope", "app:org.gnome.Text-Editor.desktop"),
            ("app-dbus\\x2d:1.2\\x2dorg.gnome.Nautilus.slice", "dbus:org.gnome.Nautilus"), ("dbus-:1.2-org.gnome.Nautilus@0.service", "dbus:org.gnome.Nautilus"),
            ("app-steam@autostart.service", "auto:steam"), ("app-app\\x2dsteam.slice", "auto:steam"), ("foot-server.service", "unit:foot-server"), ("doodled.service", "unit:doodled"), ("a\\x", "unit:a\\x"), ("é\\xé", "unit:é\\xé")] {
            assert_eq!(name_of(u), n);
        }
        assert_eq!(owner("user.slice/user-1000.slice/user@1000.service/app.slice/foot-server.service"), ("1000".into(), "unit:foot-server".into()));
        assert_eq!(owner("user.slice/user-1000.slice"), ("1000".into(), "unit:session".into()));
        assert_eq!(owner("system.slice/packagekit.service"), ("system".into(), "unit:packagekit".into()));
        assert_eq!(owner("user.slice/user-x.slice/a/b/c").0, "system");
    }
    #[test]
    fn a_week() {
        let mut s = Sums::new();
        for d in 10..20 {
            add(&mut s, &format!("2026-12-{d}"), "1000", "app:x", 0, 5);
        }
        add(&mut s, "2026-12-19", "1000", "app:x", 0, 5);
        assert_eq!(s["1000"].len(), DAYS);
        assert_eq!(s["1000"]["2026-12-19"]["app:x"], json!([10, 0]));
    }
}
