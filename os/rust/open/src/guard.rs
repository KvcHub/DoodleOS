//! Asking at the moment it's needed: a program from another system opens straight away, with nothing extra. The first time it
//! tries to go online, open Documents, use the camera or draw on the older display system, that one call waits, DoodleOS asks
//! the person, and the program goes on with the answer.
//!
//! Two parts, and only the first one is a wall:
//!   * The sandbox. What isn't allowed isn't there: the network is one of its own with a rule that turns everything back,
//!     Documents is covered by an empty folder, camera files can't be opened (nodev), the older display's folder is covered.
//!     Those belong to the sandbox's outer user namespace, which the program has no rights in.
//!   * The bell. A seccomp filter tells this supervisor about connect(), sendto(), open() and mkdir(). It decides nothing and is
//!     never trusted: a program that gets around it is simply never asked about, and stays without.
//! Sound and the microphone go another way (sound.rs).
//! On "Allow" the supervisor takes that one wall away from outside; the waiting call then runs as if it had always been so.
use crate::{notify, Allow};
use doodle_common::{http, paths};
use std::ffi::CString;
use std::io::{BufReader, Write};
use std::net::TcpStream;
use std::os::fd::{AsRawFd, FromRawFd, OwnedFd, RawFd};
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::Duration;

pub const DNS: &str = "169.254.53.53"; // inside the sandbox; pasta passes questions sent there to this computer's resolver
const PASTA: &str = "/usr/bin/pasta";
const NFT: &str = "/usr/sbin/nft";
const WALL: &str = "table inet doodle {\n chain out {\n  type filter hook output priority 0; policy accept;\n  oifname \"lo\" accept\n  \
    icmpv6 type { nd-neighbor-solicit, nd-neighbor-advert, nd-router-solicit } accept\n  meta l4proto tcp reject with tcp reset\n  reject\n }\n}\n";

/// Which things the program doesn't have yet but may ask for.
#[derive(Default, Clone, Copy, Debug)]
pub struct Ask {
    pub net: bool,
    pub docs: bool,
    pub devices: bool,
    pub x11: bool,
}

impl Ask {
    pub fn any(&self) -> bool {
        self.net || self.docs || self.devices || self.x11
    }
}

/// Everything that isn't allowed and wasn't said no to.
pub fn what_to_ask(allow: Allow, deny: Allow, x11: bool) -> Ask {
    let there = Path::new(PASTA).exists() && Path::new(NFT).exists() && Path::new("/dev/net/tun").exists();
    Ask {
        net: !allow.net && !deny.net && there,
        docs: !allow.docs && !deny.docs,
        devices: !allow.devices && !deny.devices && !cameras().is_empty(),
        x11: x11 && !allow.x11 && !deny.x11 && Path::new("/tmp/.X11-unix").is_dir(),
    }
}

pub fn cameras() -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = std::fs::read_dir("/dev").into_iter().flatten().flatten().map(|d| d.path()).filter(|p| is_camera(&p.to_string_lossy())).collect();
    v.sort();
    v
}

fn is_camera(p: &str) -> bool {
    p.strip_prefix("/dev/video").is_some_and(|n| !n.is_empty() && n.len() < 4 && n.bytes().all(|b| b.is_ascii_digit()))
}

// ---------------------------------------------------------------- the kernel's side (linux/seccomp.h, linux/filter.h)
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Data {
    nr: i32,
    arch: u32,
    ip: u64,
    args: [u64; 6],
}
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Notif {
    id: u64,
    pid: u32,
    flags: u32,
    data: Data,
}
#[repr(C)]
struct Resp {
    id: u64,
    val: i64,
    error: i32,
    flags: u32,
}
#[repr(C)]
struct AddFd {
    id: u64,
    flags: u32,
    srcfd: u32,
    newfd: u32,
    newfd_flags: u32,
}
const RECV: u64 = 0xc050_2100;
const SEND: u64 = 0xc018_2101;
const VALID: u64 = 0x4008_2102;
const ADDFD: u64 = 0x4018_2103;
const NS_GET_USERNS: u64 = 0xb701;
const X86_64: u32 = 0xc000_003e;
const I386: u32 = 0x4000_0003;
const AARCH64: u32 = 0xc000_00b7;

