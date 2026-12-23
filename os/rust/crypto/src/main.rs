//! Native hardware-accelerated cryptography helper for DoodleOS (`doodle-crypto`).
//!
//! Links directly to OpenSSL's `libcrypto` (`#[link(name = "crypto")]`) using `libc` FFI so
//! builds are 100% offline, reproducible, and AES-NI / ARMv8-CE accelerated.
//!
//! Subcommands (JSON stdin -> JSON stdout, byte-for-byte compatible with `tunnel.py` and `crypto.js`):
//!   * `pairing-keys`: `{"code": "...", "salt": "..."}` -> `{"channel": "<32-hex>", "key_b64": "<b64>"}`
//!   * `short-key`:    `{"room": "...", "secret": "...", "domain": "..."}` -> `{"key_b64": "<b64>"}`
//!   * `seal-json`:    `{"key_b64": "...", "aad": "...", "data": "..."}` -> `{"envelope": "<b64>"}`
//!   * `unseal-json`:  `{"key_b64": "...", "aad": "...", "envelope": "..."}` -> `{"data": "<utf8-json>"}`

use libc::{c_char, c_int, c_uchar, c_void, size_t};
use serde_json::{json, Value};
use std::io::Read;
use std::ptr::{null, null_mut};

const SCRYPT_N: u64 = 16_384;
const SCRYPT_R: u64 = 8;
const SCRYPT_P: u64 = 1;
const SCRYPT_MAXMEM: u64 = 64 * 1024 * 1024;
const PBKDF2_ROUNDS: c_int = 200_000;

const AES_KEY_LEN: usize = 32;
const GCM_IV_LEN: usize = 12;
const GCM_TAG_LEN: usize = 16;

const EVP_CTRL_AEAD_SET_IVLEN: c_int = 0x9;
const EVP_CTRL_AEAD_GET_TAG: c_int = 0x10;
const EVP_CTRL_AEAD_SET_TAG: c_int = 0x11;

#[repr(C)]
struct EvpCipherCtx {
    _opaque: [u8; 0],
}

#[repr(C)]
struct EvpCipher {
    _opaque: [u8; 0],
}

#[repr(C)]
struct EvpMd {
    _opaque: [u8; 0],
}

#[repr(C)]
struct Engine {
    _opaque: [u8; 0],
}

#[link(name = "crypto")]
extern "C" {
    fn EVP_PBE_scrypt(
        pass: *const c_char,
        passlen: size_t,
        salt: *const c_uchar,
        saltlen: size_t,
        n: u64,
        r: u64,
        p: u64,
        maxmem: u64,
        key: *mut c_uchar,
        keylen: size_t,
    ) -> c_int;

    fn PKCS5_PBKDF2_HMAC(
        pass: *const c_char,
        passlen: c_int,
        salt: *const c_uchar,
        saltlen: c_int,
        iter: c_int,
        digest: *const EvpMd,
        keylen: c_int,
        out: *mut c_uchar,
    ) -> c_int;

    fn EVP_sha256() -> *const EvpMd;
    fn EVP_aes_256_gcm() -> *const EvpCipher;

    fn EVP_CIPHER_CTX_new() -> *mut EvpCipherCtx;
    fn EVP_CIPHER_CTX_free(ctx: *mut EvpCipherCtx);
    fn EVP_CIPHER_CTX_ctrl(ctx: *mut EvpCipherCtx, type_: c_int, arg: c_int, ptr: *mut c_void) -> c_int;

    fn EVP_EncryptInit_ex(
        ctx: *mut EvpCipherCtx,
        cipher: *const EvpCipher,
        impl_: *mut Engine,
        key: *const c_uchar,
        iv: *const c_uchar,
    ) -> c_int;
    fn EVP_EncryptUpdate(
        ctx: *mut EvpCipherCtx,
        out: *mut c_uchar,
        outl: *mut c_int,
        in_: *const c_uchar,
        inl: c_int,
    ) -> c_int;
    fn EVP_EncryptFinal_ex(ctx: *mut EvpCipherCtx, out: *mut c_uchar, outl: *mut c_int) -> c_int;

    fn EVP_DecryptInit_ex(
        ctx: *mut EvpCipherCtx,
        cipher: *const EvpCipher,
        impl_: *mut Engine,
        key: *const c_uchar,
        iv: *const c_uchar,
    ) -> c_int;
    fn EVP_DecryptUpdate(
        ctx: *mut EvpCipherCtx,
        out: *mut c_uchar,
        outl: *mut c_int,
        in_: *const c_uchar,
        inl: c_int,
    ) -> c_int;
    fn EVP_DecryptFinal_ex(ctx: *mut EvpCipherCtx, outm: *mut c_uchar, outl: *mut c_int) -> c_int;

    fn RAND_bytes(buf: *mut c_uchar, num: c_int) -> c_int;
    fn OPENSSL_cleanse(ptr: *mut c_void, len: size_t);
}

