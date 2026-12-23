// doodle-avheur — Doodle Antivirus's own detection engine.
//
// ClamAV recognises malware it has a signature for. This engine recognises what malware *does* to get onto a
// computer, so it also catches things nobody has a signature for yet:
//   disguises      a program named “invoice.pdf”, “photo.jpg.exe”, a hidden right-to-left character in a name,
//                  a launcher (.desktop) dressed up as a document
//   droppers       scripts, launchers, shortcuts and macros that download code and run it, or run code they hid
//                  (base64, encoded PowerShell, certutil, mshta, regsvr32…)
//   documents      Office macros that run on open and start programs, remote templates, Follina (ms-msdt:),
//                  DDE, Equation Editor exploits in RTF, PDFs that launch programs or run script on open
//   web pages      HTML smuggling (a download hidden inside a page), scripts in SVG images
//   behaviour      reverse shells, password/cookie/wallet stealers, crypto miners, ransomware deleting backups,
//                  switching off security, wiping disks
//   archives       zips whose files escape the folder, zip bombs, zips holding only a Windows script; and
//                  every small file inside a zip is checked with all of the above
// Levels: high (doodle-avd moves it to quarantine), medium (the person is warned), low (noted only).
//
// Protocol, like doodle-avscan: prints {"ready":true,…}, then for each NUL-ended path on stdin one line
//   {"level":"high","name":"Doodle.Disguised.Program","reasons":["…"]}
// `doodle-avheur FILE…` checks files directly (for tests and the curious).
// SPDX-License-Identifier: GPL-2.0-or-later
#include <zlib.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <set>
#include <string>
#include <string_view>
#include <vector>
#ifdef __linux__
#include "sandbox.h"
#else
static int doodle_lockdown(const char *, uint64_t) { return 0; } // building on a Mac to test the rules
#endif

using std::string;
using std::string_view;
static constexpr size_t npos = string_view::npos;

enum { NONE, LOW, MEDIUM, HIGH };
static const char *LEVEL_NAMES[] = {"none", "low", "medium", "high"};

struct Finding {
    int level;
    string name, reason;
};

struct Result {
    std::vector<Finding> f;
    void add(int level, const string &name, const string &reason) {
        for (auto &x : f)
            if (x.name == name && x.reason == reason) {
                x.level = std::max(x.level, level);
                return;
            }
        f.push_back({level, name, reason});
    }
    int level() const {
        int m = NONE;
        for (auto &x : f) m = std::max(m, x.level);
        return m;
    }
};

// ------------------------------------------------------------------ small helpers
static string lower(string_view s) {
    string o(s);
    for (auto &c : o)
        if (c >= 'A' && c <= 'Z') c = char(c - 'A' + 'a');
    return o;
}

static string strip_nuls(string_view s) {
    string o;
    o.reserve(s.size());
    for (char c : s)
        if (c) o.push_back(c);
    return o;
}

static bool has(string_view h, string_view n) { return h.find(n) != npos; }

static int count(string_view h, std::initializer_list<string_view> ns) {
    int c = 0;
    for (auto n : ns)
        if (has(h, n)) c++;
    return c;
}

static bool any(string_view h, std::initializer_list<string_view> ns) { return count(h, ns) > 0; }

static bool starts(string_view s, string_view p) { return s.substr(0, p.size()) == p; }

static string_view trim(string_view s) {
    while (!s.empty() && (s.front() == ' ' || s.front() == '\t' || s.front() == '\r')) s.remove_prefix(1);
    while (!s.empty() && (s.back() == ' ' || s.back() == '\t' || s.back() == '\r')) s.remove_suffix(1);
    return s;
}

static bool b64c(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '+' || c == '/' || c == '=';
}

static size_t longest_b64(string_view s) {
    size_t best = 0, cur = 0;
    for (char c : s) {
        cur = b64c(c) ? cur + 1 : 0;
        best = std::max(best, cur);
    }
    return best;
}

static uint16_t u16(string_view d, size_t o) { return o + 2 <= d.size() ? uint16_t(uint8_t(d[o]) | uint8_t(d[o + 1]) << 8) : 0; }
static uint32_t u32(string_view d, size_t o) { return o + 4 <= d.size() ? uint32_t(u16(d, o)) | uint32_t(u16(d, o + 2)) << 16 : 0; }

static string base_name(const string &p) {
    auto i = p.find_last_of("/\\");
    return i == string::npos ? p : p.substr(i + 1);
}

static string ext_of(string_view name) {
    auto i = name.find_last_of('.');
    if (i == npos || i == 0) return "";
    return lower(trim(name.substr(i + 1)));
}

// the extension before the last one ("report.pdf.exe" → "pdf"), ignoring padding ("report.pdf      .exe")
static string ext2_of(string_view name) {
    auto i = name.find_last_of('.');
    if (i == npos || i == 0) return "";
    string_view rest = name.substr(0, i);
    while (!rest.empty() && (rest.back() == ' ' || rest.back() == '_' || rest.back() == '\t')) rest.remove_suffix(1);
    return ext_of(rest);
}

static const std::set<string> DOC_EXT = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "rtf", "odt", "ods",
                                         "odp", "jpg", "jpeg", "png", "gif", "bmp", "webp", "heic", "tif", "tiff", "svg",
                                         "mp3", "mp4", "m4a", "mov", "avi", "mkv", "wav", "csv", "md", "epub", "pages"};
static const std::set<string> WIN_RUN = {"exe", "scr", "com", "pif", "bat", "cmd", "vbs", "vbe", "js", "jse", "wsf", "wsh",
                                         "hta", "lnk", "cpl", "ps1", "msi", "jar", "reg", "msc", "application", "gadget"};
static const std::set<string> NIX_RUN = {"desktop", "sh", "run", "appimage", "bin", "command", "py", "pl"};
static const std::set<string> CODE_EXT = {"sh",  "bash", "zsh", "py", "pl", "rb",  "js",  "mjs", "cjs", "ps1", "psm1",
                                          "bat", "cmd",  "vbs", "vbe", "jse", "wsf", "wsh", "hta", "php", "lua", "command",
                                          "desktop", "service", "timer", "applescript", "scpt", "fish", "ksh"};
static const std::set<string> WIN_SCRIPT = {"js", "jse", "vbs", "vbe", "wsf", "wsh", "hta", "lnk", "bat", "cmd", "ps1", "scr", "pif", "cpl"};

