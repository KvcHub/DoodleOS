package main

import (
	"bufio"
	"io/fs"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"
)

const system = "linux"

var notMine = map[string]bool{"snap": true, "public": true, "templates": true}

func folders() map[string]string {
	h := home()
	out := map[string]string{"Documents": h + "/Documents", "Pictures": h + "/Pictures", "Music": h + "/Music", "Videos": h + "/Videos", "Desktop": h + "/Desktop", "Downloads": h + "/Downloads",
		"Fonts": h + "/.local/share/fonts"}
	if f, err := os.Open(h + "/.config/user-dirs.dirs"); err == nil { // they have other names in other languages
		defer f.Close()
		names := map[string]string{"DOCUMENTS": "Documents", "PICTURES": "Pictures", "MUSIC": "Music", "VIDEOS": "Videos", "DESKTOP": "Desktop", "DOWNLOAD": "Downloads", "PUBLICSHARE": "-", "TEMPLATES": "-"}
		re := regexp.MustCompile(`^XDG_([A-Z]+)_DIR="(.*)"`)
		for s := bufio.NewScanner(f); s.Scan(); {
			if m := re.FindStringSubmatch(s.Text()); m != nil && names[m[1]] != "" {
				p := filepath.Clean(strings.Replace(m[2], "$HOME", h, 1))
				if names[m[1]] == "-" {
					notMine[strings.ToLower(filepath.Base(p))] = true
				} else if p != h {
					out[names[m[1]]] = p
				}
			}
		}
	}
	return out
}

func browsers() map[string]string {
	h := home()
	out := map[string]string{}
	for n, l := range map[string][]string{
		"chrome": {".config/google-chrome", ".var/app/com.google.Chrome/config/google-chrome"}, "edge": {".config/microsoft-edge", ".var/app/com.microsoft.Edge/config/microsoft-edge"},
		"brave": {".config/BraveSoftware/Brave-Browser", ".var/app/com.brave.Browser/config/BraveSoftware/Brave-Browser", "snap/brave/current/.config/BraveSoftware/Brave-Browser"},
		"vivaldi": {".config/vivaldi"}, "chromium": {".config/chromium", "snap/chromium/common/chromium", ".var/app/org.chromium.Chromium/config/chromium"}, "opera": {".config/opera"},
		"firefox": {".mozilla/firefox", "snap/firefox/common/.mozilla/firefox", ".var/app/org.mozilla.firefox/.mozilla/firefox", ".config/mozilla/firefox"}} {
		i := 0
		for _, d := range l {
			if p := filepath.Join(h, d); exists(p) {
				k := n
				if i > 0 {
					k += string(rune('1' + i))
				}
				out[k], i = p, i+1
			}
		}
	}
	return out
}

func away(fs.FileInfo) bool { return false }

func fromURI(s string) string {
	s = strings.Trim(s, "'\"")
	if u, err := url.Parse(s); err == nil && u.Scheme == "file" {
		return u.Path
	}
	if strings.HasPrefix(s, "/") {
		return s
	}
	return ""
}

func wallpaper() string {
	if strings.Contains(strings.ToUpper(os.Getenv("XDG_CURRENT_DESKTOP")), "KDE") {
		b, _ := os.ReadFile(home() + "/.config/plasma-org.kde.plasma.desktop-appletsrc")
		if m := regexp.MustCompile(`(?m)^Image=(.+)$`).FindStringSubmatch(string(b)); m != nil {
			if p := fromURI(m[1]); !strings.HasSuffix(p, "/") {
				return p
			}
		}
		return ""
	}
	p := fromURI(say("gsettings", "get", "org.gnome.desktop.background", "picture-uri"))
	if strings.HasSuffix(p, ".xml") {
		return ""
	}
	return p
}