fn cleanse(buf: &mut [u8]) {
    if !buf.is_empty() {
        unsafe {
            OPENSSL_cleanse(buf.as_mut_ptr() as *mut c_void, buf.len());
        }
    }
}

struct SecretBuf(Vec<u8>);

impl SecretBuf {
    fn zeroed(n: usize) -> Self {
        Self(vec![0u8; n])
    }
}

impl Drop for SecretBuf {
    fn drop(&mut self) {
        cleanse(&mut self.0);
    }
}

struct CipherCtx(*mut EvpCipherCtx);

impl CipherCtx {
    fn new() -> Result<Self, String> {
        let ptr = unsafe { EVP_CIPHER_CTX_new() };
        if ptr.is_null() {
            Err("OpenSSL failed to allocate cipher context.".into())
        } else {
            Ok(Self(ptr))
        }
    }
}

impl Drop for CipherCtx {
    fn drop(&mut self) {
        if !self.0.is_null() {
            unsafe {
                EVP_CIPHER_CTX_free(self.0);
            }
        }
    }
}

fn to_hex(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        out.push(HEX[(b >> 4) as usize] as char);
        out.push(HEX[(b & 0x0f) as usize] as char);
    }
    out
}

fn b64_encode(data: &[u8]) -> String {
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(data.len().div_ceil(3) * 4);
    for chunk in data.chunks(3) {
        let b0 = chunk[0] as u32;
        let b1 = if chunk.len() > 1 { chunk[1] as u32 } else { 0 };
        let b2 = if chunk.len() > 2 { chunk[2] as u32 } else { 0 };
        let triple = (b0 << 16) | (b1 << 8) | b2;
        out.push(TABLE[((triple >> 18) & 0x3f) as usize] as char);
        out.push(TABLE[((triple >> 12) & 0x3f) as usize] as char);
        if chunk.len() > 1 {
            out.push(TABLE[((triple >> 6) & 0x3f) as usize] as char);
        } else {
            out.push('=');
        }
        if chunk.len() > 2 {
            out.push(TABLE[(triple & 0x3f) as usize] as char);
        } else {
            out.push('=');
        }
    }
    out
}

fn b64_val(b: u8) -> Option<u8> {
    match b {
        b'A'..=b'Z' => Some(b - b'A'),
        b'a'..=b'z' => Some(b - b'a' + 26),
        b'0'..=b'9' => Some(b - b'0' + 52),
        b'+' => Some(62),
        b'/' => Some(63),
        _ => None,
    }
}