static string what(const string &ext) {
    if (ext == "pdf") return "a PDF";
    if (ext == "jpg" || ext == "jpeg" || ext == "png" || ext == "gif" || ext == "webp" || ext == "heic" || ext == "bmp") return "a picture";
    if (ext == "mp3" || ext == "wav" || ext == "m4a") return "a song";
    if (ext == "mp4" || ext == "mov" || ext == "avi" || ext == "mkv") return "a video";
    return "a ." + ext + " document";
}

// ------------------------------------------------------------------ what a file really is
enum Kind { K_OTHER, K_TEXT, K_PE, K_ELF, K_MACHO, K_ZIP, K_OLE, K_PDF, K_LNK, K_RTF, K_SCRIPT };

static bool looks_text(string_view d) {
    string_view s = d.substr(0, 8192);
    if (s.empty()) return false;
    size_t odd = 0;
    for (unsigned char c : s) {
        if (c == 0) return false;
        if (c < 0x20 && c != '\n' && c != '\r' && c != '\t' && c != '\f' && c != 0x1b) odd++;
    }
    return odd * 50 < s.size();
}

static Kind detect(string_view d) {
    if (d.size() >= 64 && starts(d, "MZ")) {
        uint32_t off = u32(d, 0x3c);
        if (off + 4 <= d.size() && d.substr(off, 4) == string_view("PE\0\0", 4)) return K_PE;
    }
    if (starts(d, "\x7f" "ELF")) return K_ELF;
    if (starts(d, "\xfe\xed\xfa\xce") || starts(d, "\xfe\xed\xfa\xcf") || starts(d, "\xce\xfa\xed\xfe") || starts(d, "\xcf\xfa\xed\xfe"))
        return K_MACHO;
    if (starts(d, "\xca\xfe\xba\xbe") && d.size() > 8 && (uint8_t(d[4]) | uint8_t(d[5]) | uint8_t(d[6])) == 0 && uint8_t(d[7]) < 20)
        return K_MACHO; // universal binary (Java class files share the magic but carry a version ≥ 45 here)
    if (starts(d, "PK\x03\x04") || starts(d, "PK\x05\x06")) return K_ZIP;
    if (starts(d, "\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")) return K_OLE;
    if (starts(d, string_view("\x4c\x00\x00\x00\x01\x14\x02\x00", 8))) return K_LNK;
    if (starts(d, "{\\rt")) return K_RTF; // Word opens "{\rt" as RTF; attackers drop the f
    if (d.substr(0, 1024).find("%PDF-") != npos) return K_PDF;
    if (starts(d, "#!")) return K_SCRIPT;
    if (starts(d, "\xff\xfe") || starts(d, "\xfe\xff")) return K_TEXT; // UTF-16
    if (looks_text(d)) return K_TEXT;
    return K_OTHER;
}

static const char *kind_word(Kind k) {
    switch (k) {
    case K_PE: return "a Windows program";
    case K_ELF: return "a Linux program";
    case K_MACHO: return "a Mac program";
    default: return "a program";
    }
}

// ------------------------------------------------------------------ zip
struct ZipEntry {
    string name;
    uint16_t method;
    uint32_t csize, usize, lho;
};

static std::vector<ZipEntry> zip_list(string_view d, bool &ok) {
    std::vector<ZipEntry> v;
    ok = false;
    if (d.size() < 22) return v;
    size_t lo = d.size() > 65557 ? d.size() - 65557 : 0, eocd = npos;
    for (size_t i = d.size() - 22 + 1; i-- > lo;)
        if (u32(d, i) == 0x06054b50) {
            eocd = i;
            break;
        }
    if (eocd == npos) return v;
    size_t n = u16(d, eocd + 10), p = u32(d, eocd + 16);
    for (size_t k = 0; k < n && k < 20000; k++) {
        if (u32(d, p) != 0x02014b50) break;
        size_t nlen = u16(d, p + 28), xlen = u16(d, p + 30), clen = u16(d, p + 32);
        if (p + 46 + nlen > d.size()) break;
        v.push_back({string(d.substr(p + 46, nlen)), u16(d, p + 10), u32(d, p + 20), u32(d, p + 24), u32(d, p + 42)});
        p += 46 + nlen + xlen + clen;
    }
    ok = true;
    return v;
}

static bool zip_read(string_view d, const ZipEntry &e, string &out, size_t max) {
    if (e.usize > max || e.csize == 0xffffffff) return false;
    size_t p = e.lho;
    if (u32(d, p) != 0x04034b50) return false;
    size_t data = p + 30 + u16(d, p + 26) + u16(d, p + 28);
    if (data > d.size() || e.csize > d.size() - data) return false;
    string_view c = d.substr(data, e.csize);
    if (e.method == 0) {
        out.assign(c);
        return true;
    }
    if (e.method != 8) return false;
    out.assign(e.usize, '\0');
    z_stream z;
    memset(&z, 0, sizeof z);
    if (inflateInit2(&z, -MAX_WBITS) != Z_OK) return false;
    z.next_in = (Bytef *)c.data();
    z.avail_in = (uInt)c.size();
    z.next_out = (Bytef *)&out[0];
    z.avail_out = (uInt)out.size();
    int r = inflate(&z, Z_FINISH);
    out.resize(z.total_out);
    inflateEnd(&z);
    return r == Z_STREAM_END || z.total_out > 0;
}

// ------------------------------------------------------------------ Office macros (MS-OVBA compression)
static string ovba_decompress(string_view s, size_t max_out = 1 << 20) {
    string out;
    if (s.empty() || uint8_t(s[0]) != 0x01) return out;
    size_t p = 1;
    while (p + 2 <= s.size() && out.size() < max_out) {
        uint16_t hdr = u16(s, p);
        if (((hdr >> 12) & 7) != 3) break;
        size_t end = std::min(s.size(), p + (hdr & 0x0fff) + 3);
        p += 2;
        size_t start = out.size();
        if (!(hdr & 0x8000)) {
            out.append(s.substr(p, std::min<size_t>(4096, s.size() - p)));
            p = end;
            continue;
        }
        while (p < end) {
            uint8_t flags = uint8_t(s[p++]);
            for (int bit = 0; bit < 8 && p < end; bit++) {
                if (!(flags & (1 << bit))) {
                    out.push_back(s[p++]);
                    continue;
                }
                if (p + 2 > end) return out;
                uint16_t tok = u16(s, p);
                p += 2;
                size_t diff = out.size() - start;
                unsigned bits = 4;
                while (bits < 12 && (1u << bits) < diff) bits++;
                size_t len = (tok & (0xffff >> bits)) + 3, off = (size_t(tok) >> (16 - bits)) + 1;
                if (off > diff) return out; // damaged
                for (size_t i = 0; i < len; i++) out.push_back(out[out.size() - off]);
            }
        }
        p = end;
    }
    return out;
}

