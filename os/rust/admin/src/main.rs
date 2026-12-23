//! doodle-admin: the root helper for Settings, and the only DoodleOS program that runs as root.
//! It runs through pkexec (polkit asks for an administrator's password, remembered briefly). Only these fixed,
//! validated actions exist; there is no way to run arbitrary commands through it.
//!
//!   set-locale LANG                     user-add NAME FULLNAME admin|standard   (password on stdin)
//!   user-delete NAME keep-files|delete-files                user-password NAME  (password on stdin)
//!   user-admin NAME on|off              user-fullname NAME FULLNAME
//!   count                    (doodle-count.service) how much each app sends and receives
//!   go-back TIME yes|no   versions-forget   versions-clear   versions-set on|off   (services/keeper)
//!   reset keep|erase|cancel   (Settings › Reset: at the next start, by services/keeper; "erase" keeps only the caller's account)
//!   snapshot LABEL                      rollback SNAPSHOT   (undo an update: the system goes back, your files stay)
//!   update       (installs every system update; a snapshot comes first)
//!   clean-system                        install-wine | remove-wine
//!   door sync|close|(phone|nearby|camera|screen|reach|mover)[-close]        boot-windows | family
//!   boot-first ID | boot-next ID | boot-menu SECONDS     guest on|off
//!   kiosk on | off     (what it shows on stdin)          disk-password   (old and new on stdin)
//!   disk-recovery on|off   (the disk's password on stdin; "on" prints the key)
//!   ocr-language LANG
//!   firewall on|off                     auto-updates on|off      av-update
//!   power-tune on|off   (tune for the battery by itself)        firmware refresh|update DEVICE-ID
mod count;

use std::ffi::{CStr, CString};
use std::io::{BufRead, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

// Not "input": whoever is in it can read every key typed on this computer, also by others. The desktop and games don't need it.
const GROUPS: &[&str] = &["netdev", "plugdev", "video", "audio", "render", "bluetooth", "lpadmin", "scanner"];
const SNAPS: &str = "/.snapshots";
const TOP: &str = "/run/doodle-top";
const AUTO_UPDATES: &str = "/etc/apt/apt.conf.d/20doodleos-auto-upgrades";

fn die(msg: &str) -> ! {
    for what in ["old", "new"] {
        let _ = std::fs::remove_file(key_path(what)); // a password in a file never outlives this program
    }
    eprintln!("{msg}");
    std::process::exit(1);
}

fn command(prog: &str) -> Command {
    let mut c = Command::new(prog);
    c.env_clear()
        .env("PATH", "/usr/sbin:/usr/bin:/sbin:/bin")
        .env("LC_ALL", "C.UTF-8")
        .env("DEBIAN_FRONTEND", "noninteractive");
    c
}

/// Runs a program; stops with its own message if it fails. Returns what it printed.
fn run(prog: &str, args: &[&str]) -> String {
    run_input(prog, args, None)
}

fn run_input(prog: &str, args: &[&str], input: Option<&str>) -> String {
    let mut c = command(prog);
    c.args(args).stdout(Stdio::piped()).stderr(Stdio::piped()).stdin(if input.is_some() { Stdio::piped() } else { Stdio::null() });
    let mut child = c.spawn().unwrap_or_else(|e| die(&format!("{prog}: {e}")));
    if let Some(i) = input {
        if let Some(mut s) = child.stdin.take() {
            let _ = s.write_all(i.as_bytes());
        }
    }
    let out = child.wait_with_output().unwrap_or_else(|e| die(&format!("{prog}: {e}")));
    if !out.status.success() {
        let err = String::from_utf8_lossy(if out.stderr.is_empty() { &out.stdout } else { &out.stderr }).trim().to_string();
        let tail: String = err.chars().rev().take(300).collect::<Vec<_>>().into_iter().rev().collect();
        die(&format!("{prog}: {tail}"));
    }
    String::from_utf8_lossy(&out.stdout).into_owned()
}

/// Runs a program and only says whether it worked.
fn quiet(prog: &str, args: &[&str]) -> bool {
    command(prog).args(args).stdout(Stdio::null()).stderr(Stdio::null()).stdin(Stdio::null()).status().map(|s| s.success()).unwrap_or(false)
}

// ---------------------------------------------------------------- checks
fn valid_name(n: &str) -> bool {
    let b = n.as_bytes();
    !b.is_empty() && b.len() <= 32 && (b[0].is_ascii_lowercase() || b[0] == b'_')
        && b.iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'_' || *c == b'-')
}

fn valid_locale(l: &str) -> bool {
    let Some(base) = l.strip_suffix(".UTF-8") else { return false };
    let (base, modifier) = match base.split_once('@') {
        Some((b, m)) => (b, Some(m)),
        None => (base, None),
    };
    if let Some(m) = modifier {
        if m.is_empty() || !m.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
            return false;
        }
    }
    let (lang, country) = match base.split_once('_') {
        Some((a, b)) => (a, Some(b)),
        None => (base, None),
    };
    (2..=3).contains(&lang.len()) && lang.chars().all(|c| c.is_ascii_lowercase())
        && country.map(|c| c.len() == 2 && c.chars().all(|x| x.is_ascii_uppercase())).unwrap_or(true)
}

fn valid_label(l: &str) -> bool {
    (1..=40).contains(&l.len()) && l.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
}

fn valid_snapshot(n: &str) -> bool {
    (1..=64).contains(&n.len()) && n.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
}

