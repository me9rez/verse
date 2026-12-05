<script setup lang="ts">
import { computed, ref } from 'vue'
import type { TodoItem } from '../types'
import Icon from './Icon.vue'

const props = defineProps<{ todos: TodoItem[] }>()
const open = ref(true)

const done = computed(() => props.todos.filter((t) => t.status === 'completed').length)
const total = computed(() => props.todos.length)
const percent = computed(() => (total.value ? Math.round((done.value / total.value) * 100) : 0))
const allDone = computed(() => total.value > 0 && done.value === total.value)

function label(todo: TodoItem): string {
  return todo.status === 'in_progress' && todo.activeForm ? todo.activeForm : todo.content
}
</script>

<template>
  <div class="todo-card" :class="{ done: allDone }">
    <button class="todo-head" type="button" @click="open = !open">
      <span class="todo-mark">
        <Icon :name="allDone ? 'check' : 'spark'" :size="14" />
      </span>
      <span class="todo-title">任务清单</span>
      <span class="todo-count">{{ done }}/{{ total }}</span>
      <span class="todo-progress"><span :style="{ width: `${percent}%` }" /></span>
      <Icon name="chevron" :size="14" class="todo-chevron" :class="{ closed: !open }" />
    </button>

    <div v-if="open" class="todo-list">
      <div
        v-for="(todo, index) in todos"
        :key="`${index}-${todo.content}`"
        class="todo-item"
        :class="todo.status"
      >
        <span class="todo-status">
          <Icon v-if="todo.status === 'completed'" name="check" :size="11" />
          <span v-else-if="todo.status === 'in_progress'" class="todo-spinner" />
        </span>
        <span class="todo-text">{{ label(todo) }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.todo-card {
  margin: 2px 0 10px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--panel);
  overflow: hidden;
}
.todo-card.done {
  border-color: color-mix(in srgb, var(--c-success) 30%, var(--line));
}
.todo-head {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 10px;
  text-align: left;
  color: var(--c-textDim);
}
.todo-head:hover {
  background: var(--hover);
}
.todo-mark {
  flex: none;
  width: 23px;
  height: 23px;
  border-radius: 7px;
  display: grid;
  place-items: center;
  background: color-mix(in srgb, var(--c-primary) 12%, var(--panel-2));
  color: var(--c-primary);
}
.todo-card.done .todo-mark {
  background: color-mix(in srgb, var(--c-success) 12%, var(--panel-2));
  color: var(--c-success);
}
.todo-title {
  flex: none;
  font-size: 11.5px;
  font-weight: 650;
  color: var(--c-text);
}
.todo-count {
  flex: none;
  font-family: var(--mono);
  font-size: 10px;
  color: var(--c-textMuted);
}
.todo-progress {
  flex: 1;
  height: 4px;
  margin: 0 3px;
  border-radius: 999px;
  background: var(--panel-2);
  overflow: hidden;
}
.todo-progress > span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--c-primary);
  transition: width 0.25s ease;
}
.todo-card.done .todo-progress > span {
  background: var(--c-success);
}
.todo-chevron {
  flex: none;
  color: var(--c-textMuted);
  transition: transform 0.15s ease;
}
.todo-chevron.closed {
  transform: rotate(-90deg);
}
.todo-list {
  padding: 1px 10px 7px;
  border-top: 1px solid var(--line);
}
.todo-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 4px 0;
  font-size: 11.5px;
  line-height: 1.45;
  color: var(--c-textDim);
}
.todo-item.completed {
  color: var(--c-textMuted);
}
.todo-item.completed .todo-text {
  text-decoration: line-through;
  text-decoration-color: color-mix(in srgb, var(--c-textMuted) 55%, transparent);
}
.todo-status {
  flex: none;
  width: 15px;
  height: 15px;
  margin-top: 1px;
  border: 1.5px solid var(--line-strong);
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: var(--c-success);
}
.todo-item.completed .todo-status {
  border-color: color-mix(in srgb, var(--c-success) 45%, var(--line));
  background: color-mix(in srgb, var(--c-success) 10%, transparent);
}
.todo-item.in_progress .todo-status {
  border-color: color-mix(in srgb, var(--c-primary) 55%, var(--line));
}
.todo-spinner {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--c-primary);
  animation: todo-pulse 1.1s ease-in-out infinite;
}
.todo-text {
  min-width: 0;
  overflow-wrap: anywhere;
}
@keyframes todo-pulse {
  0%,
  100% {
    opacity: 0.35;
    transform: scale(0.8);
  }
  50% {
    opacity: 1;
    transform: scale(1);
  }
}
</style>
