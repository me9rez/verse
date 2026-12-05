<script setup lang="ts">
import {
  currentBot,
  openBotDialog,
  store,
  toggleSidebar,
} from '../state'
import { truncate } from '../format'
import BotAvatar from './BotAvatar.vue'
import Icon from './Icon.vue'
</script>

<template>
  <header class="topbar">
    <button v-if="!store.sidebarOpen" class="icon-btn" title="展开侧栏" @click="toggleSidebar">
      <Icon name="menu" />
    </button>

    <BotAvatar :bot="currentBot" :size="26" />
    <div class="bot-head">
      <strong>{{ currentBot.name }}</strong>
      <span>{{ truncate(currentBot.role || '自定义 Bot', 38) }}</span>
    </div>

    <span class="top-spacer" />

    <span v-if="store.streaming" class="working">
      <span class="working-dot" />
      执行中
    </span>
    <button class="icon-btn" title="Bot 设置" @click="openBotDialog(currentBot.id)">
      <Icon name="more" />
    </button>
  </header>
</template>
