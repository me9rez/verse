<script setup lang="ts">
import { computed, reactive } from 'vue'
import {
  BOT_COLORS,
  BOT_SHAPES,
  sanitizeMcpName,
  slugSkillName,
  uid,
  type BotMcp,
  type BotShape,
  type BotSkill,
} from '../bots'
import { truncate } from '../format'
import {
  closeBotDialog,
  deleteBotProfile,
  saveBotProfile,
  store,
} from '../state'
import BotAvatar from './BotAvatar.vue'
import Icon from './Icon.vue'

const editing = computed(() => store.bots.find((b) => b.id === store.editingBotId))

function cloneSkills(skills: BotSkill[] | undefined): BotSkill[] {
  return (skills ?? []).map((s) => ({ ...s }))
}

function cloneMcp(servers: BotMcp[] | undefined): BotMcp[] {
  return (servers ?? []).map((m) => ({
    ...m,
    args: [...m.args],
    env: { ...m.env },
    headers: { ...m.headers },
  }))
}

const draft = reactive({
  name: editing.value?.name ?? '',
  role: editing.value?.role ?? '',
  color: editing.value?.color ?? BOT_COLORS[0] ?? '#8B5CF6',
  shape: (editing.value?.shape ?? 'blob') as BotShape,
  skills: cloneSkills(editing.value?.skills),
  mcp: cloneMcp(editing.value?.mcp),
})

const preview = computed(() => ({ name: draft.name || 'New Bot', color: draft.color, shape: draft.shape }))
const canSave = computed(() => Boolean(draft.name.trim()))

function addSkill(): void {
  draft.skills.push({
    id: uid('skill'),
    name: `skill-${draft.skills.length + 1}`,
    description: '',
    instructions: '',
  })
}

function removeSkill(index: number): void {
  draft.skills.splice(index, 1)
}

function addMcp(): void {
  draft.mcp.push({
    id: uid('mcp'),
    name: `server-${draft.mcp.length + 1}`,
    transport: 'stdio',
    command: '',
    args: [],
    env: {},
    cwd: '',
    url: '',
    headers: {},
    enabled: true,
  })
}

function removeMcp(index: number): void {
  draft.mcp.splice(index, 1)
}

function argsText(server: BotMcp): string {
  return server.args.join('\n')
}

function setArgs(server: BotMcp, event: Event): void {
  server.args = (event.target as HTMLTextAreaElement).value
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean)
}

function mapText(map: Record<string, string>): string {
  return Object.entries(map)
    .map(([k, v]) => `${k}=${v}`)
    .join('\n')
}

function setMap(target: Record<string, string>, event: Event): void {
  const next: Record<string, string> = {}
  for (const line of (event.target as HTMLTextAreaElement).value.split('\n')) {
    const index = line.indexOf('=')
    if (index <= 0) continue
    const key = line.slice(0, index).trim()
    if (key) next[key] = line.slice(index + 1).trim()
  }
  for (const key of Object.keys(target)) delete target[key]
  Object.assign(target, next)
}

function save(): void {
  if (!canSave.value) return
  saveBotProfile({
    id: editing.value?.id,
    name: draft.name,
    role: draft.role,
    color: draft.color,
    shape: draft.shape,
    skills: draft.skills
      .map((s) => ({
        ...s,
        name: slugSkillName(s.name),
        description: s.description.trim(),
        instructions: s.instructions.trim(),
      }))
      .filter((s) => s.instructions),
    mcp: draft.mcp
      .map((m) => ({
        ...m,
        name: sanitizeMcpName(m.name),
        command: m.command.trim(),
        url: m.url.trim(),
      }))
      .filter((m) => m.name && (m.transport === 'http' ? m.url : m.command)),
  })
}

