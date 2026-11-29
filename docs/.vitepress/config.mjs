import { defineConfig } from 'vitepress'
import { AUTO_LANG_SCRIPT, isTranslated, toPage, toPath } from './theme/lang'

const SITE = 'https://oekit.github.io'
const repo = 'https://github.com/orgs/oekit/repositories'

// 英文译文覆盖范围（第一阶段）：首页 + guide/* + about/architecture。
// about/PLATFORM_CONTRACT 与 about/SERVICE_TEMPLATE 仍是中文长文，
// en 侧先标注 (Chinese) 指回中文页，后续补译。
export default defineConfig({
  // root = 中文（默认），en = 英文（/en/ 子目录）。
  // 首访按系统语言自动跳转：脚本内联在 head 里（见 theme/lang.ts），
  // 显式选择记忆在 localStorage['vp-lang-pref']，由 LangSwitch 写入。
  lang: 'zh-CN',
  title: 'oekit',
  description: 'Open Easy Kit — 开源易用的 Go 工具集：21 个独立发版的模块矩阵',
  cleanUrls: false,
  head: [
    ['link', { rel: 'icon', type: 'image/x-icon', href: '/favicon.ico' }],
    ['script', {}, AUTO_LANG_SCRIPT]
  ],

  // 逐页 hreflang 互指（无译文的页不发 en 互指）。
  transformHead({ pageData }) {
    const rp = pageData.relativePath
    if (rp === '404.md') return []
    const { key } = toPage('/' + rp.replace(/\.md$/, ''))
    const zh = SITE + toPath('zh', key)
    const en = SITE + toPath('en', key)
    const links = [
      ['link', { rel: 'alternate', hreflang: 'zh-CN', href: zh }],
      ['link', { rel: 'alternate', hreflang: 'x-default', href: zh }]
    ]
    if (isTranslated(key)) links.push(['link', { rel: 'alternate', hreflang: 'en', href: en }])
    return links
  },

  themeConfig: {
    siteTitle: 'oekit',
    logo: '/logo.png',
    socialLinks: [{ icon: 'github', link: 'https://github.com/oekit' }]
  },

  locales: {
    root: {
      label: '简体中文',
      lang: 'zh-CN',
      themeConfig: {
        nav: [
          { text: '首页', link: '/' },
          { text: '指南', link: '/guide/getting-started' },
          {
            text: '参考文档',
            items: [
              { text: '架构总览', link: '/about/architecture' },
              { text: '平台契约', link: '/about/PLATFORM_CONTRACT' },
              { text: '服务模板', link: '/about/SERVICE_TEMPLATE' },
              { text: 'llms.txt', link: '/llms.txt' }
            ]
          },
          { text: 'GitHub', link: repo }
        ],
        sidebar: {
          '/guide/': [
            {
              text: '指南',
              items: [
                { text: '01 快速开始', link: '/guide/getting-started' },
                { text: '02 日志（logx）', link: '/guide/logging' },
                { text: '03 错误处理', link: '/guide/errors' },
                { text: '04 缓存（data）', link: '/guide/caching' },
                { text: '05 HTTP 服务全栈', link: '/guide/http-service' },
                { text: '06 RPC 服务（Kitex）', link: '/guide/rpc-service' },
                { text: '07 可观测性', link: '/guide/observability' },
                { text: '08 迁移指南', link: '/guide/migration' },
                { text: '09 AI Agent 使用', link: '/guide/ai-agent' },
                { text: '10 选型速查（场景 → 包）', link: '/guide/selection' }
              ]
            },
            {
              text: '参考文档',
              items: [
                { text: '架构总览', link: '/about/architecture' },
                { text: '平台契约', link: '/about/PLATFORM_CONTRACT' },
                { text: '服务模板', link: '/about/SERVICE_TEMPLATE' }
              ]
            }
          ],
          '/about/': [
            {
              text: '参考文档',
              items: [
                { text: '架构总览', link: '/about/architecture' },
                { text: '平台契约', link: '/about/PLATFORM_CONTRACT' },
                { text: '服务模板', link: '/about/SERVICE_TEMPLATE' },
                { text: '指南目录', link: '/guide/getting-started' }
              ]
            }
          ]
        },
        outline: { level: [2, 3], label: '本页目录' },
        footer: {
          message: 'Open Easy Kit · MIT License',
          copyright: 'Copyright © 2026 oekit'
        }
      }
    },

    en: {
      label: 'English',
      lang: 'en-US',
      link: '/en/',
      title: 'oekit',
      description: 'Open Easy Kit — an open, easy-to-use Go toolkit: a matrix of 21 independently released modules',
      themeConfig: {
        nav: [
          { text: 'Home', link: '/en/' },
          { text: 'Guide', link: '/en/guide/getting-started', activeMatch: '/en/guide/' },
          {
            text: 'Reference',
            items: [
              { text: 'Architecture', link: '/en/about/architecture.html' },
              // 长文暂未翻译，先指回中文页。
              { text: 'Platform contract (Chinese)', link: '/about/PLATFORM_CONTRACT' },
              { text: 'Service template (Chinese)', link: '/about/SERVICE_TEMPLATE' },
              { text: 'llms.txt', link: '/llms.txt' }
            ]
          },
          { text: 'GitHub', link: repo }
        ],
        sidebar: {
          '/en/guide/': [
            {
              text: 'Guide',
              items: [
                { text: '01 Quick start', link: '/en/guide/getting-started' },
                { text: '02 Logging (logx)', link: '/en/guide/logging' },
                { text: '03 Error handling', link: '/en/guide/errors' },
                { text: '04 Caching (data)', link: '/en/guide/caching' },
                { text: '05 Full-stack HTTP service', link: '/en/guide/http-service' },
                { text: '06 RPC service (Kitex)', link: '/en/guide/rpc-service' },
                { text: '07 Observability', link: '/en/guide/observability' },
                { text: '08 Migration guide', link: '/en/guide/migration' },
                { text: '09 AI agent usage', link: '/en/guide/ai-agent' },
                { text: '10 Selection cheat-sheet (scenario → package)', link: '/en/guide/selection' }
              ]
            },
            {
              text: 'Reference',
              items: [
                { text: 'Architecture', link: '/en/about/architecture.html' },
                { text: 'Platform contract (Chinese)', link: '/about/PLATFORM_CONTRACT' },
                { text: 'Service template (Chinese)', link: '/about/SERVICE_TEMPLATE' }
              ]
            }
          ],
          '/en/about/': [
            {
              text: 'Reference',
              items: [
                { text: 'Architecture', link: '/en/about/architecture.html' },
                { text: 'Platform contract (Chinese)', link: '/about/PLATFORM_CONTRACT' },
                { text: 'Service template (Chinese)', link: '/about/SERVICE_TEMPLATE' },
                { text: 'Guide index', link: '/en/guide/getting-started' }
              ]
            }
          ]
        },
        outline: { level: [2, 3], label: 'On this page' },
        footer: {
          message: 'Open Easy Kit · MIT License',
          copyright: 'Copyright © 2026 oekit'
        }
      }
    }
  }
})
