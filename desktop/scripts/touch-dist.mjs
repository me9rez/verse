// vite build 会清空 dist；补一个占位文件，让 `go build` 在干净克隆里也能编译（前端未构建时显示提示页）。
import { mkdirSync, writeFileSync } from 'node:fs'

mkdirSync('dist', { recursive: true })
writeFileSync('dist/.gitkeep', '')
