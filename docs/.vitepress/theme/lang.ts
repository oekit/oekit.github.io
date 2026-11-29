// 系统语言自动选中文/英文 —— 两站（oagentkit / oekit）同一套规则。
//
// 1. 显式选择优先：用户点过切换器（localStorage['vp-lang-pref']）后，
//    一切自动逻辑只认这个选择。
// 2. 没有显式选择时按 navigator.language 判断：en* → en，其余 → zh。
// 3. 跳转只发生在「目标语言有译文镜像」的页面上：
//    zh→en 要求镜像存在（guide/* 等已翻译路径），en→zh 直接去掉 /en/ 前缀
//    （中文页永远存在）。没译文的深链（如模块页）不劫持，按 URL 原样打开。
// 4. 只在整页加载时执行（见 AUTO_LANG_SCRIPT 注入 head），SPA 站内导航不触发。

export type Lang = 'zh' | 'en'

export const PREF_KEY = 'vp-lang-pref'

/** 页面识别：locale + 去掉 locale 前缀与 .html 的逻辑路径（首页 key 为空串）。 */
export function toPage(pathname: string): { lang: Lang; key: string } {
  let p = pathname.replace(/\.html$/, '')
  if (p.endsWith('/')) p = p.slice(0, -1)
  if (p === '/index') p = ''
  if (p === '/en' || p === '/en/index') return { lang: 'en', key: '' }
  if (p.startsWith('/en/')) return { lang: 'en', key: p.slice(4) }
  return { lang: 'zh', key: p.replace(/^\//, '') }
}

export function toPath(lang: Lang, key: string): string {
  if (lang === 'en') return key === '' ? '/en/' : `/en/${key}.html`
  return key === '' ? '/' : `/${key}.html`
}

/**
 * 英文译文覆盖范围（本阶段）：首页 + guide/*（oekit 另含 about/architecture）。
 * 模块页/参考长文仍是中文，见各站 config 里的注释。
 * 规则与 AUTO_LANG_SCRIPT 里的 translated() 保持一致，两站共用本文件。
 */
export function isTranslated(key: string): boolean {
  return key === '' || key.startsWith('guide/') || key === 'about/architecture'
}

export function readPref(): Lang | null {
  try {
    const v = window.localStorage.getItem(PREF_KEY)
    return v === 'zh' || v === 'en' ? v : null
  } catch (e) {
    return null
  }
}

export function writePref(lang: Lang): void {
  try {
    window.localStorage.setItem(PREF_KEY, lang)
  } catch (e) {
    // 隐私模式下 localStorage 不可写：当次切换仍生效，只是不记忆。
  }
}

export function detectLang(): Lang {
  const l = (navigator.language || '').toLowerCase()
  return l.startsWith('en') ? 'en' : 'zh'
}

/** 切换器目标：无镜像时返回 null（调用方回退到目标语言首页）。 */
export function targetFor(current: string, want: Lang): string | null {
  const cur = toPage(current)
  if (cur.lang === want) return toPath(want, cur.key)
  if (want === 'en' && !isTranslated(cur.key)) return null
  return toPath(want, cur.key)
}

// 整页加载即跳转：写成纯字符串内联进 head，SSR HTML 出现前就换好语言，
// 避免「先闪一下中文首页再跳英文」。逻辑必须自包含（不能 import），
// 与上面的 TS 函数是同一套规则 —— 改规则时两处一起改。
export const AUTO_LANG_SCRIPT = `(function () {
  var PREF = 'vp-lang-pref';
  function toPage(pathname) {
    var p = pathname.replace(/\\.html$/, '');
    if (p.charAt(p.length - 1) === '/') p = p.slice(0, -1);
    if (p === '/index') p = '';
    if (p === '/en' || p === '/en/index') return { lang: 'en', key: '' };
    if (p.indexOf('/en/') === 0) return { lang: 'en', key: p.slice(4) };
    return { lang: 'zh', key: p.replace(/^\\//, '') };
  }
  function toPath(lang, key) {
    if (lang === 'en') return key === '' ? '/en/' : '/en/' + key + '.html';
    return key === '' ? '/' : '/' + key + '.html';
  }
  function translated(key) {
    return key === '' || key.indexOf('guide/') === 0 || key === 'about/architecture';
  }
  var want = null;
  try { want = window.localStorage.getItem(PREF); } catch (e) {}
  if (want !== 'zh' && want !== 'en') {
    var l = (navigator.language || '').toLowerCase();
    want = l.indexOf('en') === 0 ? 'en' : 'zh';
  }
  var cur = toPage(location.pathname);
  if (cur.lang === want) return;
  if (want === 'en' && !translated(cur.key)) return;
  location.replace(toPath(want, cur.key) + location.search + location.hash);
})();`
