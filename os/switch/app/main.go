// SwitchToDoodleOS: copies what's yours from a Windows PC, a Mac or a Linux computer to your new DoodleOS computer, over
// the network or a cable, or onto a USB drive. It only reads here, changes nothing, and sends nothing anywhere else.
package main

import (
	"crypto/rand"
	"crypto/subtle"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
)

//go:embed page.html
var page string

var version = "dev"

var atEnd []func()

// leave: ends the program, and takes back what it had to set up
func leave(code int) {
	for _, f := range atEnd {
		f()
	}
	os.Exit(code)
}

func itoa(n int) string { return strconv.Itoa(n) }

type app struct {
	mu      sync.Mutex
	link    *link
	address string
	code    string
	groups  []*group
	looking bool
	job     *job
	seen    time.Time
}

var a = &app{seen: time.Now()}

// connect: the right computer is the one the code belongs to, so nobody has to choose
func (a *app) connect(code, address string) error {
	code = tidy(code)
	if len(code) != 12 {
		return errors.New("The code has 12 letters and numbers. It's on the screen of your DoodleOS computer.")
	}
	var err error
	try := func(to string) bool {
		var l *link
		if l, err = dial(to, code); err != nil {
			return false
		}
		a.mu.Lock()
		a.link, a.address, a.code = l, to, code
		a.mu.Unlock()
		return true
	}
	if address = strings.TrimSpace(address); address != "" {
		if try(address) {
			return nil
		}
		if errors.Is(err, errCode) {
			return errors.New("That isn't the code of this computer. Look at its screen again.")
		}
		return fmt.Errorf("There's no DoodleOS computer waiting at %s. Is “Bring Your Things” open there?", address)
	}
	found := find(2500 * time.Millisecond)
	if len(found) == 0 {
		n := len(atEnd)
		if cable(); len(atEnd) > n {
			found = find(6 * time.Second)
		}
	}
	wrong := false
	for _, to := range found {
		if try(to) {
			return nil
		}
		wrong = wrong || errors.Is(err, errCode)
	}
	if wrong {
		return errors.New("That isn't the right code. Look at the screen of your DoodleOS computer again.")
	}
	if len(found) > 0 {
		return errors.New("Your DoodleOS computer is there, but didn't answer properly. Close “Bring Your Things” there, open it again and use the new code.")
	}
	return errors.New("No DoodleOS computer found. Both computers have to be in the same network (or joined by a cable), with “Bring Your Things” open on the new one. You can also type its address below.")
}

