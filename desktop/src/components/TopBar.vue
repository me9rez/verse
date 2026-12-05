<script setup lang="ts">
import { ref } from 'vue'
import {
  currentBot,
  openBotDialog,
  store,
  toggleSidebar,
} from '../state'
import { truncate } from '../format'
import BotAvatar from './BotAvatar.vue'
import Icon from './Icon.vue'

// 自绘窗口控件（main.go 设了 HideWindowButtons，原生 caption 按钮已隐藏）。
// window.mygo 只在 MyGo 外壳里存在；pnpm dev 纯浏览器 → 隐藏控件。
interface MyGoWindow {
  window: {
    minimize(): Promise<void>
    toggleMaximize(): Promise<void>
    close(): Promise<void>
  }
}
const shell = ref((window as unknown as { mygo?: MyGoWindow }).mygo?.window ?? null)

async function winAction(kind: 'minimize' | 'toggleMaximize' | 'close'): Promise<void> {
  try {
    await shell.value?.[kind]()
  } catch {
    /* 窗口操作失败静默（如已关闭） */
  }
}
</script>

<template>
  <header class="topbar">
    <button v-if="!store.sidebarOpen" class="icon-btn" title="展开侧栏" @click="toggleSidebar">
      <Icon name="menu" />
    </button>

    <BotAvatar :bot="currentBot" :size="26" />
    <div class="bot-head">
      <strong>{{ currentBot.name }}</strong>
      <span>{{ truncate(currentBot.role || '自定义 Bot', 38) }}</span>
    </div>

    <span class="top-spacer" />

    <span v-if="store.streaming" class="working">
      <span class="working-dot" />
      执行中
    </span>
    <button class="icon-btn" title="Bot 设置" @click="openBotDialog(currentBot.id)">
      <Icon name="more" />
    </button>

    <!-- 自绘窗口控件（外壳模式才有）：样式跟随主题，hover 反色 -->
    <div v-if="shell" class="win-controls">
      <button class="win-btn" title="最小化" @click="winAction('minimize')">
        <Icon name="minus" :size="15" />
      </button>
      <button class="win-btn" title="最大化/还原" @click="winAction('toggleMaximize')">
        <Icon name="square" :size="12" />
      </button>
      <button class="win-btn danger" title="关闭" @click="winAction('close')">
        <Icon name="close" :size="15" />
      </button>
    </div>
  </header>
</template>