// Every macro module's source starts "Attribute VB_Name", which compresses to 01 hh hh 00 "Attribut".
static string vba_source(string_view ole) {
    string all;
    size_t pos = 0;
    while ((pos = ole.find(string_view("\0Attribut", 9), pos)) != npos && all.size() < (4u << 20)) {
        if (pos >= 3) {
            string src = ovba_decompress(ole.substr(pos - 3));
            if (has(lower(string_view(src).substr(0, 64)), "attribute vb_")) all += src + "\n";
        }
        pos += 9;
    }
    return lower(all);
}

// ------------------------------------------------------------------ rules
static bool word_follows(string_view rest, string_view w) {
    if (!starts(rest, w)) return false;
    return rest.size() == w.size() || !(isalnum((unsigned char)rest[w.size()]) || rest[w.size()] == '_');
}

// curl … | sh, wget -O- … | sudo bash, bash <(curl …), sh -c "$(wget …)"
static bool download_and_run(string_view t) {
    if (any(t, {"<(curl", "<(wget", "< <(curl"})) return true;
    if (any(t, {"$(curl", "$(wget", "`curl", "`wget"}) && any(t, {"sh -c", "bash -c", "eval"})) return true;
    size_t pos = 0;
    while (pos < t.size()) {
        size_t end = t.find('\n', pos);
        if (end == npos) end = t.size();
        string_view line = t.substr(pos, end - pos);
        size_t dl = std::min({line.find("curl"), line.find("wget"), line.find("fetch "), line.find("iwr ")});
        for (size_t bar = dl == npos ? npos : line.find('|', dl); bar != npos; bar = line.find('|', bar + 1)) {
            string_view rest = trim(line.substr(bar + 1));
            if (starts(rest, "sudo ")) rest = trim(rest.substr(5));
            for (auto sh : {"sh", "bash", "zsh", "dash", "ksh", "/bin/sh", "/bin/bash", "/usr/bin/bash", "/usr/bin/env bash",
                            "python", "python3", "perl", "ruby", "node", "source /dev/stdin", "iex", "invoke-expression"})
                if (word_follows(rest, sh)) return true;
        }
        pos = end + 1;
    }
    return false;
}

static bool destroys(string_view t) {
    if (any(t, {":(){ :|:& };:", ":(){ :|: & };:", "rm -rf --no-preserve-root", "rm -rf /*", "rm -rf ~/*", "rm -rf $home/*",
                "dd if=/dev/zero of=/dev/sd", "dd if=/dev/urandom of=/dev/sd", "dd if=/dev/zero of=/dev/nvme",
                "dd if=/dev/urandom of=/dev/nvme", "> /dev/sda", "mkfs.ext4 /dev/sda", "shred -n 0 -z /dev/",
                "format c: /q", "rd /s /q c:\\", "del /f /s /q c:\\"}))
        return true;
    // "rm -rf /" or "rm -rf ~" as a whole argument (not rm -rf /tmp/build)
    for (auto pat : {"rm -rf /", "rm -rf ~", "rm -rf $home", "rm -rf ${home}", "rm -fr /", "rm -fr ~"}) {
        size_t pos = 0;
        string_view p(pat);
        while ((pos = t.find(p, pos)) != npos) {
            size_t after = pos + p.size();
            if (after < t.size() && t[after] == '/' && (p.back() == '~' || p.back() == 'e' || p.back() == '}')) after++;
            if (after >= t.size() || strchr(" \n;&|\"'", t[after])) return true;
            pos = after;
        }
    }
    return false;
}

static void powershell_rules(string_view t, Result &r) {
    bool ps = any(t, {"powershell", "pwsh"}) || has(t, "invoke-expression") || has(t, "iex(") || has(t, "iex (");
    bool fetch = any(t, {"downloadstring", "downloadfile", "downloaddata", "invoke-webrequest", "iwr ", "net.webclient",
                         "start-bitstransfer", "invoke-restmethod", "irm ", "msxml2.xmlhttp", "winhttp.winhttprequest",
                         "urldownloadtofile", "xmlhttp"});
    if (ps) {
        for (auto flag : {"-encodedcommand", "-enc ", "-ec ", "-en ", "-e "}) {
            size_t pos = 0;
            while ((pos = t.find(flag, pos)) != npos) {
                string_view after = trim(t.substr(pos + strlen(flag), 4096));
                if (longest_b64(after.substr(0, after.find_first_of(" \n\"'"))) >= 60) {
                    r.add(HIGH, "Doodle.PowerShell.Encoded", "It runs a scrambled, hidden PowerShell command");
                    break;
                }
                pos += strlen(flag);
            }
        }
        if ((has(t, "iex") || has(t, "invoke-expression")) && fetch)
            r.add(HIGH, "Doodle.PowerShell.Dropper", "It downloads code from the internet and runs it straight away");
        bool hidden = any(t, {"-windowstyle hidden", "-w hidden", "-win hidden", "-window hidden", "-nop -w 1"});
        bool bypass = any(t, {"-executionpolicy bypass", "-ep bypass", "-exec bypass", "-executionpolicy unrestricted"});
        if (hidden && (bypass || fetch))
            r.add(fetch ? HIGH : MEDIUM, "Doodle.PowerShell.Hidden", "It runs PowerShell in a hidden window and switches off its safety checks");
        if (has(t, "system.net.sockets.tcpclient") && has(t, "getstream") && (has(t, "iex") || has(t, "invoke-expression")))
            r.add(HIGH, "Doodle.PowerShell.ReverseShell", "It lets someone else control this computer over the internet");
    }
    if (has(t, "certutil") && any(t, {"-urlcache", "/urlcache"}))
        r.add(HIGH, "Doodle.LOLBin.Certutil", "It misuses a Windows tool (certutil) to download files");
    else if (has(t, "certutil") && any(t, {"-decode", "/decode"}))
        r.add(MEDIUM, "Doodle.LOLBin.Certutil", "It misuses a Windows tool (certutil) to unpack hidden files");
    if (has(t, "mshta") && any(t, {"http:", "https:", "vbscript:", "javascript:"}))
        r.add(HIGH, "Doodle.LOLBin.Mshta", "It uses mshta to run a script from the internet");
    if (has(t, "regsvr32") && any(t, {"/i:http", "-i:http", "scrobj.dll"}))
        r.add(HIGH, "Doodle.LOLBin.Regsvr32", "It uses regsvr32 to run a script from the internet");
    if (has(t, "rundll32") && any(t, {"javascript:", "url.dll,fileprotocolhandler http", "shell32.dll,shellexec_rundll"}))
        r.add(HIGH, "Doodle.LOLBin.Rundll32", "It uses rundll32 to run hidden code");
    if (has(t, "bitsadmin") && has(t, "/transfer"))
        r.add(MEDIUM, "Doodle.LOLBin.Bitsadmin", "It downloads files with a background Windows tool (bitsadmin)");
    if (has(t, "wscript.shell") && (fetch || has(t, "adodb.stream")) && any(t, {".run", ".exec", "shellexecute"}))
        r.add(HIGH, "Doodle.Script.Dropper", "It downloads a file and runs it");
    if (any(t, {"vssadmin delete shadows", "vssadmin.exe delete shadows", "wmic shadowcopy delete", "delete shadows /all",
                "recoveryenabled no", "wbadmin delete catalog", "wbadmin delete systemstatebackup"}))
        r.add(HIGH, "Doodle.Ransom.DeleteBackups", "It deletes the computer's backups, which ransomware does before locking files");
    if (any(t, {"add-mppreference -exclusionpath", "add-mppreference -exclusionprocess", "set-mppreference -disablerealtimemonitoring",
                "disableantispyware", "set-mppreference -disableioavprotection"}))
        r.add(HIGH, "Doodle.Script.SecurityOff", "It switches off virus protection");
}