func (a *app) start(ids []string, drive string) error {
	want := map[string]bool{}
	for _, i := range ids {
		want[i] = true
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.job != nil && (a.job.State == "running" || a.job.State == "waiting") {
		return errors.New("It's copying already.")
	}
	j := &job{State: "running", began: time.Now()}
	files, parts := []file{}, []msg{}
	for _, g := range a.groups {
		if want[g.ID] && g.Files > 0 {
			files = append(files, g.list...)
			parts = append(parts, msg{"id": g.ID, "name": g.Name, "files": g.Files, "bytes": g.Bytes})
			j.All += g.Bytes
			j.Total += g.Files
		}
	}
	if len(files) == 0 {
		return errors.New("Choose something to copy.")
	}
	plan := msg{"t": "plan", "files": j.Total, "bytes": j.All, "groups": parts}
	if drive != "" {
		if f := space(drive); f >= 0 && f < j.All/20 {
			return errors.New("There's almost no room on that drive.")
		}
		j.To = drive
		a.job = j
		go func() { j.over(toDrive(drive, files, plan, j)) }()
		return nil
	}
	if a.link == nil {
		return errors.New("Type the code first.")
	}
	if a.link.free > 0 && a.link.free < j.All {
		return fmt.Errorf("There isn't enough room on %s. Choose less.", a.link.name)
	}
	j.To = a.link.name
	a.job = j
	go a.run(files, plan, j)
	return nil
}

// run: sends everything. When the line breaks it connects again and goes on where it was, for a quarter of an hour.
func (a *app) run(files []file, plan msg, j *job) {
	a.mu.Lock()
	l, to, code := a.link, a.address, a.code
	a.mu.Unlock()
	broke, idle := time.Time{}, 0
	for {
		j.mu.Lock()
		j.Files, j.Bytes, j.missed = 0, 0, nil
		j.State = "running"
		j.mu.Unlock()
		err := l.send(files, plan, j)
		l.c.Close()
		var s stopped
		for m := range l.in { // it may have said why
			if m.s("t") == "stop" && err != nil {
				err = stopped{m.s("why")}
			}
		}
		if err == nil || errors.As(err, &s) {
			j.over(err)
			break
		}
		j.mu.Lock()
		if j.sent > 0 || broke.IsZero() {
			broke, idle = time.Now(), 0
		} else if idle++; idle > 20 { // it connects, but nothing ever arrives
			j.mu.Unlock()
			j.over(stopped{"line"})
			break
		}
		j.sent = 0
		j.mu.Unlock()
		j.mu.Lock()
		j.State = "waiting"
		j.mu.Unlock()
		for {
			if j.stopped() {
				j.over(stopped{"you"})
				return
			}
			if time.Since(broke) > 15*time.Minute {
				j.over(stopped{"line"})
				return
			}
			time.Sleep(2 * time.Second)
			if n, err := dial(to, code); err == nil {
				l = n
				break
			} else if errors.Is(err, errCode) {
				j.over(stopped{"code"})
				return
			}
			for _, x := range find(1500 * time.Millisecond) { // it can have another address now
				to = x
			}
		}
	}
	a.mu.Lock()
	a.link = nil
	a.mu.Unlock()
}

// lost: the line is gone while nothing was being copied (Bring Your Things was closed there)
func (a *app) lost(l *link) {
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.link == l && (a.job == nil || (a.job.State != "running" && a.job.State != "waiting")) {
		a.link = nil
	}
}

func (j *job) over(err error) {
	j.mu.Lock()
	defer j.mu.Unlock()
	j.State = "done"
	if err != nil {
		j.State, j.Why = "failed", err.Error()
	}
}

func (a *app) state() msg {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.seen = time.Now()
	m := msg{"system": system, "version": version, "looking": a.looking, "groups": a.groups, "to": nil}
	if a.link != nil {
		m["to"] = msg{"name": a.link.name, "free": a.link.free}
	}
	if j := a.job; j != nil {
		j.mu.Lock()
		sec := time.Since(j.began).Seconds()
		m["job"] = msg{"state": j.State, "why": j.Why, "now": j.Now, "files": j.Files, "total": j.Total, "bytes": j.Bytes, "all": j.All, "seconds": sec, "to": j.To, "end": j.end, "missed": len(j.missed), "left": j.missed[:min(len(j.missed), 200)]}
		j.mu.Unlock()
	}
	return m
}

func (a *app) look() {
	a.mu.Lock()
	if a.looking {
		a.mu.Unlock()
		return
	}
	a.looking = true
	a.mu.Unlock()
	g := look()
	a.mu.Lock()
	a.groups, a.looking = g, false
	a.mu.Unlock()
}

func (a *app) post(what string, b msg) (any, error) {
	switch what {
	case "connect":
		return msg{}, a.connect(b.s("code"), b.s("address"))
	case "look":
		go a.look()
	case "start":
		l := []string{}
		x, _ := b["groups"].([]any)
		for _, v := range x {
			if s, ok := v.(string); ok {
				l = append(l, s)
			}
		}
		d := b.s("drive")
		if d != "" {
			ok := false
			for _, x := range drives() {
				ok = ok || x == d
			}
			if !ok {
				return nil, errors.New("That drive isn't there any more.")
			}
		}
		return msg{}, a.start(l, d)
	case "stop":
		a.mu.Lock()
		if a.job != nil {
			a.job.mu.Lock()
			a.job.stop = true
			a.job.mu.Unlock()
		}
		a.mu.Unlock()
	case "drives":
		l := []msg{}
		for _, d := range drives() {
			n := filepath.Base(d)
			if system == "windows" {
				n = d[:2]
			}
			l = append(l, msg{"path": d, "name": n, "free": space(d)})
		}
		return msg{"drives": l}, nil
	case "again":
		a.mu.Lock()
		a.job = nil
		a.mu.Unlock()
	case "quit":
		go func() { time.Sleep(200 * time.Millisecond); leave(0) }()
	default:
		return nil, errors.New("unknown")
	}
	return msg{}, nil
}

func serve(ready func(url string)) {
	k := make([]byte, 16)
	rand.Read(k)
	key := hex.EncodeToString(k)
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	host := ln.Addr().String()
	same := func(x, y string) bool { return subtle.ConstantTimeCompare([]byte(x), []byte(y)) == 1 }
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("Cache-Control", "no-store")
		if r.Host != host { // only this computer, and no website pretending to be it
			http.Error(w, "", 403)
			return
		}
		if r.Method == "GET" && same(r.URL.Path, "/"+key) {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			io.WriteString(w, page)
			return
		}
		what, ok := strings.CutPrefix(r.URL.Path, "/api/")
		if !ok || !same(r.Header.Get("X-Key"), key) {
			http.Error(w, "", 403)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		if r.Method == "GET" {
			json.NewEncoder(w).Encode(a.state())
			return
		}
		var b msg
		json.NewDecoder(io.LimitReader(r.Body, 1<<20)).Decode(&b)
		out, err := a.post(what, b)
		if err != nil {
			w.WriteHeader(400)
			out = msg{"error": err.Error()}
		}
		json.NewEncoder(w).Encode(out)
	})
	ready("http://" + host + "/" + key)
	http.Serve(ln, h)
}

