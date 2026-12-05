<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { botFor, currentBot, store } from '../state'
import type { Session } from '../types'
import BotAvatar from './BotAvatar.vue'
import Icon from './Icon.vue'
import TurnView from './TurnView.vue'

const props = defineProps<{ session?: Session }>()
const emit = defineEmits<{ suggest: [prompt: string] }>()

const scroller = ref<HTMLDivElement | null>(null)
const atBottom = ref(true)

const bot = computed(() => botFor(props.session) ?? currentBot.value)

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
}

function toBottom(force = false): void {
  const el = scroller.value
  if (!el) return
  if (force || atBottom.value) el.scrollTop = el.scrollHeight
}

function suggest(prompt: string): void {
  emit('suggest', prompt)
}

function lastSize(): number {
  const turns = props.session?.turns ?? []
  const last = turns[turns.length - 1]
  return (last?.text.length ?? 0) + (last?.tools.length ?? 0) * 11 + (last?.thinking.length ?? 0) * 5
}

watch(
  () => [props.session?.turns.length ?? 0, lastSize()],
  () => {
    void nextTick(() => toBottom())
  },
)

watch(
  () => props.session?.id,
  () => {
    void nextTick(() => toBottom(true))
  },
)

onMounted(() => toBottom(true))
</script>

<template>
  <div ref="scroller" class="scroll" @scroll.passive="onScroll">
    <div v-if="!session?.turns.length" class="empty bot-empty">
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

    <div v-else class="thread">
      <TurnView v-for="turn in session.turns" :key="turn.id" :turn="turn" />
    </div>
  </div>
</template>