static const std::initializer_list<string_view> SECRETS = {
    "login data", "logins.json", "key4.db", "cookies.sqlite", "/cookies", "\\cookies", "local state", "wallet.dat",
    ".ssh/id_rsa", ".ssh/id_ed25519", "local storage/leveldb", "local storage\\leveldb", "exodus/exodus.wallet",
    "electrum/wallets", "nkbihfbeogaeaoehlefnkodbefgpgknn", "/.gnupg", "login.keychain", ".aws/credentials",
    "discord/local storage", "discord\\local storage", "web data", ".mozilla/firefox", "google-chrome/default",
    "bravesoftware", "keychain-db", ".config/solana", "metamask", "phantom", "/etc/shadow"};
static const std::initializer_list<string_view> SEND = {
    "discord.com/api/webhooks", "discordapp.com/api/webhooks", "api.telegram.org/bot", "curl -f ", "curl --upload-file",
    "curl -t ", "--data-binary @", "-f \"file=@", "-f file=@", "requests.post(", "urllib.request.urlopen(", "invoke-restmethod",
    "uploadfile(", "pastebin.com/api", "transfer.sh", "file.io", ".ngrok", "smtplib", "sendmail(", "nc -w", "anonfiles", "gofile.io"};

// Scripts, launcher commands, shortcut and macro text: what does this code do?
static void code_rules(string_view t, Result &r, bool launcher, bool autostart) {
    bool dl = any(t, {"curl ", "wget ", "urllib", "requests.get", "invoke-webrequest", "downloadstring", "downloadfile", "fetch(",
                      "net.webclient", "urldownloadtofile", "xmlhttp", "http.get(", "lwp::simple", "open-uri"});
    bool dlexec = download_and_run(t);
    bool droptmp = dl && has(t, "chmod +x") && any(t, {"/tmp/", "/dev/shm", "/var/tmp", "$tmpdir", "/run/user"});
    bool b64run = (any(t, {"base64 -d", "base64 --decode", "base64 -di", "openssl enc -d", "openssl base64 -d", "xxd -r"}) &&
                   any(t, {"| sh", "|sh", "| bash", "|bash", "eval", "| python", "| perl", "sh -c"}));
    bool pyobf = has(t, "exec(") && any(t, {"b64decode", "zlib.decompress", "marshal.loads", "codecs.decode", "bytes.fromhex", "lzma.decompress"});
    bool jsobf = has(t, "eval(") && (has(t, "atob(") || (has(t, "buffer.from(") && has(t, "base64")) || count(t, {"fromcharcode", "\\x", "unescape("}) >= 2) &&
                 longest_b64(t) >= 400;
    bool obf = b64run || pyobf || jsobf || (longest_b64(t) >= 2000 && any(t, {"eval", "exec(", "| sh", "| bash", "iex"}));
    bool persist = any(t, {".config/autostart", "crontab", "/etc/cron", ">> ~/.bashrc", ">>~/.bashrc", ">> ~/.profile", ">> ~/.zshrc",
                           "systemctl --user enable", "/etc/systemd/system/", ".config/systemd/user", "/etc/rc.local", "ld.so.preload",
                           "currentversion\\run", "schtasks /create", "startup\\"});
    bool hide = any(t, {"history -c", "unset histfile", "histfile=/dev/null", "histsize=0", "rm -rf /var/log", "> /var/log/", "chattr +i",
                        "nohup", "disown", "setsid", "> /dev/null 2>&1 &", ">/dev/null 2>&1 &"});
    bool killsec = any(t, {"pkill -f clam", "killall clamd", "systemctl stop clamav", "systemctl disable clamav", "setenforce 0",
                           "ufw disable", "systemctl stop apparmor", "systemctl stop firewalld", "aa-teardown", "doodle-avd",
                           "iptables -f", "nft flush ruleset", "kill -9 -1"});

    // reverse shells: let someone on the internet type commands on this computer
    bool rev = (has(t, "/dev/tcp/") && any(t, {"bash -i", "sh -i", "0>&1", ">&", "exec "})) ||
               ((has(t, "nc ") || has(t, "ncat ") || has(t, "netcat ")) &&
                any(t, {" -e /bin/sh", " -e /bin/bash", " -e sh", " -e bash", " -c sh", " -c bash", " -e cmd", " -c /bin/sh"})) ||
               (has(t, "mkfifo") && any(t, {"nc ", "ncat ", "telnet "}) && any(t, {"/bin/sh", "/bin/bash", "sh -i"})) ||
               (has(t, "socat") && has(t, "exec:") && any(t, {"tcp:", "tcp4:", "ssl:", "openssl:"})) ||
               (has(t, "socket") && has(t, "subprocess") && has(t, "dup2(") && any(t, {"/bin/sh", "/bin/bash", "pty.spawn", "cmd.exe"})) ||
               (has(t, "socket") && any(t, {"/bin/sh -i", "/bin/bash -i", "exec(\"/bin/sh", "exec \"/bin/sh"}));
    if (rev) r.add(HIGH, "Doodle.Script.ReverseShell", "It lets someone else control this computer over the internet");

    int secrets = count(t, SECRETS);
    bool sends = any(t, SEND);
    if ((secrets >= 2 && sends) || (secrets >= 1 && any(t, {"api/webhooks", "api.telegram.org/bot"})))
        r.add(HIGH, "Doodle.Stealer", "It gathers saved passwords, cookies or crypto wallets and sends them away");
    else if (secrets >= 4)
        r.add(MEDIUM, "Doodle.Stealer", "It reads saved passwords, cookies or crypto wallets");

    bool miner = any(t, {"stratum+tcp://", "stratum+ssl://", "stratum2+tcp://", "--donate-level", "cryptonight", "randomx"}) ||
                 (has(t, "xmrig") && any(t, {"pool", "--url", "-o "}));
    if (miner)
        r.add(persist || hide || killsec ? HIGH : MEDIUM, "Doodle.Miner", "It uses this computer to mine cryptocurrency for someone");

    if (destroys(t)) r.add(HIGH, "Doodle.Script.Destructive", "It would erase your files or your disk");

    if (killsec && (dl || persist || hide)) r.add(HIGH, "Doodle.Script.SecurityOff", "It switches off security protections, then does more");
    else if (killsec) r.add(MEDIUM, "Doodle.Script.SecurityOff", "It switches off security protections");

    if (obf && (dl || dlexec)) r.add(HIGH, "Doodle.Script.Dropper", "It hides what it does, downloads code and runs it");
    else if (obf) r.add(MEDIUM, "Doodle.Script.Obfuscated", "It hides what it does and runs the hidden code");

    if (dlexec || droptmp) {
        int lvl = launcher ? HIGH : (persist || hide) ? HIGH : droptmp ? MEDIUM : LOW;
        r.add(lvl, launcher ? "Doodle.Launcher.Dropper" : "Doodle.Script.Dropper",
              launcher ? "It's a launcher that secretly downloads code and runs it" : "It downloads code from the internet and runs it");
    }
    if (persist && (dl || obf) && (hide || dlexec || obf))
        r.add(HIGH, "Doodle.Script.Persistence", "It downloads code and sets it to start every time you log in");
    if (autostart && (dl || obf || hide))
        r.add(MEDIUM, "Doodle.Autostart.Suspicious", "It starts by itself every time you log in and reaches the internet or hides");
    powershell_rules(t, r);
}

