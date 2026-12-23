//! Sound for a program in the sandbox. It never gets this computer's sound system itself, because everything there is one door:
//! playing, the microphone, other programs' sound, the camera's picture. It gets a door of its own that only knows how to play
//! (the PulseAudio protocol, which nearly every program speaks). Each request that goes through is looked at here, outside:
//!   * playing and its own volume go on to the sound system,
//!   * recording waits until the person has answered (guard.rs), while the program's other sound keeps playing. Getting ready to
//!     record, without starting, is no question: Wine does that with every microphone when a program only wants to play,
//!   * everything else (loading modules, other programs' streams, the computer's settings) is turned down.
use std::io::{Read, Write};
use std::os::unix::fs::PermissionsExt;
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::PathBuf;
use std::sync::{Arc, Mutex};

const RECORD: u32 = 5; // CREATE_RECORD_STREAM (pulsecore/native-common.h)
const HOLD: u32 = 58; // CORK_RECORD_STREAM: stops one for a while, or lets it start
/// What a program that plays sound needs, by number: streams of its own, asking what there is, its own volume and name.
const FINE: [u32; 41] = [
    3, 4, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 21, 22, 23, 24, 29, 30, 35, 37, 41, 42, 43, 46, 47, 57, 59, 60, 69, 72, 73, 74, 75, 80, 81, 82, 83, 84,
];
const ACCESS: u32 = 1; // "Access denied"
const CONTROL: u32 = 0xffff_ffff;
const BIGGEST: usize = 16 << 20; // the protocol's own limit for one packet

/// Answers whether the program may record now. May take as long as the person does.
pub type Mic = Arc<dyn Fn() -> bool + Send + Sync>;

pub struct Door {
    pub path: PathBuf,
}

impl Drop for Door {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.path);
    }
}

/// Opens the door, before the sandbox starts. None: this computer has no sound system running.
pub fn door(mic: Mic) -> Option<Door> {
    let rt = doodle_common::paths::runtime();
    let real = rt.join("pulse/native");
    if !real.exists() {
        return None;
    }
    let dir = rt.join("doodle/sound");
    std::fs::create_dir_all(&dir).ok()?;
    let _ = std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o700));
    for f in std::fs::read_dir(&dir).into_iter().flatten().flatten() {
        // left behind by one that was stopped the hard way
        if !std::path::Path::new("/proc").join(f.file_name()).exists() {
            let _ = std::fs::remove_file(f.path());
        }
    }
    let path = dir.join(std::process::id().to_string());
    let _ = std::fs::remove_file(&path);
    let l = UnixListener::bind(&path).ok()?;
    std::thread::spawn(move || {
        for c in l.incoming().flatten() {
            let (real, mic) = (real.clone(), mic.clone());
            std::thread::spawn(move || {
                if let Ok(s) = UnixStream::connect(&real) {
                    pass(c, s, mic);
                }
            });
        }
    });
    Some(Door { path })
}

/// One packet: 20 bytes that say how long it is and which stream it's for, then that much.
fn packet(s: &mut UnixStream) -> Option<Vec<u8>> {
    let mut b = vec![0u8; 20];
    s.read_exact(&mut b).ok()?;
    let len = word(&b, 0)? as usize;
    if len > BIGGEST {
        return None;
    }
    b.resize(20 + len, 0);
    s.read_exact(&mut b[20..]).ok()?;
    Some(b)
}

fn word(b: &[u8], at: usize) -> Option<u32> {
    b.get(at..at + 4).map(|w| u32::from_be_bytes([w[0], w[1], w[2], w[3]]))
}

/// The request in a packet: its number and its tag. None: it isn't one.
fn request(p: &[u8]) -> Option<(u32, u32)> {
    let n = |at: usize| if p.get(at) == Some(&b'L') { word(p, at + 1) } else { None };
    Some((n(20)?, n(25)?))
}

/// Whether this request makes sound from the microphone flow. What can't be read counts as yes.
fn starts_recording(p: &[u8], what: u32) -> bool {
    let quiet = |at: Option<usize>| at.and_then(|a| p.get(a)) == Some(&b'1');
    if what == HOLD {
        return !quiet((p.get(30) == Some(&b'L')).then_some(35)); // which stream, then: stop it?
    }
    // sample format (7 bytes), channels (2 + one each), which source: its number and its name or none, buffer size, then: stopped?
    let at = || {
        if p.get(30) != Some(&b'a') || p.get(37) != Some(&b'm') {
            return None;
        }
        let i = 39 + *p.get(38)? as usize;
        if p.get(i) != Some(&b'L') {
            return None;
        }
        let i = match p.get(i + 5)? {
            b'N' => i + 6,
            b't' => i + 6 + p.get(i + 6..)?.iter().position(|c| *c == 0)? + 1,
            _ => return None,
        };
        (p.get(i) == Some(&b'L')).then_some(i + 5)
    };
    !quiet(at())
}

