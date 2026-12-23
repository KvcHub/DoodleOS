package main

import (
	"io/fs"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"
	"unsafe"
)

const system = "windows"

var notMine = map[string]bool{"appdata": true, "application data": true, "local settings": true, "searches": true, "links": true, "favorites": true, "contacts": true, "saved games": false,
	"intelgraphicsprofiles": true, "microsoftedgebackups": true, "start menu": true, "cookies": true, "recent": true, "sendto": true, "templates": true, "nethood": true, "printhood": true}

var (
	kernel = syscall.NewLazyDLL("kernel32.dll")
)

func utf(s string) *uint16 { p, _ := syscall.UTF16PtrFromString(s); return p }

const hkcu, hklm = syscall.HKEY_CURRENT_USER, syscall.HKEY_LOCAL_MACHINE

func open(root syscall.Handle, path string, wide uint32) (h syscall.Handle, ok bool) {
	return h, syscall.RegOpenKeyEx(root, utf(path), 0, syscall.KEY_READ|wide, &h) == nil
}

func value(h syscall.Handle, name string) (string, uint32, bool) {
	var t, n uint32
	if syscall.RegQueryValueEx(h, utf(name), nil, &t, nil, &n) != nil || n == 0 {
		return "", 0, false
	}
	b := make([]uint16, n/2+2)
	if syscall.RegQueryValueEx(h, utf(name), nil, &t, (*byte)(unsafe.Pointer(&b[0])), &n) != nil {
		return "", 0, false
	}
	if t == syscall.REG_DWORD {
		return "", uint32(b[0]) | uint32(b[1])<<16, true
	}
	s := syscall.UTF16ToString(b)
	if t == syscall.REG_EXPAND_SZ {
		s = regexp.MustCompile(`%([^%]+)%`).ReplaceAllStringFunc(s, func(v string) string { return os.Getenv(strings.Trim(v, "%")) })
	}
	return s, 0, true
}

func reg(root syscall.Handle, path, name string) (string, uint32, bool) {
	h, ok := open(root, path, 0)
	if !ok {
		return "", 0, false
	}
	defer syscall.RegCloseKey(h)
	return value(h, name)
}

func folders() map[string]string {
	h := home()
	out := map[string]string{"Documents": h + `\Documents`, "Pictures": h + `\Pictures`, "Music": h + `\Music`, "Videos": h + `\Videos`, "Desktop": h + `\Desktop`, "Downloads": h + `\Downloads`,
		"Fonts": os.Getenv("LOCALAPPDATA") + `\Microsoft\Windows\Fonts`}
	for k, n := range map[string]string{"Documents": "Personal", "Pictures": "My Pictures", "Music": "My Music", "Videos": "My Video", "Desktop": "Desktop", "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}"} {
		if v, _, ok := reg(hkcu, `Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders`, n); ok && v != "" && exists(v) {
			out[k] = filepath.Clean(v) // moved to another disk, or into OneDrive
		}
	}
	return out
}

