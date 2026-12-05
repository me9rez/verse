import { createApp } from 'vue'
import App from './App.vue'
// 自带可变字体（参考 dsh-better-fonts 方案）：本地打包、不联网、不依赖系统字体。
import '@fontsource-variable/schibsted-grotesk'
import '@fontsource-variable/noto-sans-sc'
import '@fontsource-variable/jetbrains-mono'
import './styles.css'

createApp(App).mount('#app')
