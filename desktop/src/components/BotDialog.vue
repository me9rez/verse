<script setup lang="ts">
import { computed, reactive } from 'vue'
import { BOT_COLORS, BOT_SHAPES, type BotShape } from '../bots'
import { truncate } from '../format'
import {
  closeBotDialog,
  deleteBotProfile,
  modelLabel,
  models,
  saveBotProfile,
  toast,
  store,
} from '../state'
import BotAvatar from './BotAvatar.vue'
import Icon from './Icon.vue'

const editing = computed(() => store.bots.find((b) => b.id === store.editingBotId))

const draft = reactive({
  name: editing.value?.name ?? '',
  role: editing.value?.role ?? '',
  color: editing.value?.color ?? BOT_COLORS[0] ?? '#8B5CF6',
  shape: (editing.value?.shape ?? 'blob') as BotShape,
  skills: [...(editing.value?.skills ?? [])],
  mcp: [...(editing.value?.mcp ?? [])],
  isMain: editing.value?.isMain ?? false,
  model: editing.value?.model ?? '',
  effort: editing.value?.effort ?? '',
  workspace: editing.value?.workspace ?? '',
})

const preview = computed(() => ({ name: draft.name || 'New Bot', color: draft.color, shape: draft.shape }))
const canSave = computed(() => Boolean(draft.name.trim()))
const draftModel = computed(() =>
  models.value.find((m) => m.alias === (draft.model || store.model)),
)
const botEfforts = computed(() => {
  const sup = draftModel.value?.support_efforts?.length
    ? draftModel.value.support_efforts
    : ['low', 'medium', 'high', 'xhigh']
  return [...sup, 'off']
})

function toggleId(list: string[], id: string, checked: boolean): void {
  const index = list.indexOf(id)
  if (checked && index < 0) list.push(id)
  else if (!checked && index >= 0) list.splice(index, 1)
}

function toggleSkill(id: string, event: Event): void {
  toggleId(draft.skills, id, (event.target as HTMLInputElement).checked)
}

function toggleMcp(id: string, event: Event): void {
  toggleId(draft.mcp, id, (event.target as HTMLInputElement).checked)
}

function save(): void {
  if (!canSave.value) return
  saveBotProfile({
    id: editing.value?.id,
    name: draft.name,
    role: draft.role,
    color: draft.color,
    shape: draft.shape,
    isMain: draft.isMain,
    model: draft.model,
    effort: draft.effort,
    workspace: draft.workspace.trim(),
    skills: [...draft.skills],
    mcp: [...draft.mcp],
  })
}

function remove(): void {
  const bot = editing.value
  if (!bot) return
  if (!window.confirm(`删除 Bot「${bot.name}」？它的线程会转给第一个 Bot。`)) return
  deleteBotProfile(bot.id)
}

interface MyGoRuntime {
  call<T = unknown>(method: string, ...args: unknown[]): Promise<T>
}

/** MyGo 外壳的原生文件夹选择器；在浏览器（pnpm dev 无外壳）里没有 window.mygo → 返回 null。 */
async function pickFolder(): Promise<void> {
  const g = window as unknown as { mygo?: MyGoRuntime }
  if (!g.mygo) {
    toast('浏览器里没有原生对话框，请手动输入路径')
    return
  }
  try {
    const path = await g.mygo.call<string>('FolderPicker.Pick')
    if (path) draft.workspace = path
  } catch (err) {
    toast(`选择文件夹失败：${err instanceof Error ? err.message : String(err)}`)
  }
}
</script>

