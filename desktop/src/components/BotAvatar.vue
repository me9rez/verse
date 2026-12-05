<script setup lang="ts">
/** Grok Bot 风格的彩色小怪物：形状 + 两只斜眼，同一个 Bot 永远同一张脸。 */
import { computed } from 'vue'
import type { Bot, BotShape } from '../bots'

const props = withDefaults(
  defineProps<{ bot: Pick<Bot, 'name' | 'color' | 'shape'>; size?: number; active?: boolean }>(),
  { size: 32, active: false },
)

const shapes: Record<BotShape, string> = {
  blob: 'M32 5c13 0 24 7 24 20 0 12-5 20-11 25-5 4-9 5-13 5s-8-1-13-5C13 45 8 37 8 25 8 12 19 5 32 5Z',
  star: 'M32 4l7.4 13.2 14.9 2.1-10.8 10.5 2.6 14.9L32 38l-13.1 6.7 2.6-14.9L10.7 19.3l14.9-2.1L32 4Z',
  flower:
    'M32 6c6 0 10 5 10 5s6-4 11 0 3 10 3 10 6 3 6 9-5 9-5 9 3 8-2 12-11 2-11 2-4 6-10 6-9-5-9-5-8 3-12-2 1-11 1-11-5-4-5-10 5-9 5-9-2-7 2-11 11 0 11 0 4-5 10-5Z',
  cloud:
    'M18 26a10 10 0 0 1 10-10 12 12 0 0 1 22 4 9 9 0 0 1-2 18H20a10 10 0 0 1-2-12Z',
  drop: 'M32 4c9 12 20 20 20 31a20 20 0 0 1-40 0C12 24 23 16 32 4Z',
  hex: 'M32 4l22 12v24L32 52 10 40V16L32 4Z',
  egg: 'M32 4c12 0 20 14 20 28 0 13-9 22-20 22S12 45 12 32C12 18 20 4 32 4Z',
  burst:
    'M32 3l5 11 12-4-4 12 11 5-11 5 4 12-12-4-5 11-5-11-12 4 4-12-11-5 11-5-4-12 12 4 5-11Z',
}

const d = computed(() => shapes[props.bot.shape] ?? shapes.blob)
const bg = computed(() => props.bot.color)
</script>

<template>
  <svg
    :width="props.size"
    :height="props.size"
    viewBox="0 0 64 64"
    :class="{ 'bot-avatar': true, active: props.active }"
    :aria-label="props.bot.name"
    role="img"
  >
    <path :d="d" :fill="bg" />
    <g fill="#fff" opacity="0.95">
      <rect x="23" y="25" width="4.6" height="10" rx="2.3" transform="rotate(-18 25.3 30)" />
      <rect x="36.4" y="25" width="4.6" height="10" rx="2.3" transform="rotate(-18 38.7 30)" />
    </g>
  </svg>
</template>

<style scoped>
.bot-avatar {
  flex: none;
  display: block;
  transition: transform 0.15s ease, filter 0.15s ease;
}
.bot-avatar.active {
  filter: drop-shadow(0 0 0 2px var(--bg)) drop-shadow(0 0 0 3px currentColor);
}
</style>
