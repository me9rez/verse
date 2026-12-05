// Verse 桌面端 —— MyGo 外壳（Go + 系统 webview）+ Vue 3 前端。
//
// 前端构建产物在 dist/，编译时嵌入可执行文件；页面通过 WebSocket 连
// backend/rpc_server.py（唯一 agent 后端）。应用启动时会尝试自动拉起后端，
// 关窗时把它收回，让「双击打开」就能用。
//
// 开发：
//
//	pnpm dev            # Vite（http://localhost:5180）
//	MYGO_DEV_URL=http://localhost:5180 go run .   # 窗口加载开发服务器
//
// 构建：
//
//	pnpm app:build      # 先 vite build，再 go build 到 build/
package main

import (
	"embed"
	"io/fs"
	"log"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"github.com/egoist/mygo"
)

//go:embed all:dist
var distFS embed.FS

const (
	appName    = "Verse"
	appVersion = "0.1.0"
	backendURL = "127.0.0.1:8765"
)

var backendCmd *exec.Cmd

// FolderPicker 暴露给前端（window.mygo.call("FolderPicker.Pick")）：原生文件夹选择对话框。
// 在浏览器（dev 无外壳）里 window.mygo 不存在，前端自己兜底为手动输入路径。
type FolderPicker struct{}

func (FolderPicker) Pick() (string, error) {
	paths, err := mygo.Dialog.Open(mygo.OpenDialogOptions{
		Title:             "选择工作区文件夹",
		Directory:         true,
		CreateDirectories: true,
	})
	if err != nil {
		return "", err
	}
	if len(paths) == 0 {
		return "", nil   // 用户取消
	}
	return paths[0], nil
}

func main() {
	mygo.App.SetName(appName)
	mygo.App.SetVersion(appVersion)
	mygo.Bind(FolderPicker{})

	web, err := fs.Sub(distFS, "dist")
	if err != nil {
		log.Fatalf("读取内置前端失败：%v", err)
	}
	built := fileExists(web, "index.html")
	if built {
		mygo.SetFrontend(web)
	}

	mygo.App.WhenReady(func() {
		mygo.App.SetMenu(buildMenu())
		startBackend()
		openWindow(built)
	})
	// 关窗即退出；退出前把子进程收掉（defer 在 Run 返回后执行）
	mygo.App.OnQuit(stopBackend)
	if err := mygo.App.Run(); err != nil {
		log.Fatal(err)
	}
	stopBackend()
}

func openWindow(built bool) {
	opts := mygo.WindowOptions{
		Title:           appName,
		Width:           1180,
		Height:          780,
		MinWidth:        900,
		MinHeight:       600,
		TitleBarStyle:   mygo.TitleBarHidden, // 页面自绘标题栏
		TitleBarHeight:  56,
		// 原生 caption 按钮（WebView2 叠加层）样式不可定制 → 藏掉，TopBar 自绘
		// 最小化/最大化/关闭（window.mygo.window.*），样式跟随应用主题。
		HideWindowButtons: true,
		BackgroundColor:   "light-dark(#f6f3ec, #0e0e0f)",
	}
	if dev := os.Getenv("MYGO_DEV_URL"); dev != "" {
		opts.URL = dev
	} else if built {
		opts.URL = "/"
	}

	win := mygo.NewWindow(opts)
	if !built && os.Getenv("MYGO_DEV_URL") == "" {
		win.Page().LoadHTML(fallbackHTML, "")
	}
}

func buildMenu() *mygo.Menu {
	return mygo.NewMenu([]*mygo.MenuItem{
		{Role: mygo.RoleAppMenu},
		{Label: "文件", Submenu: []*mygo.MenuItem{
			{Label: "新建会话", Accelerator: "CmdOrCtrl+N", Click: func(*mygo.MenuItem, *mygo.Window) {
				execPage("verse:new-session")
			}},
			mygo.Separator(),
			{Role: mygo.RoleClose},
			{Role: mygo.RoleQuit},
		}},
		{Role: mygo.RoleEditMenu},
		{Label: "视图", Submenu: []*mygo.MenuItem{
			{Role: mygo.RoleReload},
			{Role: mygo.RoleForceReload},
			{Role: mygo.RoleToggleDevTools},
			mygo.Separator(),
			{Role: mygo.RoleResetZoom},
			{Role: mygo.RoleZoomIn},
			{Role: mygo.RoleZoomOut},
			mygo.Separator(),
			{Role: mygo.RoleToggleFullScreen},
		}},
		{Role: mygo.RoleWindowMenu},
		{Label: "帮助", Submenu: []*mygo.MenuItem{
			{Label: "打开后端日志", Click: func(*mygo.MenuItem, *mygo.Window) {
				if p := backendLogPath(); p != "" {
					_ = mygo.Shell.OpenExternal("file://" + filepath.ToSlash(p))
				}
			}},
			{Role: mygo.RoleAbout},
		}},
	})
}