/// Programs say which process they are, for the list of what's using sound. In the sandbox they only know a number that means
/// nothing out here (or make one up), and the badge that shows who is listening would miss them: the true one goes in.
fn true_number(p: &mut Vec<u8>) {
    const KEY: &[u8] = b"tapplication.process.id\0L";
    let mine = format!("{}\0", std::process::id()).into_bytes();
    let mut from = 30;
    while let Some(i) = p.get(from..).and_then(|b| b.windows(KEY.len()).position(|w| w == KEY)) {
        let at = from + i + KEY.len(); // its length, then x, its length again, and the text
        let (Some(len), Some(b'x')) = (word(p, at), p.get(at + 4)) else { return };
        let end = at + 9 + len as usize;
        if len > 64 || end > p.len() {
            return;
        }
        let n = (mine.len() as u32).to_be_bytes();
        p.splice(at..end, [&n[..], b"x", &n[..], &mine[..]].concat());
        from = at + 9 + mine.len();
    }
    let n = (p.len() - 20) as u32;
    p[..4].copy_from_slice(&n.to_be_bytes());
}

fn no(tag: u32) -> Vec<u8> {
    let mut p = Vec::with_capacity(35);
    for w in [15, CONTROL, 0, 0, 0] {
        p.extend(u32::to_be_bytes(w));
    }
    for w in [0, tag, ACCESS] {
        p.push(b'L');
        p.extend(u32::to_be_bytes(w));
    }
    p
}

