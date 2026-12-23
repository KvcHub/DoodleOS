//go:build !windows

package main

import (
	"io/fs"
	"net"
	"os/exec"
	"strings"
	"syscall"
	"time"
)

func isFolder(fs.FileInfo) bool { return false }

func broadcast(p net.PacketConn) {
	if u, ok := p.(*net.UDPConn); ok {
		if c, err := u.SyscallConn(); err == nil {
			c.Control(func(fd uintptr) { syscall.SetsockoptInt(int(fd), syscall.SOL_SOCKET, syscall.SO_BROADCAST, 1) })
		}
	}
}

// say: what a small program prints, or nothing
func say(name string, args ...string) string {
	c := exec.Command(name, args...)
	t := time.AfterFunc(5*time.Second, func() {
		if c.Process != nil {
			c.Process.Kill()
		}
	})
	defer t.Stop()
	b, err := c.Output()
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(b))
}

func space(dir string) int64 {
	var s syscall.Statfs_t
	if syscall.Statfs(dir, &s) != nil {
		return -1
	}
	return int64(s.Bavail) * int64(s.Bsize)
}