// execPage 在页面里执行一段脚本：菜单项与前端约定用 CustomEvent 通信。
func execPage(script string) {
	if win := mygo.FocusedWindow(); win != nil {
		win.Page().Eval(script)
	}
}

func fileExists(fsys fs.FS, name string) bool {
	info, err := fs.Stat(fsys, name)
	return err == nil && !info.IsDir()
}

// ── 后端进程 ────────────────────────────────────────────────

func startBackend() {
	if portOpen(backendURL) {
		log.Printf("后端已在 %s 运行", backendURL)
		return
	}
	dir := findBackendDir()
	if dir == "" {
		log.Printf("未找到 backend/ 目录：请先在仓库根运行 pnpm backend")
		return
	}
	name, args := pythonCommand(dir)
	cmd := exec.Command(name, args...)
	cmd.Dir = dir
	cmd.Env = append(os.Environ(), "PYTHONUNBUFFERED=1")
	if logFile, err := os.OpenFile(backendLogPath(), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644); err == nil {
		cmd.Stdout = logFile
		cmd.Stderr = logFile
	}
	hideWindow(cmd)
	if err := cmd.Start(); err != nil {
		log.Printf("启动后端失败：%v", err)
		return
	}
	backendCmd = cmd
	log.Printf("已启动后端：%s %s（cwd=%s，pid=%d）", name, strings.Join(args, " "), dir, cmd.Process.Pid)
	go func() {
		if err := cmd.Wait(); err != nil {
			log.Printf("后端退出：%v", err)
		}
	}()
}

func stopBackend() {
	if backendCmd == nil || backendCmd.Process == nil {
		return
	}
	killTree(backendCmd)
	backendCmd = nil
}

func findBackendDir() string {
	candidates := []string{os.Getenv("VERSE_BACKEND_DIR")}
	if cwd, err := os.Getwd(); err == nil {
		candidates = append(candidates, cwd, filepath.Join(cwd, ".."), filepath.Join(cwd, "..", ".."))
	}
	if exe, err := os.Executable(); err == nil {
		dir := filepath.Dir(exe)
		candidates = append(candidates, dir, filepath.Join(dir, ".."))
	}
	for _, base := range candidates {
		if base == "" {
			continue
		}
		dir, err := filepath.Abs(filepath.Join(base, "backend"))
		if err != nil {
			continue
		}
		if fileExists(os.DirFS(dir), "rpc_server.py") {
			return dir
		}
	}
	return ""
}

func pythonCommand(dir string) (string, []string) {
	if uv, err := exec.LookPath("uv"); err == nil {
		return uv, []string{"run", "python", "rpc_server.py"}
	}
	for _, venv := range []string{
		filepath.Join(dir, ".venv", "Scripts", "python.exe"),
		filepath.Join(dir, ".venv", "bin", "python"),
	} {
		if info, err := os.Stat(venv); err == nil && !info.IsDir() {
			return venv, []string{"rpc_server.py"}
		}
	}
	return "python", []string{"rpc_server.py"}
}

func backendLogPath() string {
	dir, err := mygo.App.Path(mygo.PathCache)
	if err != nil || dir == "" {
		dir = os.TempDir()
	}
	return filepath.Join(dir, "verse-desktop-backend.log")
}

func portOpen(addr string) bool {
	conn, err := net.DialTimeout("tcp", addr, 250*time.Millisecond)
	if err != nil {
		return false
	}
	_ = conn.Close()
	return true
}

const fallbackHTML = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Verse</title>
<style>
  :root { color-scheme: light dark; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
  body { margin: 0; height: 100vh; display: grid; place-content: center; text-align: center;
         background: light-dark(#f6f6f8, #0f1014); color: light-dark(#1a1a1a, #e8e8ee); }
  code { padding: 2px 6px; border-radius: 6px; background: light-dark(#e8e8ee, #1c1d24); }
  p { color: light-dark(#555, #9a9aa8); }
</style></head>
<body><div>
  <h1>Verse</h1>
  <p>前端还没有构建。先在 <code>desktop/</code> 里运行：</p>
  <p><code>pnpm build</code></p>
  <p>然后再 <code>go run .</code>。</p>
</div></body></html>`
