// The line to the DoodleOS computer: finding it, making sure it is the right one, and sending files that can go on
// where they stopped. The other end is services/doodled/mover.py; the messages are described there.
package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"

	"golang.org/x/crypto/scrypt"
)

const (
	port     = 1823
	letters  = "23456789ABCDEFGHJKMNPQRSTVWXYZ" // nothing that looks like something else
	question = "doodle-switch?1"
)

var errCode = errors.New("code")

type link struct {
	c    net.Conn
	w    *bufio.Writer
	r    *bufio.Reader
	mu   sync.Mutex
	name string
	free int64
	in   chan msg
	err  error
}

type msg map[string]any

func (m msg) s(k string) string { v, _ := m[k].(string); return v }
func (m msg) n(k string) int64  { v, _ := m[k].(float64); return int64(v) }

// tidy: what was typed as a code, in the way it was meant
func tidy(s string) string {
	s = strings.ToUpper(s)
	out := ""
	for _, r := range s {
		if strings.ContainsRune(letters, r) {
			out += string(r)
		}
	}
	return out
}

// who: the first eight characters of the code belong to the certificate of the right computer. Working them out takes a
// tenth of a second on purpose: trying certificates until one fits would take somebody in between centuries.
func who(cert []byte) string {
	h := sha256.Sum256(cert)
	k, err := scrypt.Key(h[:], []byte("doodle-switch|1"), 1<<15, 8, 1, 8)
	if err != nil {
		return ""
	}
	n := binary.BigEndian.Uint64(k)
	out := make([]byte, 8)
	for i := range out {
		out[i] = letters[n%uint64(len(letters))]
		n /= uint64(len(letters))
	}
	return string(out)
}

// find: the addresses of computers that wait for things, as they answer. It asks everybody at once, and then knocks on
// every door of small networks, for networks that don't pass such questions on.
func find(wait time.Duration) []string {
	found, mu := []string{}, sync.Mutex{}
	add := func(a string) {
		mu.Lock()
		defer mu.Unlock()
		for _, x := range found {
			if x == a {
				return
			}
		}
		found = append(found, a)
	}
	ifs, _ := net.Interfaces()
	var wg sync.WaitGroup
	end := time.Now().Add(wait)
	ask := func(network string, to []net.Addr) {
		defer wg.Done()
		p, err := net.ListenPacket(network, ":0")
		if err != nil {
			return
		}
		defer p.Close()
		broadcast(p)
		go func() {
			for i := 0; i < 4; i++ {
				for _, a := range to {
					p.WriteTo([]byte(question), a)
				}
				time.Sleep(350 * time.Millisecond)
			}
		}()
		p.SetReadDeadline(end)
		b := make([]byte, 2000)
		for {
			n, a, err := p.ReadFrom(b)
			if err != nil {
				return
			}
			var m msg
			if json.Unmarshal(b[:n], &m) == nil && m.s("t") == "here" {
				u := a.(*net.UDPAddr)
				add(net.JoinHostPort((&net.IPAddr{IP: u.IP, Zone: u.Zone}).String(), strconv.Itoa(int(m.n("port")))))
			}
		}
	}
	v4 := []net.Addr{&net.UDPAddr{IP: net.IPv4bcast, Port: port}}
	v6 := []net.Addr{}
	knock := []string{}
	for _, f := range ifs {
		if f.Flags&net.FlagUp == 0 || f.Flags&net.FlagLoopback != 0 {
			continue
		}
		v6 = append(v6, &net.UDPAddr{IP: net.ParseIP("ff02::1"), Port: port, Zone: f.Name})
		as, _ := f.Addrs()
		for _, a := range as {
			n, ok := a.(*net.IPNet)
			if !ok || n.IP.To4() == nil {
				continue
			}
			ip, m := n.IP.To4(), n.Mask
			b := make(net.IP, 4)
			for i := range b {
				b[i] = ip[i] | ^m[len(m)-4+i]
			}
			v4 = append(v4, &net.UDPAddr{IP: b, Port: port})
			if n.IP.IsPrivate() {
				for i := 1; i < 255; i++ {
					if byte(i) != ip[3] {
						knock = append(knock, fmt.Sprintf("%d.%d.%d.%d:%d", ip[0], ip[1], ip[2], i, port))
					}
				}
			}
		}
	}
	// The way printers are found (mDNS): firewalls that throw other answers away let these through. Whoever says our
	// service's name is the computer we look for; the rest of the answer doesn't matter.
	group := &net.UDPAddr{IP: net.IPv4(224, 0, 0, 251), Port: 5353}
	service := []byte("\x0e_doodle-switch\x04_tcp\x05local\x00")
	for _, f := range ifs {
		if f.Flags&net.FlagUp == 0 || f.Flags&net.FlagMulticast == 0 || f.Flags&net.FlagLoopback != 0 {
			continue
		}
		c, err := net.ListenMulticastUDP("udp4", &f, group)
		if err != nil {
			continue
		}
		wg.Add(1)
		go func() {
			defer wg.Done()
			defer c.Close()
			go func() {
				q := append(append(make([]byte, 5, 64), 1, 0, 0, 0, 0, 0, 0), service...)
				for i := 0; i < 3; i++ {
					c.WriteTo(append(q, 0, 12, 0, 1), group)
					time.Sleep(700 * time.Millisecond)
				}
			}()
			c.SetReadDeadline(end)
			b := make([]byte, 9000)
			for {
				n, a, err := c.ReadFromUDP(b)
				if err != nil {
					return
				}
				if n > 3 && b[2]&0x80 != 0 && bytes.Contains(b[:n], []byte("_doodle-switch")) {
					add(net.JoinHostPort(a.IP.String(), strconv.Itoa(port)))
				}
			}
		}()
	}
	wg.Add(2)
	go ask("udp4", v4)
	go ask("udp6", v6)
	if len(knock) > 254*4 { // virtual machines and containers bring networks of their own
		knock = knock[:254*4]
	}
	room := make(chan bool, 120)
	try := func(a string) {
		wg.Add(1)
		go func() {
			defer wg.Done()
			room <- true
			defer func() { <-room }()
			if time.Now().After(end) {
				return
			}
			c, err := net.DialTimeout("tcp", a, 600*time.Millisecond)
			if err == nil {
				c.Close()
				add(a)
			}
		}()
	}
	for _, a := range knock {
		try(a)
	}
	// This computer's own firewall may throw the answers away. But whoever wants to answer asks for our hardware address
	// first, so the network card knows it now: knock there too.
	met := map[string]bool{}
	for time.Until(end) > 700*time.Millisecond {
		time.Sleep(500 * time.Millisecond)
		for _, ip := range neighbours() {
			if p := net.ParseIP(ip).To4(); p != nil && !met[ip] && len(met) < 500 && (p.IsPrivate() || p.IsLinkLocalUnicast()) {
				met[ip] = true
				try(net.JoinHostPort(ip, strconv.Itoa(port)))
			}
		}
	}
	wg.Wait()
	sort.SliceStable(found, func(i, j int) bool { return direct(found[i]) && !direct(found[j]) })
	return found
}

