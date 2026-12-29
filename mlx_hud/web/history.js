import { bytes, esc, ms, num, t } from './copy.js'
import { icon } from './icons.js'
import { hint, option } from './parts.js'

const metrics = () => ({
  duration_ms: t('总耗时', 'Duration'),
  ttft_ms: t('首 Token 延迟', 'First token'),
  gap_max_ms: t('最长间隔', 'Longest gap'),
  decode_tps: t('解码速度', 'Decode rate'),
  peak_bytes: t('峰值内存', 'Peak memory'),
})
export const metricName = (metric) => metrics()[metric]
export function reading(metric, value) {
  if (!Number.isFinite(value)) return '—'
  if (metric === 'peak_bytes') return bytes(value)
  if (metric === 'decode_tps') return num(value) + ' tok/s'
  return ms(value)
}
function options(labels, selected) {
  return Object.entries(labels).map(([id, label]) => option(id, label, selected)).join('')
}
const defaults = () => ({
  q: '',
  model: '',
  filter: '',
  period: 'all',
  metric: 'duration_ms',
  sort: 'recent',
  page: 0,
})
const filters = () => ({
  '': t('全部请求', 'All requests'),
  native: t('标准推理', 'Standard'),
  reuse: t('前缀复用', 'Prefix reuse'),
  draft: t('投机解码', 'Drafting'),
  kv: t('KV 量化', 'KV quantization'),
  prefill: t('预填分块', 'Prefill chunks'),
  fail: t('校验失败', 'Mismatch'),
  cancelled: t('已取消', 'Cancelled'),
  api: 'API',
  lab: t('对照实验', 'Experiments'),
  clip: t('到达上限', 'Limit'),
})
const action = (key, body, extra = '', style = 'ghost') =>
  `<button type="button" class="${style}" data-history="${key}" ${extra}>${body}</button>`

function rangeLabel(metric, { lo, hi, inclusive }) {
  const digits = (x) => Number(x.toPrecision(6))
  const value = (v) =>
    metric === 'peak_bytes'
      ? digits(v / 2 ** 20) + ' MiB'
      : digits(v) + (metric === 'decode_tps' ? ' tok/s' : ' ms')
  return lo === hi ? value(lo) : `${value(lo)} – ${inclusive ? '' : '&lt; '}${value(hi)}`
}

function histogram(dist, metric, range) {
  if (!dist.n) {
    return `<p class="ledger-empty">${
      t(
        '没有已完成且含此指标的请求。',
        'No completed requests with this metric.',
      )
    }</p>`
  }
  const { edges, counts } = dist, high = Math.max(...counts)
  const stat = (caption, val, color) =>
    `<div><span>${caption}</span><strong class="${color}">${reading(metric, val)}</strong></div>`
  const bars = counts.map((n, i) => {
    const bin = binRange(dist, i)
    const label = `${rangeLabel(metric, bin)} · ${num(n, 0)} ${t('条', 'requests')}`
    const selected = range && range.lo === bin.lo && range.hi === bin.hi && range.inclusive === bin.inclusive
    return action(
      'bin:' + i,
      `<i style="height:${n ? Math.max(4, n / high * 100) : 0}%"></i>`,
      `aria-pressed="${!!selected}" aria-label="${label}" ${n ? '' : 'disabled'}`,
      'bin',
    )
  }).join('')
  return `<div class="dist-stats">${stat(t('中位数', 'Median'), dist.median, 'mint')}${
    stat('P95', dist.p95, 'sky')
  }${stat(t('最大值', 'Maximum'), edges.at(-1), '')}</div>
    <div class="dist-chart">
      <div class="bin-bars" role="group" aria-label="${
    t('按数值区间筛选', 'Filter by interval')
  }">${bars}</div>
      <div class="bin-axis"><span>${reading(metric, edges[0])}</span>
        <span id="bin-label">${t('点选柱形筛选区间', 'Select a bar to filter')}</span>
        <span>${reading(metric, edges.at(-1))}</span></div>
    </div>`
}
function binRange(dist, i) {
  return { lo: dist.edges[i], hi: dist.edges[i + 1], inclusive: Number(i === dist.counts.length - 1) }
}