func main() {
	code := flag.String("code", "", "copy without a window: the code DoodleOS shows")
	address := flag.String("address", "", "the address DoodleOS shows, if it isn't found by itself")
	drive := flag.String("drive", "", "copy to this folder of a USB drive instead")
	only := flag.String("only", "", "what to copy, like documents,pictures,bookmarks (everything that's on in the window)")
	list := flag.Bool("list", false, "show what there is to copy")
	flag.Parse()
	c := make(chan os.Signal, 1)
	signal.Notify(c, os.Interrupt, syscall.SIGTERM)
	go func() { <-c; leave(1) }()
	if *code != "" || *drive != "" || *list {
		leave(alone(*code, *address, *drive, *only, *list))
	}
	wrapped := os.Getenv("SWITCH_WINDOW") != "" // the Mac app has a window of its own, and stops us when it closes
	go a.look()
	go func() { runtime.LockOSThread(); awake(); select {} }()
	if wrapped {
		go func() { io.Copy(io.Discard, os.Stdin); leave(0) }()
	} else {
		go func() { // nobody is looking any more, and nothing is going on
			for {
				time.Sleep(5 * time.Second)
				a.mu.Lock()
				busy := a.job != nil && (a.job.State == "running" || a.job.State == "waiting")
				gone := time.Since(a.seen) > 150*time.Second
				a.mu.Unlock()
				if gone && !busy {
					leave(0)
				}
			}
		}()
	}
	serve(func(url string) {
		if wrapped {
			fmt.Println(url)
		} else {
			window(url)
		}
	})
}

func alone(code, address, drive, only string, list bool) int {
	a.look()
	ids := []string{}
	for _, g := range a.groups {
		if list {
			fmt.Printf("%-10s %6d files %12d bytes  %s", g.ID, g.Files, g.Bytes, g.Name)
			if g.Away > 0 {
				fmt.Printf(" (%d only in the cloud)", g.Away)
			}
			if g.Shut {
				fmt.Print(" (not allowed to look)")
			}
			fmt.Println()
		}
		if (only == "" && g.On) || (only != "" && strings.Contains(","+only+",", ","+g.ID+",")) {
			ids = append(ids, g.ID)
		}
	}
	if list {
		return 0
	}
	if drive == "" {
		if err := a.connect(code, address); err != nil {
			fmt.Fprintln(os.Stderr, err)
			return 1
		}
	}
	if err := a.start(ids, drive); err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	for {
		time.Sleep(300 * time.Millisecond)
		j := a.state()["job"].(msg)
		fmt.Printf("\r%v %v/%v files, %v/%v bytes   ", j["state"], j["files"], j["total"], j["bytes"], j["all"])
		if j["state"] == "done" || j["state"] == "failed" {
			fmt.Println(j["why"], j["end"])
			for _, m := range j["left"].([]missed) {
				fmt.Println("  not copied:", m.Path, "-", m.Why)
			}
			if j["state"] == "failed" {
				return 1
			}
			return 0
		}
	}
}