static bool in_autostart(const string &path) {
    return has(path, "/.config/autostart/") || starts(path, ".config/autostart/") || has(path, "/etc/xdg/autostart/");
}

static void desktop_rules(string_view t, const string &path, Result &r) {
    string exec, name, icon;
    size_t pos = 0;
    while (pos < t.size()) {
        size_t end = t.find('\n', pos);
        if (end == npos) end = t.size();
        string_view line = trim(t.substr(pos, end - pos));
        if (starts(line, "exec=") || starts(line, "tryexec=")) exec += string(line.substr(line.find('=') + 1)) + "\n";
        else if (starts(line, "name=") && name.empty()) name = string(trim(line.substr(5)));
        else if (starts(line, "icon=") && icon.empty()) icon = string(trim(line.substr(5)));
        pos = end + 1;
    }
    bool autostart = in_autostart(path);
    code_rules(exec, r, true, autostart);
    bool shellish = any(exec, {"sh -c", "bash", "zsh -c", "python", "perl ", "curl", "wget", "/tmp/", "/dev/shm/", "base64", "nc ", "xdg-open http"});
    string next = ext_of(name);
    if (DOC_EXT.count(next) && shellish)
        r.add(HIGH, "Doodle.Launcher.Disguised", "It looks like " + what(next) + " (“" + name + "”) but it's a launcher that runs commands");
    else if (shellish && any(icon, {"pdf", "x-office", "text-x", "image-", "folder", "document"}) && !autostart)
        r.add(MEDIUM, "Doodle.Launcher.Disguised", "It has a document's icon but runs commands when opened");
    if (any(exec, {"/tmp/", "/dev/shm/", "/var/tmp/"}))
        r.add(autostart ? HIGH : MEDIUM, "Doodle.Launcher.TempProgram", "It runs a program kept in a temporary folder");
    else if (autostart && (has(exec, "/.") && !has(exec, "/.local/bin/") && !has(exec, "/.local/share/flatpak")))
        r.add(MEDIUM, "Doodle.Autostart.Hidden", "It starts a hidden program every time you log in");
}

