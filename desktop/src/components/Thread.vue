<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useVirtualizer } from '@tanstack/vue-virtual'
import { botFor, currentBot, store } from '../state'
import type { Session, Turn } from '../types'
import BotAvatar from './BotAvatar.vue'
import Icon from './Icon.vue'
import TurnView from './TurnView.vue'

const props = defineProps<{ session?: Session }>()
const emit = defineEmits<{ suggest: [prompt: string] }>()

const scroller = ref<HTMLDivElement | null>(null)
const atBottom = ref(true)
const atTop = ref(true)

// ── 用户消息导航 ──────────────────────────────────────────────
const navOpen = ref(false)
/** 当前滚动位置附近的用户消息 id（高亮用），滚动时更新。 */
const nearId = ref('')

interface UserMsg {
  id: string
  index: number
  text: string
}

/** 所有用户消息（含位置），做导航列表用。 */
const userMessages = computed<UserMsg[]>(() => {
  const list: UserMsg[] = []
  turns.value.forEach((t, index) => {
    if (t.role === 'user') {
      list.push({ id: t.id, index, text: t.text.replace(/\s+/g, ' ').trim() || '（贴图）' })
    }
  })
  return list
})

/** 当前视口内最靠上的用户消息 → 列表里高亮，一眼看出「现在在哪」。 */
function updateNearId(): void {
  const el = scroller.value
  if (!el) return
  const top = el.scrollTop
  let near = ''
  for (const row of virtualizer.value.getVirtualItems()) {
    const t = turns.value[row.index]
    if (t?.role === 'user' && row.start >= top - 40) {
      near = t.id
      break
    }
  }
  nearId.value = near
}

function toggleNav(): void {
  navOpen.value = !navOpen.value
}

/** 定位到某条用户消息：先滚过去，等测量稳定后再校正一次（动态高度需要两跳）。 */
function jumpTo(index: number): void {
  navOpen.value = false
  const v = virtualizer.value
  if (!v) return
  v.scrollToIndex(index, { align: 'start' })
  window.setTimeout(() => v.scrollToIndex(index, { align: 'start' }), 120)
  nearId.value = turns.value[index]?.id ?? nearId.value
}

const bot = computed(() => botFor(props.session) ?? currentBot.value)

const turns = computed(() => props.session?.turns ?? [])

function turnAt(index: number): Turn {
  const turn = turns.value[index]
  if (!turn) throw new Error(`turn ${index} 不存在`)
  return turn
}

/** 虚拟滚动：消息高度差异大（贴图/代码块/工具卡），用动态测量。 */
const virtualizer = useVirtualizer(
  computed(() => ({
    count: turns.value.length,
    getScrollElement: () => scroller.value,
    estimateSize: () => 160,
    overscan: 8,
    getItemKey: (i: number) => turns.value[i]?.id ?? i,
  })),
)

const workspace = computed(() => {
  const path = store.config?.gateway.workspace ?? ''
  return path.split(/[\\/]/).filter(Boolean).pop() ?? '本地目录'
})

const suggestions = [
  { title: '排一下今天的活', desc: '先看仓库，再给计划', prompt: '先看看当前仓库，帮我排一下今天最该做的三件事，按优先级给出计划。' },
  { title: '看懂这个仓库', desc: '从 backend 的数据流开始', prompt: '梳理这个仓库的架构，重点讲 backend 的 RPC 数据流。' },
  { title: '写一个脚本', desc: '把重复流程自动化', prompt: '帮我写一个脚本，把当前工作区里重复的文件处理自动化。' },
  { title: '检查最近的改动', desc: '找 bug 和测试缺口', prompt: '检查当前工作区最近的改动，找出 bug、边界条件和测试缺口。' },
]

function onScroll(): void {
  const el = scroller.value
  if (!el) return
  atBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 96
  atTop.value = el.scrollTop < 24
  updateNearId()
}

function toTop(): void {
  const el = scroller.value
  if (!el) return
  el.scrollTop = 0
}

