import { defineConfig } from "mygo-cli";

// Verse 桌面端打包配置（替代裸 go build）：
// - mygo build：跑 buildCommand 构建前端 → 经 -overlay 嵌进 main.go 的 go:embed dist
//   （frontendDist 与 embed 路径一致，main.go 不用改）→ 编译 exe，并把 icon.png
//   作为 Windows 图标嵌进资源（rsrc_windows_amd64.syso 手工方案已退役）
// - mygo dev：等 vite dev server（devUrl）起来后拉起应用窗口
export default defineConfig({
  name: "Verse",
  slug: "verse",
  identifier: "app.verse.desktop",
  version: "0.1.0",
  icon: "icon.png",
  main: ".",
  frontendDist: "dist",
  devUrl: "http://localhost:5180",
  devCommand: "pnpm dev",
  buildCommand: "pnpm build",
  out: "build",
});