static void pdf_rules(string_view raw, Result &r) {
    string t = lower(raw.substr(0, 16u << 20));
    // names can be spelled with #hex escapes (/J#61vaScript) to slip past simple scanners: undo that
    string n;
    n.reserve(t.size());
    bool escaped = false;
    for (size_t i = 0; i < t.size(); i++) {
        if (t[i] == '#' && i + 2 < t.size() && isxdigit((unsigned char)t[i + 1]) && isxdigit((unsigned char)t[i + 2]) && i > 0 &&
            isalpha((unsigned char)t[i - 1])) {
            char c = (char)strtol(string(t.substr(i + 1, 2)).c_str(), nullptr, 16);
            if (isalpha((unsigned char)c)) {
                n.push_back((char)tolower((unsigned char)c));
                i += 2;
                escaped = true;
                continue;
            }
        }
        n.push_back(t[i]);
    }
    bool auto_ = any(n, {"/openaction", "/aa"});
    bool js = any(n, {"/javascript", "/js ", "/js(", "/js<", "/js/", "/js\n", "/js\r"});
    bool hid = false;
    if (escaped)
        for (auto k : {"/javascript", "/launch", "/openaction", "/aa", "/js"})
            if (has(n, k) && !has(t, k)) hid = true; // a keyword that only appears once the escapes are undone
    if (has(n, "/launch"))
        r.add(auto_ ? HIGH : MEDIUM, "Doodle.PDF.Launch", "It tries to start a program when it's opened");
    if (js && auto_)
        r.add(hid ? HIGH : MEDIUM, "Doodle.PDF.AutoScript", hid ? "It hides a script that runs as soon as it's opened" : "It runs a script as soon as it's opened");
    if (has(n, "/embeddedfile") && any(n, {".exe)", ".scr)", ".js)", ".vbs)", ".hta)", ".lnk)", ".bat)", ".desktop)", ".sh)"}))
        r.add(MEDIUM, "Doodle.PDF.EmbeddedProgram", "It carries a program hidden inside it");
}

static void html_rules(string_view t, Result &r, bool svg) {
    bool blob = has(t, "mssaveoropenblob") || (has(t, "new blob(") && has(t, ".download") && any(t, {".click()", "dispatchevent"}));
    if (blob && (longest_b64(t) >= 4000 || (has(t, "atob(") && longest_b64(t) >= 500) || has(t, "uint8array")))
        r.add(HIGH, "Doodle.HTML.Smuggling", "It hides a download inside a web page that saves itself as soon as you open it");
    if (svg && has(t, "<script") && any(t, {"atob(", "window.location", "document.location", "location.href", "location.replace", "eval("}))
        r.add(MEDIUM, "Doodle.SVG.Script", "It's a picture that runs a script and sends you somewhere else");
    if (has(t, "<form") && any(t, {"type=\"password\"", "type='password'", "type=password"}) &&
        any(t, {"action=\"http", "action='http", "api.telegram.org", "fetch(\"http", "$.post("}) && t.size() < 400000)
        r.add(LOW, "Doodle.HTML.LoginForm", "It's a saved page that asks for a password and sends it to a website");
}

static void office_macro_rules(const string &src, Result &r, const string &where) {
    if (src.empty()) return;
    bool autoexec = any(src, {"autoopen", "auto_open", "document_open", "workbook_open", "autoexec", "autoclose", "auto_close",
                              "document_close", "workbook_beforeclose", "workbook_activate", "document_contentcontrolonenter",
                              "inkpicture1_painted", "frame1_layout", "userform_initialize"});
    bool runs = any(src, {"shell(", "shell ", "wscript.shell", "shellexecute", "createprocess", "win32_process", "getobject(\"winmgmts",
                          "powershell", "cmd.exe", "cmd /c", "mshta", "certutil", "regsvr32", "rundll32", "macscript", "do shell script"});
    bool fetch = any(src, {"urldownloadtofile", "msxml2.xmlhttp", "winhttp", "serverxmlhttp", "internetexplorer.application", "adodb.stream",
                           "savetofile", "http://", "https://"});
    bool native = any(src, {"virtualalloc", "rtlmovememory", "createthread", "writeprocessmemory", "lib \"kernel32\"", "enumsystemcodepages"});
    bool obf = count(src, {"chr(", "chrw(", "strreverse", "callbyname", "replace(", "mid("}) >= 3 && longest_b64(src) >= 200;
    if (autoexec && (runs || fetch || native))
        r.add(HIGH, "Doodle.Office.MacroDropper", "Its macros run the moment it's opened" + where + " and start programs or download files");
    else if (native)
        r.add(HIGH, "Doodle.Office.MacroShellcode", "Its macros load raw machine code into memory" + where);
    else if ((runs && fetch) || (obf && (runs || fetch)))
        r.add(MEDIUM, "Doodle.Office.SuspiciousMacro", "Its macros can download files and start programs" + where);
    else if (autoexec)
        r.add(LOW, "Doodle.Office.AutoMacro", "Its macros run when it's opened" + where);
    if (!src.empty()) code_rules(src, r, false, false);
}

static void analyze(const string &path, string_view d, int depth, Result &r);