/// 2026-12-10_103000-label: the snapshots this program makes (and may clean up)
fn is_auto_snapshot(n: &str) -> bool {
    let b = n.as_bytes();
    b.len() > 18
        && b[..4].iter().all(u8::is_ascii_digit) && b[4] == b'-' && b[5..7].iter().all(u8::is_ascii_digit) && b[7] == b'-'
        && b[8..10].iter().all(u8::is_ascii_digit) && b[10] == b'_' && b[11..17].iter().all(u8::is_ascii_digit) && b[17] == b'-'
        && b[18..].iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'-')
}

fn full_ok(full: &str) -> &str {
    if full.is_empty() || full.chars().count() > 80 || full.contains([':', ',', '\n', '\r']) {
        die("bad full name");
    }
    full
}

struct User {
    name: String,
    uid: u32,
}

fn getpw(name: &str) -> Option<User> {
    let c = CString::new(name).ok()?;
    let p = unsafe { libc::getpwnam(c.as_ptr()) };
    if p.is_null() {
        return None;
    }
    let p = unsafe { &*p };
    Some(User { name: unsafe { CStr::from_ptr(p.pw_name) }.to_string_lossy().into_owned(), uid: p.pw_uid })
}

fn getpw_uid(uid: i64) -> Option<String> {
    if !(1000..60000).contains(&uid) {
        return None;
    }
    let p = unsafe { libc::getpwuid(uid as libc::uid_t) };
    if p.is_null() {
        return None;
    }
    Some(unsafe { CStr::from_ptr((*p).pw_name) }.to_string_lossy().into_owned())
}

fn person(name: &str) -> User {
    if !valid_name(name) {
        die("bad username");
    }
    let u = getpw(name).unwrap_or_else(|| die("no such user"));
    if u.uid < 1000 || u.uid >= 60000 {
        die("not a person's account");
    }
    u
}

fn group_members(g: &str) -> Option<Vec<String>> {
    let c = CString::new(g).ok()?;
    let gr = unsafe { libc::getgrnam(c.as_ptr()) };
    if gr.is_null() {
        return None;
    }
    let mut out = Vec::new();
    let mut m = unsafe { (*gr).gr_mem };
    while !m.is_null() && !unsafe { *m }.is_null() {
        out.push(unsafe { CStr::from_ptr(*m) }.to_string_lossy().into_owned());
        m = unsafe { m.add(1) };
    }
    Some(out)
}

fn admins() -> Vec<String> {
    group_members("sudo").unwrap_or_default().into_iter().filter(|m| getpw(m).map(|u| u.uid >= 1000).unwrap_or(false)).collect()
}

fn password() -> String {
    let mut pw = String::new();
    let _ = std::io::stdin().lock().read_line(&mut pw);
    let pw = pw.trim_end_matches('\n').to_string();
    if pw.chars().count() < 4 {
        die("Choose a password with at least 4 characters.");
    }
    if pw.contains(['\n', '\r', '\0']) {
        die("bad password");
    }
    pw
}

fn arg(a: &[String], i: usize) -> &str {
    a.get(i).map(String::as_str).unwrap_or_else(|| die("missing argument"))
}

// ---------------------------------------------------------------- snapshots (undo an update)
fn on_btrfs_layout() -> bool {
    run("findmnt", &["-no", "FSTYPE", "/"]).trim() == "btrfs" && run("findmnt", &["-no", "FSROOT", "/"]).trim() == "/@" && quiet("mountpoint", &["-q", SNAPS])
}

fn timestamp() -> String {
    let mut t: libc::time_t = unsafe { libc::time(std::ptr::null_mut()) };
    let mut tm: libc::tm = unsafe { std::mem::zeroed() };
    unsafe { libc::localtime_r(&mut t, &mut tm) };
    format!("{:04}-{:02}-{:02}_{:02}{:02}{:02}", tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec)
}

/// Read-only btrfs snapshot of / in /.snapshots; keeps the 6 newest automatic ones.
/// A separate /boot (encrypted systems) isn't in the snapshot, so its kernels are saved next to it.
fn snapshot(label: &str) {
    if !valid_label(label) {
        die("bad label");
    }
    if !on_btrfs_layout() {
        println!("skipped: not on btrfs");
        return;
    }
    let name = format!("{}-{label}", timestamp());
    let dest = format!("{SNAPS}/{name}");
    run("btrfs", &["subvolume", "snapshot", "-r", "/", &dest]);
    if quiet("mountpoint", &["-q", "/boot"]) {
        let btar = format!("{dest}.boot.tar");
        run("tar", &["--one-file-system", "--exclude=./efi", "--exclude=./lost+found", "-C", "/boot", "-cf", &btar, "."]);
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&btar, std::fs::Permissions::from_mode(0o600));
    }
    let mut auto: Vec<String> = std::fs::read_dir(SNAPS)
        .map(|d| d.flatten().filter(|e| e.path().is_dir()).map(|e| e.file_name().to_string_lossy().into_owned()).filter(|n| is_auto_snapshot(n)).collect())
        .unwrap_or_default();
    auto.sort();
    if auto.len() > 6 {
        for old in &auto[..auto.len() - 6] {
            quiet("btrfs", &["subvolume", "delete", &format!("{SNAPS}/{old}")]);
            let _ = std::fs::remove_file(format!("{SNAPS}/{old}.boot.tar"));
        }
    }
    if Path::new("/usr/sbin/update-grub").exists() {
        quiet("update-grub", &[]); // refreshes "Undo last update" in the start-up menu
    }
}

/// Installs every system update, with a snapshot first so it can be undone. Settings asked for the password once, for
/// this; a running automatic update is waited for. Nothing already installed is removed, and changed settings files stay.
fn update() {
    snapshot("before-update");
    quiet("dpkg", &["--force-confdef", "--force-confold", "--configure", "-a"]); // finish what a power cut interrupted
    let out = run(
        "apt-get",
        &["-y", "-q", "-o", "DPkg::Lock::Timeout=900", "-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold", "--with-new-pkgs", "upgrade"],
    );
    println!("{}", out.lines().filter(|l| l.contains(" upgraded, ")).last().unwrap_or("done"));
}

