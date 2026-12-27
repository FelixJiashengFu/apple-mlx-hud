export let en = false
try {
  en = localStorage.getItem('language') === 'en'
} catch { /* File viewers may disable storage. */ }
export const t = (zh, english) => en ? english : zh
export function switchLanguage() {
  en = !en
  try {
    localStorage.setItem('language', en ? 'en' : 'zh')
  } catch { /* Session only. */ }
}
export function esc(v) {
  return String(v ?? '').replace(
    /[&<>"']/g,
    (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]),
  )
}
const formatters = new Map()
export function num(n, digits = 1) {
  if (!Number.isFinite(n)) return '—'
  if (!formatters.has(digits)) {
    formatters.set(
      digits,
      new Intl.NumberFormat('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits }),
    )
  }
  return formatters.get(digits).format(n)
}
export const ms = (v) =>
  v == null ? '—' : Math.abs(v) >= 1000 ? num(v / 1000, 2) + ' s' : num(v, Math.abs(v) < 10 ? 2 : 0) + ' ms'
export const pct = (v) => v == null ? '—' : num(v * 100, 1) + '%'
export const bytes = (b) =>
  b == null
    ? '—'
    : b >= 2 ** 30
    ? num(b / 2 ** 30, 2) + ' GiB'
    : b >= 2 ** 20
    ? num(b / 2 ** 20, 1) + ' MiB'
    : num(b / 1024, 0) + ' KiB'
const times = new Intl.DateTimeFormat('en-GB', {
  hour12: false,
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
})
const days = ['zh-CN', 'en-CA'].map((locale) =>
  new Intl.DateTimeFormat(locale, { month: 'short', day: 'numeric' })
)
export const clock = (sec) => times.format(sec * 1000)
export const date = (sec) => days[Number(en)].format(sec * 1000)
export const plain = (id) => String(id || '').replace(/[-_]([248])[-_]?bit$/i, '')
export const median = (values) => {
  const xs = values.filter(Number.isFinite).sort((a, b) => a - b)
  const n = xs.length
  return n ? (xs[Math.floor((n - 1) / 2)] + xs[Math.floor(n / 2)]) / 2 : null
}
export function task(k) {
  return ({
    custom: t('自定义', 'Custom'),
    explain: t('中文解释', 'Explanation'),
    json: t('JSON 编辑', 'JSON edit'),
    lookup: t('长文检索', 'Long context'),
    correction: t('拼写纠错', 'Spelling'),
  })[k] || '—'
}
export function mode(r) {
  return ({
    draft: t('投机解码', 'Speculative'),
    reuse: t('前缀复用', 'Prefix reuse'),
    kv: 'KV ' + r.kv_bits + '-bit',
    prefill: t('分块 ', 'Chunk ') + r.chunk,
    native: t('标准推理', 'Standard'),
  })[r.mode] || '—'
}
export function stage(a) {
  if (a?.stopping) return t('正在停止', 'Stopping')
  return ({
    starting: t('启动中', 'Starting'),
    initializing: t('初始化 MLX', 'Starting MLX'),
    preparing: t('准备中', 'Preparing'),
    loading: t('加载主模型', 'Loading model'),
    draft: t('加载草稿模型', 'Loading draft'),
    prefill: t('预填中', 'Prefilling'),
    generating: t('生成中', 'Generating'),
  })[a?.phase] || t('空闲', 'Idle')
}
export const source = (r) =>
  r.study_id
    ? t('实验 ', 'Lab ') + r.side
    : r.source === 'api'
    ? 'API'
    : r.source === 'cli'
    ? 'CLI'
    : t('面板', 'HUD')
export const valid = (r) => r.status === 'done'
export function verdict(v) {
  return ({
    changed: t('输出或参考答案不一致', 'Check output quality first'),
    faster: t('方案 B 每轮都更快', 'B was faster in every pair'),
    slower: t('方案 A 每轮都更快', 'A was faster in every pair'),
    mixed: t('各轮胜负不一', 'No consistent winner'),
    verify: t('需要更多证据', 'More evidence needed'),
  })[v] || '—'
}
