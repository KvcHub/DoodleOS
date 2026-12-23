//! Shared by DoodleOS's Rust programs: where things live, who is at the other end of a socket, a small
//! HTTP/1.1 layer, Landlock (the kernel's file and network sandbox for unprivileged programs) and hashing.
pub mod http;
pub mod landlock;
pub mod paths;
pub mod peer;
pub mod vault;

use sha2::{Digest, Sha256};

/// Lowercase hex SHA-256 of a whole file, read in pieces.
pub fn sha256_file(path: &std::path::Path) -> std::io::Result<String> {
    use std::io::Read;
    let mut f = std::fs::File::open(path)?;
    let mut h = Sha256::new();
    let mut buf = vec![0u8; 1 << 16];
    loop {
        let n = f.read(&mut buf)?;
        if n == 0 {
            break;
        }
        h.update(&buf[..n]);
    }
    Ok(h.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

/// Lowercase hex SHA-256.
pub fn sha256_hex(data: &[u8]) -> String {
    let d = Sha256::digest(data);
    d.iter().map(|b| format!("{b:02x}")).collect()
}

/// Reads a JSON file; anything missing or broken reads as an empty object.
pub fn read_json(path: &std::path::Path) -> serde_json::Value {
    std::fs::read(path)
        .ok()
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or_else(|| serde_json::json!({}))
}

/// Writes a JSON file in one step (a reader never sees half of it).
pub fn write_json(path: &std::path::Path, v: &serde_json::Value) -> std::io::Result<()> {
    if let Some(d) = path.parent() {
        std::fs::create_dir_all(d)?;
    }
    use std::io::Write;
    use std::os::unix::fs::OpenOptionsExt;
    // Everything kept this way is private to the person (settings, App Check, quarantine records)
    let mut rnd = [0u8; 8];
    let _ = vault::random(&mut rnd);
    let hex: String = rnd.iter().map(|b| format!("{b:02x}")).collect();
    let mut tmp_os = path.as_os_str().to_os_string();
    tmp_os.push(format!(".tmp.{}.{hex}", std::process::id()));
    let tmp = std::path::PathBuf::from(tmp_os);
    let mut f = std::fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(&tmp)?;
    let res = (|| -> std::io::Result<()> {
        f.write_all(&serde_json::to_vec_pretty(v).unwrap_or_default())?;
        f.sync_all()?;
        Ok(())
    })();
    drop(f);
    if let Err(e) = res {
        let _ = std::fs::remove_file(&tmp);
        return Err(e);
    }
    if let Err(e) = std::fs::rename(&tmp, path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(e);
    }
    Ok(())
}

/// Settings › section, with the defaults doodled uses for the parts the Rust programs read.
pub fn settings(section: &str) -> serde_json::Value {
    let all = read_json(&paths::conf().join("settings.json"));
    let mut v = match section {
        "ai" => serde_json::json!({"enabled": true, "model": null, "vision": true, "idle_unload": 120, "apps_may_use_ai": true}),
        "antivirus" => serde_json::json!({"realtime": true}),
        _ => serde_json::json!({}),
    };
    if let (Some(base), Some(got)) = (v.as_object_mut(), all.get(section).and_then(|s| s.as_object())) {
        for (k, val) in got {
            base.insert(k.clone(), val.clone());
        }
    }
    v
}

#[cfg(test)]
mod tests {
    #[test]
    fn sha256_known_values() {
        assert_eq!(super::sha256_hex(b""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(super::sha256_hex(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    }

    #[test]
    fn state_files_are_private() {
        use std::os::unix::fs::PermissionsExt;
        let dir = std::env::temp_dir().join(format!("doodle-json-{}", std::process::id()));
        let f = dir.join("state.json");
        super::write_json(&f, &serde_json::json!({"a": 1})).unwrap();
        assert_eq!(std::fs::metadata(&f).unwrap().permissions().mode() & 0o777, 0o600);
        assert_eq!(super::read_json(&f)["a"], 1);
        std::fs::remove_dir_all(dir).unwrap();
    }
}