func info() msg {
	apps, ids := []string{}, []string{}
	for _, d := range []string{"/usr/share/applications", "/usr/local/share/applications", "/var/lib/snapd/desktop/applications", home() + "/.local/share/applications"} {
		l, _ := filepath.Glob(d + "/*.desktop")
		for _, p := range l {
			b, _ := os.ReadFile(p)
			s := string(b)
			if i := strings.Index(s[min(1, len(s)):], "\n["); i > 0 {
				s = s[:i+1]
			}
			if m := regexp.MustCompile(`(?m)^Name=(.+)$`).FindStringSubmatch(s); m != nil && !strings.Contains(s, "NoDisplay=true") && !strings.Contains(s, "Hidden=true") {
				apps = append(apps, m[1])
			}
		}
	}
	for _, d := range []string{"/var/lib/flatpak/app", home() + "/.local/share/flatpak/app"} {
		l, _ := os.ReadDir(d)
		for _, e := range l {
			ids = append(ids, e.Name())
		}
	}
	n, _ := os.Hostname()
	v := ""
	if b, err := os.ReadFile("/etc/os-release"); err == nil {
		if m := regexp.MustCompile(`(?m)^PRETTY_NAME="?([^"\n]+)`).FindStringSubmatch(string(b)); m != nil {
			v = m[1]
		}
	}
	return msg{"os": "linux", "version": v, "name": n, "apps": apps, "flatpaks": ids, "dark": strings.Contains(say("gsettings", "get", "org.gnome.desktop.interface", "color-scheme"), "dark"),
		"natural": say("gsettings", "get", "org.gnome.desktop.peripherals.touchpad", "natural-scroll") != "false"}
}

func window(url string) {
	for _, b := range []string{"chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "brave-browser", "microsoft-edge", "vivaldi"} {
		if p, err := exec.LookPath(b); err == nil {
			if exec.Command(p, "--app="+url, "--window-size=900,760").Start() == nil {
				return
			}
		}
	}
	exec.Command("xdg-open", url).Start()
}

func awake() {
	exec.Command("systemd-inhibit", "--what=idle:sleep", "--who=SwitchToDoodleOS", "--why=Copying your things", "tail", "--pid="+itoa(os.Getpid()), "-f", "/dev/null").Start()
}

func drives() (out []string) {
	b, _ := os.ReadFile("/proc/self/mounts")
	for _, l := range strings.Split(string(b), "\n") {
		f := strings.Fields(l)
		if len(f) < 4 || !strings.HasPrefix(f[0], "/dev/") {
			continue
		}
		p := strings.NewReplacer(`\040`, " ", `\011`, "\t", `\134`, `\`).Replace(f[1])
		if (strings.HasPrefix(p, "/media/") || strings.HasPrefix(p, "/run/media/") || strings.HasPrefix(p, "/mnt/")) && syscall.Access(p, 2) == nil {
			out = append(out, p)
		}
	}
	return
}

func extra() []root { return nil }

// cable: a bare cable between two computers has nobody who hands out addresses, and NetworkManager gives up on it. It gets
// one of its own choosing while this program runs; nothing about it is kept.
func cable() {
	l, _ := filepath.Glob("/sys/class/net/*/carrier")
	for _, p := range l {
		d := filepath.Base(filepath.Dir(p))
		b, _ := os.ReadFile(p)
		st := say("nmcli", "-g", "GENERAL.TYPE,GENERAL.STATE", "dev", "show", d)
		if strings.TrimSpace(string(b)) != "1" || !strings.HasPrefix(st, "ethernet") || strings.Contains(st, "100 ") {
			continue
		}
		n := "SwitchToDoodleOS " + d
		say("nmcli", "con", "add", "save", "no", "type", "ethernet", "ifname", d, "con-name", n, "connection.autoconnect", "no", "ipv4.method", "link-local", "ipv6.method", "link-local")
		say("nmcli", "con", "up", n)
		atEnd = append(atEnd, func() { say("nmcli", "con", "delete", n) })
	}
}

// neighbours: the addresses this computer's network cards have met
func neighbours() (out []string) {
	b, _ := os.ReadFile("/proc/net/arp")
	for _, l := range strings.Split(string(b), "\n") {
		if f := strings.Fields(l); len(f) > 3 && f[2] != "0x0" {
			out = append(out, f[0])
		}
	}
	return
}
