<script setup>
import { notifications, dismiss } from '../composables/useNotify'
import Icon from './Icon.vue'
</script>

<template>
  <div class="toast-host">
    <TransitionGroup name="toast">
      <div
        v-for="item in notifications"
        :key="item.id"
        class="toast"
        :class="'toast--' + item.type"
        @click="dismiss(item.id)"
      >
        <Icon :name="item.icon" :size="15" class="toast__icon" />
        <span class="toast__text">{{ item.message }}</span>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-host {
  position: fixed;
  top: calc(var(--topbar-h) + 12px);
  right: 16px;
  z-index: 9000;
  display: flex;
  flex-direction: column;
  gap: 8px;
  pointer-events: none;
  max-width: 400px;
}

.toast {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-raised);
  border: 1px solid var(--border-default);
  box-shadow: var(--shadow-lg);
  font-size: var(--fs-base);
  line-height: 1.45;
  color: var(--text-primary);
  pointer-events: auto;
  cursor: pointer;
  border-left-width: 3px;
}

.toast--success { border-left-color: var(--ok-500); }
.toast--error   { border-left-color: var(--err-500); }
.toast--warning { border-left-color: var(--warn-500); }
.toast--info    { border-left-color: var(--brand-500); }

.toast__icon { margin-top: 1px; }
.toast--success .toast__icon { color: var(--ok-500); }
.toast--error   .toast__icon { color: var(--err-500); }
.toast--warning .toast__icon { color: var(--warn-500); }
.toast--info    .toast__icon { color: var(--brand-500); }

.toast__text { flex: 1; word-break: break-word; }

.toast-enter-active { transition: all var(--dur-base) var(--ease-spring); }
.toast-leave-active { transition: all var(--dur-fast) var(--ease-out); position: absolute; right: 0; }
.toast-enter-from { opacity: 0; transform: translateX(24px) scale(.96); }
.toast-leave-to { opacity: 0; transform: translateX(24px) scale(.96); }
.toast-move { transition: transform var(--dur-base) var(--ease-out); }
</style>
