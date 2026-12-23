// For when DoodleOS comes onto the same computer: everything goes onto a USB drive first, as ordinary files that any
// computer can open, with a list next to them. "Bring Your Things" on DoodleOS finds the drive.
package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

var (
	bad      = regexp.MustCompile(`[<>:"|?*\\\x00-\x1f]`)
	reserved = regexp.MustCompile(`(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)`)
)

// plain: a name every kind of drive takes
func plain(to string) string {
	l := strings.Split(to, "/")
	for i, n := range l {
		n = bad.ReplaceAllString(n, "_")
		if t := strings.TrimRight(n, " ."); t != n {
			n = t + "_"
		}
		if reserved.MatchString(n) {
			n = "_" + n
		}
		l[i] = n
	}
	return strings.Join(l, "/")
}

func toDrive(drive string, files []file, plan msg, j *job) error {
	me := info()
	dir := filepath.Join(drive, "SwitchToDoodleOS "+bad.ReplaceAllString(me.s("name"), "_"))
	if err := os.MkdirAll(filepath.Join(dir, "files"), 0o755); err != nil {
		return err
	}
	lf, err := os.Create(filepath.Join(dir, "list.jsonl"))
	if err != nil {
		return err
	}
	defer lf.Close()
	list, used, buf := bufio.NewWriter(lf), map[string]bool{}, make([]byte, 1<<20)
	for _, f := range files {
		if j.stopped() {
			return stopped{"you"}
		}
		at := plain(f.to)
		for e := filepath.Ext(at); used[strings.ToLower(at)]; {
			at = strings.TrimSuffix(at, e) + "_" + e
		}
		used[strings.ToLower(at)] = true
		p := filepath.Join(dir, "files", filepath.FromSlash(at))
		st, err := os.Stat(p)
		if d := int64(0); err == nil && st.Size() == f.size {
			if d = st.ModTime().UnixMilli() - f.time; d > -2500 && d < 2500 { // copied the last time
				j.step(f, f.size, true)
				err = line(list, f, at)
				if err != nil {
					return err
				}
				continue
			}
		}
		if err = put(f, p, buf, j); err != nil {
			var w wrote
			if errors.As(err, &w) {
				if space(drive) < f.size { // full, or the drive is gone: no use in going on
					return stopped{"full"}
				}
				if !exists(drive) {
					return stopped{"drive"}
				}
				j.miss(f, "the drive couldn't take it")
				if f.size >= 4<<30 {
					j.mu.Lock()
					j.missed[len(j.missed)-1].Why = "too big for this kind of drive (FAT32). Format it as exFAT"
					j.mu.Unlock()
				}
			} else if j.stopped() {
				return stopped{"you"}
			} else {
				j.miss(f, reason(err))
			}
			continue
		}
		j.step(f, 0, true)
		if err = line(list, f, at); err != nil {
			return err
		}
	}
	if err = list.Flush(); err != nil {
		return err
	}
	if err = lf.Sync(); err != nil {
		return err
	}
	b, _ := json.MarshalIndent(msg{"v": 1, "id": myID(), "info": me, "plan": plan, "left": j.left(), "made": time.Now().Unix()}, "", " ")
	return os.WriteFile(filepath.Join(dir, "switch.json"), b, 0o644)
}

func line(w io.Writer, f file, at string) error {
	x := 0
	if f.exec {
		x = 1
	}
	b, _ := json.Marshal([]any{f.to, f.size, f.time, x, at})
	_, err := w.Write(append(b, '\n'))
	return err
}

type wrote struct{ error } // it went wrong on the drive, not here

func put(f file, p string, buf []byte, j *job) error {
	in, err := os.Open(f.path)
	if err != nil {
		return err
	}
	defer in.Close()
	if err = os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		return wrote{err}
	}
	out, err := os.Create(p)
	if err != nil {
		return wrote{err}
	}
	done := int64(0)
	for err == nil {
		var n int
		n, err = in.Read(buf)
		if n > 0 {
			if _, e := out.Write(buf[:n]); e != nil {
				err = wrote{e}
				break
			}
			done += int64(n)
			j.step(f, int64(n), false)
		}
		if err == nil && j.stopped() {
			err = errors.New("stopped")
		}
	}
	if e := out.Close(); e != nil && err == io.EOF {
		err = wrote{e}
	}
	if err != io.EOF {
		os.Remove(p)
		j.step(f, -done, false)
		return err
	}
	t := time.UnixMilli(f.time)
	os.Chtimes(p, t, t)
	return nil
}