fn ioctl<T>(fd: RawFd, what: u64, arg: *mut T) -> i32 {
    unsafe { libc::ioctl(fd, what as _, arg) }
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Op {
    Connect,
    Sendto,
    Socketcall,
    Open,    // open(path, flags)
    Openat,  // openat(dir, path, flags)
    Openat2, // openat2(dir, path, how)
    Creat,
    Mkdir,
    Mkdirat,
}

/// The calls the bell rings for, per kind of program.
fn calls(arch: u32) -> &'static [(u32, Op)] {
    match arch {
        X86_64 => &[(42, Op::Connect), (44, Op::Sendto), (2, Op::Open), (257, Op::Openat), (437, Op::Openat2), (85, Op::Creat), (83, Op::Mkdir), (258, Op::Mkdirat)],
        I386 => &[(362, Op::Connect), (369, Op::Sendto), (102, Op::Socketcall), (5, Op::Open), (295, Op::Openat), (437, Op::Openat2), (8, Op::Creat), (39, Op::Mkdir), (296, Op::Mkdirat)],
        AARCH64 => &[(203, Op::Connect), (206, Op::Sendto), (56, Op::Openat), (437, Op::Openat2), (34, Op::Mkdirat)],
        _ => &[],
    }
}

fn filter(sockets: bool, files: bool) -> Vec<libc::sock_filter> {
    const LD: u16 = 0x20;
    const JEQ: u16 = 0x15;
    const RET: u16 = 0x06;
    const RING: u32 = 0x7fc0_0000;
    const GO: u32 = 0x7fff_0000;
    let st = |k: u32| libc::sock_filter { code: LD, jt: 0, jf: 0, k };
    let jeq = |k: u32, jt: u8, jf: u8| libc::sock_filter { code: JEQ, jt, jf, k };
    let ret = |k: u32| libc::sock_filter { code: RET, jt: 0, jf: 0, k };
    let mut out = Vec::new();
    for arch in [X86_64, I386, AARCH64] {
        let mut b = vec![st(0)];
        for (nr, op) in calls(arch) {
            match op {
                Op::Connect if sockets => b.extend([jeq(*nr, 0, 1), ret(RING)]),
                // only with an address: on a connected socket there's nothing to ask any more
                Op::Sendto if sockets => b.extend([jeq(*nr, 0, 6), st(48), jeq(0, 0, 2), st(52), jeq(0, 1, 0), ret(RING), ret(GO)]),
                Op::Socketcall if sockets => b.extend([jeq(*nr, 0, 5), st(16), jeq(3, 1, 0), jeq(11, 0, 1), ret(RING), ret(GO)]),
                Op::Connect | Op::Sendto | Op::Socketcall => {}
                _ if files => b.extend([jeq(*nr, 0, 1), ret(RING)]),
                _ => {}
            }
        }
        b.push(ret(GO));
        out.extend([st(4), jeq(arch, 0, b.len() as u8)]);
        out.extend(b);
    }
    out.push(ret(GO));
    out
}

