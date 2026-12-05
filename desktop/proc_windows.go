//go:build windows

package main

import (
	"os/exec"
	"strconv"
	"syscall"
)

// hideWindow 不给后端子进程弹黑框。
func hideWindow(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
}

// killTree 连子进程一起杀：uv → python 的孙子进程不能留。
func killTree(cmd *exec.Cmd) {
	if cmd.Process == nil {
		return
	}
	_ = exec.Command("taskkill", "/PID", strconv.Itoa(cmd.Process.Pid), "/T", "/F").Run()
}