func browsers() map[string]string {
	l, r := os.Getenv("LOCALAPPDATA")+`\`, os.Getenv("APPDATA")+`\`
	return map[string]string{"chrome": l + `Google\Chrome\User Data`, "edge": l + `Microsoft\Edge\User Data`, "brave": l + `BraveSoftware\Brave-Browser\User Data`, "vivaldi": l + `Vivaldi\User Data`,
		"chromium": l + `Chromium\User Data`, "opera": r + `Opera Software\Opera Stable`, "firefox": r + `Mozilla\Firefox\Profiles`}
}

func attributes(st fs.FileInfo) uint32 {
	if a, ok := st.Sys().(*syscall.Win32FileAttributeData); ok {
		return a.FileAttributes
	}
	return 0
}

// away: only in OneDrive or another cloud; opening it would download it
func away(st fs.FileInfo) bool { return attributes(st)&(0x400000|0x1000|0x40000) != 0 }

// Folders that a cloud program looks after don't say they are folders
func isFolder(st fs.FileInfo) bool {
	return attributes(st)&syscall.FILE_ATTRIBUTE_DIRECTORY != 0 && st.Mode()&fs.ModeSymlink == 0 && st.Mode()&fs.ModeIrregular != 0 && attributes(st)&0x4 == 0
}

func wallpaper() string {
	if p := os.Getenv("APPDATA") + `\Microsoft\Windows\Themes\TranscodedWallpaper`; exists(p) {
		return p
	}
	v, _, _ := reg(hkcu, `Control Panel\Desktop`, "WallPaper")
	return v
}

func info() msg {
	apps, seen := []string{}, map[string]bool{}
	for _, w := range []struct {
		root syscall.Handle
		wide uint32
	}{{hklm, 0x100}, {hklm, 0x200}, {hkcu, 0}} {
		h, ok := open(w.root, `Software\Microsoft\Windows\CurrentVersion\Uninstall`, w.wide)
		if !ok {
			continue
		}
		for i := uint32(0); ; i++ {
			var b [300]uint16
			n := uint32(len(b))
			if syscall.RegEnumKeyEx(h, i, &b[0], &n, nil, nil, nil, nil) != nil {
				break
			}
			k, ok := open(h, syscall.UTF16ToString(b[:]), w.wide)
			if !ok {
				continue
			}
			name, _, _ := value(k, "DisplayName")
			_, part, _ := value(k, "SystemComponent")
			parent, _, _ := value(k, "ParentKeyName")
			syscall.RegCloseKey(k)
			if name != "" && part != 1 && parent == "" && !seen[name] {
				seen[name] = true
				apps = append(apps, name)
			}
		}
		syscall.RegCloseKey(h)
	}
	n, _ := os.Hostname()
	_, light, ok := reg(hkcu, `Software\Microsoft\Windows\CurrentVersion\Themes\Personalize`, "AppsUseLightTheme")
	v, _, _ := reg(hklm, `SOFTWARE\Microsoft\Windows NT\CurrentVersion`, "ProductName")
	if b, _, _ := reg(hklm, `SOFTWARE\Microsoft\Windows NT\CurrentVersion`, "CurrentBuild"); len(b) == 5 && b >= "22000" {
		v = strings.Replace(v, "Windows 10", "Windows 11", 1) // Windows 11 still calls itself 10 there
	}
	_, dir, has := reg(hkcu, `Software\Microsoft\Windows\CurrentVersion\PrecisionTouchPad`, "ScrollDirection")
	return msg{"os": "windows", "version": v, "name": n, "apps": apps, "dark": ok && light == 0, "natural": !has || dir == 0}
}

// Edge is on every Windows, and can show one page as if it were a program. Anything else opens in the browser.
func window(url string) {
	for _, e := range []string{"ProgramFiles(x86)", "ProgramFiles", "ProgramW6432"} {
		p := os.Getenv(e) + `\Microsoft\Edge\Application\msedge.exe`
		if exists(p) && exec.Command(p, "--app="+url, "--window-size=920,780", "--no-first-run").Start() == nil {
			return
		}
	}
	exec.Command("rundll32", "url.dll,FileProtocolHandler", url).Start()
}

func awake() { kernel.NewProc("SetThreadExecutionState").Call(0x80000001) } // the computer doesn't fall asleep while this runs

func broadcast(p net.PacketConn) {
	if u, ok := p.(*net.UDPConn); ok {
		if c, err := u.SyscallConn(); err == nil {
			c.Control(func(fd uintptr) { syscall.SetsockoptInt(syscall.Handle(fd), syscall.SOL_SOCKET, syscall.SO_BROADCAST, 1) })
		}
	}
}

func space(dir string) int64 {
	var free uint64
	if r, _, _ := kernel.NewProc("GetDiskFreeSpaceExW").Call(uintptr(unsafe.Pointer(utf(dir))), uintptr(unsafe.Pointer(&free)), 0, 0); r == 0 {
		return -1
	}
	return int64(free)
}

func drives() (out []string) {
	m, _, _ := kernel.NewProc("GetLogicalDrives").Call()
	sys := strings.ToUpper(os.Getenv("SystemDrive"))
	for i := 0; i < 26; i++ {
		d := string(rune('A'+i)) + ":"
		if m&(1<<i) == 0 || d == sys {
			continue
		}
		t, _, _ := kernel.NewProc("GetDriveTypeW").Call(uintptr(unsafe.Pointer(utf(d + `\`))))
		if (t == 2 || t == 3) && space(d+`\`) > 0 { // a stick, or another disk
			out = append(out, d+`\`)
		}
	}
	return
}

func extra() []root { return nil }

// neighbours: the addresses this computer's network cards have met
func neighbours() []string {
	c := exec.Command(filepath.Join(os.Getenv("SystemRoot"), "System32", "arp.exe"), "-a")
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	b, _ := c.Output()
	return regexp.MustCompile(`\d+\.\d+\.\d+\.\d+`).FindAllString(string(b), -1)
}

func cable() {} // this system does it by itself
