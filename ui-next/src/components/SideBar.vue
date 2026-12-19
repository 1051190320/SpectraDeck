<script setup>
import { computed } from 'vue'
import Icon from './Icon.vue'
// 用 import 让 Vite 处理路径，file:// 下也能正确加载
import logoUrl from '../../public/logo-128.png'

const props = defineProps({
  items: { type: Array, required: true },
  active: { type: String, required: true },
  collapsed: { type: Boolean, default: false },
  online: { type: Boolean, default: false },
})

const emit = defineEmits(['select', 'toggle', 'about'])

const width = computed(() => props.collapsed ? 'var(--sidebar-w-collapsed)' : 'var(--sidebar-w)')
</script>

<template>
  <aside class="sidebar" :style="{ width }">
    <div class="sidebar__brand" @click="emit('about')">
      <div class="sidebar__logo">
        <img :src="logoUrl" alt="SpectraDeck" class="sidebar__logo-img" />
      </div>
      <div v-if="!collapsed" class="sidebar__brand-text">
        <strong>SpectraDeck</strong>
        <small>控制中心</small>
      </div>
    </div>

    <nav class="sidebar__nav">
      <button
        v-for="item in items"
        :key="item.id"
        class="nav-item"
        :class="{ 'nav-item--active': active === item.id }"
        :title="collapsed ? item.label : ''"
        @click="emit('select', item.id)"
      >
        <span class="nav-item__rail" aria-hidden="true" />
        <Icon :name="item.icon" :size="18" class="nav-item__icon" />
        <span v-if="!collapsed" class="nav-item__label">{{ item.label }}</span>
        <span v-if="!collapsed && item.badge" class="badge badge--brand nav-item__badge">
          {{ item.badge }}
        </span>
      </button>
    </nav>

    <div class="sidebar__foot">
      <div class="conn" :class="online ? 'conn--on' : 'conn--off'">
        <span class="conn__dot" />
        <span v-if="!collapsed" class="conn__text">{{ online ? '设备在线' : '设备离线' }}</span>
      </div>
      <button class="sidebar__toggle" :title="collapsed ? '展开' : '收起'" @click="emit('toggle')">
        <Icon :name="collapsed ? 'chevron-right' : 'chevron-left'" :size="15" />
      </button>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--bg-surface);
  border-right: 1px solid var(--border-subtle);
  transition: width var(--dur-base) var(--ease-out);
  overflow: hidden;
  flex: 0 0 auto;
}

/* 品牌区 */
.sidebar__brand {
  display: flex;
  align-items: center;
  gap: 10px;
  height: var(--topbar-h);
  padding: 0 16px;
  cursor: pointer;
  flex: 0 0 auto;
}

.sidebar__logo {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  overflow: hidden;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  box-shadow: 0 2px 8px rgba(13, 155, 214, .35);
}

.sidebar__logo-img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
}

.sidebar__logo-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 0 6px rgba(255, 255, 255, .9);
}

.sidebar__brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
  overflow: hidden;
  white-space: nowrap;
}
.sidebar__brand-text strong {
  font-size: var(--fs-md);
  font-weight: 650;
  letter-spacing: -0.015em;
}
.sidebar__brand-text small {
  font-size: var(--fs-xs);
  color: var(--text-tertiary);
}

/* 导航 */
.sidebar__nav {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  height: 36px;
  padding: 0 10px;
  border-radius: var(--radius-sm);
  color: var(--text-secondary);
  font-size: var(--fs-base);
  font-weight: 500;
  transition: background var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
  text-align: left;
  white-space: nowrap;
}

.nav-item:hover { background: var(--bg-hover); color: var(--text-primary); }

.nav-item--active {
  background: var(--bg-active);
  color: var(--brand-600);
  font-weight: 600;
}
[data-theme="dark"] .nav-item--active { color: var(--brand-300); }

.nav-item__rail {
  position: absolute;
  left: 0;
  top: 50%;
  transform: translateY(-50%) scaleY(0);
  width: 3px;
  height: 18px;
  border-radius: 0 3px 3px 0;
  background: var(--brand-500);
  transition: transform var(--dur-base) var(--ease-spring);
}
.nav-item--active .nav-item__rail { transform: translateY(-50%) scaleY(1); }

.nav-item__icon { flex: 0 0 auto; }
.nav-item__label { flex: 1 1 auto; overflow: hidden; text-overflow: ellipsis; }
.nav-item__badge { flex: 0 0 auto; }

/* 底部 */
.sidebar__foot {
  flex: 0 0 auto;
  padding: 8px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  gap: 6px;
}

.conn {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  gap: 7px;
  height: 28px;
  padding: 0 8px;
  border-radius: var(--radius-sm);
  font-size: var(--fs-sm);
  overflow: hidden;
  white-space: nowrap;
  background: var(--bg-sunken);
}

.conn__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex: 0 0 auto;
}
.conn--on .conn__dot { background: var(--ok-500); box-shadow: 0 0 0 3px color-mix(in srgb, var(--ok-400) 22%, transparent); }
.conn--off .conn__dot { background: var(--text-tertiary); }
.conn--on .conn__text { color: var(--ok-500); font-weight: 600; }
.conn--off .conn__text { color: var(--text-tertiary); }

.sidebar__toggle {
  width: 28px;
  height: 28px;
  border-radius: var(--radius-sm);
  display: grid;
  place-items: center;
  color: var(--text-tertiary);
  flex: 0 0 auto;
  transition: background var(--dur-fast), color var(--dur-fast);
}
.sidebar__toggle:hover { background: var(--bg-hover); color: var(--text-primary); }
</style>
