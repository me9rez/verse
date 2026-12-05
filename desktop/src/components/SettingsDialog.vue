<script setup lang="ts">
import { computed, nextTick, reactive, ref } from 'vue'
import { uid } from '../bots'
import { truncate } from '../format'
import {
  deleteMcpDef,
  deleteModelConfig,
  deleteProvider,
  deleteSkillDef,
  effortOptions,
  fetchProviderModels,
  modelLabel,
  models,
  openBotDialog,
  saveMcpDef,
  saveModelConfig,
  saveProvider,
  saveSkillDef,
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

// ── 提供商 / 模型配置表单 ─────────────────────────────────────
type ProviderForm = {
  editing: boolean
  name: string
  type: string
  base_url: string
  api_key: string
}
const providerForm = ref<ProviderForm | null>(null)
const providerQuery = ref('')
const bodyEl = ref<HTMLElement | null>(null)

function resetScroll(): void {
  void nextTick(() => bodyEl.value?.scrollTo({ top: 0 }))
}

function newProvider(): void {
  modelForm.value = null
  providerQuery.value = ''
  providerForm.value = reactive({ editing: false, name: '', type: 'openai', base_url: '', api_key: '' })
  resetScroll()
}

function editProvider(p: { name: string; type: string; base_url: string }): void {
  modelForm.value = null
  providerQuery.value = ''
  providerForm.value = reactive({ editing: true, name: p.name, type: p.type, base_url: p.base_url, api_key: '' })
  resetScroll()
}

function closeProviderEditor(): void {
  providerForm.value = null
  modelForm.value = null
  resetScroll()
}

async function submitProvider(): Promise<void> {
  const f = providerForm.value
  if (!f || !f.name.trim()) return
  await saveProvider({ name: f.name.trim(), type: f.type, base_url: f.base_url.trim(), api_key: f.api_key.trim() })
  providerForm.value = null
}

type ModelForm = {
  editing: boolean
  alias: string
  provider: string
  model: string
  display_name: string
  max_context_size: string
  max_output_size: string
  capabilities: string[]
  support_efforts: string[]
  default_effort: string
  off_effort: string
}
const modelForm = ref<ModelForm | null>(null)
const providerNames = computed(() => (store.config?.providers ?? []).map((p) => p.name))

const EFFORT_LEVELS = ['low', 'medium', 'high', 'xhigh', 'max'] as const
const KNOWN_CAPS = ['image_in'] as const

const CONTEXT_PRESETS = [
  { label: '8k', value: 8_000 },
  { label: '32k', value: 32_000 },
  { label: '64k', value: 64_000 },
  { label: '128k', value: 128_000 },
  { label: '200k', value: 200_000 },
  { label: '1M', value: 1_000_000 },
] as const
const OUTPUT_PRESETS = [
  { label: '4k', value: 4_096 },
  { label: '8k', value: 8_192 },
  { label: '16k', value: 16_384 },
  { label: '32k', value: 32_768 },
  { label: '64k', value: 65_536 },
] as const

function setTokenSize(field: 'max_context_size' | 'max_output_size', value: number): void {
  const f = modelForm.value
  if (f) f[field] = String(value)
}

function blankModelForm(provider: string): ModelForm {
  return reactive({
    editing: false,
    alias: '',
    provider,
    model: '',
    display_name: '',
    max_context_size: '',
    max_output_size: '',
    capabilities: [],
    support_efforts: [],
    default_effort: '',
    off_effort: '',
  })
}

function newModel(): void {
  modelForm.value = blankModelForm(providerNames.value[0] ?? '')
}

function focusModelForm(): void {
  void nextTick(() => document.querySelector('.model-form')?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}

function editModel(m: {
  alias: string
  provider: string
  model: string
  display_name: string
  max_context_size: number
  max_output_size: number
  capabilities: string[]
  support_efforts: string[]
  default_effort: string
  off_effort: string
}): void {
  modelForm.value = reactive({
    editing: true,
    alias: m.alias,
    provider: m.provider,
    model: m.model,
    display_name: m.display_name === m.model ? '' : m.display_name,
    max_context_size: m.max_context_size ? String(m.max_context_size) : '',
    max_output_size: m.max_output_size ? String(m.max_output_size) : '',
    capabilities: [...m.capabilities],
    support_efforts: [...m.support_efforts],
    default_effort: m.default_effort,
    off_effort: m.off_effort,
  })
  focusModelForm()
}

function toggleIn(list: string[], value: string): void {
  const i = list.indexOf(value)
  if (i >= 0) list.splice(i, 1)
  else list.push(value)
}

function toggleCap(value: string): void {
  const f = modelForm.value
  if (f) toggleIn(f.capabilities, value)
}

function toggleEffort(value: string): void {
  const f = modelForm.value
  if (!f) return
  toggleIn(f.support_efforts, value)
  if (!f.support_efforts.includes(f.default_effort)) f.default_effort = ''
}

async function submitModel(): Promise<void> {
  const f = modelForm.value
  if (!f || !f.alias.trim() || !f.provider || !f.model.trim()) return
  const ctx = Number(f.max_context_size)
  const out = Number(f.max_output_size)
  await saveModelConfig({
    alias: f.alias.trim(),
    provider: f.provider,
    model: f.model.trim(),
    display_name: f.display_name.trim(),
    max_context_size: Number.isFinite(ctx) && ctx > 0 ? ctx : null,
    max_output_size: Number.isFinite(out) && out > 0 ? out : null,
    capabilities: [...f.capabilities],
    support_efforts: [...f.support_efforts],
    default_effort: f.default_effort,
    off_effort: f.off_effort.trim(),
  })
  modelForm.value = null
}

async function chooseDefaultModel(event: Event): Promise<void> {
  const alias = (event.target as HTMLSelectElement).value
  if (alias) await setModel(alias)
}

async function chooseDefaultModelByAlias(alias: string): Promise<void> {
  if (alias) await setModel(alias)
}

// ── 提供商分组 + /models 拉取 ─────────────────────────────────
const OTHER_KEY = '（其他来源）'
const fetchedModels = reactive<Record<string, string[]>>({})
const fetchingProvider = ref('')

/** 模型按提供商分组；不属于已配置提供商的（local.toml 定义）归入「其他来源」。 */
const modelsByProvider = computed<Record<string, typeof models.value>>(() => {
  const providerSet = new Set((store.config?.providers ?? []).map((p) => p.name))
  const groups: Record<string, typeof models.value> = {}
  for (const m of models.value) {
    const key = providerSet.has(m.provider) ? m.provider : OTHER_KEY
    ;(groups[key] ??= []).push(m)
  }
  return groups
})
const otherModels = computed(() => modelsByProvider.value[OTHER_KEY] ?? [])

const modelQuery = ref('')
const filteredModelsByProvider = computed<Record<string, typeof models.value>>(() => {
  const query = modelQuery.value.trim().toLowerCase()
  if (!query) return modelsByProvider.value
  const out: Record<string, typeof models.value> = {}
  for (const [provider, list] of Object.entries(modelsByProvider.value)) {
    out[provider] = list.filter((m) =>
      [m.alias, m.model, m.display_name].some((v) => v.toLowerCase().includes(query)),
    )
  }
  return out
})
const filteredOtherModels = computed(() => {
  const query = modelQuery.value.trim().toLowerCase()
  if (!query) return otherModels.value
  return otherModels.value.filter((m) =>
    [m.alias, m.model, m.display_name].some((v) => v.toLowerCase().includes(query)),
  )
})

/** 拉取该提供商的 /models 列表，展示成可点击的芯片（点击 = 新增模型预填）。 */
const editorFetchKey = computed(() =>
  providerForm.value?.editing ? providerForm.value.name : '__new__',
)

async function pullModels(p: { name: string; base_url: string; api_key?: string }): Promise<void> {
  const key = p.name || '__new__'
  fetchingProvider.value = key
  try {
    fetchedModels[key] = await fetchProviderModels({
      name: p.name || undefined,
      base_url: p.base_url,
      api_key: p.api_key || undefined,
    })
  } finally {
    fetchingProvider.value = ''
  }
}

const currentProvider = computed(() =>
  (store.config?.providers ?? []).find((p) => p.name === providerForm.value?.name),
)

const providerModels = computed(() => {
  const name = providerForm.value?.name ?? ''
  const query = providerQuery.value.trim().toLowerCase()
  return (modelsByProvider.value[name] ?? []).filter((m) => {
    if (!query) return true
    return [m.alias, m.model, m.display_name].some((v) => v.toLowerCase().includes(query))
  })
})

const providerFetched = computed(() => {
  const name = providerForm.value?.name ?? ''
  const query = providerQuery.value.trim().toLowerCase()
  return (fetchedModels[name] ?? []).filter((id) => !query || id.toLowerCase().includes(query))
})

const providerIsCurrent = computed(() => {
  const name = providerForm.value?.name
  if (!name) return false
  return models.value.some((m) => m.alias === store.model && m.provider === name)
})

const providerHasKey = computed(() =>
  Boolean(providerForm.value?.api_key || currentProvider.value?.api_key),
)

const providerHost = computed(() => {
  const base = providerForm.value?.base_url?.trim()
  if (!base) return '使用 SDK 默认端点'
  try {
    return new URL(base).host
  } catch {
    return base
  }
})

async function pullEditorModels(): Promise<void> {
  const f = providerForm.value
  if (!f) return
  await pullModels({ name: f.editing ? f.name : '', base_url: f.base_url, api_key: f.api_key })
}

async function removeProviderEditor(): Promise<void> {
  const f = providerForm.value
  if (!f?.editing || !f.name) return
  if (!window.confirm(`删除提供商「${f.name}」？它下面还有模型时无法删除。`)) return
  await deleteProvider(f.name)
  closeProviderEditor()
}

/** 从某个提供商新增模型（可选预填拉取到的 model id）。 */
function newModelFor(provider: string, presetId = ''): void {
  modelForm.value = reactive({
    editing: false,
    alias: presetId ? `${provider}/${presetId}` : '',
    provider,
    model: presetId,
    display_name: '',
    max_context_size: '',
    max_output_size: '',
    capabilities: [],
    support_efforts: [],
    default_effort: '',
    off_effort: '',
  })
  focusModelForm()
}

/** 拉取列表里这个 model id 是否已经配置成模型别名。 */
function isModelAdded(id: string): boolean {
  const provider = providerForm.value?.name ?? ''
  return models.value.some((m) => m.provider === provider && m.model === id)
}

// ── tab 导航 ─────────────────────────────────────────────────
// Bots / 模型（提供商+模型）/ Skills & MCP（全局注册表）/ 偏好（思考强度+主题）/ 关于。
// 弹窗是 v-if 挂载的，activeTab 每次打开都回到默认页。
const TABS = [
  { id: 'bots', label: 'Bots' },
  { id: 'model', label: '模型' },
  { id: 'tools', label: 'Skills / MCP' },
  { id: 'prefs', label: '偏好' },
  { id: 'about', label: '关于' },
] as const
const activeTab = ref<string>('bots')

function selectTab(id: string): void {
  activeTab.value = id
  resetScroll()
  if (id !== 'model' || providerForm.value) return
  const first = store.config?.providers?.[0]
  if (first) editProvider(first)
}

// ── 全局 Skill / MCP 编辑表单 ────────────────────────────────
type SkillForm = { id: string; name: string; description: string; instructions: string }
const skillForm = ref<SkillForm | null>(null)

function newSkill(): void {
  skillForm.value = reactive({ id: '', name: '', description: '', instructions: '' })
}

function editSkill(s: { id: string; name: string; description: string; instructions: string }): void {
  skillForm.value = reactive({ id: s.id, name: s.name, description: s.description, instructions: s.instructions })
}

async function submitSkill(): Promise<void> {
  const f = skillForm.value
  if (!f || !f.name.trim() || !f.instructions.trim()) return
  saveSkillDef({ id: f.id || undefined, name: f.name, description: f.description, instructions: f.instructions })
  skillForm.value = null
}

type McpForm = {
  id: string
  name: string
  transport: 'stdio' | 'http'
  command: string
  args: string[]
  env: Record<string, string>
  cwd: string
  url: string
  headers: Record<string, string>
}

function blankMcpForm(): McpForm {
  return reactive({
    id: '',
    name: '',
    transport: 'stdio',
    command: '',
    args: [],
    env: {},
    cwd: '',
    url: '',
    headers: {},
  })
}
const mcpForm = ref<McpForm | null>(null)

function newMcp(): void {
  mcpForm.value = blankMcpForm()
}

function editMcp(m: {
  id: string
  name: string
  transport: 'stdio' | 'http'
  command: string
  args: string[]
  env: Record<string, string>
  cwd: string
  url: string
  headers: Record<string, string>
}): void {
  mcpForm.value = reactive({
    id: m.id,
    name: m.name,
    transport: m.transport,
    command: m.command,
    args: [...m.args],
    env: { ...m.env },
    cwd: m.cwd,
    url: m.url,
    headers: { ...m.headers },
  })
}

function mcpArgsText(m: McpForm): string {
  return m.args.join('\n')
}

function mcpSetArgs(m: McpForm, event: Event): void {
  m.args = (event.target as HTMLTextAreaElement).value
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean)
}

function mcpMapText(map: Record<string, string>): string {
  return Object.entries(map)
    .map(([k, v]) => `${k}=${v}`)
    .join('\n')
}

function mcpSetMap(target: Record<string, string>, event: Event): void {
  const next: Record<string, string> = {}
  for (const line of (event.target as HTMLTextAreaElement).value.split('\n')) {
    const i = line.indexOf('=')
    if (i <= 0) continue
    const key = line.slice(0, i).trim()
    if (key) next[key] = line.slice(i + 1).trim()
  }
  for (const key of Object.keys(target)) delete target[key]
  Object.assign(target, next)
}

function submitMcp(): void {
  const f = mcpForm.value
  if (!f) return
  saveMcpDef({
    id: f.id || uid('mcp'),
    name: f.name,
    transport: f.transport,
    command: f.command,
    args: [...f.args],
    env: { ...f.env },
    cwd: f.cwd.trim(),
    url: f.url,
    headers: { ...f.headers },
    enabled: true,
  })
  mcpForm.value = null
}
</script>

<template>
  <div class="modal-mask" @click.self="emit('close')">
    <div class="modal settings-modal" role="dialog" aria-modal="true" aria-label="设置">
      <div class="modal-head">
        <Icon name="settings" :size="17" />
        <h2>设置</h2>
        <button class="icon-btn" title="关闭" @click="emit('close')"><Icon name="close" /></button>
      </div>

      <div class="settings-shell">
        <nav class="settings-nav" role="tablist">
          <button
            v-for="t in TABS"
            :key="t.id"
            class="modal-tab"
            role="tab"
            :aria-selected="activeTab === t.id"
            :class="{ active: activeTab === t.id }"
            @click="selectTab(t.id)"
          >
            {{ t.label }}
          </button>
        </nav>

        <div ref="bodyEl" class="modal-body">
        <template v-if="activeTab === 'bots'">
        <div class="section">
          <h3>Bot 档案</h3>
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
                  <template v-if="bot.isMain"> · 主 Bot</template>
                  <template v-if="bot.model || bot.effort">
                    · {{ bot.model || '全局模型' }} / {{ bot.effort || '全局思考' }}
                  </template>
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

        </template>

        <template v-if="activeTab === 'model'">
        <div class="model-layout">
          <aside class="provider-rail">
            <div class="rail-head">提供商</div>
            <button
              v-for="p in store.config?.providers ?? []"
              :key="p.name"
              class="rail-item"
              :class="{ active: providerForm?.name === p.name }"
              @click="editProvider(p)"
            >
              <span class="rail-avatar">{{ p.name.slice(0, 1).toUpperCase() }}</span>
              <span class="rail-copy">
                <strong>{{ p.name }}</strong>
                <span>{{ (modelsByProvider[p.name] ?? []).length }} 个模型</span>
              </span>
              <span
                v-if="(modelsByProvider[p.name] ?? []).some((m) => m.alias === store.model)"
                class="rail-dot"
              />
            </button>
            <div v-if="!store.config?.providers.length" class="rail-empty">还没有提供商</div>
            <button class="rail-add" @click="newProvider">
              <Icon name="plus" :size="14" />
              <span>新增提供商</span>
            </button>
          </aside>

          <div class="provider-main">
        <div v-if="providerForm" class="provider-editor">
          <div class="provider-editor-head">
            <button class="link-btn editor-back" @click="closeProviderEditor">← 返回</button>
            <div class="editor-head-row">
              <span class="provider-mark">{{ (providerForm.name || 'P').slice(0, 1).toUpperCase() }}</span>
              <div class="editor-head-copy">
                <h3>
                  {{ providerForm.name || '新提供商' }}
                  <span class="tag">{{ providerForm.type }}</span>
                  <span v-if="providerIsCurrent" class="tag tag-live">使用中</span>
                </h3>
                <span>{{ providerHost }}</span>
              </div>
            </div>
          </div>

          <div class="editor-block">
            <div class="editor-block-head">
              <h4>连接</h4>
              <span>保存后写入用户级 config.toml</span>
            </div>
            <div class="cfg-grid">
              <label class="field">
                <span>名称 / ID</span>
                <input v-model="providerForm.name" :disabled="providerForm.editing" placeholder="myapi" />
              </label>
              <label class="field">
                <span>类型</span>
                <select v-model="providerForm.type">
                  <option value="openai">openai · Chat Completions</option>
                  <option value="openai_responses">openai_responses · Responses API</option>
                </select>
              </label>
            </div>
            <label class="field">
              <span>Base URL（可选）</span>
              <input v-model="providerForm.base_url" placeholder="https://api.example.com/v1" />
              <small>留空使用 SDK 默认端点；通常以 /v1 结尾。</small>
            </label>
          </div>

          <div class="editor-block">
            <div class="editor-block-head">
              <h4>账号</h4>
              <span>{{ providerHasKey ? 'API Key 已设置' : '还没有 API Key' }}</span>
            </div>
            <div class="account-card">
              <div class="account-row">
                <span class="key-dot" :class="{ on: providerHasKey }" />
                <span>{{ providerHasKey ? '•••••••• 已保存' : '未设置密钥' }}</span>
                <span v-if="providerIsCurrent" class="tag tag-live">使用中</span>
                <span v-else class="sub">保存后可用于该提供商的模型</span>
              </div>
              <label class="field">
                <span>{{ providerForm.editing ? '更换 API Key' : 'API Key' }}</span>
                <input
                  v-model="providerForm.api_key"
                  type="password"
                  :placeholder="providerForm.editing ? '留空保持现有密钥' : 'sk-...'"
                />
                <small>{{ providerForm.editing ? '只填新密钥才会覆盖；留空保持原值。' : '只保存在本机用户级 config.toml，不会下发明文。' }}</small>
              </label>
            </div>
          </div>

          <div class="editor-block">
            <div class="editor-block-head">
              <h4>模型 <span class="count">{{ providerModels.length }}</span></h4>
              <div class="model-toolbar">
                <input v-model="providerQuery" class="model-search" placeholder="筛选模型…" />
                <button
                  class="link-btn"
                  :disabled="fetchingProvider === editorFetchKey"
                  @click="pullEditorModels"
                >
                  {{ fetchingProvider === editorFetchKey ? '拉取中…' : '拉取模型' }}
                </button>
              </div>
            </div>
            <div v-if="providerModels.length" class="editor-model-list">
              <div
                v-for="m in providerModels"
                :key="m.alias"
                class="editor-model-row"
                :class="{ active: m.alias === store.model }"
                @click="setModel(m.alias)"
              >
                <span class="model-main">
                  <strong>{{ m.display_name || m.model }}</strong>
                  <span>
                    {{ m.alias }} · {{ m.max_context_size ? `${Math.round(m.max_context_size / 1000)}k ctx` : 'ctx 未配置' }}
                    · {{ m.max_output_size ? `${Math.round(m.max_output_size / 1000)}k out` : 'out 默认' }}
                  </span>
                </span>
                <span v-if="m.alias === store.model" class="tag tag-live">默认</span>
                <span class="row-actions" @click.stop>
                  <button
                    v-if="m.alias !== store.model"
                    class="link-btn"
                    @click="setModel(m.alias)"
                  >
                    设为默认
                  </button>
                  <button class="link-btn" @click="editModel(m)">编辑</button>
                  <button
                    class="link-btn danger"
                    :disabled="m.alias === store.config?.default_model"
                    :title="m.alias === store.config?.default_model ? '当前默认模型，先切换再删' : '删除'"
                    @click="deleteModelConfig(m.alias)"
                  >
                    删除
                  </button>
                </span>
              </div>
            </div>
            <div v-else class="sub editor-empty">该提供商下还没有模型，可在下方新增。</div>
            <div v-if="providerFetched.length" class="available-models">
              <div class="available-head">
                <span>可添加模型</span>
                <span class="count">{{ providerFetched.length }}</span>
              </div>
              <div class="available-list">
                <button
                  v-for="id in providerFetched"
                  :key="id"
                  class="available-row"
                  :class="{ added: isModelAdded(id) }"
                  :disabled="isModelAdded(id)"
                  :title="isModelAdded(id) ? '已经添加' : `添加 ${providerForm.name}/${id}`"
                  @click="newModelFor(providerForm.name, id)"
                >
                  <span class="available-id">{{ id }}</span>
                  <span class="available-action">{{ isModelAdded(id) ? '已添加' : '添加' }}</span>
                </button>
              </div>
            </div>
            <button
              v-if="providerForm.editing"
              class="option editor-add-model"
              @click="newModelFor(providerForm.name)"
            >
              <Icon name="plus" :size="15" />
              <span>新增模型</span>
            </button>
          </div>

          <div class="provider-editor-foot">
            <button v-if="providerForm.editing" class="link-btn danger" @click="removeProviderEditor">
              删除提供商
            </button>
            <span class="spacer" />
            <button class="link-btn" @click="closeProviderEditor">关闭</button>
            <button class="pill" @click="submitProvider">保存提供商</button>
          </div>
        </div>

        <div class="section">
          <h3 v-if="!providerForm">提供商与模型</h3>
          <div v-if="!providerForm && models.length" class="model-toolbar list-toolbar">
            <input v-model="modelQuery" class="model-search" placeholder="筛选模型…" />
          </div>
          <div v-if="!providerForm" class="option-list">
            <template v-for="p in store.config?.providers ?? []" :key="p.name">
              <div class="option provider-head provider-card" role="button" @click="editProvider(p)">
                <span>
                  <span class="provider-title">
                    {{ p.name }}
                    <span class="tag">{{ p.type }}</span>
                    <span
                      v-if="(modelsByProvider[p.name] ?? []).some((m) => m.alias === store.model)"
                      class="tag tag-live"
                    >使用中</span>
                  </span>
                  <span class="sub" style="display: block">
                    {{ p.base_url || '使用 SDK 默认端点' }} ·
                    <span :class="{ 'key-ok': p.api_key }">{{ p.api_key ? '密钥已设置' : '无密钥' }}</span>
                    · {{ (modelsByProvider[p.name] ?? []).length }} 个模型
                  </span>
                </span>
                <span class="row-actions" @click.stop>
                  <button class="link-btn" :disabled="fetchingProvider === p.name" @click="pullModels(p)">
                    {{ fetchingProvider === p.name ? '拉取中…' : '拉取模型' }}
                  </button>
                  <button class="link-btn" @click="newModelFor(p.name)">新增模型</button>
                  <button class="link-btn" @click="editProvider(p)">编辑</button>
                  <button class="link-btn danger" @click="deleteProvider(p.name)">删除</button>
                </span>
              </div>
              <div v-if="fetchedModels[p.name]?.length" class="fetched">
                <span class="sub">/models 拉取到 {{ fetchedModels[p.name]?.length ?? 0 }} 个（点击添加）：</span>
                <div class="chips">
                  <button
                    v-for="id in fetchedModels[p.name]"
                    :key="id"
                    class="chip"
                    :title="`添加 ${p.name}/${id}`"
                    @click="newModelFor(p.name, id)"
                  >
                    {{ id }}
                  </button>
                </div>
              </div>
              <div v-else-if="fetchedModels[p.name]" class="option model-empty">
                <span class="sub">端点没有返回模型，检查 base_url / 密钥</span>
              </div>
              <div
                v-for="m in filteredModelsByProvider[p.name] ?? []"
                :key="m.alias"
                class="option model-row"
                :class="{ active: m.alias === store.model }"
                role="button"
                @click="setModel(m.alias)"
              >
                <span>
                  {{ m.display_name || m.model }}
                  <span class="sub" style="display: block">
                    {{ m.alias }} · {{ m.max_context_size ? `${Math.round(m.max_context_size / 1000)}k ctx` : 'ctx 未配置' }}
                    · {{ m.max_output_size ? `${Math.round(m.max_output_size / 1000)}k out` : 'out 默认' }}
                  </span>
                </span>
                <span class="row-actions" @click.stop>
                  <button class="link-btn" @click="editModel(m)">编辑</button>
                  <button
                    class="link-btn danger"
                    :disabled="m.alias === store.config?.default_model"
                    :title="m.alias === store.config?.default_model ? '当前默认模型，先切换再删' : '删除'"
                    @click="deleteModelConfig(m.alias)"
                  >
                    删除
                  </button>
                </span>
                <Icon v-if="m.alias === store.model" name="check" :size="14" class="check" />
              </div>
              <div v-if="!filteredModelsByProvider[p.name]?.length" class="option model-empty">
                <span class="sub">该提供商下还没有模型，可拉取或新增</span>
              </div>
            </template>

            <template v-if="filteredOtherModels.length">
              <div class="option provider-head">
                <span>{{ OTHER_KEY }}</span>
              </div>
              <div
                v-for="m in filteredOtherModels"
                :key="m.alias"
                class="option model-row"
                :class="{ active: m.alias === store.model }"
                role="button"
                @click="setModel(m.alias)"
              >
                <span>
                  {{ m.display_name || m.model }}
                  <span class="sub" style="display: block">
                    {{ m.alias }} · {{ m.max_context_size ? `${Math.round(m.max_context_size / 1000)}k ctx` : 'ctx 未配置' }}
                    · {{ m.max_output_size ? `${Math.round(m.max_output_size / 1000)}k out` : 'out 默认' }}
                  </span>
                </span>
                <span class="row-actions" @click.stop>
                  <button class="link-btn" @click="editModel(m)">编辑</button>
                  <button
                    class="link-btn danger"
                    :disabled="m.alias === store.config?.default_model"
                    :title="m.alias === store.config?.default_model ? '当前默认模型，先切换再删' : '删除'"
                    @click="deleteModelConfig(m.alias)"
                  >
                    删除
                  </button>
                </span>
                <Icon v-if="m.alias === store.model" name="check" :size="14" class="check" />
              </div>
            </template>

            <div v-if="!store.config?.providers.length" class="option">还没有提供商</div>
            <button class="option" @click="newProvider">
              <Icon name="plus" :size="15" />
              <span>新增提供商</span>
            </button>
            <button class="option" @click="newModel">
              <Icon name="plus" :size="15" />
              <span>手动添加模型（任选提供商）</span>
            </button>
          </div>

          <div v-if="modelForm" class="form-grid model-form">
            <div class="form-head">
              <div>
                <strong>{{ modelForm.editing ? '编辑模型' : '新增模型' }}</strong>
                <span>别名是配置里引用模型的唯一键；模型中转/代理可以单独填 Base URL。</span>
              </div>
            </div>
            <div class="cfg-grid">
              <label class="field">
                <span>别名</span>
                <input v-model="modelForm.alias" :disabled="modelForm.editing" placeholder="myapi/gpt-x" />
              </label>
              <label class="field">
                <span>提供商</span>
                <select v-model="modelForm.provider">
                  <option v-for="n in providerNames" :key="n" :value="n">{{ n }}</option>
                </select>
              </label>
              <label class="field">
                <span>Model ID</span>
                <input v-model="modelForm.model" placeholder="gpt-x" />
              </label>
              <label class="field">
                <span>显示名（可选）</span>
                <input v-model="modelForm.display_name" placeholder="GPT X" />
              </label>
              <label class="field">
                <span>上下文窗口（token 数）</span>
                <input v-model="modelForm.max_context_size" inputmode="numeric" placeholder="例如 128000" />
                <div class="preset-row">
                  <button
                    v-for="p in CONTEXT_PRESETS"
                    :key="p.label"
                    class="preset"
                    :class="{ active: modelForm.max_context_size === String(p.value) }"
                    @click="setTokenSize('max_context_size', p.value)"
                  >
                    {{ p.label }}
                  </button>
                </div>
              </label>
              <label class="field">
                <span>最大输出长度（token 数）</span>
                <input v-model="modelForm.max_output_size" inputmode="numeric" placeholder="留空使用默认" />
                <div class="preset-row">
                  <button
                    v-for="p in OUTPUT_PRESETS"
                    :key="p.label"
                    class="preset"
                    :class="{ active: modelForm.max_output_size === String(p.value) }"
                    @click="setTokenSize('max_output_size', p.value)"
                  >
                    {{ p.label }}
                  </button>
                </div>
              </label>
            </div>
            <p class="cfg-hint">
              上下文窗口决定历史压缩阈值；最大输出长度是每轮回答的 token 预留。留空 = 由后端默认值/模型窗口推导。
            </p>
            <div class="form-row">
              <div class="field">
                <span>多模态</span>
                <div class="chips">
                  <button
                    v-for="c in KNOWN_CAPS"
                    :key="c"
                    class="chip"
                    :class="{ active: modelForm.capabilities.includes(c) }"
                    @click="toggleCap(c)"
                  >
                    {{ c === 'image_in' ? '图片输入 (image_in)' : c }}
                  </button>
                </div>
              </div>
              <div class="field">
                <span>思考档位</span>
                <div class="chips">
                  <button
                    v-for="e in EFFORT_LEVELS"
                    :key="e"
                    class="chip"
                    :class="{ active: modelForm.support_efforts.includes(e) }"
                    @click="toggleEffort(e)"
                  >
                    {{ e }}
                  </button>
                </div>
              </div>
            </div>
            <div class="cfg-grid">
              <label class="field">
                <span>默认档位（可选）</span>
                <select v-model="modelForm.default_effort">
                  <option value="">不设置</option>
                  <option v-for="e in modelForm.support_efforts" :key="e" :value="e">{{ e }}</option>
                </select>
              </label>
              <label class="field">
                <span>off 档位映射（可选）</span>
                <input v-model="modelForm.off_effort" placeholder="none" />
                <small>用户选「关闭思考」时透传给端点的档位名</small>
              </label>
            </div>
            <div class="form-actions">
              <button class="pill" @click="submitModel">保存模型</button>
              <button class="link-btn" @click="modelForm = null">取消</button>
              <button
                v-if="modelForm.editing && modelForm.alias"
                class="link-btn"
                @click="chooseDefaultModelByAlias(modelForm.alias)"
              >
                设为默认
              </button>
            </div>
          </div>
        </div>
          </div>
        </div>

        </template>

        <template v-if="activeTab === 'tools'">
        <div class="section">
          <h3>Skills（全局技能库）</h3>
          <div class="option-list">
            <div v-for="s in store.skills" :key="s.id" class="option">
              <span>
                {{ s.name }}
                <span class="sub" style="display: block">{{ s.description || '无描述' }}</span>
              </span>
              <span class="row-actions">
                <button class="link-btn" @click="editSkill(s)">编辑</button>
                <button class="link-btn danger" @click="deleteSkillDef(s.id)">删除</button>
              </span>
            </div>
            <div v-if="!store.skills.length" class="option">还没有 Skill</div>
            <button class="option" @click="newSkill">
              <Icon name="plus" :size="15" />
              <span>新增 Skill</span>
            </button>
          </div>
          <div v-if="skillForm" class="form-grid">
            <div class="cfg-grid">
              <label class="field">
                <span>名称（kebab-case）</span>
                <input v-model="skillForm.name" maxlength="64" placeholder="code-review" />
              </label>
              <label class="field">
                <span>描述</span>
                <input v-model="skillForm.description" maxlength="800" placeholder="一句话说明它做什么" />
              </label>
            </div>
            <label class="field">
              <span>Instructions（markdown）</span>
              <textarea
                v-model="skillForm.instructions"
                rows="4"
                maxlength="20000"
                placeholder="什么时候用、步骤、输出要求…"
              />
            </label>
            <div class="form-actions">
              <button class="pill" @click="submitSkill">保存</button>
              <button class="link-btn" @click="skillForm = null">取消</button>
            </div>
          </div>
        </div>

        <div class="section">
          <h3>MCP servers（全局注册表）</h3>
          <div class="option-list">
            <div v-for="m in store.mcps" :key="m.id" class="option">
              <span>
                <span class="cfg-dot" :class="m.transport" />
                {{ m.name }}
                <span class="sub" style="display: block">
                  {{ m.transport === 'stdio' ? `stdio · ${m.command}` : `HTTP · ${m.url}` }}
                </span>
              </span>
              <span class="row-actions">
                <button class="link-btn" @click="editMcp(m)">编辑</button>
                <button class="link-btn danger" @click="deleteMcpDef(m.id)">删除</button>
              </span>
            </div>
            <div v-if="!store.mcps.length" class="option">还没有 MCP server</div>
            <button class="option" @click="newMcp">
              <Icon name="plus" :size="15" />
              <span>新增 MCP</span>
            </button>
          </div>
          <div v-if="mcpForm" class="form-grid">
            <div class="cfg-grid">
              <label class="field">
                <span>名字（工具前缀）</span>
                <input v-model="mcpForm.name" maxlength="64" placeholder="github" />
              </label>
              <label class="field">
                <span>传输</span>
                <select v-model="mcpForm.transport">
                  <option value="stdio">stdio（本地命令）</option>
                  <option value="http">HTTP（远程 URL）</option>
                </select>
              </label>
            </div>
            <template v-if="mcpForm.transport === 'stdio'">
              <label class="field">
                <span>命令</span>
                <input v-model="mcpForm.command" placeholder="npx" />
              </label>
              <label class="field">
                <span>参数（一行一个）</span>
                <textarea
                  :value="mcpArgsText(mcpForm)"
                  rows="3"
                  placeholder="-y&#10;@modelcontextprotocol/server-filesystem&#10;D:\work"
                  @input="mcpSetArgs(mcpForm, $event)"
                />
              </label>
              <label class="field">
                <span>环境变量（KEY=VALUE，一行一个）</span>
                <textarea
                  :value="mcpMapText(mcpForm.env)"
                  rows="2"
                  placeholder="GITHUB_TOKEN=..."
                  @input="mcpSetMap(mcpForm.env, $event)"
                />
              </label>
              <label class="field">
                <span>cwd（可选）</span>
                <input v-model="mcpForm.cwd" placeholder="工作目录" />
              </label>
            </template>
            <template v-else>
              <label class="field">
                <span>URL</span>
                <input v-model="mcpForm.url" placeholder="https://example.com/mcp" />
              </label>
              <label class="field">
                <span>Headers（KEY=VALUE，一行一个）</span>
                <textarea
                  :value="mcpMapText(mcpForm.headers)"
                  rows="2"
                  placeholder="Authorization=Bearer ..."
                  @input="mcpSetMap(mcpForm.headers, $event)"
                />
              </label>
            </template>
            <div class="form-actions">
              <button class="pill" @click="submitMcp">保存</button>
              <button class="link-btn" @click="mcpForm = null">取消</button>
            </div>
          </div>
        </div>
        </template>

        <template v-if="activeTab === 'prefs'">
        <div class="section">
          <h3>默认模型</h3>
          <label class="field">
            <span>新会话与未覆盖模型的 Bot 使用</span>
            <select :value="store.model" @change="chooseDefaultModel">
              <option v-if="!models.length" value="">还没有可用模型</option>
              <option
                v-if="store.model && !models.some((m) => m.alias === store.model)"
                :value="store.model"
              >
                {{ store.model }}
              </option>
              <option v-for="m in models" :key="m.alias" :value="m.alias">
                {{ m.display_name || m.model }}
              </option>
            </select>
            <small>当前别名：{{ store.model || '—' }}。单个 Bot 可以在 Bot 设置里覆盖模型，空值才跟随这里。</small>
          </label>
        </div>

        <div class="section">
          <h3>默认思考强度</h3>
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
          <p class="cfg-hint section-hint">Bot 可以单独覆盖思考等级；未覆盖的线程跟随这里。</p>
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
              <span class="swatches">
                <span v-for="c in swatches(t.colors)" :key="c" class="swatch" :style="{ background: c }" />
              </span>
              <Icon v-if="t.name === store.theme?.current" name="check" :size="15" class="check" />
            </button>
          </div>
        </div>

        </template>

        <template v-if="activeTab === 'about'">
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
        </template>
        </div>
      </div>
    </div>
  </div>
</template>
