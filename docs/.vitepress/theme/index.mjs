import DefaultTheme from 'vitepress/theme'
import { h } from 'vue'

import LangSwitch from './components/LangSwitch.vue'
import './custom.css'

// Layout 必须是**函数组件**（与 oagentkit 站同一形状）：写成普通对象会静默
// 替换掉整个 Layout —— 构建照样报 success，但页面只剩空壳、SSR 失效。
// h() 的第三个参数本身就是槽对象，槽名直接作 key。
//
// nav-bar-content-after 挂中/EN 语言切换：主题自带的翻译下拉不记忆用户的
// 显式选择，会跟「按系统语言自动跳转」互相打架，故由 custom.css 隐藏。
export default {
  extends: DefaultTheme,
  Layout: () =>
    h(DefaultTheme.Layout, null, {
      'nav-bar-content-after': () => h(LangSwitch)
    })
}
