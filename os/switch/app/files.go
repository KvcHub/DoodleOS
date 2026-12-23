// What there is to copy on this computer, and how much of it.
package main

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io/fs"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
	"time"
)

type file struct {
	path, to string // where it is here, and "Pictures/Summer/a.jpg": the first part says which folder there
	size     int64
	time     int64 // when it was changed, in milliseconds
	exec     bool
	group    string
}

type root struct{ path, to string }

type group struct {
	ID    string `json:"id"`
	Name  string `json:"name"`
	Note  string `json:"note"`
	On    bool   `json:"on"`
	Files int    `json:"files"`
	Bytes int64  `json:"bytes"`
	Away  int    `json:"away"` // only in the cloud, not on this computer
	Shut  bool   `json:"shut"` // this computer doesn't let us look
	roots []root
	list  []file
}

func home() string { h, _ := os.UserHomeDir(); return h }

func myID() string {
	n, _ := os.Hostname()
	h := sha256.Sum256([]byte("doodle-switch|" + runtime.GOOS + "|" + n + "|" + home()))
	return hex.EncodeToString(h[:8])
}

// Nobody misses these
var junk = map[string]bool{"desktop.ini": true, "thumbs.db": true, "ehthumbs.db": true, ".ds_store": true, ".localized": true, "icon\r": true, "$recycle.bin": true,
	"system volume information": true, ".trash": true, ".trashes": true, ".spotlight-v100": true, ".fseventsd": true, ".temporaryitems": true, ".documentrevisions-v100": true, ".directory": true}

func skip(name string) bool {
	l := strings.ToLower(name)
	return junk[l] || strings.HasPrefix(l, "._") || strings.HasPrefix(l, "~$") || strings.HasSuffix(l, ".crdownload") || strings.HasSuffix(l, ".part")
}

func (g *group) walk(r root) {
	st, err := os.Stat(r.path)
	if err != nil {
		if errors.Is(err, fs.ErrPermission) {
			g.Shut = true
		}
		return
	}
	if !st.IsDir() {
		g.add(r.path, r.to, st)
		return
	}
	g.dir(r.path, r.to, 0)
}

func (g *group) dir(path, to string, deep int) {
	if deep > 60 {
		return
	}
	l, err := os.ReadDir(path)
	if err != nil {
		if errors.Is(err, fs.ErrPermission) {
			g.Shut = true
		}
		return
	}
	hidden := g.ID == "dev"
	for _, e := range l {
		n := e.Name()
		if skip(n) || (!hidden && deep == 0 && strings.HasPrefix(n, ".")) {
			continue
		}
		p, t := filepath.Join(path, n), to+"/"+n
		if len(to) == 0 {
			t = n
		}
		st, err := e.Info()
		if err != nil {
			continue
		}
		if st.Mode()&fs.ModeSymlink != 0 { // links, and Windows' old names for folders: what they point at is copied where it is
			continue
		}
		if st.IsDir() || isFolder(st) {
			if runtime.GOOS == "darwin" {
				low := strings.ToLower(n)
				if strings.HasSuffix(low, ".photoslibrary") {
					g.photos(p, to+"/"+strings.TrimSuffix(n, filepath.Ext(n)))
					continue
				}
				if strings.HasSuffix(low, ".app") {
					continue
				}
			}
			g.dir(p, t, deep+1)
		} else if st.Mode().IsRegular() {
			g.add(p, t, st)
		}
	}
}

// Photos on a Mac keeps the pictures in one big package, with names nobody can read. They come out sorted by month.
func (g *group) photos(path, to string) {
	start := filepath.Join(path, "originals")
	if _, err := os.ReadDir(start); err != nil {
		if errors.Is(err, fs.ErrPermission) {
			g.Shut = true
		}
		return
	}
	filepath.WalkDir(start, func(p string, e fs.DirEntry, err error) error {
		if err == nil && e.Type().IsRegular() && !skip(e.Name()) {
			if st, err := e.Info(); err == nil {
				g.add(p, to+"/"+st.ModTime().Format("2006-01")+"/"+e.Name(), st)
			}
		}
		return nil
	})
}

func (g *group) add(path, to string, st fs.FileInfo) {
	if away(st) {
		g.Away++
		return
	}
	g.list = append(g.list, file{path, strings.ToValidUTF8(filepath.ToSlash(to), "_"), st.Size(), st.ModTime().UnixMilli(), runtime.GOOS != "windows" && st.Mode()&0111 != 0, g.ID})
	g.Files++
	g.Bytes += st.Size()
}

func exists(p string) bool { _, err := os.Stat(p); return err == nil }

// Where browsers keep their bookmarks, below the folder for programs' settings
func bookmarks(base map[string]string) (out []root) {
	for name, dir := range base {
		if strings.HasPrefix(name, "firefox") {
			l, _ := filepath.Glob(filepath.Join(dir, "*", "places.sqlite"))
			for _, p := range l {
				d := filepath.Dir(p)
				to := "@browser/" + name + "/" + filepath.Base(d) + "/"
				out = append(out, root{p, to + "places.sqlite"})
				if exists(p + "-wal") {
					out = append(out, root{p + "-wal", to + "places.sqlite-wal"})
				}
				b, _ := filepath.Glob(filepath.Join(d, "bookmarkbackups", "*.jsonlz4"))
				sort.Strings(b)
				if len(b) > 0 {
					out = append(out, root{b[len(b)-1], to + "backup.jsonlz4"})
				}
			}
			continue
		}
		l, _ := filepath.Glob(filepath.Join(dir, "*", "Bookmarks"))
		if exists(filepath.Join(dir, "Bookmarks")) {
			l = append(l, filepath.Join(dir, "Bookmarks"))
		}
		for _, p := range l {
			out = append(out, root{p, "@browser/" + name + "/" + filepath.Base(filepath.Dir(p)) + "/Bookmarks"})
		}
	}
	return
}

