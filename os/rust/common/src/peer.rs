//! Who is at the other end of a Unix socket.
//!
//! The kernel tells us the process id and user (SO_PEERCRED) and, since Linux 6.5, hands us a pidfd for that
//! exact process (SO_PEERPIDFD). Process ids get reused, so whatever we read from /proc/<pid> is only trusted
//! if the pidfd still refers to a living process afterwards: a recycled id fails that check.
use std::fs;
use std::os::fd::{AsRawFd, FromRawFd, OwnedFd};
use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};

const SO_PEERPIDFD: libc::c_int = 77;

pub struct Peer {
    pub pid: i32,
    pub uid: u32,
    pidfd: Option<OwnedFd>,
}

impl Peer {
    pub fn of(s: &UnixStream) -> std::io::Result<Peer> {
        let fd = s.as_raw_fd();
        let mut cred: libc::ucred = unsafe { std::mem::zeroed() };
        let mut len = std::mem::size_of::<libc::ucred>() as libc::socklen_t;
        let r = unsafe {
            libc::getsockopt(fd, libc::SOL_SOCKET, libc::SO_PEERCRED, &mut cred as *mut _ as *mut libc::c_void, &mut len)
        };
        if r != 0 {
            return Err(std::io::Error::last_os_error());
        }
        let mut pfd: libc::c_int = -1;
        let mut l2 = std::mem::size_of::<libc::c_int>() as libc::socklen_t;
        let r = unsafe { libc::getsockopt(fd, libc::SOL_SOCKET, SO_PEERPIDFD, &mut pfd as *mut _ as *mut libc::c_void, &mut l2) };
        let pidfd = if r == 0 && pfd >= 0 {
            Some(unsafe { OwnedFd::from_raw_fd(pfd) })
        } else {
            // Older kernels: open one now. Nearly as good (the window is the time since connect()).
            let f = unsafe { libc::syscall(libc::SYS_pidfd_open, cred.pid, 0) } as libc::c_int;
            if f >= 0 {
                Some(unsafe { OwnedFd::from_raw_fd(f) })
            } else {
                None
            }
        };
        Ok(Peer { pid: cred.pid, uid: cred.uid, pidfd })
    }

    /// Is this still the process that connected? Ask after reading anything from /proc/<pid>.
    pub fn still_there(&self) -> bool {
        match &self.pidfd {
            Some(fd) => unsafe {
                libc::syscall(libc::SYS_pidfd_send_signal, fd.as_raw_fd(), 0, std::ptr::null::<libc::siginfo_t>(), 0) == 0
            },
            None => false,
        }
    }

    pub fn same_user(&self) -> bool {
        self.uid == unsafe { libc::getuid() }
    }

    pub fn exe(&self) -> Option<PathBuf> {
        fs::read_link(format!("/proc/{}/exe", self.pid)).ok()
    }

    pub fn cmdline(&self) -> Option<Vec<String>> {
        let b = fs::read(format!("/proc/{}/cmdline", self.pid)).ok()?;
        Some(b.split(|c| *c == 0).filter(|a| !a.is_empty()).map(|a| String::from_utf8_lossy(a).into_owned()).collect())
    }

    /// Safely reads a small regular file (<= 64 KiB) inside the process's root without following symlinks or blocking on FIFOs.
    pub fn root_file(&self, rel: &str) -> Option<String> {
        use std::ffi::CString;
        use std::io::Read;
        use std::os::unix::ffi::OsStrExt;
        let p = PathBuf::from(format!("/proc/{}/root/{}", self.pid, rel.trim_start_matches('/')));
        let c = CString::new(p.as_os_str().as_bytes()).ok()?;
        let fd = unsafe { libc::open(c.as_ptr(), libc::O_RDONLY | libc::O_NONBLOCK | libc::O_NOFOLLOW | libc::O_CLOEXEC) };
        if fd < 0 {
            return None;
        }
        let f = unsafe { fs::File::from_raw_fd(fd) };
        let mut st: libc::stat = unsafe { std::mem::zeroed() };
        if unsafe { libc::fstat(f.as_raw_fd(), &mut st) } != 0 {
            return None;
        }
        if (st.st_mode & libc::S_IFMT) != libc::S_IFREG || st.st_size < 0 || st.st_size > 65536 {
            return None;
        }
        let mut s = String::new();
        f.take(65536).read_to_string(&mut s).ok()?;
        Some(s)
    }