fn b64_decode(s: &str) -> Result<Vec<u8>, String> {
    let clean: Vec<u8> = s.bytes().filter(|b| !b.is_ascii_whitespace()).collect();
    if clean.is_empty() {
        return Ok(Vec::new());
    }
    if clean.len() % 4 != 0 {
        return Err("Invalid base64 length.".into());
    }
    let mut out = Vec::with_capacity((clean.len() / 4) * 3);
    let groups = clean.len() / 4;
    for (idx, q) in clean.chunks_exact(4).enumerate() {
        let last = idx + 1 == groups;
        let p2 = q[2] == b'=';
        let p3 = q[3] == b'=';
        if (p2 || p3) && !last {
            return Err("Invalid base64 padding position.".into());
        }
        if p2 && !p3 {
            return Err("Invalid base64 padding.".into());
        }
        let v0 = b64_val(q[0]).ok_or_else(|| "Invalid base64 character.".to_string())? as u32;
        let v1 = b64_val(q[1]).ok_or_else(|| "Invalid base64 character.".to_string())? as u32;
        let v2 = if p2 {
            0
        } else {
            b64_val(q[2]).ok_or_else(|| "Invalid base64 character.".to_string())? as u32
        };
        let v3 = if p3 {
            0
        } else {
            b64_val(q[3]).ok_or_else(|| "Invalid base64 character.".to_string())? as u32
        };
        let triple = (v0 << 18) | (v1 << 12) | (v2 << 6) | v3;
        out.push(((triple >> 16) & 0xff) as u8);
        if !p2 {
            out.push(((triple >> 8) & 0xff) as u8);
        }
        if !p3 {
            out.push((triple & 0xff) as u8);
        }
    }
    Ok(out)
}

fn clean_code(raw: &str) -> String {
    raw.to_uppercase()
        .chars()
        .filter(|c| c.is_ascii_uppercase() || c.is_ascii_digit())
        .collect()
}

fn derive_pairing_keys(code20: &str, domain_salt: &str) -> Result<(String, SecretBuf), String> {
    let mut cleaned = clean_code(code20);
    if cleaned.len() != 20 {
        unsafe { cleanse(cleaned.as_bytes_mut()); }
        return Err("The code has 20 letters and digits.".into());
    }
    let mut dk = SecretBuf::zeroed(48);
    let rc = unsafe {
        EVP_PBE_scrypt(
            cleaned.as_ptr() as *const c_char,
            cleaned.len(),
            domain_salt.as_ptr(),
            domain_salt.len(),
            SCRYPT_N,
            SCRYPT_R,
            SCRYPT_P,
            SCRYPT_MAXMEM,
            dk.0.as_mut_ptr(),
            dk.0.len(),
        )
    };
    unsafe { cleanse(cleaned.as_bytes_mut()); }
    if rc != 1 {
        return Err("OpenSSL scrypt derivation failed.".into());
    }
    let channel = to_hex(&dk.0[..16]);
    let mut key = SecretBuf::zeroed(AES_KEY_LEN);
    key.0.copy_from_slice(&dk.0[16..48]);
    Ok((channel, key))
}

fn derive_short_key(room6: &str, secret8: &str, domain: &str) -> Result<SecretBuf, String> {
    let room: String = room6.chars().filter(|c| c.is_ascii_digit()).collect();
    let mut sec = clean_code(secret8);
    if room.len() != 6 || sec.len() != 8 {
        unsafe { cleanse(sec.as_bytes_mut()); }
        return Err("The code has six digits and eight letters.".into());
    }
    let salt = format!("{domain}|{room}");
    let salt_len = c_int::try_from(salt.len()).map_err(|_| "Salt too long.")?;
    let sec_len = c_int::try_from(sec.len()).map_err(|_| "Secret too long.")?;
    let mut key = SecretBuf::zeroed(AES_KEY_LEN);
    let rc = unsafe {
        PKCS5_PBKDF2_HMAC(
            sec.as_ptr() as *const c_char,
            sec_len,
            salt.as_ptr(),
            salt_len,
            PBKDF2_ROUNDS,
            EVP_sha256(),
            AES_KEY_LEN as c_int,
            key.0.as_mut_ptr(),
        )
    };
    unsafe { cleanse(sec.as_bytes_mut()); }
    if rc != 1 {
        return Err("OpenSSL PBKDF2-HMAC-SHA256 derivation failed.".into());
    }
    Ok(key)
}