// direct: over a cable between the two computers, which is faster than the Wi-Fi they may also share
func direct(a string) bool { return strings.HasPrefix(a, "169.254.") || strings.HasPrefix(a, "[fe80:") }

func dial(address, code string) (*link, error) {
	if _, _, err := net.SplitHostPort(address); err != nil {
		address = net.JoinHostPort(strings.Trim(address, "[]"), strconv.Itoa(port))
	}
	right := false
	c, err := tls.DialWithDialer(&net.Dialer{Timeout: 6 * time.Second, KeepAlive: 15 * time.Second}, "tcp", address, &tls.Config{
		MinVersion: tls.VersionTLS13, InsecureSkipVerify: true, // nobody signs these certificates: the code says whose it is
		VerifyPeerCertificate: func(raw [][]byte, _ [][]*x509.Certificate) error {
			if len(raw) == 1 && who(raw[0]) == code[:8] {
				right = true
				return nil
			}
			return errCode
		}})
	if err != nil {
		if errors.Is(err, errCode) {
			return nil, errCode
		}
		return nil, err
	}
	if !right {
		c.Close()
		return nil, errCode
	}
	l := &link{c: c, w: bufio.NewWriterSize(c, 1<<18), r: bufio.NewReaderSize(c, 1<<16), in: make(chan msg, 64)}
	if err := l.say(msg{"t": "hello", "v": 1, "secret": code[8:], "id": myID(), "info": info()}); err != nil {
		return nil, err
	}
	m, err := l.hear()
	if err != nil {
		c.Close()
		return nil, err
	}
	if m.s("t") != "ok" {
		c.Close()
		if m.s("why") == "code" {
			return nil, errCode
		}
		return nil, errors.New(m.s("why"))
	}
	l.name, l.free = m.s("name"), m.n("free")
	go func() { // so the other side knows we're still here while somebody chooses, or nothing has to be sent
		for {
			time.Sleep(20 * time.Second)
			if l.say(msg{"t": "beat"}) != nil {
				return
			}
		}
	}()
	go func() {
		for {
			m, err := l.hear()
			if err != nil {
				l.err = err
				close(l.in)
				a.lost(l)
				return
			}
			if m.s("t") != "beat" {
				l.in <- m
			}
		}
	}()
	return l, nil
}