    pub fn cgroup(&self) -> Option<String> {
        fs::read_to_string(format!("/proc/{}/cgroup", self.pid)).ok()
    }
}

/// The app at the other end: ("flatpak:<id>" | "doodle:<id>" | "doodle-dev:<id>" | "exe:<program>", a name).
/// None when it can't be told, or the process changed while we looked.
pub fn identify(p: &Peer) -> Option<(String, String)> {
    let found = identify_unchecked(p)?;
    if p.still_there() {
        Some(found)
    } else {
        None
    }
}

fn identify_unchecked(p: &Peer) -> Option<(String, String)> {
    if let Some(info) = p.root_file(".flatpak-info") {
        if let Some(id) = info.lines().find_map(|l| l.strip_prefix("name=")) {
            let id = id.trim().to_string();
            let esc_id = id.replace('-', "\\x2d");
            let cg_ok = p.cgroup().map(|c| {
                c.contains(&format!("app-flatpak-{id}-")) || c.contains(&format!("app-flatpak-{esc_id}-"))
            }).unwrap_or(false);
            if valid_id(&id) && cg_ok {
                let short = id.rsplit('.').next().unwrap_or(&id).to_string();
                return Some((format!("flatpak:{id}"), short));
            }
        }
    }
    let exe = p.exe()?;
    if let Some((key, name)) = doodle_app(&exe, &p.cmdline().unwrap_or_default()) {
        return Some((key, name));
    }
    let name = exe.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    Some((format!("exe:{}", exe.display()), name))
}

/// A DoodleOS SDK app's host: python3 /usr/bin/doodle-run --host <id> [--dev <folder>] -- …
pub fn doodle_app(exe: &Path, argv: &[String]) -> Option<(String, String)> {
    let base = exe.file_name()?.to_string_lossy();
    if exe.parent() != Some(Path::new("/usr/bin")) || !base.starts_with("python3") || argv.len() < 4 || argv[2] != "--host" {
        return None;
    }
    let allowed: Vec<String> = std::iter::once("/usr/bin/doodle-run".to_string())
        .chain(std::env::var("DOODLE_RUN_BIN").unwrap_or_default().split(':').filter(|s| !s.is_empty()).map(String::from))
        .collect();
    if !allowed.contains(&argv[1]) || !valid_id(&argv[3]) {
        return None;
    }
    let dev = argv.len() > 5 && argv[4] == "--dev";
    let short = argv[3].rsplit('.').next().unwrap_or(&argv[3]).to_string();
    Some((format!("{}:{}", if dev { "doodle-dev" } else { "doodle" }, argv[3]), short))
}

/// Reverse-DNS app ids: letters, digits, _ and - in dot-separated parts, at least two parts.
pub fn valid_id(id: &str) -> bool {
    let parts: Vec<&str> = id.split('.').collect();
    id.len() <= 200
        && parts.len() >= 2
        && parts.iter().all(|p| {
            !p.is_empty()
                && p.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
                && !p.starts_with(|c: char| c.is_ascii_digit())
        })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ids() {
        assert!(valid_id("com.example.Notes"));
        assert!(valid_id("org.gnome.Epiphany"));
        assert!(!valid_id("com"));
        assert!(!valid_id("com..x"));
        assert!(!valid_id("com.example/../x"));
        assert!(!valid_id("1com.example"));
    }

    #[test]
    fn doodle_hosts() {
        let exe = Path::new("/usr/bin/python3.13");
        let a = |v: &[&str]| v.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        assert_eq!(doodle_app(exe, &a(&["python3", "/usr/bin/doodle-run", "--host", "com.example.Notes", "--"])),
                   Some(("doodle:com.example.Notes".into(), "Notes".into())));
        assert_eq!(doodle_app(exe, &a(&["python3", "/usr/bin/doodle-run", "--host", "com.example.Notes", "--dev", "/x"])),
                   Some(("doodle-dev:com.example.Notes".into(), "Notes".into())));
        assert_eq!(doodle_app(exe, &a(&["python3", "/tmp/doodle-run", "--host", "com.example.Notes"])), None);
        assert_eq!(doodle_app(Path::new("/usr/bin/bash"), &a(&["bash", "/usr/bin/doodle-run", "--host", "com.example.Notes"])), None);
        assert_eq!(doodle_app(Path::new("/tmp/python3"), &a(&["python3", "/usr/bin/doodle-run", "--host", "com.example.Notes", "--"])), None);
    }
}