fn pass(mut program: UnixStream, mut sound: UnixStream, mic: Mic) {
    let (Ok(mut from_sound), Ok(p2), Ok(s2)) = (sound.try_clone(), program.try_clone(), sound.try_clone()) else { return };
    let to_program = Arc::new(Mutex::new(p2));
    let to_sound = Arc::new(Mutex::new(s2));
    let back = to_program.clone();
    std::thread::spawn(move || {
        while let Some(p) = packet(&mut from_sound) {
            if back.lock().unwrap().write_all(&p).is_err() {
                break;
            }
        }
        let _ = from_sound.shutdown(std::net::Shutdown::Both);
        let _ = back.lock().unwrap().shutdown(std::net::Shutdown::Both);
    });
    while let Some(mut p) = packet(&mut program) {
        let control = word(&p, 4) == Some(CONTROL);
        if control {
            true_number(&mut p);
        }
        let ok = if !control {
            to_sound.lock().unwrap().write_all(&p) // sound for one of its streams
        } else {
            match request(&p) {
                Some((n @ (RECORD | HOLD), tag)) if starts_recording(&p, n) => {
                    let (mic, s, back) = (mic.clone(), to_sound.clone(), to_program.clone());
                    std::thread::spawn(move || {
                        let _ = if mic() { s.lock().unwrap().write_all(&p) } else { back.lock().unwrap().write_all(&no(tag)) };
                    });
                    Ok(())
                }
                Some((n, _)) if n == RECORD || n == HOLD || FINE.contains(&n) => to_sound.lock().unwrap().write_all(&p),
                Some((_, tag)) => to_program.lock().unwrap().write_all(&no(tag)),
                None => break, // not a request at all
            }
        };
        if ok.is_err() {
            break;
        }
    }
    let _ = sound.shutdown(std::net::Shutdown::Both);
    let _ = program.shutdown(std::net::Shutdown::Both);
    let _ = sound.flush();
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ask(n: u32, tag: u32) -> Vec<u8> {
        let mut p = no(tag);
        p[21..25].copy_from_slice(&n.to_be_bytes());
        p
    }

    fn through(mic: bool, send: &[Vec<u8>], back: usize) -> (Vec<(u32, u32)>, Vec<(u32, u32)>) {
        let (mut me, program) = UnixStream::pair().unwrap();
        let (mut server, sound) = UnixStream::pair().unwrap();
        std::thread::spawn(move || pass(program, sound, Arc::new(move || mic)));
        for p in send {
            me.write_all(p).unwrap();
        }
        let got_back = (0..back).map(|_| request(&packet(&mut me).unwrap()).unwrap()).collect();
        let got = (0..send.len() - back).map(|_| request(&packet(&mut server).unwrap()).unwrap()).collect();
        (got, got_back)
    }

    #[test]
    fn playing_goes_through_and_modules_do_not() {
        let (sound, back) = through(false, &[ask(8, 0), ask(3, 1), ask(51, 2), ask(45, 3), ask(999, 4)], 3);
        assert_eq!(sound, [(8, 0), (3, 1)]);
        assert_eq!(back, [(0, 2), (0, 3), (0, 4)]);
    }

    #[test]
    fn recording_needs_a_yes() {
        assert_eq!(through(false, &[ask(5, 7)], 1).1, [(0, 7)]);
        assert_eq!(through(true, &[ask(5, 7)], 0).0, [(5, 7)]);
    }

    /// CREATE_RECORD_STREAM as libpulse writes it, two channels.
    fn record(name: Option<&str>, stopped: bool) -> Vec<u8> {
        let mut p = ask(5, 7)[..30].to_vec();
        p.extend([b'a', 3, 2, 0, 0, 0xbb, 0x80, b'm', 2, 1, 2, b'L', 0xff, 0xff, 0xff, 0xff]);
        match name {
            Some(n) => p.extend([b"t", n.as_bytes(), b"\0"].concat()),
            None => p.push(b'N'),
        }
        p.extend([b'L', 0, 0, 0x10, 0, if stopped { b'1' } else { b'0' }, b'L', 0, 0, 0, 0]);
        let n = (p.len() - 20) as u32;
        p[..4].copy_from_slice(&n.to_be_bytes());
        p
    }

    fn hold(stop: bool) -> Vec<u8> {
        let mut p = ask(58, 9)[..30].to_vec();
        p.extend([b'L', 0, 0, 0, 1, if stop { b'1' } else { b'0' }]);
        p[..4].copy_from_slice(&16u32.to_be_bytes());
        p
    }

    #[test]
    fn getting_ready_is_no_question_but_starting_is() {
        for name in [None, Some("mic"), Some("")] {
            assert_eq!(through(false, &[record(name, true)], 0).0, [(5, 7)]);
            assert_eq!(through(false, &[record(name, false)], 1).1, [(0, 7)]);
            assert_eq!(through(true, &[record(name, false)], 0).0, [(5, 7)]);
        }
        assert_eq!(through(false, &[hold(true)], 0).0, [(58, 9)]);
        assert_eq!(through(false, &[hold(false)], 1).1, [(0, 9)]);
        for cut in 30..record(Some("mic"), true).len() - 6 {
            assert!(starts_recording(&record(Some("mic"), true)[..cut], RECORD), "{cut}");
        }
    }

    #[test]
    fn the_true_number_goes_in() {
        let prop = |k: &[u8], v: &[u8]| [b"t", k, b"\0L", &(v.len() as u32).to_be_bytes()[..], b"x", &(v.len() as u32).to_be_bytes()[..], v].concat();
        let whole = |pid: &[u8]| {
            let mut p = ask(9, 1)[..30].to_vec();
            p.extend([b"P".to_vec(), prop(b"application.name", b"Notes\0"), prop(b"application.process.id", pid), prop(b"window.x11.display", b":0\0"), b"N".to_vec()].concat());
            let n = (p.len() - 20) as u32;
            p[..4].copy_from_slice(&n.to_be_bytes());
            p
        };
        let me = format!("{}\0", std::process::id()).into_bytes();
        for said in [&b"3\0"[..], b"4194304\0", b""] {
            let mut p = whole(said);
            true_number(&mut p);
            assert_eq!(p, whole(&me));
        }
        for n in 30..whole(b"3\0").len() {
            true_number(&mut whole(b"3\0")[..n].to_vec()); // cut off anywhere: no crash
        }
    }

    #[test]
    fn junk_ends_the_connection() {
        let (mut me, program) = UnixStream::pair().unwrap();
        let (_server, sound) = UnixStream::pair().unwrap();
        std::thread::spawn(move || pass(program, sound, Arc::new(|| true)));
        me.write_all(&[0, 0, 0, 3, 0xff, 0xff, 0xff, 0xff, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3]).unwrap();
        let mut b = [0u8; 1];
        assert_eq!(me.read(&mut b).unwrap(), 0);
    }
}