// frames: one letter (J a message, D a piece of a file), four bytes of length, then the contents
func (l *link) frame(kind byte, b []byte) error {
	var h [5]byte
	h[0] = kind
	binary.BigEndian.PutUint32(h[1:], uint32(len(b)))
	l.c.SetWriteDeadline(time.Now().Add(90 * time.Second))
	if _, err := l.w.Write(h[:]); err != nil {
		return err
	}
	_, err := l.w.Write(b)
	return err
}

func (l *link) say(m msg) error {
	b, err := json.Marshal(m)
	if err != nil {
		return err
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	if err := l.frame('J', b); err != nil {
		return err
	}
	return l.w.Flush()
}

func (l *link) hear() (msg, error) {
	l.c.SetReadDeadline(time.Now().Add(90 * time.Second))
	var h [5]byte
	if _, err := io.ReadFull(l.r, h[:]); err != nil {
		return nil, err
	}
	n := binary.BigEndian.Uint32(h[1:])
	if h[0] != 'J' || n > 8<<20 {
		return nil, errors.New("strange answer")
	}
	b := make([]byte, n)
	if _, err := io.ReadFull(l.r, b); err != nil {
		return nil, err
	}
	var m msg
	return m, json.Unmarshal(b, &m)
}

type stopped struct{ why string } // the other side doesn't want to go on: trying again wouldn't help

func (s stopped) Error() string { return s.why }

// await: the next message of this kind
func (l *link) await(kind string) (msg, error) {
	for m := range l.in {
		switch m.s("t") {
		case kind:
			return m, nil
		case "stop":
			return nil, stopped{m.s("why")}
		}
	}
	if l.err != nil {
		return nil, l.err
	}
	return nil, io.ErrUnexpectedEOF
}

const batch = 400

// send: everything in the list. The other side says for every file where to start: at the beginning, in the middle, or not at all.
func (l *link) send(files []file, plan msg, j *job) error {
	if err := l.say(plan); err != nil {
		return err
	}
	if _, err := l.await("ready"); err != nil {
		return err
	}
	type piece struct {
		n     int
		files []file
	}
	ask := func(n int) (*piece, error) {
		if n*batch >= len(files) {
			return nil, nil
		}
		p := &piece{n, files[n*batch : min((n+1)*batch, len(files))]}
		list := make([][]any, len(p.files))
		for i, f := range p.files {
			x := 0
			if f.exec {
				x = 1
			}
			list[i] = []any{f.to, f.size, f.time, x}
		}
		return p, l.say(msg{"t": "batch", "n": n, "files": list})
	}
	now, err := ask(0)
	buf := make([]byte, 1<<18)
	for now != nil && err == nil {
		var next *piece
		if next, err = ask(now.n + 1); err != nil { // asked early, so the line never waits for an answer
			return err
		}
		var m msg
		if m, err = l.await("want"); err != nil {
			return err
		}
		from, _ := m["from"].([]any)
		if len(from) != len(now.files) || int(m.n("n")) != now.n {
			return errors.New("strange answer")
		}
		for i, f := range now.files {
			at, _ := from[i].(float64)
			if at < 0 {
				j.step(f, f.size, true)
				continue
			}
			if err = l.one(now.n, i, f, int64(at), buf, j); err != nil {
				return err
			}
		}
		now = next
	}
	if err != nil {
		return err
	}
	if err := l.say(msg{"t": "done", "left": j.left()}); err != nil {
		return err
	}
	m, err := l.await("bye")
	if err == nil {
		j.finish(m)
	}
	return err
}

func (l *link) one(n, i int, f file, at int64, buf []byte, j *job) error {
	if j.stopped() {
		l.say(msg{"t": "stop"})
		return stopped{"you"}
	}
	end := msg{"t": "end", "ok": true}
	h, err := os.Open(f.path)
	if err == nil {
		defer h.Close()
		_, err = h.Seek(at, io.SeekStart)
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	js := func(m msg) error { b, _ := json.Marshal(m); return l.frame('J', b) }
	if e := js(msg{"t": "file", "n": n, "i": i, "o": at}); e != nil {
		return e
	}
	j.step(f, at, false)
	total := at
	for err == nil {
		var k int
		k, err = h.Read(buf)
		if k > 0 {
			if e := l.frame('D', buf[:k]); e != nil {
				return e
			}
			total += int64(k)
			j.mu.Lock()
			j.sent += int64(k)
			j.mu.Unlock()
			j.step(f, int64(k), false)
			if j.stopped() {
				err = errors.New("stopped")
			}
		}
	}
	if err != nil && err != io.EOF {
		end = msg{"t": "end", "ok": false}
		j.miss(f, reason(err))
		j.step(f, f.size-total, false) // so the bar still reaches the end
	} else {
		end["s"] = total
		j.step(f, 0, true)
	}
	if e := js(end); e != nil {
		return e
	}
	if l.w.Buffered() > 1<<17 || f.size > 1<<16 {
		return l.w.Flush()
	}
	return nil
}
