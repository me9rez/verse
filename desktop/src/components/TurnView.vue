<script setup lang="ts">
import { computed, ref } from 'vue'
import { summarizeParams, truncate } from '../format'
import { renderMarkdown } from '../markdown'
import type { ToolCall, Turn } from '../types'
import Icon from './Icon.vue'
import TodoCard from './TodoCard.vue'

const props = defineProps<{ turn: Turn }>()

const copied = ref(false)
const thinkOpen = ref<Record<number, boolean>>({})
const toolOpen = ref<Record<string, boolean>>({})

const html = computed(() => renderMarkdown(props.turn.text))
const busy = computed(() => Boolean(props.turn.streaming))
const visibleTools = computed(() =>
  props.turn.tools.filter((tool) => !(tool.name === 'todo_write' && props.turn.todos?.length)),
)

const FILE_TOOLS = new Set(['read', 'write', 'edit'])
const DELEGATE_TOOLS = new Set(['delegate_to_bot', 'assign_tasks'])

function isDelegation(tool: ToolCall): boolean {
  return DELEGATE_TOOLS.has(tool.name)
}

function delegationTitle(tool: ToolCall): string {
  if (tool.name === 'assign_tasks') return 'Bot 任务结果'
  const bot = tool.params?.bot
  return typeof bot === 'string' && bot ? `Bot 回复 · ${bot}` : 'Bot 回复'
}

function delegationNote(tool: ToolCall): string {
  if (tool.name === 'assign_tasks') {
    const tasks = tool.params?.tasks
    return Array.isArray(tasks) ? `${tasks.length} 个任务` : '并行分配'
  }
  const task = tool.params?.task
  return typeof task === 'string' ? truncate(task.replace(/\s+/g, ' '), 70) : '委派任务'
}

function filePath(tool: ToolCall): string {
  if (!FILE_TOOLS.has(tool.name)) return ''
  const p = tool.params?.path
  return typeof p === 'string' ? p : ''
}

function baseName(path: string): string {
  return path.split(/[\\/]/).filter(Boolean).pop() ?? path
}

function fileNote(tool: ToolCall): string {
  if (tool.status === 'running') return tool.name === 'read' ? '读取中…' : '写入中…'
  if (tool.output) return truncate(tool.output.replace(/\s+/g, ' '), 70)
  return tool.name === 'read' ? '已读取' : '已写入'
}

function toolTitle(tool: ToolCall): string {
  const path = filePath(tool)
  return path ? baseName(path) : tool.name
}

function toolNote(tool: ToolCall): string {
  const path = filePath(tool)
  if (path) return fileNote(tool)
  return truncate(tool.arg || summarizeParams(tool.params) || '工具调用', 70)
}

async function copy(): Promise<void> {
  try {
    await navigator.clipboard.writeText(props.turn.text)
    copied.value = true
    window.setTimeout(() => {
      copied.value = false
    }, 1400)
  } catch {
    /* 剪贴板不可用 */
  }
}

function toggleTool(id: string, event: Event): void {
  toolOpen.value[id] = (event.target as HTMLDetailsElement).open
}

function statusText(status: string): string {
  if (status === 'running') return '执行中'
  if (status === 'error') return '失败'
  return '完成'
}
</script>

<template>
  <div v-if="turn.role === 'system'" class="note">{{ turn.text }}</div>

  <div v-else-if="turn.role === 'user'" class="turn user">
    <div class="user-stack">
      <div class="bubble">{{ turn.text }}</div>
      <div v-if="turn.images?.length" class="user-images">
        <img
          v-for="(img, i) in turn.images"
          :key="i"
          :src="`data:${img.media_type};base64,${img.data}`"
          alt="附件"
        />
      </div>
      <div v-else-if="(turn as { hasImages?: boolean }).hasImages" class="img-placeholder">
        （贴图）
      </div>
    </div>
  </div>

  <div v-else class="turn assistant">
    <div class="body">
      <details
        v-for="(block, i) in turn.thinking"
        :key="i"
        class="think"
        :open="thinkOpen[i] ?? !block.done"
        @toggle="thinkOpen[i] = ($event.target as HTMLDetailsElement).open"
      >
        <summary>
          <Icon name="spark" :size="13" :class="{ spark: !block.done }" />
          <span>{{ block.done ? 'Thinking' : 'Thinking…' }}</span>
        </summary>
        <div class="think-body">{{ block.text || '…' }}</div>
      </details>

      <TodoCard v-if="turn.todos?.length" :todos="turn.todos" />

      <details
        v-for="tool in visibleTools"
        :key="tool.id"
        class="tool"
        :class="{ 'file-tool': filePath(tool), 'delegation-tool': isDelegation(tool) }"
        :open="toolOpen[tool.id] ?? tool.status === 'running'"
        @toggle="toggleTool(tool.id, $event)"
      >
        <summary>
          <span class="tool-ico">
            <Icon :name="filePath(tool) ? 'file' : 'spark'" :size="15" />
          </span>
          <span class="tool-meta">
            <strong>{{ isDelegation(tool) ? delegationTitle(tool) : toolTitle(tool) }}</strong>
            <span>{{ isDelegation(tool) ? delegationNote(tool) : toolNote(tool) }}</span>
          </span>
          <span class="status" :class="tool.status">{{ statusText(tool.status) }}</span>
        </summary>
        <pre class="tool-out" :class="{ 'delegation-out': isDelegation(tool) }">{{ tool.output || (tool.status === 'running' ? '等待队友回复…' : '（无输出）') }}</pre>
      </details>

      <div v-if="turn.text" class="markdown" :class="{ cursor: busy }" v-html="html" />
      <div v-else-if="busy" class="thinking-now">
        <span class="working-dot" /> 正在思考…
      </div>

      <div v-if="turn.error" class="error-note">{{ turn.error }}</div>

      <div v-if="turn.text && !busy" class="msg-actions">
        <button class="icon-btn" :title="copied ? '已复制' : '复制'" @click="copy">
          <Icon :name="copied ? 'check' : 'copy'" :size="14" />
        </button>
      </div>
    </div>
  </div>
</template>