static void zip_rules(const string &path, string_view d, int depth, Result &r) {
    bool ok;
    auto entries = zip_list(d, ok);
    if (!ok) return;
    string ext = ext_of(base_name(path));
    bool office = false, ooxml_plain = ext == "docx" || ext == "xlsx" || ext == "pptx" || ext == "dotx" || ext == "xltx";
    uint64_t total = 0;
    size_t risky = 0, files = 0, budget = 64u << 20;
    for (auto &e : entries) {
        string ln = lower(e.name);
        if (ln == "[content_types].xml" || starts(ln, "word/") || starts(ln, "xl/") || starts(ln, "ppt/")) office = true;
        if (!e.name.empty() && e.name.back() != '/') files++;
        total += e.usize;
        if (starts(e.name, "/") || has(e.name, "../") || has(e.name, "..\\") || (e.name.size() > 1 && e.name[1] == ':'))
            r.add(MEDIUM, "Doodle.Archive.PathTraversal", "It tries to put files outside the folder you unpack it into");
        if (WIN_SCRIPT.count(ext_of(base_name(e.name)))) risky++;
    }
    if (total > (20ull << 30) || (d.size() > 0 && total / d.size() > 1000 && total > (1ull << 30)))
        r.add(MEDIUM, "Doodle.Archive.Bomb", "It would expand to fill your disk (a zip bomb)");
    if (!office && files >= 1 && files <= 3 && risky >= 1 && depth == 0)
        r.add(MEDIUM, "Doodle.Archive.ScriptDropper", "It holds little but a Windows script or shortcut, a common way to deliver malware");

    for (auto &e : entries) {
        if (e.name.empty() || e.name.back() == '/') continue;
        string ln = lower(e.name), bn = base_name(e.name), ex = ext_of(bn);
        bool rels = ex == "rels" || ex == "xml";
        bool interesting = CODE_EXT.count(ex) || WIN_RUN.count(ex) || NIX_RUN.count(ex) || ex == "html" || ex == "htm" ||
                           ex == "svg" || ex == "pdf" || ex == "zip" || ex == "rtf" || ex == "doc" || ex == "docm" ||
                           ex == "xls" || ex == "xlsm" || ex == "docx" || ex == "xlsx" || ex == "bin" || ex == "lnk" || ex == "iso" ||
                           (office && rels && (has(ln, "_rels/") || ln == "word/document.xml" || has(ln, "sheet")));
        if (!interesting) {
            // still check the name: “invoice.pdf.exe” inside a zip
            string inner_note;
            analyze(path + "/" + e.name, string_view(), depth + 1, r);
            continue;
        }
        string inner;
        if (e.usize > (16u << 20) || e.usize > budget || !zip_read(d, e, inner, 16u << 20)) {
            analyze(path + "/" + e.name, string_view(), depth + 1, r);
            continue;
        }
        budget -= std::min<size_t>(budget, inner.size());
        if (office && (ex == "rels" || ex == "xml")) {
            string t = lower(inner);
            if (any(t, {"ms-msdt:", "search-ms:", "ms-officecmd:", "mhtml:http"}))
                r.add(HIGH, "Doodle.Office.Follina", "It's built to run code through a Windows weakness (Follina) when opened");
            if (has(t, "attachedtemplate") && has(t, "targetmode=\"external\"") && any(t, {"http://", "https://", "\\\\"}))
                r.add(HIGH, "Doodle.Office.RemoteTemplate", "It fetches a template from the internet when opened, a common way to sneak in malware");
            if (has(t, "oleobject") && has(t, "targetmode=\"external\"") && any(t, {"http://", "https://"}))
                r.add(HIGH, "Doodle.Office.RemoteObject", "It loads an object from the internet when opened");
            if (any(t, {"ddeauto", " dde ", "\"dde\""}) && has(t, "instrtext"))
                r.add(HIGH, "Doodle.Office.DDE", "It uses a hidden Office field (DDE) to start programs");
            continue;
        }
        if (office && ln.size() >= 14 && ln.compare(ln.size() - 14, 14, "vbaproject.bin") == 0) {
            if (ooxml_plain)
                r.add(MEDIUM, "Doodle.Office.HiddenMacros", "Its name says it has no macros, but it does");
            office_macro_rules(vba_source(inner), r, "");
            continue;
        }
        if (depth < 2) analyze(path + "/" + e.name, inner, depth + 1, r);
    }
}

// The name alone: double extensions, padding, right-to-left tricks.
static void name_rules(const string &name, Result &r, bool inside) {
    string ext = ext_of(name), ext2 = ext2_of(name);
    string where = inside ? " (inside the archive: “" + name + "”)" : "";
    if (has(name, "\xe2\x80\xae") || has(name, "\xe2\x80\xad"))
        r.add(HIGH, "Doodle.Disguised.Name", "Its name uses a hidden character to fake its file type" + where);
    if (!ext2.empty() && DOC_EXT.count(ext2) && (WIN_RUN.count(ext) || NIX_RUN.count(ext))) {
        bool strong = ext != "jar" && ext != "msi" && ext != "py" && ext != "pl" && ext != "reg";
        r.add(strong ? HIGH : MEDIUM, "Doodle.Disguised.DoubleExtension",
              "It pretends to be " + what(ext2) + " but it's really a ." + ext + " program" + where);
    }
    auto dot = name.find_last_of('.');
    if (dot != string::npos && dot >= 6 && name.compare(dot - 6, 6, "      ") == 0 && (WIN_RUN.count(ext) || NIX_RUN.count(ext)))
        r.add(HIGH, "Doodle.Disguised.Padding", "Its name is padded with spaces to hide that it's a program" + where);
}

