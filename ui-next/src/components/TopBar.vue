<script setup>
import Icon from './Icon.vue'

defineProps({
  title: { type: String, default: '' },
  description: { type: String, default: '' },
  theme: { type: String, default: 'light' },
  version: { type: String, default: '' },
  online: { type: Boolean, default: false },
})

const emit = defineEmits(['toggle-theme', 'refresh', 'open-menu'])
</script>

<template>
  <header class="topbar">
    <button class="topbar__menu" title="菜单" @click="emit('open-menu')">
      <Icon name="menu" :size="17" />
    </button>

    <div class="topbar__titles u-grow">
      <h1 class="topbar__title">{{ title }}</h1>
      <p v-if="description" class="topbar__desc u-truncate">{{ description }}</p>
    </div>

    <div class="topbar__actions no-drag">
      <span v-if="version" class="badge badge--brand u-mono">{{ version }}</span>
      <span class="badge" :class="online ? 'badge--ok' : ''">
        <span class="badge__dot" :class="online ? 'badge__dot--pulse' : ''" />
        {{ online ? '已连接' : '未连接' }}
      </span>
      <button class="icon-btn" title="刷新" @click="emit('refresh')">
        <Icon name="refresh" :size="16" />
      </button>
      <button class="icon-btn" :title="theme === 'dark' ? '切换到亮色' : '切换到暗色'" @click="emit('toggle-theme')">
        <Icon :name="theme === 'dark' ? 'sun' : 'moon'" :size="16" />
      </button>
    </div>
  </header>
</template>

<style scoped>
.topbar {
  display: flex;
  align-items: center;
  gap: 12px;
  height: var(--topbar-h);
  padding: 0 18px;
  background: color-mix(in srgb, var(--bg-surface) 88%, transparent);
  backdrop-filter: saturate(160%) blur(12px);
  border-bottom: 1px solid var(--border-subtle);
  flex: 0 0 auto;
}

.topbar__menu {
  width: 30px;
  height: 30px;
  border-radius: var(--radius-sm);
  display: grid;
  place-items: center;
  color: var(--text-secondary);
  transition: background var(--dur-fast);
  flex: 0 0 auto;
}
.topbar__menu:hover { background: var(--bg-hover); color: var(--text-primary); }

.topbar__titles { display: flex; flex-direction: column; gap: 1px; overflow: hidden; }
.topbar__title {
  font-size: var(--fs-lg);
  font-weight: 650;
  letter-spacing: -0.015em;
  line-height: 1.2;
}
.topbar__desc {
  font-size: var(--fs-sm);
  color: var(--text-tertiary);
  line-height: 1.3;
}

.topbar__actions { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }

.icon-btn {
  width: 30px;
  height: 30px;
  border-radius: var(--radius-sm);
  display: grid;
  place-items: center;
  color: var(--text-secondary);
  border: 1px solid transparent;
  transition: background var(--dur-fast), color var(--dur-fast), border-color var(--dur-fast);
}
.icon-btn:hover {
  background: var(--bg-hover);
  color: var(--text-primary);
  border-color: var(--border-subtle);
}
</style>