/// Put a writable copy of a snapshot in place of the system. Takes effect at the next start; the system
/// being replaced is kept as @.undone until the next undo or clean-up. The same steps run from the start-up
/// menu (initramfs: scripts/local-premount/doodle-rollback).
fn rollback(name: &str) {
    if !valid_snapshot(name) {
        die("bad snapshot name");
    }
    if !on_btrfs_layout() {
        die("Undo needs the layout the installer sets up (btrfs with snapshots).");
    }
    if !Path::new(SNAPS).join(name).is_dir() {
        die("That snapshot is gone.");
    }
    let dev = run("findmnt", &["-nvo", "SOURCE", "/"]).trim().to_string();
    let _ = std::fs::create_dir_all(TOP);
    run("mount", &["-t", "btrfs", "-o", "subvolid=5", &dev, TOP]);
    let result = std::panic::catch_unwind(|| {
        for leftover in ["@.new", "@.undone"] {
            let p = format!("{TOP}/{leftover}");
            if Path::new(&p).exists() {
                run("btrfs", &["subvolume", "delete", "-R", &p]);
            }
        }
        run("btrfs", &["subvolume", "snapshot", &format!("{TOP}/@snapshots/{name}"), &format!("{TOP}/@.new")]);
        // So that this one isn't offered again (Settings and the start-up menu look here).
        let _ = std::fs::create_dir_all(format!("{TOP}/@.new/var/lib/doodle"));
        let _ = std::fs::write(format!("{TOP}/@.new/var/lib/doodle/undone"), format!("{name}\n"));
        std::fs::rename(format!("{TOP}/@"), format!("{TOP}/@.undone")).unwrap_or_else(|e| die(&e.to_string()));
        std::fs::rename(format!("{TOP}/@.new"), format!("{TOP}/@")).unwrap_or_else(|e| die(&e.to_string()));
    });
    quiet("umount", &[TOP]);
    if result.is_err() {
        die("Undo didn't finish.");
    }
    let tar = format!("{SNAPS}/{name}.boot.tar");
    if quiet("mountpoint", &["-q", "/boot"]) && Path::new(&tar).exists() {
        if !quiet("tar", &["-tf", &tar]) {
            die("The saved start-up archive is damaged, so /boot was left untouched.");
        }
        for e in std::fs::read_dir("/boot").into_iter().flatten().flatten() {
            let n = e.file_name();
            if n == "efi" || n == "lost+found" {
                continue;
            }
            let p = e.path();
            let is_dir = e.file_type().map(|t| t.is_dir()).unwrap_or(false);
            let _ = if is_dir { std::fs::remove_dir_all(&p) } else { std::fs::remove_file(&p) };
        }
        run("tar", &["-C", "/boot", "-xf", &tar]);
    }
}

fn clean_rollbacks() {
    if !on_btrfs_layout() {
        return;
    }
    let dev = run("findmnt", &["-nvo", "SOURCE", "/"]).trim().to_string();
    let _ = std::fs::create_dir_all(TOP);
    if !quiet("mount", &["-t", "btrfs", "-o", "subvolid=5", &dev, TOP]) {
        return;
    }
    for leftover in ["@.new", "@.undone"] {
        let p = format!("{TOP}/{leftover}");
        if Path::new(&p).exists() {
            quiet("btrfs", &["subvolume", "delete", "-R", &p]);
        }
    }
    quiet("umount", &[TOP]);
}

fn set_locale(loc: &str) {
    if !valid_locale(loc) {
        die("bad locale");
    }
    let gen = PathBuf::from("/etc/locale.gen");
    let txt = std::fs::read_to_string(&gen).unwrap_or_default();
    let want = format!("{loc} UTF-8");
    if !txt.lines().any(|l| l == want) {
        let mut found = false;
        let mut out: Vec<String> = txt
            .lines()
            .map(|l| {
                let un = l.trim_start_matches('#').trim_start();
                if !found && l.starts_with('#') && un == want {
                    found = true;
                    want.clone()
                } else {
                    l.to_string()
                }
            })
            .collect();
        if !found {
            out.push(want);
        }
        std::fs::write(&gen, out.join("\n") + "\n").unwrap_or_else(|e| die(&e.to_string()));
        run("locale-gen", &[]);
    }
    run("localectl", &["set-locale", &format!("LANG={loc}")]);
}

fn auto_updates(on: bool) {
    let v = if on { 1 } else { 0 };
    let text = format!(
        "// Written by Settings › Privacy & Security (doodle-admin auto-updates on|off).\n\
         // Security fixes install by themselves, with a snapshot first so they can be undone.\n\
         APT::Periodic::Update-Package-Lists \"{v}\";\nAPT::Periodic::Unattended-Upgrade \"{v}\";\nAPT::Periodic::AutocleanInterval \"7\";\n"
    );
    std::fs::write(AUTO_UPDATES, text).unwrap_or_else(|e| die(&e.to_string()));
}

// ---------------------------------------------------------------- start-up systems (UEFI)
fn boot_text() -> String {
    format!("\n{}", run("efibootmgr", &[]))
}

fn boot_order() -> Vec<String> {
    boot_text().lines().find_map(|l| l.strip_prefix("BootOrder: ").map(|o| o.split(',').map(|x| x.trim().to_string()).filter(|x| is_boot_id(x)).collect())).unwrap_or_default()
}

fn is_boot_id(i: &str) -> bool {
    i.len() == 4 && i.chars().all(|c| c.is_ascii_digit() || ('A'..='F').contains(&c))
}

