package main

import (
	"fmt"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"
)

const system = "mac"

var notMine = map[string]bool{"library": true, "applications": true, "public": true}

func folders() map[string]string {
	h := home()
	return map[string]string{"Documents": h + "/Documents", "Pictures": h + "/Pictures", "Music": h + "/Music", "Videos": h + "/Movies", "Desktop": h + "/Desktop",
		"Downloads": h + "/Downloads", "Fonts": h + "/Library/Fonts"}
}

func browsers() map[string]string {
	s := home() + "/Library/Application Support/"
	return map[string]string{"chrome": s + "Google/Chrome", "edge": s + "Microsoft Edge", "brave": s + "BraveSoftware/Brave-Browser", "vivaldi": s + "Vivaldi", "chromium": s + "Chromium",
		"opera": s + "com.operasoftware.Opera", "arc": s + "Arc/User Data", "firefox": s + "Firefox/Profiles"}
}

// Safari keeps its bookmarks in a file of its own, behind a permission (Full Disk Access)
func extra() []root {
	return []root{{home() + "/Library/Safari/Bookmarks.plist", "@browser/safari/Safari/Bookmarks.plist"}}
}

// away: the file is only in iCloud; opening it would download it
func away(st fs.FileInfo) bool {
	s, ok := st.Sys().(*syscall.Stat_t)
	return ok && s.Flags&0x40000000 != 0
}

// The window around this program (mac/main.swift) knows the picture; asking another way would need a permission.
func wallpaper() string { return os.Getenv("SWITCH_WALLPAPER") }

func info() msg {
	apps := []string{}
	for _, d := range []string{"/Applications", "/Applications/Utilities", home() + "/Applications"} {
		l, _ := os.ReadDir(d)
		for _, e := range l {
			if n := e.Name(); strings.HasSuffix(n, ".app") {
				apps = append(apps, strings.TrimSuffix(n, ".app"))
			}
		}
	}
	n := say("scutil", "--get", "ComputerName")
	if n == "" {
		n, _ = os.Hostname()
	}
	return msg{"os": "mac", "version": say("sw_vers", "-productVersion"), "name": n, "apps": apps, "dark": say("defaults", "read", "-g", "AppleInterfaceStyle") == "Dark",
		"natural": say("defaults", "read", "-g", "com.apple.swipescrolldirection") != "0"}
}

func window(url string) { exec.Command("open", url).Start() }

func awake() { exec.Command("caffeinate", "-i", "-w", fmt.Sprint(os.Getpid())).Start() }

func drives() (out []string) {
	l, _ := os.ReadDir("/Volumes")
	for _, e := range l {
		p := filepath.Join("/Volumes", e.Name())
		var s syscall.Statfs_t
		if st, err := os.Lstat(p); err != nil || st.Mode()&fs.ModeSymlink != 0 || syscall.Statfs(p, &s) != nil {
			continue
		}
		if s.Flags&0x1 == 0 && s.Flags&0x1000 != 0 && s.Flags&0x00100000 == 0 { // can be written, is in this computer, is shown to people
			out = append(out, p)
		}
	}
	return
}

// neighbours: the addresses this computer's network cards have met
func neighbours() []string {
	return regexp.MustCompile(`\d+\.\d+\.\d+\.\d+`).FindAllString(say("arp", "-an"), -1)
}

func cable() {} // this system does it by itself