fn aes_gcm_seal(key: &[u8], aad: &[u8], plaintext: &[u8]) -> Result<Vec<u8>, String> {
    if key.len() != AES_KEY_LEN {
        return Err("AES-256-GCM requires a 32-byte key.".into());
    }
    let aad_len = c_int::try_from(aad.len()).map_err(|_| "AAD too large.")?;
    let pt_len = c_int::try_from(plaintext.len()).map_err(|_| "Payload too large.")?;

    let mut iv = [0u8; GCM_IV_LEN];
    if unsafe { RAND_bytes(iv.as_mut_ptr(), GCM_IV_LEN as c_int) } != 1 {
        return Err("OpenSSL RAND_bytes failed.".into());
    }

    let ctx = CipherCtx::new()?;
    let mut out = vec![0u8; GCM_IV_LEN + plaintext.len() + GCM_TAG_LEN];
    out[..GCM_IV_LEN].copy_from_slice(&iv);

    unsafe {
        if EVP_EncryptInit_ex(ctx.0, EVP_aes_256_gcm(), null_mut(), null(), null()) != 1 {
            return Err("EVP_EncryptInit_ex cipher init failed.".into());
        }
        if EVP_CIPHER_CTX_ctrl(ctx.0, EVP_CTRL_AEAD_SET_IVLEN, GCM_IV_LEN as c_int, null_mut()) != 1 {
            return Err("EVP_CTRL_AEAD_SET_IVLEN failed.".into());
        }
        if EVP_EncryptInit_ex(ctx.0, null(), null_mut(), key.as_ptr(), iv.as_ptr()) != 1 {
            return Err("EVP_EncryptInit_ex key/iv init failed.".into());
        }
        let mut outl: c_int = 0;
        if aad_len > 0 && EVP_EncryptUpdate(ctx.0, null_mut(), &mut outl, aad.as_ptr(), aad_len) != 1 {
            return Err("EVP_EncryptUpdate AAD failed.".into());
        }
        let mut written = 0usize;
        if pt_len > 0 {
            if EVP_EncryptUpdate(
                ctx.0,
                out[GCM_IV_LEN..].as_mut_ptr(),
                &mut outl,
                plaintext.as_ptr(),
                pt_len,
            ) != 1
            {
                return Err("EVP_EncryptUpdate payload failed.".into());
            }
            written += outl as usize;
        }
        let mut finl: c_int = 0;
        if EVP_EncryptFinal_ex(ctx.0, out[GCM_IV_LEN + written..].as_mut_ptr(), &mut finl) != 1 {
            return Err("EVP_EncryptFinal_ex failed.".into());
        }
        written += finl as usize;
        if written != plaintext.len() {
            return Err("Unexpected AES-GCM ciphertext length.".into());
        }
        let tag_ptr = out[GCM_IV_LEN + plaintext.len()..].as_mut_ptr() as *mut c_void;
        if EVP_CIPHER_CTX_ctrl(ctx.0, EVP_CTRL_AEAD_GET_TAG, GCM_TAG_LEN as c_int, tag_ptr) != 1 {
            return Err("EVP_CTRL_AEAD_GET_TAG failed.".into());
        }
    }
    Ok(out)
}