// ---------------------------------------------------------------- inside the sandbox, before the program starts
/// `doodle-open --guard FD WHAT -- PROGRAM…`: hangs up the bell, hands its other end out through FD, waits until the walls
/// stand, and becomes the program.
pub fn inside(fd: RawFd, what: &str, program: &[String]) -> ! {
    let prog = filter(what.contains('s'), what.contains('f'));
    let fp = libc::sock_fprog { len: prog.len() as u16, filter: prog.as_ptr() as *mut _ };
    let bell = unsafe {
        libc::prctl(libc::PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
        // NEW_LISTENER, and WAIT_KILLABLE_RECV: a timer in the program doesn't restart a call that's waiting for the person
        let b = libc::syscall(libc::SYS_seccomp, 1, (1u64 << 3) | (1 << 5), &fp as *const _);
        if b >= 0 { b } else { libc::syscall(libc::SYS_seccomp, 1, 1u64 << 3, &fp as *const _) }
    } as RawFd;
    send_fd(fd, bell);
    let mut one = [0u8; 1];
    unsafe {
        libc::read(fd, one.as_mut_ptr() as *mut _, 1);
        libc::close(fd);
        if bell >= 0 {
            libc::close(bell);
        }
    }
    let err = Command::new(&program[0]).args(&program[1..]).exec();
    eprintln!("{}: {err}", program[0]);
    std::process::exit(127);
}

fn send_fd(sock: RawFd, fd: RawFd) {
    let mut byte = [if fd >= 0 { 1u8 } else { 0 }];
    let mut iov = libc::iovec { iov_base: byte.as_mut_ptr() as *mut _, iov_len: 1 };
    let mut ctl = [0u64; 8];
    unsafe {
        let mut m: libc::msghdr = std::mem::zeroed();
        m.msg_iov = &mut iov;
        m.msg_iovlen = 1;
        if fd >= 0 {
            m.msg_control = ctl.as_mut_ptr() as *mut _;
            m.msg_controllen = libc::CMSG_SPACE(4) as _;
            let c = libc::CMSG_FIRSTHDR(&m);
            (*c).cmsg_level = libc::SOL_SOCKET;
            (*c).cmsg_type = libc::SCM_RIGHTS;
            (*c).cmsg_len = libc::CMSG_LEN(4) as _;
            std::ptr::copy_nonoverlapping(&fd, libc::CMSG_DATA(c) as *mut RawFd, 1);
        }
        libc::sendmsg(sock, &m, 0);
    }
}

/// The bell's other end, and which process sent it (the kernel's word, as a number out here).
fn recv_fd(sock: RawFd) -> Option<(OwnedFd, i32)> {
    let mut byte = [0u8; 1];
    let mut iov = libc::iovec { iov_base: byte.as_mut_ptr() as *mut _, iov_len: 1 };
    let mut ctl = [0u64; 16];
    unsafe {
        let mut m: libc::msghdr = std::mem::zeroed();
        m.msg_iov = &mut iov;
        m.msg_iovlen = 1;
        m.msg_control = ctl.as_mut_ptr() as *mut _;
        m.msg_controllen = std::mem::size_of_val(&ctl) as _;
        if libc::recvmsg(sock, &mut m, libc::MSG_CMSG_CLOEXEC) <= 0 {
            return None;
        }
        let (mut fd, mut pid) = (None, 0);
        let mut c = libc::CMSG_FIRSTHDR(&m);
        while !c.is_null() {
            if (*c).cmsg_level == libc::SOL_SOCKET && (*c).cmsg_type == libc::SCM_RIGHTS {
                fd = Some(OwnedFd::from_raw_fd(std::ptr::read_unaligned(libc::CMSG_DATA(c) as *const RawFd)));
            } else if (*c).cmsg_level == libc::SOL_SOCKET && (*c).cmsg_type == libc::SCM_CREDENTIALS {
                pid = std::ptr::read_unaligned(libc::CMSG_DATA(c) as *const libc::ucred).pid;
            }
            c = libc::CMSG_NXTHDR(&m, c);
        }
        fd.filter(|_| pid > 0).map(|f| (f, pid))
    }
}

// ---------------------------------------------------------------- the walls, from outside
struct Walls {
    root: OwnedFd,
    user: OwnedFd, // the user namespace that owns the sandbox's mounts and network
    mnt: OwnedFd,
    net: OwnedFd,
    docs: String,
}

fn open_path(p: &str, flags: i32) -> Option<OwnedFd> {
    let c = CString::new(p).ok()?;
    let fd = unsafe { libc::open(c.as_ptr(), flags | libc::O_CLOEXEC) };
    (fd >= 0).then(|| unsafe { OwnedFd::from_raw_fd(fd) })
}

impl Walls {
    fn of(pid: i32, docs: &Path) -> Option<Walls> {
        let mnt = open_path(&format!("/proc/{pid}/ns/mnt"), libc::O_RDONLY)?;
        let net = open_path(&format!("/proc/{pid}/ns/net"), libc::O_RDONLY)?;
        let u = unsafe { libc::ioctl(mnt.as_raw_fd(), NS_GET_USERNS as _) };
        if u < 0 {
            return None;
        }
        Some(Walls { root: open_path(&format!("/proc/{pid}/root"), libc::O_PATH | libc::O_DIRECTORY)?, user: unsafe { OwnedFd::from_raw_fd(u) }, mnt, net, docs: docs.to_string_lossy().into_owned() })
    }

    /// A program that runs with the outer user namespace's rights in the sandbox's network.
    fn in_net(&self, prog: &str) -> Command {
        let (u, n) = (self.user.as_raw_fd(), self.net.as_raw_fd());
        let mut c = Command::new(prog);
        c.env_clear().env("PATH", "/usr/sbin:/usr/bin").stdout(Stdio::null()).stderr(Stdio::null());
        unsafe {
            c.pre_exec(move || {
                if libc::setns(u, libc::CLONE_NEWUSER) != 0 || libc::setns(n, libc::CLONE_NEWNET) != 0 {
                    return Err(std::io::Error::last_os_error());
                }
                keep_net_admin();
                Ok(())
            });
        }
        c
    }

    /// Gives the sandbox a network that looks like every other, with everything turned back until the person says yes.
    /// Returns the process that keeps it there. The wall first: without it there's no network at all.
    fn net_up(&self) -> Option<Child> {
        let mut nft = self.in_net(NFT).args(["-f", "-"]).stdin(Stdio::piped()).spawn().ok()?;
        nft.stdin.take()?.write_all(WALL.as_bytes()).ok()?;
        if !nft.wait().ok()?.success() {
            return None;
        }
        let mut anchor = self.in_net("/usr/bin/sleep");
        unsafe {
            anchor.pre_exec(|| {
                libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGKILL);
                Ok(())
            });
        }
        let mut a = anchor.arg("infinity").stdin(Stdio::null()).spawn().ok()?;
        let ok = Command::new(PASTA)
            .args(["--config-net", "--quiet", "-t", "none", "-u", "none", "-T", "none", "-U", "none", "--no-map-gw", "--dns-forward", DNS])
            .arg(a.id().to_string())
            .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
            .status().map(|s| s.success()).unwrap_or(false);
        if !ok {
            let _ = a.kill();
            let _ = a.wait();
            return None;
        }
        Some(a)
    }

    fn net_open(&self) -> bool {
        self.in_net(NFT).args(["delete", "table", "inet", "doodle"]).stdin(Stdio::null()).status().map(|s| s.success()).unwrap_or(false)
    }

    /// Takes away the empty folder that covers the real one.
    fn uncover(&self, path: &str) -> bool {
        let Ok(p) = CString::new(path) else { return false };
        let (u, m) = (self.user.as_raw_fd(), self.mnt.as_raw_fd());
        unsafe {
            let pid = libc::fork();
            if pid == 0 {
                // only calls that are safe after fork() in a program with threads
                let ok = libc::setns(u, libc::CLONE_NEWUSER) == 0 && libc::setns(m, libc::CLONE_NEWNS) == 0 && libc::umount2(p.as_ptr(), libc::MNT_DETACH | libc::UMOUNT_NOFOLLOW) == 0;
                libc::_exit(if ok { 0 } else { 1 });
            }
            let mut st = 0;
            pid > 0 && libc::waitpid(pid, &mut st, 0) == pid && libc::WIFEXITED(st) && libc::WEXITSTATUS(st) == 0
        }
    }

    /// Where a path really leads inside the sandbox. None: nowhere (then the folder it's in is tried).
    fn resolve(&self, path: &str) -> Option<String> {
        #[repr(C)]
        struct How {
            flags: u64,
            mode: u64,
            resolve: u64,
        }
        let c = CString::new(path).ok()?;
        let how = How { flags: (libc::O_PATH | libc::O_CLOEXEC) as u64, mode: 0, resolve: 0x10 }; // RESOLVE_IN_ROOT
        let fd = unsafe { libc::syscall(libc::SYS_openat2, self.root.as_raw_fd(), c.as_ptr(), &how as *const How, std::mem::size_of::<How>()) } as RawFd;
        if fd < 0 {
            return None;
        }
        let fd = unsafe { OwnedFd::from_raw_fd(fd) };
        std::fs::read_link(format!("/proc/self/fd/{}", fd.as_raw_fd())).ok().map(|p| p.to_string_lossy().into_owned())
    }

    fn in_docs(&self, path: &str) -> bool {
        let inside = |p: &str| p == self.docs || p.strip_prefix(self.docs.as_str()).is_some_and(|r| r.starts_with('/'));
        if let Some(p) = self.resolve(path) {
            return inside(&p);
        }
        match path.trim_end_matches('/').rsplit_once('/') {
            Some((dir, name)) if !dir.is_empty() => self.resolve(dir).is_some_and(|d| inside(&format!("{}/{name}", d.trim_end_matches('/')))),
            _ => false,
        }
    }
}

