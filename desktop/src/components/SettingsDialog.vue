<script setup lang="ts">
import { computed } from 'vue'
import { truncate } from '../format'
import {
  effortOptions,
  modelLabel,
  models,
  openBotDialog,
  setEffort,
  setModel,
  setThemeByName,
  store,
  themes,
  VERSION,
} from '../state'
import BotAvatar from './BotAvatar.vue'
import Icon from './Icon.vue'

const emit = defineEmits<{ close: [] }>()

const workspace = computed(() => store.config?.gateway.workspace || '—')

function swatches(colors: Record<string, string>): string[] {
  return ['primary', 'accent', 'text', 'textDim', 'roleUser']
    .map((k) => colors[k])
    .filter((v): v is string => Boolean(v))
}
</script>

<template>
  <div class="modal-mask" @click.self="emit('close')">
    <div class="modal" role="dialog" aria-modal="true" aria-label="设置">
      <div class="modal-head">
        <Icon name="settings" :size="17" />
        <h2>设置</h2>
        <button class="icon-btn" title="关闭" @click="emit('close')"><Icon name="close" /></button>
      </div>

      <div class="modal-body">
        <div class="section">
          <h3>Bots</h3>
          <div class="option-list">
            <button
              v-for="bot in store.bots"
              :key="bot.id"
              class="option"
              @click="openBotDialog(bot.id)"
            >
              <BotAvatar :bot="bot" :size="26" />
              <span>
                {{ bot.name }}
                <span class="sub" style="display: block">
                  {{ truncate(bot.role || '自定义 Bot', 34) }}
                  <template v-if="bot.skills.length || bot.mcp.length">
                    · {{ bot.skills.length }} skills · {{ bot.mcp.length }} MCP
                  </template>
                </span>
              </span>
              <Icon name="settings" :size="14" class="check" />
            </button>
            <button class="option" @click="openBotDialog()">
              <Icon name="plus" :size="15" />
              <span>新建 Bot</span>
            </button>
          </div>
        </div>

        <div class="section">
          <h3>模型</h3>
          <div class="option-list">
            <button
              v-for="m in models"
              :key="m.alias"
              class="option"
              :class="{ active: m.alias === store.model }"
              @click="setModel(m.alias)"
            >
              <span>
                {{ m.display_name || m.model }}
                <span class="sub" style="display: block">
                  {{ m.provider }} · {{ m.max_context_size ? `${Math.round(m.max_context_size / 1000)}k ctx` : 'ctx 未配置' }}
                </span>
              </span>
              <Icon v-if="m.alias === store.model" name="check" :size="15" class="check" />
            </button>
            <div v-if="!models.length" class="option">还没有配置模型（~/.verse/config.toml）</div>
          </div>
        </div>

        <div class="section">
          <h3>思考强度</h3>
          <div class="chips">
            <button
              v-for="level in effortOptions"
              :key="level"
              class="chip"
              :class="{ active: store.effort === level }"
              @click="setEffort(level)"
            >
              {{ level }}
            </button>
          </div>
        </div>

        <div class="section">
          <h3>主题</h3>
          <div class="option-list">
            <button
              v-for="t in themes"
              :key="t.name"
              class="option"
              :class="{ active: t.name === store.theme?.current }"
              @click="setThemeByName(t.name)"
            >
              <span>{{ t.displayName || t.name }}</span>
              <span class="sub">{{ t.base === 'dark' ? '深色' : '浅色' }}</span>
              <span class="swatches">
                <span v-for="c in swatches(t.colors)" :key="c" class="swatch" :style="{ background: c }" />
              </span>
              <Icon v-if="t.name === store.theme?.current" name="check" :size="15" class="check" />
            </button>
          </div>
        </div>

        <div class="section">
          <h3>连接</h3>
          <div class="kv"><span>后端</span><code>ws://127.0.0.1:8765</code></div>
          <div class="kv"><span>当前模型</span><code>{{ modelLabel }}</code></div>
          <div class="kv"><span>provider</span><code>{{ store.provider || '—' }}</code></div>
          <div class="kv"><span>工作区</span><code :title="workspace">{{ workspace }}</code></div>
        </div>

        <div class="section">
          <h3>关于</h3>
          <div class="kv"><span>Verse Desktop</span><code>v{{ VERSION }}</code></div>
          <div class="kv"><span>快捷键</span><code>Ctrl N 新会话 · Ctrl K 输入 · Ctrl , 设置 · Esc 停止</code></div>
        </div>
      </div>
    </div>
  </div>
</template>