static void analyze(const string &path, string_view d, int depth, Result &r) {
    string name = base_name(path), ext = ext_of(name);
    name_rules(name, r, depth > 0);
    if (d.empty()) return;
    Kind k = detect(d);

    static const string_view EICAR = "X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*";
    if (d.substr(0, 256).find(EICAR) != npos)
        r.add(HIGH, "Doodle.Test.EICAR", "It's the harmless EICAR test file that antivirus programs are tested with");

    if ((k == K_PE || k == K_ELF || k == K_MACHO) && DOC_EXT.count(ext))
        r.add(HIGH, "Doodle.Disguised.Program", string("It's ") + kind_word(k) + " pretending to be " + what(ext));
    if (k == K_PE && (ext == "pif" || ext == "com" || ext == "cpl"))
        r.add(HIGH, "Doodle.Disguised.Program", "It's a Windows program hiding behind an old file type (." + ext + ")");
    else if (k == K_PE && ext == "scr")
        r.add(MEDIUM, "Doodle.Suspicious.Screensaver", "It's a Windows screensaver, a favourite hiding place for malware");

    switch (k) {
    case K_PE:
    case K_ELF:
    case K_MACHO: {
        string_view head = d.substr(0, 16u << 20);
        string t = lower(head), w = lower(strip_nuls(head));
        if ((has(t, "upx0") && has(t, "upx1")) || has(t, "upx!"))
            r.add(LOW, "Doodle.Packed.UPX", "It's squeezed with a packer (UPX) that malware often uses to hide");
        for (auto *s : {&t, &w}) {
            if (any(*s, {"vssadmin delete shadows", "vssadmin.exe delete shadows", "shadowcopy delete", "delete shadows /all", "recoveryenabled no",
                         "wbadmin delete catalog"}))
                r.add(HIGH, "Doodle.Ransom.DeleteBackups", "It deletes the computer's backups, which ransomware does before locking files");
            if (count(*s, {"your files have been encrypted", "your files are encrypted", "decrypt your files", "files have been locked"}) >= 1 &&
                any(*s, {".onion", "bitcoin", "monero", "btc wallet", "tor browser"}))
                r.add(HIGH, "Doodle.Ransom.Note", "It carries a ransom note demanding payment to unlock files");
            if (any(*s, {"stratum+tcp://", "stratum+ssl://", "--donate-level"}))
                r.add(MEDIUM, "Doodle.Miner", "It uses this computer to mine cryptocurrency for someone");
            if (any(*s, {"add-mppreference -exclusionpath", "set-mppreference -disablerealtimemonitoring"}))
                r.add(HIGH, "Doodle.Script.SecurityOff", "It switches off virus protection");
        }
        break;
    }
    case K_ZIP:
        zip_rules(path, d, depth, r);
        break;
    case K_OLE: {
        string src = vba_source(d);
        if (src.empty() && has(lower(strip_nuls(d.substr(0, 16u << 20))), "_vba_project"))
            r.add(LOW, "Doodle.Office.Macros", "It contains macros");
        office_macro_rules(src, r, "");
        break;
    }
    case K_RTF: {
        string t = lower(d.substr(0, 16u << 20));
        if (has(t, "\\objdata") && any(t, {"equation.3", "0002ce02", "02ce020000000000c000000000000046", "equation native"}))
            r.add(HIGH, "Doodle.RTF.EquationExploit", "It's built to break in through an old Office weakness (Equation Editor)");
        else if (has(t, "\\objdata") && has(t, "\\objupdate"))
            r.add(MEDIUM, "Doodle.RTF.AutoObject", "It runs an embedded object as soon as it's opened");
        break;
    }
    case K_PDF:
        pdf_rules(d, r);
        break;
    case K_LNK: {
        string t = lower(strip_nuls(d.substr(0, 1u << 20)));
        bool shell = any(t, {"powershell", "cmd.exe", "mshta", "wscript", "cscript", "rundll32", "regsvr32", "certutil", "bitsadmin", "conhost"});
        if (shell) {
            Result inner;
            code_rules(t, inner, true, false);
            if (inner.level() >= MEDIUM || any(t, {"http://", "https://", "-enc", "hidden", "%temp%", "\\temp\\", "appdata"}))
                r.add(HIGH, "Doodle.LNK.Dropper", "It's a Windows shortcut that secretly runs commands");
            else
                r.add(MEDIUM, "Doodle.LNK.Command", "It's a Windows shortcut that runs commands");
            for (auto &x : inner.f) r.add(x.level, x.name, x.reason);
        }
        break;
    }
    case K_SCRIPT:
    case K_TEXT: {
        string_view head = d.substr(0, 4u << 20);
        string t = (starts(head, "\xff\xfe") || starts(head, "\xfe\xff")) ? lower(strip_nuls(head)) : lower(head);
        bool desktop = ext == "desktop" || starts(t, "[desktop entry]") || has(t.substr(0, 4096), "\n[desktop entry]");
        bool html = ext == "html" || ext == "htm" || ext == "xhtml" || ext == "shtml" || ext == "svg" || ext == "mht" ||
                    starts(trim(t), "<!doctype html") || starts(trim(t), "<html") || starts(trim(t), "<svg");
        if (desktop) desktop_rules(t, path, r);
        else if (html) html_rules(t, r, ext == "svg" || starts(trim(t), "<svg") || has(t.substr(0, 512), "<svg"));
        else if (k == K_SCRIPT || CODE_EXT.count(ext) || WIN_RUN.count(ext)) code_rules(t, r, false, in_autostart(path));
        if (ext == "rtf" && has(t, "\\objdata")) {
            if (any(t, {"equation.3", "0002ce02"})) r.add(HIGH, "Doodle.RTF.EquationExploit", "It's built to break in through an old Office weakness (Equation Editor)");
        }
        break;
    }
    default:
        break;
    }
}

// ------------------------------------------------------------------ files and answers
static bool read_file(const char *path, string &out, bool &regular) {
    regular = false;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOCTTY);
    if (fd < 0) return false;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode)) {
        close(fd);
        return false;
    }
    regular = true;
    size_t want = std::min<uint64_t>(st.st_size, 16u << 20);
    char head[4] = {0};
    if (pread(fd, head, 4, 0) == 4 && memcmp(head, "PK\x03\x04", 4) == 0) want = std::min<uint64_t>(st.st_size, 96u << 20);
    out.assign(want, '\0');
    size_t got = 0;
    while (got < want) {
        ssize_t n = pread(fd, &out[got], want - got, (off_t)got);
        if (n <= 0) break;
        got += (size_t)n;
    }
    out.resize(got);
    close(fd);
    return true;
}

static void json_str(string &o, string_view s) {
    o.push_back('"');
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') {
            o.push_back('\\');
            o.push_back((char)c);
        } else if (c < 0x20) {
            char b[8];
            snprintf(b, sizeof b, "\\u%04x", c);
            o += b;
        } else
            o.push_back((char)c);
    }
    o.push_back('"');
}

static string verdict(const char *path) {
    string data;
    bool regular;
    if (!read_file(path, data, regular)) return regular ? "{\"level\":\"none\",\"error\":\"unreadable\"}" : "{\"level\":\"none\",\"error\":\"not a file\"}";
    Result r;
    analyze(path, data, 0, r);
    std::stable_sort(r.f.begin(), r.f.end(), [](const Finding &a, const Finding &b) { return a.level > b.level; });
    int lvl = r.level();
    string o = "{\"level\":\"";
    o += LEVEL_NAMES[lvl];
    o += "\"";
    if (lvl > NONE) {
        o += ",\"name\":";
        json_str(o, r.f.front().name);
    }
    o += ",\"reasons\":[";
    bool first = true;
    std::set<string> seen;
    for (auto &x : r.f) {
        if (x.level == NONE || !seen.insert(x.reason).second) continue;
        if (!first) o.push_back(',');
        json_str(o, x.reason);
        first = false;
    }
    o += "]}";
    return o;
}

int main(int argc, char **argv) {
    // Without the cage it doesn't open a single file (see sandbox.h): Doodle Antivirus shows the engine as off instead.
    if (doodle_lockdown(nullptr, 1ull << 30) != 0) {
        printf("{\"ready\":false,\"error\":\"couldn't lock itself down (seccomp), so it won't open files\"}\n");
        fflush(stdout);
        return 2;
    }
    if (argc > 1) {
        for (int i = 1; i < argc; i++) {
            string o = "{\"path\":";
            json_str(o, argv[i]);
            string v = verdict(argv[i]);
            printf("%s,%s\n", o.c_str(), v.c_str() + 1);
        }
        return 0;
    }
    printf("{\"ready\":true,\"engine\":\"Doodle heuristics 1.0\"}\n");
    fflush(stdout);
    char *line = nullptr;
    size_t cap = 0;
    ssize_t n;
    while ((n = getdelim(&line, &cap, '\0', stdin)) > 0) {
        if (line[n - 1] == '\0') n--;
        line[n] = '\0';
        printf("%s\n", verdict(line).c_str());
        if (fflush(stdout)) break;
    }
    free(line);
    return 0;
}