/// nft needs the right to change the network after it starts, whatever number the person has in there.
unsafe fn keep_net_admin() {
    #[repr(C)]
    struct Head {
        version: u32,
        pid: i32,
    }
    #[repr(C)]
    #[derive(Clone, Copy, Default)]
    struct Caps {
        effective: u32,
        permitted: u32,
        inheritable: u32,
    }
    const NET_ADMIN: u32 = 12;
    let h = Head { version: 0x2008_0522, pid: 0 };
    let mut c = [Caps::default(); 2];
    if libc::syscall(libc::SYS_capget, &h as *const _, c.as_mut_ptr()) == 0 {
        c[0].inheritable |= 1 << NET_ADMIN;
        libc::syscall(libc::SYS_capset, &h as *const _, c.as_ptr());
        libc::prctl(libc::PR_CAP_AMBIENT, libc::PR_CAP_AMBIENT_RAISE, NET_ADMIN as libc::c_ulong, 0, 0);
    }
}

// ---------------------------------------------------------------- answering the bell
#[derive(Clone, Copy, PartialEq)]
enum Is {
    Off,
    Unknown,
    Asking,
    Yes,
    No,
}

#[derive(Clone)]
enum Then {
    Go,
    Camera(String, i32),
}

struct Thing {
    name: &'static str,
    state: Mutex<(Is, Vec<(u64, Then)>)>,
}