// look: everything that can be copied, counted. It takes a moment on a full computer.
func look() []*group {
	f := folders()
	known := map[string]bool{}
	gs := []*group{}
	add := func(id, name, note string, on bool, rs ...root) {
		l := []root{}
		for _, r := range rs {
			if r.path != "" && r.path != home() {
				l = append(l, r)
			}
		}
		if len(l) > 0 {
			gs = append(gs, &group{ID: id, Name: name, Note: note, On: on, roots: l})
		}
	}
	for _, k := range []string{"Documents", "Pictures", "Music", "Videos", "Desktop", "Downloads"} {
		add(strings.ToLower(k), k, "", true, root{f[k], k})
		known[filepath.Clean(f[k])] = true
	}
	other := []root{}
	l, _ := os.ReadDir(home())
	for _, e := range l {
		p := filepath.Join(home(), e.Name())
		st, err := e.Info()
		if err != nil || strings.HasPrefix(e.Name(), ".") || known[p] || notMine[strings.ToLower(e.Name())] || skip(e.Name()) || st.Mode()&fs.ModeSymlink != 0 {
			continue
		}
		inside := false // OneDrive holds the Documents that are copied already
		for k := range known {
			inside = inside || strings.HasPrefix(k, p+string(filepath.Separator))
		}
		if (st.IsDir() || isFolder(st)) && !inside {
			other = append(other, root{p, "Home/" + e.Name()})
		} else if inside {
			in, _ := os.ReadDir(p)
			for _, x := range in {
				q := filepath.Join(p, x.Name())
				if !known[q] && !strings.HasPrefix(x.Name(), ".") && !skip(x.Name()) {
					other = append(other, root{q, "Home/" + e.Name() + "/" + x.Name()})
				}
			}
		}
	}
	add("other", "Other folders", "Everything else you keep in your own folder", true, other...)
	add("bookmarks", "Bookmarks", "From every browser on this computer", true, append(bookmarks(browsers()), extra()...)...)
	add("fonts", "Fonts", "The ones you added yourself", true, root{f["Fonts"], "@fonts"})
	if w := wallpaper(); w != "" && exists(w) {
		e := strings.ToLower(filepath.Ext(w))
		if len(e) < 2 || len(e) > 5 {
			e = ".jpg"
		}
		add("wallpaper", "Wallpaper", "The picture behind your windows", true, root{w, "@wallpaper/wallpaper" + e})
	}
	dev := []root{}
	for _, n := range []string{".ssh", ".gitconfig", ".gnupg"} {
		if p := filepath.Join(home(), n); exists(p) {
			dev = append(dev, root{p, "@dev/" + n})
		}
	}
	add("dev", "Keys for programmers", "SSH and Git settings. Only if you know what they are", false, dev...)
	var wg sync.WaitGroup
	for _, g := range gs {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for _, r := range g.roots {
				g.walk(r)
			}
		}()
	}
	wg.Wait()
	out := []*group{}
	for _, g := range gs {
		if g.Files > 0 || g.Away > 0 || g.Shut {
			out = append(out, g)
		}
	}
	return out
}

// reason: why a file couldn't be read, in words
func reason(err error) string {
	switch {
	case errors.Is(err, fs.ErrPermission):
		return "not allowed"
	case errors.Is(err, fs.ErrNotExist):
		return "gone"
	case strings.Contains(err.Error(), "used by another process"), strings.Contains(err.Error(), "locked a portion"):
		return "open in another program"
	}
	return "couldn't be read"
}

// ---------------------------------------------------------------- a copy that's going on
type missed struct {
	Path string `json:"p"`
	Why  string `json:"why"`
}

type job struct {
	mu                   sync.Mutex
	State                string `json:"state"` // "", running, waiting (the line broke), done, failed
	Why                  string `json:"why"`
	Now                  string `json:"now"`
	Files, Total         int
	Bytes, All           int64
	sent                 int64 // over this line, since it last broke
	began                time.Time
	missed               []missed
	stop                 bool
	end                  msg
	To                   string
}

func (j *job) step(f file, n int64, whole bool) {
	j.mu.Lock()
	j.Now, j.Bytes = f.to, j.Bytes+n
	if whole {
		j.Files++
	}
	j.mu.Unlock()
}
func (j *job) miss(f file, why string) {
	j.mu.Lock()
	j.Files++
	j.missed = append(j.missed, missed{f.to, why})
	j.mu.Unlock()
}
func (j *job) stopped() bool { j.mu.Lock(); defer j.mu.Unlock(); return j.stop }
func (j *job) left() []missed {
	j.mu.Lock()
	defer j.mu.Unlock()
	if len(j.missed) > 500 {
		return j.missed[:500]
	}
	return append([]missed{}, j.missed...)
}
func (j *job) finish(m msg) { j.mu.Lock(); j.end = m; j.mu.Unlock() }
