<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import BotDialog from './components/BotDialog.vue'
import Composer from './components/Composer.vue'
import SettingsDialog from './components/SettingsDialog.vue'
import Sidebar from './components/Sidebar.vue'
import Thread from './components/Thread.vue'
import TopBar from './components/TopBar.vue'
import { ctxPercent, fmtK } from './format'
import {
  boot,
  closeBotDialog,
  activeEffortLabel,
  activeModelLabel,
  closeSettings,
  currentBot,
  currentModel,
  currentSession,
  newSession,
  openSettings,
  retry,
  send,
  stop,
  store,
  usageView,
} from './state'
import type { RawImage } from './types'

const composer = ref<InstanceType<typeof Composer> | null>(null)

const empty = computed(() => !currentSession.value?.turns.length)

const ctxText = computed(() => {
  const view = usageView.value
  if (!view) return ''
  const max = currentModel.value?.max_context_size ?? 0
  const pct = ctxPercent(view.input, max)
  return `ctx ${fmtK(view.input)}${max ? `/${fmtK(max)}` : ''}${pct !== null ? ` ${pct}%` : ''}`
})

const cacheText = computed(() => {
  const view = usageView.value
  return view?.cached ? `cache ${fmtK(view.cached)}` : ''
})

function focusComposer(): void {
  composer.value?.focus()
}

function onSend(payload: { text: string; images: RawImage[] }): void {
  void send(payload.text, payload.images)
}

function onSuggest(prompt: string): void {
  void send(prompt)
}

function onKeydown(e: KeyboardEvent): void {
  const mod = e.metaKey || e.ctrlKey
  if (mod && e.key.toLowerCase() === 'n') {
    e.preventDefault()
    newSession()
    focusComposer()
    return
  }
  if (mod && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    focusComposer()
    return
  }
  if (mod && e.key === ',') {
    e.preventDefault()
    openSettings()
    return
  }
  if (e.key === 'Escape') {
    if (store.botDialogOpen) {
      closeBotDialog()
      return
    }
    if (store.settingsOpen) {
      closeSettings()
      return
    }
    if (store.streaming) {
      e.preventDefault()
      void stop()
    }
  }
}

onMounted(() => {
  if (window.innerWidth < 900) store.sidebarOpen = false
  window.addEventListener('keydown', onKeydown)
  boot()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="app">
    <Sidebar />

    <main class="main" :class="{ 'empty-mode': empty }">
      <TopBar />
      <Thread :session="currentSession" @suggest="onSuggest" />
      <Composer ref="composer" :hero="empty" :bot-name="currentBot.name" @send="onSend" @stop="stop" />

      <div class="meta">
        <span>{{ activeModelLabel }}</span>
        <span class="sep" />
        <span>思考 {{ activeEffortLabel }}</span>
        <span v-if="ctxText" class="sep" />
        <span v-if="ctxText">{{ ctxText }}</span>
        <span v-if="cacheText" class="sep" />
        <span v-if="cacheText">{{ cacheText }}</span>
        <span class="sep" />
        <span>内容可能出错，请核实重要信息</span>
      </div>
    </main>

    <SettingsDialog v-if="store.settingsOpen" @close="closeSettings" />
    <BotDialog v-if="store.botDialogOpen" />

    <div v-if="store.connection === 'offline'" class="offline">
      <span class="dot offline" />
      <span>后端未连接</span>
      <button @click="retry">重试</button>
    </div>

    <div v-if="store.toast" class="toast">{{ store.toast }}</div>
  </div>
</template>
