<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { filterCommands, runCommand, type SlashCommand } from '../commands'
import { notify, store } from '../state'
import type { RawImage } from '../types'
import Icon from './Icon.vue'

const props = defineProps<{ hero?: boolean; botName?: string }>()
const emit = defineEmits<{ send: [payload: { text: string; images: RawImage[] }]; stop: [] }>()

const text = ref('')
const images = ref<RawImage[]>([])
const composing = ref(false)
const dragOver = ref(false)
const slashIndex = ref(0)
const ta = ref<HTMLTextAreaElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)

const filtered = computed(() => filterCommands(text.value))
const showSlash = computed(() => filtered.value.length > 0 && text.value.startsWith('/'))
const canSend = computed(() => Boolean(text.value.trim() || images.value.length))

watch(filtered, () => {
  slashIndex.value = 0
})

watch(text, () => {
  void nextTick(resize)
})

function resize(): void {
  const el = ta.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 220)}px`
}

function focus(): void {
  ta.value?.focus()
}

function clear(): void {
  text.value = ''
  images.value = []
  void nextTick(() => {
    resize()
    focus()
  })
}

function submit(): void {
  if (store.streaming) {
    emit('stop')
    return
  }
  const value = text.value.trim()
  if (!value && !images.value.length) return
  if (value.startsWith('/')) {
    if (runCommand(value)) {
      clear()
      return
    }
  }
  emit('send', { text: value, images: images.value })
  clear()
}

function applyCommand(cmd: SlashCommand): void {
  text.value = cmd.name
  submit()
}

function onKeydown(e: KeyboardEvent): void {
  if (showSlash.value) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      slashIndex.value = (slashIndex.value + 1) % filtered.value.length
      return
    }
    if (e.key === 'ArrowUp') {
      e.preventDefault()
      slashIndex.value = (slashIndex.value - 1 + filtered.value.length) % filtered.value.length
      return
    }
    if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey)) {
      const cmd = filtered.value[slashIndex.value]
      // 已经带了参数（`/model gpt-x`）就按完整命令发送，不要把参数吞掉
      if (cmd && !text.value.trim().includes(' ')) {
        e.preventDefault()
        applyCommand(cmd)
        return
      }
    }
  }
  if (e.key === 'Enter' && !e.shiftKey && !composing.value) {
    e.preventDefault()
    submit()
  } else if (e.key === 'Escape' && store.streaming) {
    e.preventDefault()
    emit('stop')
  }
}

function onPaste(e: ClipboardEvent): void {
  const items = Array.from(e.clipboardData?.items ?? [])
  const files = items.filter((i) => i.kind === 'file' && i.type.startsWith('image/')).map((i) => i.getAsFile())
  const real = files.filter((f): f is File => f !== null)
  if (real.length) {
    e.preventDefault()
    void addFiles(real)
  }
}

function onDrop(e: DragEvent): void {
  dragOver.value = false
  if (e.dataTransfer?.files?.length) void addFiles(e.dataTransfer.files)
}

async function addFiles(files: FileList | File[]): Promise<void> {
  for (const file of Array.from(files)) {
    if (!file.type.startsWith('image/')) {
      notify('只支持图片附件')
      continue
    }
    if (images.value.length >= 4) {
      notify('最多 4 张图片')
      break
    }
    if (file.size > 9 * 1024 * 1024) {
      notify('单张图片不能超过 9MB')
      continue
    }
    try {
      const url = await readDataUrl(file)
      const comma = url.indexOf(',')
      const head = url.slice(0, comma)
      const data = url.slice(comma + 1)
      const media = /data:([^;]+)/.exec(head)?.[1] ?? file.type ?? 'image/png'
      images.value.push({ media_type: media, data })
    } catch {
      notify('读取图片失败')
    }
  }
}

function readDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(reader.error ?? new Error('read failed'))
    reader.readAsDataURL(file)
  })
}

function pickFile(): void {
  fileInput.value?.click()
}

function onFileChange(e: Event): void {
  const input = e.target as HTMLInputElement
  if (input.files?.length) void addFiles(input.files)
  input.value = ''
}

function removeImage(index: number): void {
  images.value.splice(index, 1)
}

function pick(i: number): void {
  const cmd = filtered.value[i]
  if (cmd) applyCommand(cmd)
}

defineExpose({ focus })
</script>

<template>
  <div class="composer-wrap">
    <div
      class="composer"
      :class="{ hero: props.hero }"
      @dragover.prevent="dragOver = true"
      @dragleave="dragOver = false"
      @drop.prevent="onDrop"
    >
      <div v-if="dragOver" class="drag-overlay">松手添加图片</div>

      <div v-if="images.length" class="attachments">
        <div v-for="(img, i) in images" :key="i" class="attach">
          <img :src="`data:${img.media_type};base64,${img.data}`" alt="附件" />
          <button title="移除" @click="removeImage(i)"><Icon name="close" :size="11" /></button>
        </div>
      </div>

      <div class="composer-row">
        <button class="icon-btn" title="添加图片（也可以直接粘贴/拖入）" @click="pickFile">
          <Icon name="paperclip" />
        </button>
        <input ref="fileInput" type="file" accept="image/*" multiple hidden @change="onFileChange" />
        <textarea
          ref="ta"
          v-model="text"
          rows="1"
          :placeholder="props.botName ? `Ask ${props.botName}` : 'Ask anything'"
          :title="'/ 命令 · Enter 发送 · Shift+Enter 换行'"
          @keydown="onKeydown"
          @paste="onPaste"
          @compositionstart="composing = true"
          @compositionend="composing = false"
          @input="resize"
        />
        <button
          v-if="store.streaming"
          class="send stop"
          title="停止生成（Esc）"
          @click="emit('stop')"
        >
          <Icon name="stop" :size="14" />
        </button>
        <button v-else class="send" :disabled="!canSend" title="发送（Enter）" @click="submit">
          <Icon name="send" :size="16" />
        </button>
      </div>

      <div v-if="showSlash" class="slash">
        <button
          v-for="(cmd, i) in filtered"
          :key="cmd.name"
          class="slash-item"
          :class="{ active: i === slashIndex }"
          @mousedown.prevent="pick(i)"
        >
          <span class="cmd">{{ cmd.name }}</span>
          <span v-if="cmd.arg" class="desc">{{ cmd.arg }}</span>
          <span class="desc">{{ cmd.desc }}</span>
        </button>
      </div>
    </div>
  </div>
</template>