<template>
  <div class="modal-mask" @click.self="closeBotDialog">
    <div class="modal bot-modal" role="dialog" aria-modal="true" aria-label="Bot 设置">
      <div class="modal-head">
        <Icon name="spark" :size="17" />
        <h2>{{ editing ? '编辑 Bot' : '新建 Bot' }}</h2>
        <button class="icon-btn" title="关闭" @click="closeBotDialog"><Icon name="close" /></button>
      </div>

      <div class="modal-body">
        <div class="bot-preview">
          <BotAvatar :bot="preview" :size="64" />
          <div>
            <strong>{{ preview.name }}</strong>
            <p>{{ draft.role || '给这个 Bot 一个职责，它会按这个角色干活。' }}</p>
          </div>
        </div>

        <label class="field">
          <span>名字</span>
          <input v-model="draft.name" maxlength="24" placeholder="例如 Chief of staff" />
        </label>

        <label class="field">
          <span>职责 / 角色指令</span>
          <textarea
            v-model="draft.role"
            rows="3"
            maxlength="4000"
            placeholder="例如：统筹任务，拆解步骤后直接推进并汇报。"
          />
          <small>会追加进该 Bot 线程的 system prompt，不覆盖工作区边界。</small>
        </label>

        <label class="toggle-row main-toggle">
          <input v-model="draft.isMain" type="checkbox" />
          <span>
            设为主 Bot
            <small>可查看并调度其他 Bot（list_bots / delegate_to_bot / assign_tasks）</small>
          </span>
        </label>

        <div class="cfg-grid">
          <label class="field">
            <span>模型</span>
            <select v-model="draft.model">
              <option value="">跟随全局（{{ modelLabel }}）</option>
              <option v-for="m in models" :key="m.alias" :value="m.alias">
                {{ m.display_name || m.model }}
              </option>
            </select>
          </label>
          <label class="field">
            <span>思考等级</span>
            <select v-model="draft.effort">
              <option value="">跟随全局（{{ store.effort || '默认' }}）</option>
              <option v-for="e in botEfforts" :key="e" :value="e">{{ e }}</option>
            </select>
          </label>
        </div>
        <p class="cfg-hint">空值跟随设置页的全局模型/思考档位；这里只覆盖当前 Bot 的线程。</p>

        <label class="field">
          <span>工作区文件夹（可选）</span>
          <div class="ws-row">
            <input v-model="draft.workspace" placeholder="D:\projects\my-app（空 = 全局工作区）" spellcheck="false" />
            <button class="pill" type="button" @click="pickFolder">浏览…</button>
          </div>
          <small>这个 Bot 的默认工作目录：文件操作与命令执行都以它为家；目录不存在会自动创建。</small>
        </label>

        <div class="field">
          <span>颜色</span>
          <div class="color-row">
            <button
              v-for="c in BOT_COLORS"
              :key="c"
              class="color-dot"
              :class="{ active: draft.color === c }"
              :style="{ background: c }"
              :title="c"
              @click="draft.color = c"
            />
          </div>
        </div>

        <div class="field">
          <span>形状</span>
          <div class="shape-row">
            <button
              v-for="s in BOT_SHAPES"
              :key="s"
              class="shape-btn"
              :class="{ active: draft.shape === s }"
              :title="s"
              @click="draft.shape = s"
            >
              <BotAvatar :bot="{ name: s, color: draft.color, shape: s }" :size="28" />
            </button>
          </div>
        </div>

        <div class="cfg-head">
          <span>Skills</span>
          <span class="cfg-sub">{{ draft.skills.length }} / {{ store.skills.length }} 启用</span>
        </div>
        <p class="cfg-hint">全局技能库（在 设置 → Skills/MCP 维护），勾选该 Bot 启用哪些。</p>
        <div v-if="!store.skills.length" class="cfg-empty">全局还没有 Skill，去设置里添加</div>
        <label v-for="s in store.skills" :key="s.id" class="toggle-row">
          <input type="checkbox" :checked="draft.skills.includes(s.id)" @change="toggleSkill(s.id, $event)" />
          <span>
            {{ s.name }}
            <small>{{ truncate(s.description || '无描述', 44) }}</small>
          </span>
        </label>

        <div class="cfg-head">
          <span>MCP servers</span>
          <span class="cfg-sub">{{ draft.mcp.length }} / {{ store.mcps.length }} 启用</span>
        </div>
        <p class="cfg-hint">每个 Bot 独立连接；工具名会带 server 前缀，改动后下一轮重建 Agent。</p>
        <div v-if="!store.mcps.length" class="cfg-empty">全局还没有 MCP server，去设置里添加</div>
        <label v-for="m in store.mcps" :key="m.id" class="toggle-row">
          <input type="checkbox" :checked="draft.mcp.includes(m.id)" @change="toggleMcp(m.id, $event)" />
          <span>
            <span class="cfg-dot" :class="m.transport" />
            {{ m.name }}
            <small>{{ m.transport === 'stdio' ? `stdio · ${m.command}` : `HTTP · ${m.url}` }}</small>
          </span>
        </label>
      </div>

      <div class="modal-foot">
        <button v-if="editing && store.bots.length > 1" class="danger-btn" @click="remove">
          删除
        </button>
        <span class="spacer" />
        <button class="ghost-btn" @click="closeBotDialog">取消</button>
        <button class="primary-btn" :disabled="!canSave" @click="save">
          {{ editing ? '保存' : '创建并开始' }}
        </button>
      </div>
    </div>
  </div>
</template>
