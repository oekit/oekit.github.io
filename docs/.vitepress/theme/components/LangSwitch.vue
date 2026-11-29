<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vitepress'
import { type Lang, targetFor, toPage, writePref } from '../lang'

// 中 / EN 分段切换。与 ThemeModeSwitch 同挂在 nav-bar-content-after。
// 点击即写入显式选择（localStorage['vp-lang-pref']）——此后自动选语言只认
// 这个选择，不会出现「手动切了中文、下次进来又被系统语言弹回英文」。
//
// 高亮的是**当前页面语言**（不是偏好）：没译文的页面（模块页等）停在中文时，
// 高亮中文才如实反映「你正在读什么」；此时点 EN 回退到英文首页，而不是 404。
const OPTIONS: { value: Lang; label: string; title: string }[] = [
  { value: 'zh', label: '中', title: '切换到简体中文' },
  { value: 'en', label: 'EN', title: 'Switch to English' },
]

const route = useRoute()
const current = computed<Lang>(() => toPage(route.path).lang)

const select = (want: Lang) => {
  if (want === current.value) return
  writePref(want)
  const target = targetFor(route.path, want)
  location.href = target ?? (want === 'en' ? '/en/' : '/')
}

const hint = computed(() =>
  current.value === 'en' ? 'Language: English' : '当前语言：简体中文'
)
</script>

<template>
  <div class="lang-switch" role="group" :aria-label="hint" :title="hint">
    <button
      v-for="o in OPTIONS"
      :key="o.value"
      type="button"
      class="lang-switch__opt"
      :class="{ 'lang-switch__opt--on': current === o.value }"
      :aria-pressed="current === o.value ? 'true' : 'false'"
      :title="o.title"
      @click="select(o.value)"
    >
      {{ o.label }}
    </button>
  </div>
</template>

<style scoped>
.lang-switch {
  display: flex;
  align-items: center;
  margin-left: 12px;
  padding: 2px;
  border: 1px solid var(--vp-c-border);
  border-radius: 8px;
  background: var(--vp-c-default-soft);
}

.lang-switch__opt {
  padding: 2px 8px;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--vp-c-text-2);
  font-size: 12px;
  font-weight: 600;
  line-height: 18px;
  cursor: pointer;
}

.lang-switch__opt:hover {
  color: var(--vp-c-text-1);
}

.lang-switch__opt--on {
  background: var(--vp-c-brand-1);
  color: var(--vp-c-white);
}

.lang-switch__opt--on:hover {
  color: var(--vp-c-white);
}
</style>
