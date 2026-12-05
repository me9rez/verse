<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { fmtTime, truncate } from '../format'
import {
  botFor,
  currentBot,
  currentThreads,
  newSession,
  openBot,
  openBotDialog,
  openSettings,
  removeSession,
  selectSession,
  store,
  toggleSidebar,
} from '../state'
import type { Session } from '../types'
import BotAvatar from './BotAvatar.vue'
import Icon from './Icon.vue'

const searching = ref(false)
const searchEl = ref<HTMLInputElement | null>(null)

const threads = computed(() => {
  const q = store.search.trim().toLowerCase()
  if (!q) return currentThreads.value
  return currentThreads.value.filter((s) => {
    const bot = botFor(s)
    return [s.title, bot?.name ?? '', subtitle(s)].join(' ').toLowerCase().includes(q)
  })
})

function toggleSearch(): void {
  searching.value = !searching.value
  if (searching.value) {
    void nextTick(() => searchEl.value?.focus())
  } else {
    store.search = ''
  }
}

function subtitle(s: Session): string {
  const last = [...s.turns].reverse().find((t) => t.role === 'assistant' && (t.text || t.tools.length || t.streaming))
  if (!last) return '还没有消息'
  if (last.streaming) return '正在执行…'
  if (last.error) return `失败 · ${truncate(last.error, 18)}`
  const tool = last.tools[last.tools.length - 1]
  if (tool) {
    const state = tool.status === 'running' ? '执行中' : tool.status === 'error' ? '失败' : '完成'
    return `${tool.name} · ${state}`
  }
  return truncate(last.text.replace(/\s+/g, ' ').trim(), 30)
}

function shortName(name: string): string {
  return name.length > 9 ? `${name.slice(0, 9)}…` : name
}

function onDelete(s: Session, event: MouseEvent): void {
  event.stopPropagation()
  if (s.turns.length && !window.confirm(`删除线程「${s.title}」？`)) return
  removeSession(s.id)
}

</script>

<template>
  <aside class="sidebar" :class="{ closed: !store.sidebarOpen }">
    <div class="side-top">
      <div class="brand">
        <div class="brand-mark">V</div>
        <span>Verse</span>
      </div>
      <button class="icon-btn" title="搜索线程" @click="toggleSearch">
        <Icon name="search" :size="16" />
      </button>
      <button class="icon-btn" title="新建线程 (Ctrl N)" @click="newSession()">
        <Icon name="plus" :size="17" />
      </button>
      <button class="icon-btn" title="收起侧栏" @click="toggleSidebar">
        <Icon name="menu" :size="17" />
      </button>
    </div>

    <div v-if="searching" class="side-search">
      <Icon name="search" :size="14" />
      <input
        ref="searchEl"
        v-model="store.search"
        placeholder="搜索线程 / Bot"
        @keydown.esc="toggleSearch"
      />
      <button v-if="store.search" class="icon-btn" title="清空" @click="store.search = ''">
        <Icon name="close" :size="12" />
      </button>
    </div>

    <div class="bots-strip">
      <div class="bots-scroll">
        <button
          v-for="bot in store.bots"
          :key="bot.id"
          class="bot-chip"
          :class="{ active: bot.id === currentBot.id }"
          :title="`${bot.name} · ${bot.role || '自定义 Bot'}`"
          @click="openBot(bot.id)"
          @contextmenu.prevent="openBotDialog(bot.id)"
        >
          <BotAvatar :bot="bot" :size="34" :active="bot.id === currentBot.id" />
          <span class="bot-name">{{ shortName(bot.name) }}</span>
        </button>
        <button class="bot-add" title="新建 Bot" @click="openBotDialog()">
          <Icon name="plus" :size="16" />
        </button>
      </div>
    </div>

    <div class="side-label">
      <span>线程</span>
      <button class="mini-link" @click="openBotDialog(currentBot.id)">管理 Bot</button>
    </div>

    <div class="side-list">
      <button
        v-for="s in threads"
        :key="s.id"
        class="thread-item"
        :class="{ active: s.id === store.currentId }"
        :title="`${s.title}\n${subtitle(s)}`"
        @click="selectSession(s.id)"
      >
        <BotAvatar v-if="botFor(s)" :bot="botFor(s)!" :size="22" />
        <div class="thread-meta">
          <div class="thread-title">{{ s.title }}</div>
          <div class="thread-sub">{{ subtitle(s) }}</div>
        </div>
        <span class="thread-time">{{ fmtTime(s.updatedAt) }}</span>
        <span class="thread-del" title="删除线程" @click="onDelete(s, $event)">
          <Icon name="trash" :size="13" />
        </span>
      </button>
      <div v-if="!threads.length" class="side-empty">
        {{ store.search ? '没有匹配的线程' : '点 + 开一条新线程' }}
      </div>
    </div>

    <div class="side-foot">
      <div class="profile">
        <div class="profile-avatar">L</div>
        <div class="profile-meta">
          <strong>本地工作区</strong>
          <span :class="['conn-text', store.connection]">
            {{ store.connection === 'online' ? 'Bots 在线' : store.connection === 'connecting' ? '连接中…' : '离线' }}
          </span>
        </div>
        <button class="icon-btn" title="设置" @click="openSettings">
          <Icon name="settings" :size="17" />
        </button>
      </div>
    </div>
  </aside>
</template>