function remove(): void {
  const bot = editing.value
  if (!bot) return
  if (!window.confirm(`删除 Bot「${bot.name}」？它的线程会转给第一个 Bot。`)) return
  deleteBotProfile(bot.id)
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
          <button class="mini-add" @click="addSkill"><Icon name="plus" :size="12" /> 添加 Skill</button>
        </div>
        <p class="cfg-hint">能力包：模型先看 name/description，需要时再加载完整 instructions。</p>
        <div v-if="!draft.skills.length" class="cfg-empty">还没有 Skill</div>
        <details
          v-for="(s, i) in draft.skills"
          :key="s.id"
          class="cfg-item"
          :open="!s.instructions"
        >
          <summary>
            <span class="cfg-title">{{ s.name || '未命名 skill' }}</span>
            <span class="cfg-sub">{{ truncate(s.description || '无描述', 38) }}</span>
            <button class="cfg-del" title="删除 Skill" @click.prevent.stop="removeSkill(i)">
              <Icon name="close" :size="12" />
            </button>
          </summary>
          <div class="cfg-fields">
            <div class="cfg-grid">
              <label class="field">
                <span>名称（kebab-case）</span>
                <input v-model="s.name" maxlength="64" placeholder="code-review" />
              </label>
              <label class="field">
                <span>描述</span>
                <input v-model="s.description" maxlength="800" placeholder="一句话说明它做什么" />
              </label>
            </div>
            <label class="field">
              <span>Instructions（markdown）</span>
              <textarea
                v-model="s.instructions"
                rows="4"
                maxlength="20000"
                placeholder="什么时候用、步骤、输出要求…"
              />
            </label>
          </div>
        </details>

        <div class="cfg-head">
          <span>MCP servers</span>
          <button class="mini-add" @click="addMcp"><Icon name="plus" :size="12" /> 添加 MCP</button>
        </div>
        <p class="cfg-hint">每个 Bot 独立连接；工具名会带 server 前缀，改动后下一轮重建 Agent。</p>
        <div v-if="!draft.mcp.length" class="cfg-empty">还没有 MCP server</div>
        <details
          v-for="(m, i) in draft.mcp"
          :key="m.id"
          class="cfg-item"
          :open="!m.command && !m.url"
        >
          <summary>
            <span class="cfg-dot" :class="m.transport" />
            <span class="cfg-title">{{ m.name || '未命名 server' }}</span>
            <span class="cfg-sub">{{ m.transport === 'stdio' ? 'stdio' : 'HTTP' }} · {{ m.enabled ? '启用' : '停用' }}</span>
            <button class="cfg-del" title="删除 MCP" @click.prevent.stop="removeMcp(i)">
              <Icon name="close" :size="12" />
            </button>
          </summary>
          <div class="cfg-fields">
            <div class="cfg-grid">
              <label class="field">
                <span>名字（工具前缀）</span>
                <input v-model="m.name" maxlength="64" placeholder="github" />
              </label>
              <label class="field">
                <span>传输</span>
                <select v-model="m.transport">
                  <option value="stdio">stdio（本地命令）</option>
                  <option value="http">HTTP（远程 URL）</option>
                </select>
              </label>
            </div>

            <template v-if="m.transport === 'stdio'">
              <label class="field">
                <span>命令</span>
                <input v-model="m.command" placeholder="npx" />
              </label>
              <label class="field">
                <span>参数（一行一个）</span>
                <textarea
                  :value="argsText(m)"
                  rows="3"
                  placeholder="-y&#10;@modelcontextprotocol/server-filesystem&#10;D:\work"
                  @input="setArgs(m, $event)"
                />
              </label>
              <label class="field">
                <span>环境变量（KEY=VALUE，一行一个）</span>
                <textarea
                  :value="mapText(m.env)"
                  rows="2"
                  placeholder="GITHUB_TOKEN=..."
                  @input="setMap(m.env, $event)"
                />
              </label>
              <label class="field">
                <span>cwd（可选）</span>
                <input v-model="m.cwd" placeholder="工作目录" />
              </label>
            </template>

            <template v-else>
              <label class="field">
                <span>URL</span>
                <input v-model="m.url" placeholder="https://example.com/mcp" />
              </label>
              <label class="field">
                <span>Headers（KEY=VALUE，一行一个）</span>
                <textarea
                  :value="mapText(m.headers)"
                  rows="2"
                  placeholder="Authorization=Bearer ..."
                  @input="setMap(m.headers, $event)"
                />
              </label>
            </template>

            <label class="toggle-row">
              <input v-model="m.enabled" type="checkbox" />
              <span>启用这个 MCP server</span>
            </label>
          </div>
        </details>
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