fn boot_id(i: &str) -> String {
    if !is_boot_id(i) {
        die("bad start-up entry");
    }
    i.to_string()
}

// ---------------------------------------------------------------- accounts that forget everything (guest, kiosk)
/// An account without a password and without rights. Its home folder is thrown away and made new before every login and after
/// every logout (a drop-in for its systemd user manager, run as root), and at every start of the computer.
fn throwaway(name: &str, full: &str, on: bool) {
    let mark = format!("/etc/doodleos/{name}.account");
    let ours = Path::new(&mark).exists();
    let have = getpw(name);
    if have.is_some() && !ours {
        die(&format!("There's already an account called “{name}”. Rename or remove it first."));
    }
    let logind = format!("/etc/systemd/logind.conf.d/doodleos-{name}.conf");
    let tmp = format!("/etc/tmpfiles.d/doodleos-{name}.conf");
    let dropin = |uid: u32| format!("/etc/systemd/system/user@{uid}.service.d");
    let put = |f: &str, t: String| {
        let p = Path::new(f);
        if std::fs::create_dir_all(p.parent().unwrap_or(Path::new("/"))).and_then(|_| std::fs::write(p, t)).is_err() {
            die(&format!("{f} can't be written."));
        }
    };
    if on {
        if have.is_none() {
            put(&mark, "Made by Settings > Users\n".into());
            run("useradd", &["-m", "-K", "HOME_MODE=0700", "-s", "/bin/bash", "-c", full, "-K", "UID_MIN=1000", name]);
        }
        run("passwd", &["-d", name]);
        let u = getpw(name).unwrap_or_else(|| die("The account couldn't be made."));
        let clean = format!("/usr/lib/doodle/fresh-home {name}");
        put(&format!("{}/doodleos.conf", dropin(u.uid)), format!("# This account forgets everything\n[Service]\nExecStartPre=+{clean}\nExecStopPost=+{clean}\n"));
        // Whatever it left running ends with the session, so nothing writes after the clean-up.
        put(&logind, format!("[Login]\nUserStopDelaySec=0\nKillUserProcesses=yes\nKillOnlyUsers={}\n", kill_only(name, true)));
        put(&tmp, format!("R! /home/{name}\n"));
        let other = format!("/etc/systemd/logind.conf.d/doodleos-{}.conf", if name == "guest" { "kiosk" } else { "guest" });
        if Path::new(&other).exists() {
            let _ = std::fs::remove_file(&other); // one file names them both
        }
    } else {
        if let (true, Some(u)) = (ours, &have) {
            quiet("loginctl", &["terminate-user", name]);
            quiet("systemctl", &["stop", &format!("user@{}.service", u.uid)]);
            let _ = std::fs::remove_dir_all(dropin(u.uid));
            run("userdel", &["-r", "-f", name]);
        }
        for f in [&mark, &logind, &tmp] {
            let _ = std::fs::remove_file(f);
        }
        let left = kill_only(name, false);
        if !left.is_empty() {
            put(&format!("/etc/systemd/logind.conf.d/doodleos-{left}.conf"), format!("[Login]\nUserStopDelaySec=0\nKillUserProcesses=yes\nKillOnlyUsers={left}\n"));
        }
    }
    quiet("systemctl", &["daemon-reload"]);
    quiet("systemctl", &["reload", "systemd-logind.service"]);
}

/// The accounts that forget everything: this one (or not any more), and the other one when it's on.
fn kill_only(name: &str, with: bool) -> String {
    ["guest", "kiosk"].into_iter().filter(|n| if *n == name { with } else { Path::new(&format!("/etc/doodleos/{n}.account")).exists() }).collect::<Vec<_>>().join(" ")
}

// ---------------------------------------------------------------- the locked disk (LUKS)
const RECOVERY_SLOT: &str = "31";

fn key_path(what: &str) -> String {
    format!("/run/doodle-key-{}-{what}", std::process::id())
}

/// A password in a file that only root can read, in memory (tmpfs), gone when this ends.
struct KeyFile(String);

impl KeyFile {
    fn new(what: &str, key: &str) -> KeyFile {
        use std::os::unix::fs::OpenOptionsExt;
        let p = key_path(what);
        let _ = std::fs::remove_file(&p);
        match std::fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(&p) {
            Ok(mut f) => {
                let _ = f.write_all(key.as_bytes());
            }
            Err(e) => die(&format!("{p}: {e}")),
        }
        KeyFile(p)
    }
}

impl Drop for KeyFile {
    fn drop(&mut self) {
        if let Ok(len) = std::fs::metadata(&self.0).map(|m| m.len() as usize) {
            if let Ok(mut f) = std::fs::OpenOptions::new().write(true).open(&self.0) {
                let _ = f.write_all(&vec![0u8; len.min(4096)]);
            }
        }
        let _ = std::fs::remove_file(&self.0);
    }
}

fn lines(n: usize) -> Vec<String> {
    let mut out: Vec<String> = std::io::stdin().lock().lines().take(n).map_while(Result::ok).collect();
    out.resize(n, String::new());
    if out.iter().any(|l| l.len() > 500 || l.contains('\0')) {
        die("bad password");
    }
    out
}

/// The partition under /dev/mapper/doodle-root.
fn locked_disk() -> String {
    let t = command("cryptsetup").args(["status", "doodle-root"]).output().map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default();
    t.lines().find_map(|l| l.trim().strip_prefix("device:")).map(|d| d.trim().to_string()).filter(|d| d.starts_with("/dev/")).unwrap_or_else(|| die("This computer's disk isn't locked."))
}