fn aes_gcm_unseal(key: &[u8], aad: &[u8], raw_envelope: &[u8]) -> Result<SecretBuf, String> {
    if key.len() != AES_KEY_LEN {
        return Err("AES-256-GCM requires a 32-byte key.".into());
    }
    if raw_envelope.len() < GCM_IV_LEN + 1 + GCM_TAG_LEN {
        return Err("Truncated encrypted envelope.".into());
    }
    let aad_len = c_int::try_from(aad.len()).map_err(|_| "AAD too large.")?;
    let iv = &raw_envelope[..GCM_IV_LEN];
    let ct = &raw_envelope[GCM_IV_LEN..raw_envelope.len() - GCM_TAG_LEN];
    let mut tag = [0u8; GCM_TAG_LEN];
    tag.copy_from_slice(&raw_envelope[raw_envelope.len() - GCM_TAG_LEN..]);
    let ct_len = c_int::try_from(ct.len()).map_err(|_| "Ciphertext too large.")?;

    let ctx = CipherCtx::new()?;
    let mut pt = SecretBuf::zeroed(ct.len());

    unsafe {
        if EVP_DecryptInit_ex(ctx.0, EVP_aes_256_gcm(), null_mut(), null(), null()) != 1 {
            return Err("EVP_DecryptInit_ex cipher init failed.".into());
        }
        if EVP_CIPHER_CTX_ctrl(ctx.0, EVP_CTRL_AEAD_SET_IVLEN, GCM_IV_LEN as c_int, null_mut()) != 1 {
            return Err("EVP_CTRL_AEAD_SET_IVLEN failed.".into());
        }
        if EVP_DecryptInit_ex(ctx.0, null(), null_mut(), key.as_ptr(), iv.as_ptr()) != 1 {
            return Err("EVP_DecryptInit_ex key/iv init failed.".into());
        }
        let mut outl: c_int = 0;
        if aad_len > 0 && EVP_DecryptUpdate(ctx.0, null_mut(), &mut outl, aad.as_ptr(), aad_len) != 1 {
            return Err("EVP_DecryptUpdate AAD failed.".into());
        }
        let mut written = 0usize;
        if ct_len > 0 {
            if EVP_DecryptUpdate(ctx.0, pt.0.as_mut_ptr(), &mut outl, ct.as_ptr(), ct_len) != 1 {
                return Err("EVP_DecryptUpdate ciphertext failed.".into());
            }
            written += outl as usize;
        }
        if EVP_CIPHER_CTX_ctrl(
            ctx.0,
            EVP_CTRL_AEAD_SET_TAG,
            GCM_TAG_LEN as c_int,
            tag.as_mut_ptr() as *mut c_void,
        ) != 1
        {
            return Err("EVP_CTRL_AEAD_SET_TAG failed.".into());
        }
        let mut finl: c_int = 0;
        if EVP_DecryptFinal_ex(ctx.0, pt.0[written..].as_mut_ptr(), &mut finl) <= 0 {
            return Err("Encrypted envelope authentication failed.".into());
        }
        written += finl as usize;
        pt.0.truncate(written);
    }
    Ok(pt)
}

fn req_str<'a>(v: &'a Value, field: &str) -> Result<&'a str, String> {
    v.get(field)
        .and_then(Value::as_str)
        .ok_or_else(|| format!("Missing string field '{field}'."))
}

fn opt_str<'a>(v: &'a Value, field: &str) -> Result<&'a str, String> {
    match v.get(field) {
        None | Some(Value::Null) => Ok(""),
        Some(Value::String(s)) => Ok(s.as_str()),
        _ => Err(format!("Field '{field}' must be a string.")),
    }
}

fn decode_key_field(v: &Value) -> Result<SecretBuf, String> {
    let raw = b64_decode(req_str(v, "key_b64")?)?;
    let key = SecretBuf(raw);
    if key.0.len() != AES_KEY_LEN {
        return Err("AES-256-GCM key must decode to 32 bytes.".into());
    }
    Ok(key)
}

fn dispatch(cmd: &str, input: &Value) -> Result<Value, String> {
    match cmd {
        "pairing-keys" => {
            let code = req_str(input, "code")?;
            let salt = req_str(input, "salt")?;
            let (channel, key) = derive_pairing_keys(code, salt)?;
            Ok(json!({
                "channel": channel,
                "key_b64": b64_encode(&key.0),
            }))
        }
        "short-key" => {
            let room = req_str(input, "room")?;
            let secret = req_str(input, "secret")?;
            let domain = req_str(input, "domain")?;
            let key = derive_short_key(room, secret, domain)?;
            Ok(json!({
                "key_b64": b64_encode(&key.0),
            }))
        }
        "seal-json" => {
            let key = decode_key_field(input)?;
            let aad = opt_str(input, "aad")?;
            let data_val = input.get("data").ok_or_else(|| "Missing field 'data'.".to_string())?;
            let mut owned_str = match data_val {
                Value::String(s) => s.clone(),
                other => serde_json::to_string(other).map_err(|e| format!("Invalid JSON data: {e}"))?,
            };
            let res = aes_gcm_seal(&key.0, aad.as_bytes(), owned_str.as_bytes());
            unsafe { cleanse(owned_str.as_bytes_mut()); }
            let sealed = res?;
            Ok(json!({
                "envelope": b64_encode(&sealed),
            }))
        }
        "unseal-json" => {
            let key = decode_key_field(input)?;
            let aad = opt_str(input, "aad")?;
            let env_b64 = req_str(input, "envelope")?;
            let raw_env = b64_decode(env_b64)?;
            let pt = aes_gcm_unseal(&key.0, aad.as_bytes(), &raw_env)?;
            let text = std::str::from_utf8(&pt.0).map_err(|_| "Decrypted payload is not valid UTF-8.".to_string())?;
            let _: Value = serde_json::from_str(text).map_err(|_| "Decrypted payload is not valid JSON.".to_string())?;
            Ok(json!({
                "data": text,
            }))
        }
        _ => Err(format!("Unknown subcommand '{cmd}'.")),
    }
}

