//! Seamless DoodleOS boot splash handoff between Plymouth and the Wayland compositor.
//!
//! Invoked by `greetd.service`:
//!   * `boot-splash handoff` (`ExecStartPre`): clears stale UI-ready markers, ensures Plymouth's
//!     DoodleOS logo has been visible for at least 0.6s, then runs `plymouth deactivate` so
//!     Plymouth pauses and drops DRM master while keeping the logo pinned in the framebuffer.
//!   * `boot-splash done` (`ExecStartPost`): waits (via Linux `inotify` + 25ms polling, up to 12s)
//!     until `doodle-greeter` or `doodle-shell` signals readiness (`/run/user/*/doodle-ui-ready`
//!     or `/tmp/.doodle-greeter-ready`, with a 3.5s secondary fallback once a `/run/user/*/wayland-*`
//!     compositor socket appears), waits 120ms for the compositor's atomic frame commit, then
//!     runs `plymouth quit --retain-splash` and restores the VT text console cursor.

use std::fs;
use std::os::unix::fs::FileTypeExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

const MIN_VISIBLE_SECS: f64 = 0.6;
const MAX_WAIT: Duration = Duration::from_millis(12_000);
const WAYLAND_FALLBACK: Duration = Duration::from_millis(3_500);
const POLL_STEP: Duration = Duration::from_millis(25);
const COMMIT_SETTLE: Duration = Duration::from_millis(120);

const PLYMOUTH_PID_PATH: &str = "/run/plymouth/pid";
const PROC_UPTIME_PATH: &str = "/proc/uptime";
const VT_CURSOR_PATH: &str = "/sys/module/vt/parameters/global_cursor_default";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct ReadinessScan {
    ui_ready: bool,
    wayland_socket: bool,
}

fn is_regular_non_symlink(path: &Path) -> bool {
    fs::symlink_metadata(path)
        .map(|m| m.file_type().is_file())
        .unwrap_or(false)
}

fn clear_ready_markers_in(run_dir: &Path, tmp_dir: &Path) {
    let _ = fs::remove_file(run_dir.join("doodle-ui-ready"));
    let _ = fs::remove_file(tmp_dir.join(".doodle-greeter-ready"));
    if let Ok(entries) = fs::read_dir(run_dir.join("user")) {
        for entry in entries.flatten() {
            let _ = fs::remove_file(entry.path().join("doodle-ui-ready"));
        }
    }
}