fn check_key(dev: &str, key: &KeyFile) {
    if !quiet("cryptsetup", &["open", "--test-passphrase", "--key-file", &key.0, dev]) {
        die("That isn't the disk's password.");
    }
}

fn is_recovery_slot(dev: &str, key: &KeyFile) -> bool {
    quiet("cryptsetup", &["open", "--test-passphrase", "--key-slot", RECOVERY_SLOT, "--key-file", &key.0, dev])
}

/// Six groups of five digits: about 99 bits, and easy to type at the start, where the keyboard layout may be another one.
fn recovery_key() -> String {
    let mut r = std::fs::File::open("/dev/urandom").unwrap_or_else(|e| die(&e.to_string()));
    let mut digits = String::new();
    let mut b = [0u8; 1];
    while digits.len() < 30 {
        if r.read_exact(&mut b).is_err() {
            die("no random numbers");
        }
        if b[0] < 250 {
            digits.push((b'0' + b[0] % 10) as char);
        }
    }
    digits.as_bytes().chunks(5).map(|c| String::from_utf8_lossy(c).into_owned()).collect::<Vec<_>>().join("-")
}

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    if unsafe { libc::geteuid() } != 0 {
        die("must run through pkexec");
    }
    let caller: i64 = std::env::var("PKEXEC_UID").ok().and_then(|v| v.parse().ok()).unwrap_or(-1);
    let cmd = a.first().map(String::as_str).unwrap_or_else(|| die("usage: doodle-admin ACTION …"));
    match cmd {
        "count" if caller < 0 => count::main(),
        "set-locale" => set_locale(arg(&a, 1)),
        "user-add" => {
            let (name, full, kind) = (arg(&a, 1), full_ok(arg(&a, 2)), arg(&a, 3));
            if !valid_name(name) || ["root", "user", "guest", "kiosk"].contains(&name) {
                die("Usernames use lowercase letters and numbers, and start with a letter.");
            }
            if getpw(name).is_some() {
                die("That username is taken.");
            }
            let mut groups: Vec<&str> = GROUPS.to_vec();
            if kind == "admin" {
                groups.push("sudo");
            }
            let groups: Vec<&str> = groups.into_iter().filter(|g| group_members(g).is_some()).collect();
            let pw = password();
            run("useradd", &["-m", "-K", "HOME_MODE=0700", "-s", "/bin/bash", "-c", full, "-G", &groups.join(","), name]);
            use std::os::unix::fs::PermissionsExt;
            let _ = std::fs::set_permissions(format!("/home/{name}"), std::fs::Permissions::from_mode(0o700));
            run_input("chpasswd", &[], Some(&format!("{name}:{pw}\n")));
        }
        "user-delete" => {
            let u = person(arg(&a, 1));
            if u.uid as i64 == caller {
                die("You can't remove your own account while using it.");
            }
            let ad = admins();
            if ad.contains(&u.name) && ad.len() == 1 {
                die("This is the only administrator.");
            }
            quiet("loginctl", &["terminate-user", &u.name]);
            if arg(&a, 2) == "delete-files" {
                run("userdel", &["-r", &u.name]);
            } else {
                run("userdel", &[&u.name]);
            }
        }
        "user-password" => {
            let u = person(arg(&a, 1));
            let pw = password();
            run_input("chpasswd", &[], Some(&format!("{}:{pw}\n", u.name)));
        }
        "user-admin" => {
            let u = person(arg(&a, 1));
            if arg(&a, 2) == "on" {
                run("gpasswd", &["-a", &u.name, "sudo"]);
            } else {
                if admins() == vec![u.name.clone()] {
                    die("There has to be at least one administrator.");
                }
                run("gpasswd", &["-d", &u.name, "sudo"]);
            }
        }
        "user-fullname" => {
            let u = person(arg(&a, 1));
            run("usermod", &["-c", full_ok(arg(&a, 2)), &u.name]);
        }
        "snapshot" => snapshot(a.get(1).map(String::as_str).unwrap_or("manual")),
        "rollback" => rollback(arg(&a, 1)),
        "update" => update(),
        "clean-system" => {
            clean_rollbacks();
            run("apt-get", &["autoremove", "--purge", "-y"]);
            run("apt-get", &["clean"]);
            quiet("flatpak", &["uninstall", "--system", "--unused", "-y", "--noninteractive"]);
            quiet("journalctl", &["--vacuum-size=100M"]);
        }
        "install-wine" => {
            let mut pkgs = vec!["wine", "wine64", "fonts-wine", "winbind"];
            if std::env::consts::ARCH == "x86_64" {
                if !run("dpkg", &["--print-foreign-architectures"]).contains("i386") {
                    run("dpkg", &["--add-architecture", "i386"]);
                }
                pkgs.push("wine32:i386"); // many Windows programs are still 32-bit
            }
            // Hotel and phone Wi-Fi drop out, and a second Windows program opened meanwhile starts this too: wait for the
            // other install (lock timeout), try three times, and don't give up on a list refresh that only half worked.
            let mut args = vec!["-o", "DPkg::Lock::Timeout=600", "-o", "Acquire::Retries=5", "install", "-y", "-q", "--no-install-recommends"];
            args.extend(pkgs);
            for n in 1..=3 {
                quiet("apt-get", &["-o", "DPkg::Lock::Timeout=600", "-o", "Acquire::Retries=5", "update", "-q"]);
                if quiet("apt-get", &args) && quiet("sh", &["-c", "command -v wine"]) {
                    break;
                }
                if n == 3 {
                    run("apt-get", &args); // the last try says what went wrong
                }
                std::thread::sleep(std::time::Duration::from_secs(10));
            }
        }
        "remove-wine" => {
            quiet("apt-get", &["purge", "-y", "-q", "wine", "wine64", "wine32:i386", "libwine", "libwine:i386", "fonts-wine"]);
            run("apt-get", &["autoremove", "--purge", "-y", "-q"]);
        }
        // Developer mode. Only packages that weren't there before are written down, so "off" never removes somebody's own.
        "dev-tools" => {
            const LIST: &str = "/var/lib/doodle/dev-tools";
            match arg(&a, 1) {
                "on" => {
                    let want = ["git", "python3-venv", "python3-pip", "nodejs", "npm", "build-essential"];
                    let new: Vec<&str> = want.iter().copied().filter(|p| !quiet("dpkg", &["-s", p])).collect();
                    if new.is_empty() {
                        return;
                    }
                    run("apt-get", &["update", "-q"]);
                    let mut args = vec!["install", "-y", "-q", "--no-install-recommends"];
                    args.extend(&new);
                    let _ = std::fs::create_dir_all("/var/lib/doodle");
                    let before = std::fs::read_to_string(LIST).unwrap_or_default();
                    run("apt-get", &args);
                    let mut all: Vec<&str> = before.split_whitespace().chain(new.iter().copied()).collect();
                    all.sort_unstable();
                    all.dedup();
                    if std::fs::write(LIST, all.join("\n") + "\n").is_err() {
                        die("The list of tools couldn't be saved.");
                    }
                }
                "off" => {
                    let l = std::fs::read_to_string(LIST).unwrap_or_default();
                    let p: Vec<&str> = l.split_whitespace().filter(|p| p.chars().all(|c| c.is_ascii_alphanumeric() || "+-.".contains(c))).collect();
                    if !p.is_empty() {
                        let mut args = vec!["remove", "-y", "-q"];
                        args.extend(&p);
                        run("apt-get", &args);
                        run("apt-get", &["autoremove", "-y", "-q"]);
                    }
                    let _ = std::fs::remove_file(LIST);
                }
                _ => die("dev-tools on|off"),
            }
        }
        "firewall" => match arg(&a, 1) {
            "on" => {
                run("systemctl", &["enable", "--now", "doodle-firewall.service"]);
            }
            "off" => {
                run("systemctl", &["disable", "--now", "doodle-firewall.service"]);
            }
            _ => die("firewall on|off"),
        },
        "boot-windows" => {
            // The next start, and only that one, goes to the Windows that's on this computer.
            let out = Command::new("efibootmgr").output().unwrap_or_else(|_| die("efibootmgr is missing"));
            let text = String::from_utf8_lossy(&out.stdout).into_owned();
            let entry = text.lines().find_map(|l| {
                let (id, name) = l.strip_prefix("Boot")?.split_at_checked(4)?;
                let name = name.trim_start_matches('*').trim_start();
                (id.chars().all(|c| c.is_ascii_hexdigit()) && name.starts_with("Windows Boot Manager")).then(|| id.to_string())
            });
            match entry {
                Some(id) => {
                    run("efibootmgr", &["-q", "-n", &id]);
                }
                None => die("There's no Windows on this computer."),
            }
        }
        "boot-first" => {
            let id = boot_id(arg(&a, 1));
            let now = boot_order();
            if !boot_text().contains(&format!("\nBoot{id}")) {
                die("That system isn't there any more.");
            }
            let order: Vec<String> = std::iter::once(id.clone()).chain(now.into_iter().filter(|x| *x != id)).collect();
            run("efibootmgr", &["-q", "-o", &order.join(",")]);
        }
        "boot-next" => {
            run("efibootmgr", &["-q", "-n", &boot_id(arg(&a, 1))]);
        }
        "boot-menu" => {
            // How long the start-up menu waits; 0 = it only shows with Esc (or when GRUB finds another system, as before).
            let n: u32 = arg(&a, 1).parse().unwrap_or_else(|_| die("boot-menu SECONDS"));
            let f = "/etc/default/grub.d/60-doodleos-menu.cfg";
            if n == 0 {
                let _ = std::fs::remove_file(f);
            } else if std::fs::write(f, format!("# Settings > Start-up Systems\nGRUB_TIMEOUT={}\nGRUB_TIMEOUT_STYLE=menu\n", n.min(60))).is_err() {
                die("The start-up menu's settings can't be written.");
            }
            run("update-grub", &[]);
        }
        "guest" => match arg(&a, 1) {
            "on" => throwaway("guest", "Guest", true),
            "off" => throwaway("guest", "Guest", false),
            _ => die("guest on|off"),
        },
        "kiosk" => match arg(&a, 1) {
            "on" => {
                let mut line = String::new();
                let _ = std::io::stdin().lock().take(4000).read_line(&mut line);
                let line = line.trim();
                // Only doodle-kiosk reads it, as the kiosk's own account; here it just has to be one line of JSON.
                if !line.starts_with('{') || !line.ends_with('}') || line.chars().any(|c| c.is_control()) {
                    die("bad kiosk settings");
                }
                throwaway("kiosk", "Kiosk", true);
                if std::fs::write("/etc/doodleos/kiosk.json", format!("{line}\n")).is_err() {
                    die("The kiosk's settings can't be written.");
                }
            }
            "off" => {
                let _ = std::fs::remove_file("/etc/doodleos/kiosk.json");
                throwaway("kiosk", "Kiosk", false);
            }
            _ => die("kiosk on|off"),
        },
        "disk-password" => {
            let l = lines(2);
            let dev = locked_disk();
            let (old, new) = (KeyFile::new("old", &l[0]), KeyFile::new("new", &l[1]));
            check_key(&dev, &old);
            if l[1].chars().count() < 8 || l[1].chars().any(|c| (c as u32) < 32) {
                die("Use at least 8 printable characters.");
            }
            if is_recovery_slot(&dev, &old) {
                // Enroll the new password into a normal keyslot BEFORE retiring slot 31 so access can never be lost.
                run("cryptsetup", &["luksAddKey", "--batch-mode", "--key-file", &old.0, &dev, &new.0]);
                quiet("cryptsetup", &["luksKillSlot", "--batch-mode", "--key-file", &new.0, &dev, RECOVERY_SLOT]);
                let _ = std::fs::remove_file("/var/lib/doodle/recovery-key");
            } else {
                run("cryptsetup", &["luksChangeKey", "--batch-mode", "--key-file", &old.0, &dev, &new.0]);
            }
        }
        "disk-recovery" => {
            let l = lines(1);
            let dev = locked_disk();
            let old = KeyFile::new("old", &l[0]);
            check_key(&dev, &old);
            if is_recovery_slot(&dev, &old) {
                die("That’s your recovery key. Use Change Password first to set a new main disk password with it.");
            }
            let mark = "/var/lib/doodle/recovery-key";
            quiet("cryptsetup", &["luksKillSlot", "--batch-mode", "--key-file", &old.0, &dev, RECOVERY_SLOT]);
            let _ = std::fs::remove_file(mark);
            if arg(&a, 1) == "on" {
                let key = recovery_key();
                let new = KeyFile::new("new", &key);
                run("cryptsetup", &["luksAddKey", "--batch-mode", "--new-key-slot", RECOVERY_SLOT, "--key-file", &old.0, &dev, &new.0]);
                let _ = std::fs::create_dir_all("/var/lib/doodle");
                let _ = std::fs::write(mark, "Settings > Disk Lock made a recovery key. The key itself isn't kept anywhere.\n");
                println!("{key}");
            }
        }
        "go-back" | "versions-forget" | "versions-clear" | "versions-set" | "reset" => {
            // Going back in time and older versions of files: services/keeper does it. Everybody only for themselves.
            let me = getpw_uid(caller).unwrap_or_else(|| die("no such user"));
            let mut k = std::process::Command::new("/usr/lib/doodle/doodle-keeper");
            match cmd {
                "go-back" => k.args(["go-back", arg(&a, 1), &me, if arg(&a, 2) == "yes" { "yes" } else { "no" }]),
                "versions-forget" => k.args(["forget", &me]),
                "versions-clear" => k.arg("clear"),
                "reset" => k.args(["reset", match arg(&a, 1) { "keep" => "keep", "erase" => "erase", _ => "cancel" }, &me]),
                _ => k.args(["set", if arg(&a, 1) == "on" { "on" } else { "off" }]),
            };
            let st = k.status().unwrap_or_else(|e| die(&e.to_string()));
            std::process::exit(st.code().unwrap_or(1));
        }
        "family" => {
            // Settings › Family: passes one change on to the family service, which only takes changes from root.
            let mut line = String::new();
            let _ = std::io::stdin().lock().read_line(&mut line);
            let talk = || -> std::io::Result<String> {
                let mut s = std::os::unix::net::UnixStream::connect("/run/doodle-family.sock")?;
                s.write_all(line.trim_end().as_bytes())?;
                s.write_all(b"\n")?;
                let mut out = String::new();
                std::io::BufReader::new(s).read_line(&mut out)?;
                Ok(out)
            };
            match talk() {
                Ok(o) => print!("{o}"),
                Err(_) => die("Family isn't running on this computer. Restart it, then try again."),
            }
        }
        "door" => {
            // Settings › Sync: lets the other computer in through the firewall, for an hour at most.
            let door = |what: &str, extra: &str| {
                let e = format!("{{ tcp . 17171{extra}, udp . 17171{extra} }}");
                let _ = Command::new("/usr/sbin/nft").args([what, "element", "inet", "doodle_firewall", "doors", &e]).stderr(Stdio::null()).status();
            };
            match arg(&a, 1) {
                "sync" => {
                    door("delete", "");
                    door("add", " timeout 1h");
                }
                "close" => door("delete", ""),
                // Bring Your Things: the computer somebody used before may come in, for twelve hours at most.
                how @ ("mover" | "mover-close") => {
                    for (what, extra) in [("delete", ""), ("add", " timeout 12h")] {
                        if what == "delete" || how == "mover" {
                            let e = format!("{{ tcp . 1823{extra}, udp . 1823{extra}, tcp . 1824{extra} }}");
                            let _ = Command::new("/usr/sbin/nft").args([what, "element", "inet", "doodle_firewall", "doors", &e]).stderr(Stdio::null()).status();
                        }
                    }
                }
                // Settings › Phone, Nearby Share, Phone as Camera: stays open, also after a restart. While the feature is off nothing listens there.
                how => {
                    let (name, open) = how.strip_suffix("-close").map(|n| (n, false)).unwrap_or((how, true));
                    let l: Vec<String> = match name {
                        "phone" => vec!["udp . 1816".to_string()],
                        "nearby" => vec!["tcp . 17173".to_string()],
                        "camera" => vec!["tcp . 17175".to_string()],
                        "screen" => vec!["tcp . 17176".to_string(), "tcp . 17177".to_string()],     // Second Screen: its page and the picture
                        "reach" => vec!["tcp . 17178".to_string()],                                  // One Mouse & Keyboard
                        _ => die("door sync|close|phone|nearby|camera|screen|reach|mover"),
                    };
                    let (e, f) = (format!("{{ {} }}", l.join(", ")), format!("/etc/doodleos/doors.d/{name}.nft"));
                    let nft = |what: &str| Command::new("/usr/sbin/nft").args([what, "element", "inet", "doodle_firewall", "doors", &e]).stderr(Stdio::null()).status();
                    let _ = nft("delete");
                    if open {
                        let _ = nft("add");
                        let made = std::fs::create_dir_all("/etc/doodleos/doors.d").and_then(|_| std::fs::write(&f, format!("# Written by Settings ({name})\nadd element inet doodle_firewall doors {e}\n")));
                        if made.is_err() {
                            die("The firewall's settings can't be written.");
                        }
                    } else {
                        let _ = std::fs::remove_file(&f);
                    }
                }
            }
        }
        "auto-updates" => match arg(&a, 1) {
            "on" => auto_updates(true),
            "off" => auto_updates(false),
            _ => die("auto-updates on|off"),
        },
        "charge-limit" => {
            // Some laptops can stop charging at 80%: the kernel has a file per battery for it. Kept for the next start too.
            let v = match arg(&a, 1) {
                "80" => "80",
                "100" => "100",
                _ => die("charge-limit 80|100"),
            };
            let mut found = false;
            for e in std::fs::read_dir("/sys/class/power_supply").into_iter().flatten().flatten() {
                let f = e.path().join("charge_control_end_threshold");
                if e.file_name().to_string_lossy().starts_with("BAT") && f.exists() {
                    if let Err(err) = std::fs::write(&f, v) {
                        die(&format!("The battery didn't take it: {err}"));
                    }
                    found = true;
                }
            }
            if !found {
                die("This battery can't do that.");
            }
            let _ = std::fs::create_dir_all("/etc/tmpfiles.d");
            let keep = "/etc/tmpfiles.d/doodleos-charge.conf";
            let _ = if v == "80" {
                std::fs::write(keep, "# Settings > Battery & Power > Stop charging at 80%\nw- /sys/class/power_supply/BAT*/charge_control_end_threshold - - - - 80\n")
            } else {
                std::fs::remove_file(keep)
            };
        }
        "power-tune" => {
            // Settings › Battery & Power: tune for the battery by itself (the work is /usr/lib/doodle/power-tune)
            let off = Path::new("/etc/doodleos/power-tune-off");
            match arg(&a, 1) {
                "on" => { let _ = std::fs::remove_file(off); }
                "off" => {
                    let _ = std::fs::create_dir_all("/etc/doodleos");
                    if let Err(e) = std::fs::write(off, "# Settings › Battery & Power: tuning for the battery is off\n") { die(&format!("{e}")); }
                }
                _ => die("power-tune on|off"),
            }
            if !quiet("/usr/lib/doodle/power-tune", &[]) { die("The tuning didn't run."); }
        }
        "firmware" => {
            // Settings › Software Update › Firmware (fwupd). The device id is fwupd's own: 40 hex characters.
            match arg(&a, 1) {
                "refresh" => {
                    let o = Command::new("fwupdmgr").args(["refresh", "--force", "--assume-yes"]).output();
                    if !o.map(|o| o.status.success()).unwrap_or(false) { die("Couldn't reach the firmware list. Are you online?"); }
                }
                "update" => {
                    let dev = arg(&a, 2);
                    if dev.len() != 40 || !dev.bytes().all(|b| b.is_ascii_hexdigit()) { die("bad device id"); }
                    snapshot("before-firmware");
                    let o = Command::new("fwupdmgr").args(["update", dev, "--assume-yes", "--no-reboot-check"]).stdin(Stdio::null()).output()
                        .unwrap_or_else(|e| die(&format!("{e}")));
                    let text = String::from_utf8_lossy(&o.stdout).to_string() + &String::from_utf8_lossy(&o.stderr);
                    if !o.status.success() { die(text.lines().filter(|l| !l.trim().is_empty()).last().unwrap_or("The firmware update didn't work.")); }
                    if text.to_lowercase().contains("reboot") || text.to_lowercase().contains("restart") { println!("restart"); }
                }
                _ => die("firmware refresh|update DEVICE-ID"),
            }
        }
        "ocr-language" => {
            // Copying text from pictures in one more language: only Debian's own packages for it, by name.
            let l = arg(&a, 1);
            if !(2..=12).contains(&l.len()) || !l.chars().all(|c| c.is_ascii_lowercase() || c == '-') || l.starts_with('-') {
                die("unknown language");
            }
            run("apt-get", &["install", "-y", "-q", "--no-install-recommends", &format!("tesseract-ocr-{l}")]);
        }
        "av-update" => {
            // freshclam checks every few hours by itself; this asks it to check now.
            run("systemctl", &["restart", "clamav-freshclam.service"]);
        }
        other => die(&format!("unknown action {other}")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn checks() {
        assert!(valid_name("anna"));
        assert!(valid_name("_x-1"));
        assert!(!valid_name("Anna"));
        assert!(!valid_name("1anna"));
        assert!(!valid_name("a b"));
        assert!(!valid_name(&"a".repeat(33)));
        assert!(valid_locale("en_US.UTF-8"));
        assert!(valid_locale("de_DE@euro.UTF-8"));
        assert!(valid_locale("eo.UTF-8"));
        assert!(!valid_locale("en_US"));
        assert!(!valid_locale("en_US.UTF-8; rm -rf /"));
        assert!(valid_label("before-update"));
        assert!(!valid_label("../x"));
        assert!(valid_snapshot("2026-12-10_103000-before-update"));
        assert!(!valid_snapshot("../../etc"));
        assert!(is_auto_snapshot("2026-12-10_103000-before-update"));
        assert!(!is_auto_snapshot("my-backup"));
        assert!(is_boot_id("001F"));
        assert!(!is_boot_id("1F"));
        assert!(!is_boot_id("00;f"));
        let k = recovery_key();
        assert!(k.len() == 35 && k.split('-').all(|g| g.len() == 5 && g.chars().all(|c| c.is_ascii_digit())));
    }
}