fn run() -> Result<(), String> {
    let cmd = std::env::args()
        .nth(1)
        .ok_or_else(|| "Usage: doodle-crypto <pairing-keys|short-key|seal-json|unseal-json>".to_string())?;
    let mut stdin_buf = Vec::new();
    std::io::stdin()
        .read_to_end(&mut stdin_buf)
        .map_err(|e| format!("Failed reading stdin: {e}"))?;
    let parsed = serde_json::from_slice::<Value>(&stdin_buf);
    cleanse(&mut stdin_buf);
    let input = parsed.map_err(|e| format!("Invalid JSON input: {e}"))?;
    let out = dispatch(&cmd, &input)?;
    let mut out_line = serde_json::to_string(&out).map_err(|e| format!("Serialization error: {e}"))?;
    println!("{out_line}");
    unsafe { cleanse(out_line.as_bytes_mut()); }
    Ok(())
}

fn main() {
    if let Err(err) = run() {
        eprintln!("{err}");
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn base64_rfc4648_vectors_and_validation() {
        let cases: &[(&[u8], &str)] = &[
            (b"", ""),
            (b"f", "Zg=="),
            (b"fo", "Zm8="),
            (b"foo", "Zm9v"),
            (b"foob", "Zm9vYg=="),
            (b"fooba", "Zm9vYmE="),
            (b"foobar", "Zm9vYmFy"),
        ];
        for &(raw, expected) in cases {
            assert_eq!(b64_encode(raw), expected);
            assert_eq!(b64_decode(expected).unwrap(), raw);
        }
        assert_eq!(b64_decode("  Zm9v\nYmFy\t ").unwrap(), b"foobar");
        assert!(b64_decode("abc").is_err());
        assert!(b64_decode("Zm=v").is_err());
        assert!(b64_decode("Zm9v====").is_err());
        assert!(b64_decode("Zm9*").is_err());
    }

    #[test]
    fn pairing_keys_matches_python_and_webcrypto_reference() {
        let out = dispatch(
            "pairing-keys",
            &json!({
                "code": "abcd-efgh-jkmn-pqrs-tvwx",
                "salt": "doodle-remote-lock"
            }),
        )
        .unwrap();
        assert_eq!(out["channel"], "db1923a457b741bd80939089faaa9b62");
        assert_eq!(out["key_b64"], "GLzyt0slqTWa7wVGJ+Rs7+5M7SddaOpWmShyeJdqHwI=");

        assert!(dispatch("pairing-keys", &json!({"code": "TOO-SHORT", "salt": "x"})).is_err());
    }

    #[test]
    fn short_key_matches_python_and_webcrypto_reference() {
        let out = dispatch(
            "short-key",
            &json!({
                "room": "482 913",
                "secret": "ktrx-9pwm",
                "domain": "doodle-drop"
            }),
        )
        .unwrap();
        assert_eq!(out["key_b64"], "+yHvF3eH3YhHmsrYPy+K28yKtPOgI+MCHcGSH/OgP70=");

        assert!(dispatch("short-key", &json!({"room": "12345", "secret": "KTRX9PWM", "domain": "d"})).is_err());
        assert!(dispatch("short-key", &json!({"room": "123456", "secret": "SHORT", "domain": "d"})).is_err());
    }

    #[test]
    fn unseals_real_webcrypto_reference_envelope() {
        let key_b64 = "GLzyt0slqTWa7wVGJ+Rs7+5M7SddaOpWmShyeJdqHwI=";
        let env_from_js = "kRcascqdMveBs7imjhbUVbSJOocnbTyD7Jf9AeIl1hfEm88HQsJv7oWAoJyzVqeSsa3orthGY8P5WoUHayiua8uOXRB4ybiGOVZOvewTsTc3J4Stxt8=";
        let out = dispatch(
            "unseal-json",
            &json!({
                "key_b64": key_b64,
                "aad": "lock",
                "envelope": env_from_js
            }),
        )
        .unwrap();
        let parsed: Value = serde_json::from_str(out["data"].as_str().unwrap()).unwrap();
        assert_eq!(parsed["do"], "lock");
        assert_eq!(parsed["at"], 1700000123);
        assert_eq!(parsed["message"], "Call +1 555 0100");
    }

    #[test]
    fn seal_and_unseal_roundtrip_and_tamper_resistance() {
        let key_b64 = "GLzyt0slqTWa7wVGJ+Rs7+5M7SddaOpWmShyeJdqHwI=";
        let payload = r#"{"hello":"DoodleOS 2.0","unicode":"☀️","items":[1,2,3]}"#;

        let s1 = dispatch(
            "seal-json",
            &json!({"key_b64": key_b64, "aad": "domain-a", "data": payload}),
        )
        .unwrap();
        let s2 = dispatch(
            "seal-json",
            &json!({"key_b64": key_b64, "aad": "domain-a", "data": payload}),
        )
        .unwrap();
        let e1 = s1["envelope"].as_str().unwrap();
        let e2 = s2["envelope"].as_str().unwrap();
        // Random 12-byte IV ensures two seals of identical plaintext differ.
        assert_ne!(e1, e2);

        let u1 = dispatch(
            "unseal-json",
            &json!({"key_b64": key_b64, "aad": "domain-a", "envelope": e1}),
        )
        .unwrap();
        assert_eq!(u1["data"].as_str().unwrap(), payload);

        // Empty AAD roundtrip.
        let s_empty_aad = dispatch(
            "seal-json",
            &json!({"key_b64": key_b64, "aad": "", "data": "{}"}),
        )
        .unwrap();
        let u_empty_aad = dispatch(
            "unseal-json",
            &json!({"key_b64": key_b64, "aad": "", "envelope": s_empty_aad["envelope"]}),
        )
        .unwrap();
        assert_eq!(u_empty_aad["data"], "{}");

        // Wrong AAD must fail authentication.
        assert!(dispatch(
            "unseal-json",
            &json!({"key_b64": key_b64, "aad": "wrong-aad", "envelope": e1}),
        )
        .is_err());

        // Wrong key must fail authentication.
        let other_key = "+yHvF3eH3YhHmsrYPy+K28yKtPOgI+MCHcGSH/OgP70=";
        assert!(dispatch(
            "unseal-json",
            &json!({"key_b64": other_key, "aad": "domain-a", "envelope": e1}),
        )
        .is_err());

        // Flipping any bit in IV, ciphertext, or GCM tag must fail authentication.
        let orig = b64_decode(e1).unwrap();
        for pos in [0, GCM_IV_LEN, orig.len() - 1] {
            let mut tampered = orig.clone();
            tampered[pos] ^= 0x01;
            let tampered_b64 = b64_encode(&tampered);
            assert!(dispatch(
                "unseal-json",
                &json!({"key_b64": key_b64, "aad": "domain-a", "envelope": tampered_b64}),
            )
            .is_err());
        }

        // Truncated envelope (< 29 bytes) must fail with the expected message.
        let short_b64 = b64_encode(&[0u8; 28]);
        let err = dispatch(
            "unseal-json",
            &json!({"key_b64": key_b64, "aad": "domain-a", "envelope": short_b64}),
        )
        .unwrap_err();
        assert_eq!(err, "Truncated encrypted envelope.");
    }
}