struct Guard {
    bell: OwnedFd,
    walls: Walls,
    key: String,
    file: PathBuf,
    kind: String,
    things: [Thing; 4], // net, docs, devices, x11
}

/// Asks DoodleOS (which asks the person). No answer, no DoodleOS: no.
pub fn ask_person(key: &str, what: &str, file: &Path, kind: &str) -> bool {
    let run = paths::runtime().join("doodle");
    let read = |n: &str| std::fs::read_to_string(run.join(n)).map(|s| s.trim().to_string()).unwrap_or_default();
    let (Ok(port), token) = (read("port").parse::<u16>(), read("token")) else { return false };
    let body = serde_json::json!({"key": key, "perm": what, "path": file.to_string_lossy(), "kind": kind, "fresh": crate::ask_every_time()}).to_string();
    let go = || -> std::io::Result<serde_json::Value> {
        let mut s = TcpStream::connect(("127.0.0.1", port))?;
        s.set_read_timeout(Some(Duration::from_secs(900)))?; // questions wait for each other
        write!(s, "POST /api/open/app-ask HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {token}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len())?;
        let mut r = BufReader::new(s);
        let head = http::read_response_head(&mut r)?;
        let b = http::read_body(&mut r, &head, 1 << 16)?;
        Ok(serde_json::from_slice(&b).unwrap_or_default())
    };
    go().ok().and_then(|v| v.get("allow").and_then(|a| a.as_bool())).unwrap_or(false)
}

impl Guard {
    fn go_on(&self, id: u64) {
        let mut r = Resp { id, val: 0, error: 0, flags: 1 };
        ioctl(self.bell.as_raw_fd(), SEND, &mut r);
    }

    fn finish(&self, id: u64, then: Then, yes: bool) {
        match then {
            Then::Camera(path, flags) if yes => {
                // The camera's file can't be opened in the sandbox: it gets the open camera itself, only this one.
                let f = open_path(&path, flags & (libc::O_ACCMODE | libc::O_NONBLOCK) | libc::O_NOCTTY);
                match f {
                    Some(f) => {
                        let mut a = AddFd { id, flags: 2, srcfd: f.as_raw_fd() as u32, newfd: 0, newfd_flags: (flags & libc::O_CLOEXEC) as u32 };
                        ioctl(self.bell.as_raw_fd(), ADDFD, &mut a);
                    }
                    None => {
                        let e = std::io::Error::last_os_error().raw_os_error().unwrap_or(libc::EACCES);
                        let mut r = Resp { id, val: 0, error: -e, flags: 0 };
                        ioctl(self.bell.as_raw_fd(), SEND, &mut r);
                    }
                }
            }
            _ => self.go_on(id),
        }
    }

    fn need(self: &Arc<Self>, i: usize, id: u64, then: Then) {
        let mut s = self.things[i].state.lock().unwrap();
        match s.0 {
            Is::Off | Is::No => {
                drop(s);
                self.finish(id, then, false)
            }
            Is::Yes => {
                drop(s);
                self.finish(id, then, true)
            }
            Is::Asking => s.1.push((id, then)),
            Is::Unknown => {
                s.0 = Is::Asking;
                s.1.push((id, then));
                drop(s);
                let me = self.clone();
                std::thread::spawn(move || {
                    let what = me.things[i].name;
                    let mut yes = ask_person(&me.key, what, &me.file, &me.kind);
                    if yes && !me.give(i) {
                        notify("Close the program and open it again to use what you allowed.");
                        yes = false;
                    }
                    let mut s = me.things[i].state.lock().unwrap();
                    s.0 = if yes { Is::Yes } else { Is::No };
                    let waiting = std::mem::take(&mut s.1);
                    drop(s);
                    for (id, then) in waiting {
                        me.finish(id, then, yes);
                    }
                });
            }
        }
    }

    fn give(&self, i: usize) -> bool {
        match i {
            0 => self.walls.net_open(),
            1 => self.walls.uncover(&self.walls.docs),
            3 => self.walls.uncover("/tmp/.X11-unix"),
            _ => true,
        }
    }

    fn off(&self, i: usize) -> bool {
        self.things[i].state.lock().unwrap().0 == Is::Off
    }

    fn mem(&self, pid: u32, at: u64, buf: &mut [u8]) -> usize {
        let l = libc::iovec { iov_base: buf.as_mut_ptr() as *mut _, iov_len: buf.len() };
        let r = libc::iovec { iov_base: at as *mut _, iov_len: buf.len() };
        let n = unsafe { libc::process_vm_readv(pid as i32, &l, 1, &r, 1, 0) };
        if n > 0 { n as usize } else { 0 }
    }

    fn text(&self, pid: u32, at: u64) -> Option<String> {
        let mut out: Vec<u8> = Vec::new();
        while out.len() < 4096 {
            let from = at + out.len() as u64;
            let mut b = [0u8; 256];
            let most = (4096 - (from % 4096) as usize).min(256); // never across a page that may not be there
            let n = self.mem(pid, from, &mut b[..most]);
            if n == 0 {
                return None;
            }
            if let Some(z) = b[..n].iter().position(|c| *c == 0) {
                out.extend_from_slice(&b[..z]);
                return String::from_utf8(out).ok();
            }
            out.extend_from_slice(&b[..n]);
        }
        None
    }

    /// What the address of a connect() or sendto() asks for: the internet, the older display, or nothing special.
    fn address(&self, pid: u32, at: u64, len: u64) -> Option<usize> {
        let mut b = [0u8; 128];
        let n = self.mem(pid, at, &mut b[..(len as usize).min(128)]);
        what_address(&b[..n]).filter(|i| !self.off(*i))
    }

    fn path_need(&self, pid: u32, dir: i32, at: u64) -> Option<(usize, String)> {
        let p = self.text(pid, at)?;
        const BORING: [&str; 9] = ["/usr/", "/etc/", "/lib", "/proc", "/sys", "/opt/", "/run/", "/tmp/", "/var/"];
        let boring = |p: &str| BORING.iter().any(|b| p.starts_with(b));
        if p.is_empty() || boring(&p) {
            return None;
        }
        if is_camera(&p) {
            return (!self.off(2)).then_some((2, p));
        }
        if self.off(1) || p.starts_with("/dev/") {
            return None;
        }
        let full = if p.starts_with('/') {
            p
        } else {
            let base = std::fs::read_link(if dir == libc::AT_FDCWD { format!("/proc/{pid}/cwd") } else { format!("/proc/{pid}/fd/{dir}") }).ok()?.to_string_lossy().into_owned();
            if boring(&format!("{base}/")) {
                return None;
            }
            format!("{}/{p}", base.trim_end_matches('/'))
        };
        self.walls.in_docs(&full).then_some((1, full))
    }

    fn ring(self: &Arc<Self>, n: &Notif) {
        let a = n.data.args;
        let op = calls(n.data.arch).iter().find(|(nr, _)| *nr == n.data.nr as u32).map(|(_, o)| *o);
        let need = match op {
            Some(Op::Connect) => self.address(n.pid, a[1], a[2]).map(|i| (i, Then::Go)),
            Some(Op::Sendto) => self.address(n.pid, a[4], a[5]).map(|i| (i, Then::Go)),
            Some(Op::Socketcall) => {
                let mut b = [0u8; 24]; // six 32-bit words
                let got = self.mem(n.pid, a[1] & 0xffff_ffff, &mut b);
                let w = |i: usize| u32::from_le_bytes([b[i * 4], b[i * 4 + 1], b[i * 4 + 2], b[i * 4 + 3]]) as u64;
                if a[0] == 3 && got >= 12 {
                    self.address(n.pid, w(1), w(2)).map(|i| (i, Then::Go))
                } else if a[0] == 11 && got == 24 && w(4) != 0 {
                    self.address(n.pid, w(4), w(5)).map(|i| (i, Then::Go))
                } else {
                    None
                }
            }
            Some(op) => {
                let (dir, at, flags) = match op {
                    Op::Open => (libc::AT_FDCWD, a[0], a[1] as i32),
                    Op::Creat | Op::Mkdir => (libc::AT_FDCWD, a[0], 0),
                    Op::Openat => (a[0] as i32, a[1], a[2] as i32),
                    Op::Openat2 => {
                        let mut f = [0u8; 8];
                        self.mem(n.pid, a[2], &mut f);
                        (a[0] as i32, a[1], u64::from_le_bytes(f) as i32)
                    }
                    _ => (a[0] as i32, a[1], 0),
                };
                if flags & libc::O_PATH != 0 {
                    None // only a place, nothing is read
                } else {
                    self.path_need(n.pid, dir, at).map(|(i, p)| (i, if i == 2 { Then::Camera(p, flags) } else { Then::Go }))
                }
            }
            None => None,
        };
        // The process may have ended meanwhile, and its number belong to another one: then nothing of this is true.
        let mut id = n.id;
        if need.is_some() && ioctl(self.bell.as_raw_fd(), VALID, &mut id) != 0 {
            return;
        }
        match need {
            Some((i, then)) => self.need(i, n.id, then),
            None => self.go_on(n.id),
        }
    }

    fn listen(self: Arc<Self>) {
        loop {
            let mut n = Notif::default();
            if ioctl(self.bell.as_raw_fd(), RECV, &mut n) == 0 {
                self.ring(&n);
                continue;
            }
            match std::io::Error::last_os_error().raw_os_error() {
                Some(libc::EINTR) | Some(libc::ENOENT) => {}
                _ => return, // every program with the bell has ended
            }
        }
    }
}

/// 0: the internet, 3: the older display. This computer's own addresses need no question: in there, they are the sandbox's.
fn what_address(b: &[u8]) -> Option<usize> {
    if b.len() < 3 {
        return None;
    }
    match u16::from_le_bytes([b[0], b[1]]) as i32 {
        libc::AF_UNIX => {
            let p = if b[2] == 0 { &b[3..] } else { &b[2..] };
            p.starts_with(b"/tmp/.X11-unix/").then_some(3)
        }
        libc::AF_INET if b.len() >= 8 => (b[4] != 127 && b[4..8] != [0, 0, 0, 0]).then_some(0),
        libc::AF_INET6 if b.len() >= 24 => {
            let a = &b[8..24];
            let mapped = a[..10] == [0; 10] && a[10..12] == [0xff, 0xff];
            let own = a[..15] == [0; 15] && a[15] <= 1 || mapped && (a[12] == 127 || a[12..16] == [0, 0, 0, 0]);
            (!own).then_some(0)
        }
        _ => None,
    }
}

// ---------------------------------------------------------------- start
/// Starts bwrap with these arguments and stays next to it until it ends. `program` runs behind `doodle-open --guard`.
pub fn run(mut args: Vec<String>, program: &[String], ask: Ask, key: &str, file: &Path, kind: &str, docs: &Path, door: Option<crate::sound::Door>) -> ! {
    let mut two = [0; 2];
    let on: libc::c_int = 1;
    unsafe {
        if libc::socketpair(libc::AF_UNIX, libc::SOCK_SEQPACKET | libc::SOCK_CLOEXEC, 0, two.as_mut_ptr()) != 0 {
            notify("The program couldn't start.");
            std::process::exit(1);
        }
        libc::setsockopt(two[0], libc::SOL_SOCKET, libc::SO_PASSCRED, &on as *const _ as *const _, 4);
        libc::fcntl(two[1], libc::F_SETFD, 0);
    }
    let (mine, theirs) = (unsafe { OwnedFd::from_raw_fd(two[0]) }, unsafe { OwnedFd::from_raw_fd(two[1]) });
    let me = std::env::current_exe().map(|p| p.to_string_lossy().into_owned()).unwrap_or_else(|_| "/usr/bin/doodle-open".into());
    let what = format!("{}{}", if ask.net || ask.x11 { "s" } else { "" }, if ask.docs || ask.devices { "f" } else { "" });
    if ask.any() {
        args.extend(["--ro-bind", &me, "/run/doodle-guard", "--", "/run/doodle-guard", "--guard", &theirs.as_raw_fd().to_string(), &what].map(String::from));
    }
    args.push("--".into());
    args.extend(program.iter().cloned());
    let mut child = match Command::new("bwrap").args(&args).spawn() {
        Ok(c) => c,
        Err(e) => {
            notify(&format!("The program couldn't start: {e}"));
            std::process::exit(1);
        }
    };
    drop(theirs);
    let mut anchor = None;
    if let Some((bell, pid)) = ask.any().then(|| recv_fd(mine.as_raw_fd())).flatten() {
        if let Some(walls) = Walls::of(pid, docs) {
            if ask.net {
                anchor = walls.net_up();
            }
            let is = |on: bool| Mutex::new((if on { Is::Unknown } else { Is::Off }, Vec::new()));
            let g = Arc::new(Guard {
                bell, walls, key: key.into(), file: file.into(), kind: kind.into(),
                things: [Thing { name: "net", state: is(ask.net && anchor.is_some()) }, Thing { name: "docs", state: is(ask.docs) },
                         Thing { name: "devices", state: is(ask.devices) }, Thing { name: "x11", state: is(ask.x11) }],
            });
            std::thread::spawn(move || g.listen());
        }
    }
    unsafe { libc::write(mine.as_raw_fd(), b"1".as_ptr() as *const _, 1) };
    drop(mine);
    let st = child.wait();
    if let Some(mut a) = anchor {
        let _ = a.kill();
        let _ = a.wait();
    }
    drop(door);
    use std::os::unix::process::ExitStatusExt;
    std::process::exit(st.map(|s| s.code().unwrap_or(128 + s.signal().unwrap_or(0))).unwrap_or(1));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_sizes_match_the_kernel() {
        assert_eq!(std::mem::size_of::<Notif>(), 80);
        assert_eq!(std::mem::size_of::<Resp>(), 24);
        assert_eq!(std::mem::size_of::<AddFd>(), 24);
    }

    /// Runs the filter by hand: does it ring for this call?
    fn rings(f: &[libc::sock_filter], arch: u32, nr: u32, args: [u64; 6]) -> bool {
        let d = Data { nr: nr as i32, arch, ip: 0, args };
        let raw = unsafe { std::slice::from_raw_parts(&d as *const Data as *const u8, 64) };
        let (mut pc, mut a) = (0usize, 0u32);
        loop {
            let i = &f[pc];
            pc += 1;
            match i.code {
                0x20 => a = u32::from_le_bytes(raw[i.k as usize..i.k as usize + 4].try_into().unwrap()),
                0x15 => pc += if a == i.k { i.jt } else { i.jf } as usize,
                0x06 => return i.k == 0x7fc0_0000,
                c => panic!("{c:x}"),
            }
        }
    }

    #[test]
    fn the_filter_rings_for_the_right_calls() {
        let (both, socks, files) = (filter(true, true), filter(true, false), filter(false, true));
        for (arch, connect, sendto, openat, read) in [(X86_64, 42, 44, 257, 0), (I386, 362, 369, 295, 3), (AARCH64, 203, 206, 56, 63)] {
            assert!(rings(&both, arch, connect, [0; 6]) && rings(&socks, arch, connect, [0; 6]) && !rings(&files, arch, connect, [0; 6]));
            assert!(!rings(&both, arch, sendto, [0; 6]) && rings(&both, arch, sendto, [1, 2, 3, 0, 5, 16]) && rings(&both, arch, sendto, [1, 2, 3, 0, 5 << 32, 16]));
            assert!(rings(&both, arch, openat, [0; 6]) && !rings(&socks, arch, openat, [0; 6]) && rings(&files, arch, openat, [0; 6]));
            assert!(!rings(&both, arch, read, [1; 6]));
        }
        for (call, yes) in [(3, true), (11, true), (1, false), (9, false)] {
            assert_eq!(rings(&both, I386, 102, [call, 0, 0, 0, 0, 0]), yes);
        }
        assert!(!rings(&both, 0x1234, 42, [1; 6]));
    }

    #[test]
    fn addresses() {
        let v4 = |a: [u8; 4]| [&[2, 0, 1, 187][..], &a, &[0; 8]].concat();
        let v6 = |a: [u8; 16]| [&[10, 0, 1, 187, 0, 0, 0, 0][..], &a, &[0; 4]].concat();
        assert_eq!(what_address(&v4([1, 1, 1, 1])), Some(0));
        assert_eq!(what_address(&v4([169, 254, 53, 53])), Some(0));
        assert_eq!(what_address(&v4([127, 0, 0, 1])), None);
        assert_eq!(what_address(&v4([0, 0, 0, 0])), None);
        let mut a = [0u8; 16];
        assert_eq!(what_address(&v6(a)), None);
        a[15] = 1;
        assert_eq!(what_address(&v6(a)), None);
        a[0] = 0x20;
        assert_eq!(what_address(&v6(a)), Some(0));
        let mut m = [0u8; 16];
        m[10..].copy_from_slice(&[0xff, 0xff, 127, 0, 0, 1]);
        assert_eq!(what_address(&v6(m)), None);
        m[12] = 8;
        assert_eq!(what_address(&v6(m)), Some(0));
        assert_eq!(what_address(b"\x01\x00/tmp/.X11-unix/X0\0"), Some(3));
        assert_eq!(what_address(b"\x01\x00\0/tmp/.X11-unix/X0"), Some(3));
        assert_eq!(what_address(b"\x01\x00/run/user/1000/wayland-0\0"), None);
        assert_eq!(what_address(b"\x01"), None);
    }

    #[test]
    fn camera_names() {
        assert!(is_camera("/dev/video0") && is_camera("/dev/video12"));
        for bad in ["/dev/video", "/dev/video0/../sda", "/dev/videox", "/dev/sda", "dev/video0", "/dev/video0000"] {
            assert!(!is_camera(bad), "{bad}");
        }
    }
}