export function createHistory({ request, table, settle }) {
  let query = defaults(), root, timer, controller, view, range
  const find = (s) => root.querySelector(s)
  function params() {
    const { period: _period, ...criteria } = query
    return new URLSearchParams({ ...criteria, ...range })
  }
  function markup(compare, picked) {
    const periods = {
      all: t('全部时间', 'All time'),
      day: t('近 24 小时', 'Last 24 hours'),
      week: t('近 7 天', 'Last 7 days'),
      month: t('近 30 天', 'Last 30 days'),
    }
    const sort = {
      recent: t('最近优先', 'Newest first'),
      high: t('从高到低', 'Highest first'),
      low: t('从低到高', 'Lowest first'),
    }
    return `<section class="card recent ledger" id="ledger">
      <div class="filters">
        <label class="search">${icon('search')}<input id="query" type="search" maxlength="256"
          placeholder="${t('搜索模型、任务、请求 ID', 'Find model, task or ID')}"
          aria-label="${t('搜索请求', 'Search requests')}" aria-keyshortcuts="/" value="${
      esc(query.q)
    }"><kbd>/</kbd></label>
        <select id="history-model" data-field="model" aria-label="${
      t('模型筛选', 'Filter by model')
    }"></select>
        <select id="filter" data-field="filter" aria-label="${t('条件筛选', 'Filter by condition')}">${
      options(filters(), query.filter)
    }</select>
        <select id="period" data-field="period" aria-label="${t('时间范围', 'Time range')}">${
      options(periods, query.period)
    }</select>
        ${action('reset', icon('refresh'), hint(t('重置筛选', 'Reset filters')), 'square ghost')}
        <div class="push" id="compare-actions">${compare}</div>
      </div>
      <div class="dist-box">
        <div class="dist-heading"><h2>${icon('chart')}${t('指标分布', 'Distribution')}</h2>
          <select id="metric" data-field="metric" aria-label="${t('分析指标', 'Metric')}">${
      options(metrics(), query.metric)
    }</select>
          <span class="dim" id="sample-count"></span>
          <label class="push">${t('排序', 'Sort')}<select id="sort" data-field="sort" aria-label="${
      t('排序', 'Sort')
    }">${options(sort, query.sort)}</select></label>
        </div>
        <div id="distribution"></div>
      </div>
      <div class="ledger-meta"><span id="match-count" role="status"></span><div id="interval"></div>
        <div id="picked">${picked}</div></div>
      <div id="records" aria-busy="true"><div class="loading">${
      t('读取记录中…', 'Loading requests…')
    }</div></div>
    </section>`
  }
  function populate(data) {
    view = data
    query.page = data.page
    const models = option('', t('全部模型', 'All models'), query.model) +
      data.models.map((m) => option(m, m, query.model)).join('')
    const select = find('#history-model')
    if (select.innerHTML !== models) select.innerHTML = models
    const n = data.distribution.n
    find('#sample-count').textContent = t(`有效读数 ${num(n, 0)} 条`, `${num(n, 0)} completed readings`)
    find('#distribution').innerHTML = histogram(data.distribution, query.metric, range)
    const pages = Math.max(1, Math.ceil(data.total / data.page_size))
    const start = data.page * data.page_size
    const slice = data.total ? `${num(start + 1, 0)}–${num(start + data.rows.length, 0)} / ` : ''
    find('#match-count').textContent = slice + num(data.total, 0) + t(' 条请求', ' requests')
    find('#interval').innerHTML = range
      ? action('clear', rangeLabel(query.metric, range) + icon('x', 13), '', 'interval')
      : ''
    find('#records').innerHTML = table(data.rows, query.metric) +
      (pages > 1
        ? `<div class="pages">
        ${action('prev', t('上一页', 'Previous'), !data.page ? 'disabled' : '')}
        <span>${data.page + 1} / ${pages}</span>
        ${action('next', t('下一页', 'Next'), data.page + 1 >= pages ? 'disabled' : '')}
      </div>`
        : '')
  }
  function refresh(delay = 0, focus) {
    clearTimeout(timer)
    controller?.abort()
    const owner = root
    if (!owner?.isConnected) return
    find('#records').setAttribute('aria-busy', 'true')
    const { signal } = controller = new AbortController()
    timer = setTimeout(async () => {
      try {
        const response = await request('/api/history?' + params(), null, signal)
        const data = await response.json()
        if (!signal.aborted && owner.isConnected) {
          populate(data)
          if (focus) {
            const btn = find(`[data-history="${focus}"]:not(:disabled)`) ||
              find('.pages button:not(:disabled)')
            btn?.focus({ preventScroll: true })
          }
        }
      } catch (err) {
        if (signal.aborted || !owner.isConnected) return
        view = null
        find('#distribution').replaceChildren()
        find('#sample-count').textContent = ''
        find('#match-count').textContent = ''
        find('#interval').replaceChildren()
        find('#records').innerHTML = `<div class="empty" role="alert">${esc(err.message)}
          ${action('retry', t('重试', 'Retry'), '', 'link')}</div>`
      } finally {
        if (!signal.aborted && owner.isConnected) {
          find('#records').setAttribute('aria-busy', 'false')
          settle()
        }
      }
    }, delay)
  }
  function resetPage(delay) {
    query.page = 0
    range = null
    refresh(delay)
  }
  function mount(node) {
    root = node
    root.oninput = (e) => {
      if (e.target.id !== 'query') return
      query.q = e.target.value
      resetPage(140)
    }
    root.onchange = (e) => {
      const field = e.target.dataset.field
      if (!field) return
      query[field] = e.target.value
      if (field === 'period') {
        const days = { day: 1, week: 7, month: 30 }[query.period]
        query.since = days ? Math.floor(Date.now() / 1000 - days * 86400) : 0
      }
      if (field === 'sort') {
        query.page = 0
        refresh()
      } else resetPage()
    }
    root.onclick = (e) => {
      const key = e.target.closest('[data-history]')?.dataset.history
      if (!key) return
      if (key === 'next' || key === 'prev') {
        query.page += key === 'next' ? 1 : -1
        refresh(0, key)
        return
      }
      if (key === 'reset') {
        query = defaults()
        find('#query').value = ''
        root.querySelectorAll('[data-field]').forEach((el) => el.value = query[el.dataset.field])
        resetPage()
      } else if (key === 'clear') resetPage()
      else if (key === 'retry') refresh()
      else if (key.startsWith('bin:') && view && find('#records').getAttribute('aria-busy') === 'false') {
        const btn = e.target.closest('.bin')
        range = btn.getAttribute('aria-pressed') === 'true'
          ? null
          : binRange(view.distribution, +key.slice(4))
        query.page = 0
        refresh(0, key)
      }
    }
    const describe = (e) => {
      const label = find('#bin-label')
      if (!label) return
      const btn = e.type === 'focusout' || e.type === 'pointerout' ? null : e.target.closest('.bin')
      label.textContent = btn?.getAttribute('aria-label') || t('点选柱形筛选区间', 'Select a bar to filter')
    }
    for (const event of ['pointerover', 'focusin', 'pointerout', 'focusout']) {
      root.addEventListener(event, describe)
    }
    refresh()
  }
  return {
    markup,
    mount,
    refresh,
    csv() {
      const query = params()
      query.delete('page')
      return '/api/export.csv?' + query
    },
    get metric() {
      return query.metric
    },
  }
}