fn scan_readiness_in(run_dir: &Path, tmp_dir: &Path) -> ReadinessScan {
    if is_regular_non_symlink(&run_dir.join("doodle-ui-ready"))
        || is_regular_non_symlink(&tmp_dir.join(".doodle-greeter-ready"))
    {
        return ReadinessScan {
            ui_ready: true,
            wayland_socket: true,
        };
    }

    let mut wayland_socket = false;
    if let Ok(users) = fs::read_dir(run_dir.join("user")) {
        for user_entry in users.flatten() {
            let user_dir = user_entry.path();
            if is_regular_non_symlink(&user_dir.join("doodle-ui-ready")) {
                return ReadinessScan {
                    ui_ready: true,
                    wayland_socket: true,
                };
            }
            if !wayland_socket {
                if let Ok(files) = fs::read_dir(&user_dir) {
                    for f in files.flatten() {
                        let name = f.file_name();
                        let Some(s) = name.to_str() else { continue };
                        if s.starts_with("wayland-") && !s.ends_with(".lock") {
                            if let Ok(meta) = fs::symlink_metadata(f.path()) {
                                if meta.file_type().is_socket() {
                                    wayland_socket = true;
                                    break;
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    ReadinessScan {
        ui_ready: false,
        wayland_socket,
    }
}

/// Parses field 22 (`starttime` in clock ticks) from `/proc/<pid>/stat`.
/// Uses the last `')'` delimiter so process names containing spaces or parentheses never shift fields.
fn parse_proc_start_ticks(stat_content: &str) -> Option<u64> {
    let rparen = stat_content.rfind(')')?;
    let after = stat_content.get(rparen + 1..)?;
    // Field 3 (`state`) is index 0 after `')'`, so field 22 (`starttime`) is index 19.
    after.split_whitespace().nth(19)?.parse::<u64>().ok()
}

/// Parses system uptime in seconds (first float in `/proc/uptime`).
fn parse_uptime_secs(uptime_content: &str) -> Option<f64> {
    let first = uptime_content.split_whitespace().next()?;
    let val = first.parse::<f64>().ok()?;
    if val.is_finite() && val >= 0.0 {
        Some(val)
    } else {
        None
    }
}

/// Computes remaining time to sleep so Plymouth has been visible for at least `min_secs`.
fn remaining_handoff_wait(stat_content: &str, uptime_content: &str, clk_tck: u64, min_secs: f64) -> Duration {
    if clk_tck == 0 || min_secs <= 0.0 {
        return Duration::ZERO;
    }
    let Some(start_ticks) = parse_proc_start_ticks(stat_content) else {
        return Duration::ZERO;
    };
    let Some(uptime) = parse_uptime_secs(uptime_content) else {
        return Duration::ZERO;
    };
    let start_secs = (start_ticks as f64) / (clk_tck as f64);
    let visible = uptime - start_secs;
    if visible < 0.0 {
        return Duration::ZERO;
    }
    let wait = min_secs - visible;
    if wait > 0.0 && wait <= min_secs {
        Duration::from_secs_f64(wait)
    } else {
        Duration::ZERO
    }
}

fn clock_ticks_per_sec() -> u64 {
    let v = unsafe { libc::sysconf(libc::_SC_CLK_TCK) };
    if v > 0 { v as u64 } else { 100 }
}

fn run_plymouth(args: &[&str]) -> bool {
    Command::new("plymouth")
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

#[cfg(target_os = "linux")]
struct InotifyWaiter {
    fd: libc::c_int,
}

#[cfg(target_os = "linux")]
impl InotifyWaiter {
    fn new() -> Option<Self> {
        let fd = unsafe { libc::inotify_init1(libc::IN_NONBLOCK | libc::IN_CLOEXEC) };
        if fd < 0 {
            None
        } else {
            Some(Self { fd })
        }
    }

    fn watch(&self, path: &Path) {
        use std::ffi::CString;
        use std::os::unix::ffi::OsStrExt;
        if let Ok(cpath) = CString::new(path.as_os_str().as_bytes()) {
            let mask = libc::IN_CREATE | libc::IN_MOVED_TO | libc::IN_CLOSE_WRITE | libc::IN_ATTRIB;
            unsafe {
                let _ = libc::inotify_add_watch(self.fd, cpath.as_ptr(), mask);
            }
        }
    }

    fn refresh_watches(&self, run_dir: &Path, tmp_dir: &Path) {
        self.watch(run_dir);
        self.watch(tmp_dir);
        let user_root = run_dir.join("user");
        self.watch(&user_root);
        if let Ok(entries) = fs::read_dir(&user_root) {
            for e in entries.flatten() {
                self.watch(&e.path());
            }
        }
    }

    fn wait_step(&self, step: Duration) {
        let ms = step.as_millis().min(i32::MAX as u128) as libc::c_int;
        let mut pfd = libc::pollfd {
            fd: self.fd,
            events: libc::POLLIN,
            revents: 0,
        };
        let r = unsafe { libc::poll(&mut pfd, 1, ms) };
        if r > 0 && (pfd.revents & libc::POLLIN) != 0 {
            let mut buf = [0u8; 2048];
            loop {
                let n = unsafe { libc::read(self.fd, buf.as_mut_ptr() as *mut libc::c_void, buf.len()) };
                if n <= 0 {
                    break;
                }
            }
        }
    }
}

#[cfg(target_os = "linux")]
impl Drop for InotifyWaiter {
    fn drop(&mut self) {
        if self.fd >= 0 {
            unsafe {
                let _ = libc::close(self.fd);
            }
        }
    }
}

fn wait_for_ui_in(run_dir: &Path, tmp_dir: &Path, max_wait: Duration, wayland_fallback: Duration, step: Duration) -> bool {
    let start = Instant::now();
    let mut wayland_since: Option<Instant> = None;

    #[cfg(target_os = "linux")]
    let waiter = InotifyWaiter::new();

    loop {
        #[cfg(target_os = "linux")]
        if let Some(ref w) = waiter {
            w.refresh_watches(run_dir, tmp_dir);
        }

        let scan = scan_readiness_in(run_dir, tmp_dir);
        if scan.ui_ready {
            return true;
        }
        let now = Instant::now();
        if scan.wayland_socket {
            let seen_at = *wayland_since.get_or_insert(now);
            if now.saturating_duration_since(seen_at) >= wayland_fallback {
                return false;
            }
        }

        let elapsed = now.saturating_duration_since(start);
        if elapsed >= max_wait {
            return false;
        }
        let rem = max_wait - elapsed;
        let wait = if let Some(seen_at) = wayland_since {
            let w_rem = wayland_fallback.saturating_sub(now.saturating_duration_since(seen_at));
            step.min(rem).min(w_rem)
        } else {
            step.min(rem)
        };

        #[cfg(target_os = "linux")]
        if let Some(ref w) = waiter {
            w.wait_step(wait);
            continue;
        }

        thread::sleep(wait);
    }
}

fn cmd_handoff() {
    clear_ready_markers_in(Path::new("/run"), Path::new("/tmp"));
    if !run_plymouth(&["--ping"]) {
        return;
    }

    if let Ok(raw_pid) = fs::read_to_string(PLYMOUTH_PID_PATH) {
        if let Ok(pid) = raw_pid.trim().parse::<u32>() {
            let stat_path = PathBuf::from(format!("/proc/{pid}/stat"));
            if let (Ok(stat), Ok(uptime)) = (fs::read_to_string(stat_path), fs::read_to_string(PROC_UPTIME_PATH)) {
                let wait = remaining_handoff_wait(&stat, &uptime, clock_ticks_per_sec(), MIN_VISIBLE_SECS);
                if !wait.is_zero() {
                    thread::sleep(wait);
                }
            }
        }
    }

    let _ = run_plymouth(&["deactivate"]);
}

fn cmd_done() {
    if run_plymouth(&["--ping"]) {
        let ready = wait_for_ui_in(Path::new("/run"), Path::new("/tmp"), MAX_WAIT, WAYLAND_FALLBACK, POLL_STEP);
        if ready {
            thread::sleep(COMMIT_SETTLE);
            let _ = run_plymouth(&["quit", "--retain-splash"]);
        } else {
            // UI did not report ready before timeout: release Plymouth cleanly so the framebuffer is never stuck.
            let _ = run_plymouth(&["quit"]);
        }
    }
    let _ = fs::write(VT_CURSOR_PATH, b"1\n");
}

fn main() {
    match std::env::args().nth(1).as_deref() {
        Some("handoff") => cmd_handoff(),
        Some("done") => cmd_done(),
        _ => {}
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::net::UnixListener;

    fn temp_sandbox(tag: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "doodle-splash-test-{tag}-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir_all(dir.join("run/user/1000")).unwrap();
        fs::create_dir_all(dir.join("run/user/112")).unwrap();
        fs::create_dir_all(dir.join("tmp")).unwrap();
        dir
    }

    #[test]
    fn parses_proc_stat_even_with_spaces_and_parens_in_comm() {
        let stat = "184 (plymouth (boot) d) S 1 184 184 0 -1 4194560 412 0 3 0 4 2 0 0 20 0 1 0 145 18219008 980 18446744073709551615 0 0 0 0 0 0 0 0 0 0 0 0 17 1 0 0 0 0 0";
        assert_eq!(parse_proc_start_ticks(stat), Some(145));
        assert_eq!(parse_uptime_secs("1.70 5.12\n"), Some(1.70));

        // Started at 1.45s, uptime 1.70s -> visible 0.25s -> needs 0.35s more to reach 0.60s.
        let w = remaining_handoff_wait(stat, "1.70 5.12\n", 100, 0.6);
        assert!((w.as_secs_f64() - 0.35).abs() < 1e-6, "got {w:?}");

        // Already visible >= 0.6s -> zero wait.
        assert_eq!(remaining_handoff_wait(stat, "2.50 8.00\n", 100, 0.6), Duration::ZERO);
    }

    #[test]
    fn clears_stale_markers_and_detects_ready_files_ignoring_symlinks() {
        let root = temp_sandbox("markers");
        let run_dir = root.join("run");
        let tmp_dir = root.join("tmp");

        let user_ready = run_dir.join("user/1000/doodle-ui-ready");
        let greeter_ready = tmp_dir.join(".doodle-greeter-ready");
        fs::write(&user_ready, b"ok").unwrap();
        fs::write(&greeter_ready, b"ok").unwrap();
        assert!(scan_readiness_in(&run_dir, &tmp_dir).ui_ready);

        clear_ready_markers_in(&run_dir, &tmp_dir);
        assert!(!user_ready.exists());
        assert!(!greeter_ready.exists());
        assert!(!scan_readiness_in(&run_dir, &tmp_dir).ui_ready);

        // A symlink in /tmp/.doodle-greeter-ready must never be trusted as a readiness marker.
        let target = root.join("target");
        fs::write(&target, b"fake").unwrap();
        std::os::unix::fs::symlink(&target, &greeter_ready).unwrap();
        assert!(!scan_readiness_in(&run_dir, &tmp_dir).ui_ready);

        clear_ready_markers_in(&run_dir, &tmp_dir);
        assert!(!greeter_ready.exists());
        assert!(target.exists());

        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn wait_wakes_immediately_when_ui_ready_appears() {
        let root = temp_sandbox("wakeup");
        let run_dir = root.join("run");
        let tmp_dir = root.join("tmp");

        let run_clone = run_dir.clone();
        let writer = thread::spawn(move || {
            thread::sleep(Duration::from_millis(60));
            fs::write(run_clone.join("user/112/doodle-ui-ready"), b"1").unwrap();
        });

        let t0 = Instant::now();
        let ready = wait_for_ui_in(
            &run_dir,
            &tmp_dir,
            Duration::from_secs(3),
            Duration::from_secs(2),
            Duration::from_millis(20),
        );
        writer.join().unwrap();
        assert!(ready);
        assert!(t0.elapsed() < Duration::from_millis(600));

        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn wayland_socket_triggers_secondary_fallback_timeout() {
        let root = temp_sandbox("wayland-fallback");
        let run_dir = root.join("run");
        let tmp_dir = root.join("tmp");

        let sock_path = run_dir.join("user/1000/wayland-0");
        let _listener = UnixListener::bind(&sock_path).unwrap();
        assert!(scan_readiness_in(&run_dir, &tmp_dir).wayland_socket);

        let t0 = Instant::now();
        let ready = wait_for_ui_in(
            &run_dir,
            &tmp_dir,
            Duration::from_secs(5),
            Duration::from_millis(120),
            Duration::from_millis(20),
        );
        let elapsed = t0.elapsed();
        assert!(!ready);
        assert!(elapsed >= Duration::from_millis(100) && elapsed < Duration::from_millis(900));

        fs::remove_dir_all(&root).unwrap();
    }
}