function toBottom(force = false): void {
  if (!force && !atBottom.value) return
  const v = virtualizer.value
  if (v && turns.value.length) {
    v.scrollToIndex(turns.value.length - 1, { align: 'end' })
  } else {
    scroller.value?.scrollTo({ top: scroller.value.scrollHeight })
  }
}

function suggest(prompt: string): void {
  emit('suggest', prompt)
}

/** 最后一轮的粗略体量：流式输出时高度持续变化，用来看住滚动钉底。 */
function lastSize(): number {
  const list = turns.value
  const last = list[list.length - 1]
  return (last?.text.length ?? 0) + (last?.tools.length ?? 0) * 11 + (last?.thinking.length ?? 0) * 5
}

watch(
  () => [turns.value.length, lastSize()],
  () => {
    void nextTick(() => toBottom())
  },
)

watch(
  () => props.session?.id,
  () => {
    navOpen.value = false
    void nextTick(() => toBottom(true))
  },
)

onMounted(() => toBottom(true))
</script>

<template>
  <div class="thread-wrap">
    <div ref="scroller" class="scroll" @scroll.passive="onScroll">
      <div v-if="!turns.length" class="empty bot-empty">
        <div class="hero-avatar">
          <span class="hero-ring" />
          <BotAvatar :bot="bot" :size="78" />
        </div>
        <h1>{{ bot.name }}</h1>
        <p class="sub">{{ bot.role || '你的常驻 Bot，接任务、跑工具、把活干完。' }}</p>

        <div class="connector-card">
          <span class="connector-ico"><Icon name="monitor" :size="16" /></span>
          <span class="connector-meta">
            <strong>Workspace</strong>
            <em>已连接 · {{ workspace }}</em>
          </span>
        </div>

        <div class="suggestions">
          <button v-for="s in suggestions" :key="s.title" class="suggestion" @click="suggest(s.prompt)">
            <span>
              <strong>{{ s.title }}</strong>
              <span>{{ s.desc }}</span>
            </span>
            <Icon name="plus" :size="14" />
          </button>
        </div>
      </div>

      <!-- 虚拟滚动容器：只渲染视口附近的消息，长会话不卡 -->
      <div v-else class="thread-virtual" :style="{ height: `${virtualizer.getTotalSize()}px` }">
        <div
          v-for="row in virtualizer.getVirtualItems()"
          :key="String(row.key)"
          class="vrow"
          :data-index="row.index"
          :ref="(el) => virtualizer.measureElement(el as Element | null)"
          :style="{ transform: `translateY(${row.start}px)` }"
        >
          <TurnView :turn="turnAt(row.index)" />
        </div>
      </div>
    </div>

    <!-- 用户消息导航：列出全部用户消息，点击滚动定位；当前视口的消息高亮 -->
    <div v-if="navOpen" class="msg-nav">
      <div class="msg-nav-head">
        <span>用户消息（{{ userMessages.length }}）</span>
        <button class="link-btn" @click="navOpen = false">
          <Icon name="close" :size="13" />
        </button>
      </div>
      <div class="msg-nav-list">
        <button
          v-for="m in userMessages"
          :key="m.id"
          class="msg-nav-item"
          :class="{ near: m.id === nearId }"
          :title="m.text"
          @click="jumpTo(m.index)"
        >
          <span class="msg-nav-text">{{ m.text }}</span>
        </button>
        <div v-if="!userMessages.length" class="msg-nav-item">还没有用户消息</div>
      </div>
    </div>

    <div class="scroll-nav">
      <button class="nav-btn" :class="{ active: navOpen }" title="消息导航" @click="toggleNav">
        <Icon name="menu" :size="16" />
      </button>
      <button v-if="!atTop" class="nav-btn" title="滚到顶部" @click="toTop">
        <Icon name="arrowUp" :size="16" />
      </button>
      <button v-if="!atBottom" class="nav-btn" title="滚到底部" @click="toBottom(true)">
        <Icon name="arrowDown" :size="16" />
      </button>
    </div>
  </div>
</template>
