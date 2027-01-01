import {
  bytes,
  clock,
  date,
  en,
  esc,
  median,
  mode,
  ms,
  num,
  pct,
  plain,
  source,
  stage,
  switchLanguage,
  t,
  task,
  valid,
} from './copy.js'
import { icon } from './icons.js'
import { createHistory, metricName, reading } from './history.js'
import { examples, mountComparison, mountReplay } from './replay.js'
import { draw, spark } from './charts.js'
import { longestGaps } from './timeline.js'
import { glide, material, mountGlass, systemPrefersSolid } from './glass.js'
import { compareGrid, studyBody } from './lab.js'
import {
  button,
  checks,
  dash,
  energy,
  hint,
  iconBtn,
  kv,
  labelModel,
  note,
  option,
  subTitle,
  tagged,
} from './parts.js'

const $ = (s) => document.querySelector(s)
const $$ = (s) => [...document.querySelectorAll(s)]
const sheet = $('#sheet')
const navs = ['monitor', 'lab', 'history', 'mini']
const glass = mountGlass($('#main'), '.card, .progress, .prefix-strip, .mini-card')
const ui = {
  tab: navs.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'monitor',
  model: localStorage.getItem('model') || '',
  study: '',
  kind: 'speed',
  focus: false,
  drawer: '',
  online: false,
  detail: null,
  selected: new Map(),
  text: '',
  run: null,
  batch: 20,
}
let state, noticeTimer, syncNo = 0, stream
const plotRows = new Map()
const ledger = createHistory({ request, table, settle })
const currentView = () => ui.tab === 'history' ? 'ledger' : ui.tab
const cacheScope = crypto.randomUUID()
const modelBy = (id) => state.models.find((m) => m.id === id)
const rowForModel = () => state.active ? state.active.row : state.last
const choices = (sel = ui.model) => state.models.map((m) => option(m.id, m.id, sel)).join('')
function toast(text) {
  const el = $('#notice')
  el.textContent = text
  el.classList.add('show')
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => el.classList.remove('show'), 3800)
}
async function request(path, body, signal) {
  const res = await fetch(
    path,
    body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : { signal },
  )
  if (!res.ok) {
    const error = await res.json().catch(() => null)
    throw Error(error?.error?.message || 'HTTP ' + res.status)
  }
  return res
}
function top() {
  document.body.classList.toggle('compact', ui.tab === 'mini')
  const names = [t('实时监控', 'Monitor'), t('对照实验', 'Experiments'), t('请求记录', 'Requests')]
  $('#top').innerHTML =
    `<a class="brand" href="#monitor"><img src="/mark.svg" alt="" width="33" height="33"><span>MLX <b>HUD</b></span></a>
    <nav aria-label="${t('主导航', 'Navigation')}">${
      navs.slice(0, 3).map((id, i) =>
        `<a href="#${id}" ${ui.tab === id ? 'aria-current="page"' : ''}>${icon(['live', 'lab', 'history'][i])}${
          names[i]
        }</a>`
      ).join('')
    }</nav>
    <div class="tools">
      <span id="connection" class="connection ${ui.online ? '' : 'offline'}"><i></i>${
      ui.online ? t('本机在线', 'Local') : t('重连中', 'Reconnecting')
    }</span>
      <span class="divider"></span>
      ${
      button(
        'api',
        icon('code', 18) + '<span>' + t('本地 API', 'Local API') + '</span>',
        'ghost api-btn',
        hint(t('接入本地 API', 'Connect to local API')),
      )
    }
      ${button('lang', en ? '中' : 'EN', 'ghost lang', hint(t('EN · Switch to English', '中 · 切换到中文')))}
      ${iconBtn('mini', 'window', t('迷你窗口', 'Compact mode'), 'ghost')}
      ${iconBtn('settings', 'tune', t('设置与模型', 'Settings and models'), 'ghost')}
    </div>`
  glide($('#top nav'), 'nav')
}
// Call after replacing markup: place the lenses, and redraw the glass if a panel moved.
function settle() {
  document.body.classList.toggle('measuring', Boolean(state.active))
  glide($('#top nav'), 'nav')
  $$('.seg').forEach((el) => glide(el, el.dataset.key || (el.closest('dialog') ? 'wide' : 'trace')))
  glass.refresh()
}
function titleActions(isLab = false) {
  const a = state.active
  const quick = isLab && !a
    ? button(
      'prefix-test',
      icon('stack', 15) + t('前缀复用实验', 'Test reuse'),
      'secondary quick-reuse',
      ui.online ? '' : 'disabled',
    )
    : ''
  return `<div class="actions">${quick}${
    button('export', icon('download') + t('导出', 'Export') + icon('down', 13), 'secondary export')
  }
    ${
    a ? button('stop', icon('stop', 14) + t('停止', 'Stop'), 'danger', a.stopping ? 'disabled' : '') : button(
      isLab ? 'new-lab' : 'new-run',
      icon(isLab ? 'plus' : 'play', 16) +
        (isLab ? t('新建实验', 'New experiment') : t('运行推理', 'Run inference')),
      'primary',
      !ui.online ? 'disabled' : '',
    )
  }</div>`
}
function modelTitle() {
  const a = state.active, row = rowForModel(), id = a?.model || row?.model || ui.model, m = modelBy(id)
  const meta = a
    ? stage(a) +
      (a.pairs && a.row
        ? ' · ' + (a.row.warmup ? t('预热', 'Warmup') : a.row.pair + '/' + a.pairs) + ' ' + a.row.side
        : '')
    : row
    ? t('上次运行 ', 'Last ') + date(row.created) + ' ' + clock(row.created) + ' · ' + mode(row)
    : t('等待首条请求', 'No requests yet')
  return `<div class="heading">
    <div class="identity"><span class="cube">${icon('cube', 26)}</span>
      <div class="title-col"><div class="model-name"><h1>${labelModel(id)}</h1>
        ${m?.bits ? tagged(m.bits + '-bit') : ''}
        ${button('model-info', icon('info', 16), 'iconlink', hint(t('模型信息', 'Model details')))}</div>
        <div class="subtitle"><span>MLX-LM ${
    esc(state.device.lm || '')
  }</span><i></i><span class="metal">Metal</span><i></i><span>${meta}</span></div>
      </div></div>${titleActions()}</div>`
}
function progress() {
  const a = state.active
  if (!a) return ''
  const row = a.row
  const frac = row?.stamps?.length
    ? row.stamps.length / row.limit
    : (a.processed || 0) / (row?.input_tokens || 1)
  return `<div class="progress"><div class="flex"><b>${stage(a)}</b>
    <span>${row ? task(row.task) + ' · ' + mode(row) : esc(a.model)}</span>
    <span class="push mono">${
    row?.stamps?.length
      ? row.stamps.length + ' / ' + row.limit + ' tokens'
      : a.processed
      ? a.processed + ' / ' + row.input_tokens
      : ''
  }</span>
    ${
    ui.run && !ui.run.bench && ui.run.status === 'running'
      ? button('output', t('查看输出', 'Show output') + icon('right', 13), 'link')
      : ''
  }</div>
    <div class="track"><i style="width:${Math.min(100, frac * 100)}%"></i></div></div>`
}
function readings(r) {
  return [
    [
      'speed',
      'mint',
      'decode_tps',
      t('解码速度', 'Decode rate'),
      num(r.decode_tps),
      'tok/s',
      t('预填速度', 'Prefill'),
      r.prefill_tps == null ? dash : num(r.prefill_tps) + ' tok/s',
    ],
    [
      'time',
      'sky',
      'ttft_ms',
      t('首 Token 延迟', 'First token'),
      num(r.ttft_ms, 0),
      'ms',
      t('间隔 P95', 'P95 gap'),
      ms(r.gap_p95_ms),
    ],
    [
      'stack',
      'violet',
      'peak_bytes',
      t('MLX 峰值内存', 'MLX peak memory'),
      num(r.peak_bytes / 2 ** 30, 2),
      'GiB',
      t('KV 缓存', 'KV cache'),
      bytes(r.kv_bytes),
    ],
    [
      'pulse',
      'amber',
      'tokens',
      t('生成 Token', 'Generated tokens'),
      num(r.tokens, 0),
      'tokens',
      t('输入', 'Input'),
      num(r.input_tokens, 0) + ' tokens',
    ],
  ]
}
function kpis(row) {
  const r = row || {}
  const prev = state.runs.filter((v) => v.model === r.model && valid(v)).slice(0, 16).reverse()
  return readings(r).map(([ico, color, key, title, value, unit, subtitle, info]) => {
    const values = prev.map((v) => v[key]).filter(Number.isFinite)
    const label = t(
      '同一模型最近 ' + values.length + ' 个有效读数，按时间排列',
      'Last ' + values.length + ' available readings for this model',
    )
    return `<article class="card measure ${color}">
      <div class="cap">${icon(ico, 17)}<span>${title}</span></div>
      <div class="reading"><strong>${value}</strong> <span>${unit}</span></div>
      ${spark(values, color, label)}
      <div class="sub">${subtitle} <b>${info}</b></div></article>`
  }).join('')
}
function putText(node, value) {
  if (node && node.textContent !== String(value)) node.textContent = value
}
function updateReadings(row) {
  const nodes = $$('#kpis .measure')
  readings(row).forEach((fields, i) => {
    putText(nodes[i]?.querySelector('.reading strong'), fields[4])
    putText(nodes[i]?.querySelector('.sub b'), fields[7])
  })
}
function traceValue(r, k) {
  if (k === 'memory') return bytes(r.active_bytes)
  if (k === 'gap') return 'P95 ' + ms(r.gap_p95_ms)
  return t('平均 ', 'Avg ') + num(r.decode_tps) + ' tok/s'
}
function traceParts(r) {
  const first = r.ttft_ms
  const duration = r.duration_ms
  const pct = duration > 0 ? Math.min(100, (first || 0) * 100 / duration) : 0
  return {
    times: [ms(first), ms(first == null || duration == null ? null : duration - first), ms(duration)],
    widths: [pct + '%', (duration ? 100 - pct : 0) + '%'],
  }
}
function updateTrace(r, area = $('#plot-card')) {
  if (!area) return
  const { times, widths } = traceParts(r)
  const host = area.querySelector('.graph')
  plotRows.set(host.id, r)
  draw(host, r, ui.kind, ui.focus)
  putText(area.querySelector('.legend b'), traceValue(r, ui.kind))
  putText(area.querySelector('.legend .push b'), (r.accepted ?? dash) + ' / ' + (r.proposed ?? dash))
  area.querySelectorAll('.times b').forEach((node, i) => putText(node, times[i]))
  area.querySelectorAll('.splitbar>*').forEach((node, i) => {
    node.style.width = widths[i]
  })
}

function trace(row, id = 'trace') {
  const r = row || {}, k = ui.kind
  const desc = k === 'memory'
    ? t('活跃内存', 'Active memory')
    : k === 'gap'
    ? t('Token 间隔', 'Inter-token gap')
    : t('解码速度', 'Decode rate')
  const val = traceValue(r, k)
  const color = k === 'speed' ? 'mint' : k === 'gap' ? 'sky' : 'violet'
  const selection = ['speed', 'gap', 'memory'].map((v, i) =>
    button(
      'chart:' + v,
      [t('速度', 'Speed'), t('间隔', 'Gaps'), t('内存', 'Memory')][i],
      '',
      `aria-pressed="${k === v}"`,
    )
  ).join('')
  const { times, widths } = traceParts(r)
  const heading = subTitle('live', t('推理轨迹', 'Inference trace'))
  const focusButton = button(
    'focus-time',
    icon('search', 14) + t('只看解码', 'Decode only'),
    'focus-time',
    `aria-pressed="${ui.focus}" title="${
      t(
        '横轴从首个 Token 开始，下方时间条保留完整时长',
        'Start at the first token. The timeline still shows the entire run.',
      )
    } "`,
  )
  plotRows.set(id, r)
  return `<div class="row-head"><div class="flex">${heading}${
    id === 'trace' ? button('guide', icon('info', 15), 'iconlink', hint(t('指标说明', 'Metric guide'))) : ''
  }</div>
    <div class="flex right"><div class="seg">${selection}</div>
    ${id === 'trace' ? iconBtn('expand', 'expand', t('展开图表', 'Expand chart'), 'ghost') : ''}</div></div>
    <div class="legend"><span class="key ${color}"></span>${desc} <b>${val}</b>
    ${
    r.draft
      ? `<span class="push">${t('采纳', 'Draft')} <b>${r.accepted ?? dash} / ${r.proposed ?? dash}</b></span>`
      : ''
  }${focusButton}</div>
    <div class="graph" id="${id}" tabindex="0" role="group" aria-label="${
    t('用左右键查看轨迹', 'Use arrow keys to inspect the trace')
  }"></div>
    <div class="timeline">
      <div class="splitbar"><span style="width:${widths[0]}"></span><i style="width:${widths[1]}"></i></div>
      <div class="times"><span><i class="dot sky"></i>${t('首 Token', 'TTFT')} <b>${times[0]}</b></span>
      <span><i class="dot mint"></i>${t('解码', 'Decode')} <b>${times[1]}</b></span>
      <span class="push">${t('总耗时', 'Total')} <b>${times[2]}</b></span></div>
    </div>`
}
function renderCharts() {
  $$('.graph').forEach((g) => draw(g, plotRows.get(g.id) || {}, ui.kind, ui.focus))
  settle()
}
function resources() {
  const host = state.host || {}, d = state.device
  const gauge = (id, label, color, p, value, detail = '') =>
    `<div class="resource">
    <div class="bar-info">${
      icon(id, 16)
    }<span>${label}</span><span class="push mono dim">${detail}</span><b>${value}</b></div>
    <div class="track ${color}"><i style="width:${
      Number.isFinite(p) ? Math.max(0, Math.min(100, p)) : 0
    }%"></i></div></div>`
  const pc = (v) => v == null ? dash : num(v, 0) + '%'
  return `<div class="row-head">${subTitle('chip', t('系统资源', 'System resources'))}
    <span class="chip-name">${esc(d.chip)} · ${num(d.memory / 2 ** 30, 0)} GB</span></div>
    <div class="gauges">
    ${
    gauge('pulse', t('CPU 占用', 'CPU usage'), 'sky', host.cpu, pc(host.cpu), d.cores + ' ' + t('核', 'cores'))
  }
    ${gauge('gpu', t('GPU 占用', 'GPU usage'), 'mint', host.gpu, pc(host.gpu), 'Metal')}
    ${
    gauge(
      'ram',
      t('统一内存', 'Unified memory'),
      'violet',
      host.ram / d.memory * 100,
      pc(host.ram / d.memory * 100),
      bytes(host.ram),
    )
  }
    </div>
    <div class="power">
      <div>${icon('energy', 15)}${t('GPU 功耗', 'GPU power')}<b>${
    host.gpu_w != null ? num(host.gpu_w, 2) + ' W' : dash
  }</b></div>
      <div>${icon('swap', 15)}${t('交换空间', 'Swap used')}<b>${bytes(host.swap)}</b></div>
    </div>`
}
function updateResources() {
  const host = state.host || {}, total = state.device.memory
  const fields = [host.cpu, host.gpu, host.ram / total * 100]
  $$('#resources .resource').forEach((node, i) => {
    const v = fields[i]
    putText(node.querySelector('b'), Number.isFinite(v) ? num(v, 0) + '%' : dash)
    if (i === 2) putText(node.querySelector('.dim'), bytes(host.ram))
    node.querySelector('.track i').style.width = (Number.isFinite(v) ? Math.max(0, Math.min(100, v)) : 0) + '%'
  })
  const [watts, swap] = $$('#resources .power b')
  putText(watts, host.gpu_w != null ? num(host.gpu_w, 2) + ' W' : dash)
  putText(swap, bytes(host.swap))
}
function statusPill(r) {
  if (r.status === 'cancelled') return tagged(t('已取消', 'Cancelled'), 'muted')
  if (r.check === false) return tagged(t('校验失败', 'Mismatch'), 'rose')
  if (r.finish === 'length') return tagged(t('到达上限', 'Limit'), 'amber')
  return tagged('<i class="dot"></i>' + t('已完成', 'Done'), 'mint')
}
function table(rows, metric) {
  const select = !!metric
  const rate = metric === 'gap_max_ms' || metric === 'peak_bytes' ? metric : 'decode_tps'
  if (!rows.length) return `<div class="empty">${t('暂无匹配的请求', 'No matching requests')}</div>`
  const labels = [
    t('时间', 'Time'),
    t('模型', 'Model'),
    t('来源', 'Source'),
    t('模式', 'Mode'),
    t('输入 / 输出', 'In / Out'),
    select ? `<span class="rate">${metricName(rate)}</span><span class="mobile-metric">${metricName(metric)}</span>` : t('解码速度', 'Decode'),
    'TTFT',
    t('耗时', 'Duration'),
    t('状态', 'Status'),
    '',
  ]
  return `<div class="table-box"><table><thead><tr>${select ? '<th></th>' : ''}${
    labels.map((v) => '<th>' + v + '</th>').join('')
  }</tr></thead>
    <tbody>${
    rows.map((r) =>
      `<tr data-row="${esc(r.id)}">
      ${
        select
          ? `<td><input type="checkbox" class="pick" value="${r.id}" data-caption="${esc(plain(r.model))} · ${clock(r.created)}" ${
            ui.selected.has(r.id) ? 'checked' : ''
          } aria-label="${t('对比', 'Compare')} ${r.id}"></td>`
          : ''
      }
      <td class="mono dim" title="${date(r.created)}">${select ? `<small>${date(r.created)}</small> ` : ''}${clock(r.created)}</td>
      <td><button class="model-cell" data-do="detail:${r.id}">${esc(r.model)}</button></td>
      <td>${source(r)}</td><td>${mode(r)}</td>
      <td class="mono">${r.input_tokens}<span class="dim"> / </span>${r.tokens}</td>
      <td class="mono ${!metric || rate === metric ? 'mint' : ''}"><span class="rate">${reading(rate, r[rate])}</span>${
        select ? `<span class="mobile-metric">${reading(metric, r[metric])}</span>` : ''
      }</td>
      <td class="mono ${metric === 'ttft_ms' ? 'mint' : ''}">${ms(r.ttft_ms)}</td>
      <td class="mono ${metric === 'duration_ms' ? 'mint' : ''}">${ms(r.duration_ms)}</td>
      <td>${statusPill(r)}</td><td>${
        select ? iconBtn('inspect:' + r.id, 'chart', t('查看轨迹', 'Inspect trace') + ' ' + r.id, 'ghost') : icon('right', 14)
      }</td>
    </tr>`
    ).join('')
  }</tbody></table></div>`
}

function prefixStrip(r) {
  if (r?.mode !== 'reuse' || r.computed_tokens == null) return ''
  const ratio = r.reused_tokens / r.input_tokens
  const label = ratio ? t('前缀复用', 'Prefix hit') : t('全量预填', 'Fresh input')
  const reason = ({
    short: t('输入太短', 'Short input'),
    budget: t('超过 256 MiB，不保留', 'Over 256 MiB, not retained'),
    unsupported: t('当前模型不支持', 'Unsupported cache'),
    offset: t('未保留', 'Not retained'),
  })[r.prefix_status]
  return `<div class="prefix-strip">${icon('stack', 16)}<b>${label} ${pct(ratio)}</b>
    <span>${num(r.reused_tokens, 0)} ${t('复用', 'reused')} · ${num(r.computed_tokens, 0)} ${
    t('新增', 'new')
  } tokens</span>
    <div class="track mint"><i style="width:${ratio * 100}%"></i></div>
    ${reason ? tagged(reason, 'amber') : ''}
    ${
    !state.active && ui.run?.edit && ui.run.row?.id === r.id
      ? button('edit-run', t('编辑重跑', 'Edit & rerun') + icon('arrow', 14), 'link')
      : ''
  }</div>`
}
function monitor() {
  const r = rowForModel()
  if (!r && !state.active) {
    const ready = state.models.length > 0
    return `<div class="heading first-heading">
      <div class="title-col"><h1>${t('开始一次本地测量', 'Profile a local request')}</h1>
      <div class="subtitle">${
      ready
        ? t('选择已发现的模型，或先查看下方实测记录。', 'Use a detected model or inspect a recorded run below.')
        : t(
          '添加本地 MLX 模型即可开始。下方回放无需下载权重。',
          'Add an MLX model to start. The replay below needs no weights.',
        )
    }</div></div>
      <div class="actions">${button('sample', icon('history') + t('完整回放', 'Open replay'), 'secondary')}
      ${
      button(
        ready ? 'new-run' : 'settings',
        icon(ready ? 'play' : 'folder') +
          (ready ? t('运行推理', 'Run inference') : t('模型设置', 'Model settings')),
        'primary',
      )
    }</div></div>
      <div class="panels first-panels"><div id="first-replay"><div class="loading">${
      t('正在读取内置记录…', 'Reading bundled traces…')
    }</div></div>
       <section class="card system" id="resources">${resources()}</section></div>
      <div class="first-links">
        ${button('settings', icon('cube') + t('选择模型', 'Choose model'), 'link')}
        ${button('api', icon('code') + t('接入本地 API', 'Connect a client'), 'link')}
        ${button('guide', icon('book') + t('指标说明', 'Metric guide'), 'link')}
      </div>`
  }
  return `<div id="model-title">${modelTitle()}</div><div id="progress">${progress()}</div>
    ${
    ui.run && !ui.run.bench && !state.active
      ? '<div class="last-output">' +
        button('output', icon('flash', 14) + t('查看刚才的回答', 'Show last answer'), 'link') + '</div>'
      : ''
  }
    <div id="prefix-info">${prefixStrip(r)}</div>
    <section id="kpis" class="kpis" aria-label="${t('请求指标', 'Request metrics')}">${kpis(r)}</section>
    <div class="panels"><section id="plot-card" class="card plot-card">${trace(r)}</section>
      <section class="card system" id="resources">${resources()}</section></div>
    <section class="card recent"><div class="row-head">${subTitle('history', t('最近请求', 'Recent requests'))}
      <div class="flex">${button('sample', icon('history', 14) + t('回放', 'Replay'), 'link')}
      ${button('all', t('查看全部', 'View all') + icon('arrow', 15), 'link')}</div></div>
      <div id="recent-table">${table(state.runs.slice(0, 5))}</div></section>`
}
function render(reload = false) {
  preview?.destroy()
  preview = null
  const lang = en ? 'en' : 'zh-CN'
  const keepHistory = ui.tab === 'history' && $('#ledger') && document.documentElement.lang === lang
  document.documentElement.lang = lang
  top()
  if (keepHistory) {
    $('#history-head').innerHTML = historyHead()
    if (reload) ledger.refresh()
  } else {
    $('#main').innerHTML = ui.tab === 'mini'
      ? mini()
      : ui.tab === 'monitor'
      ? monitor()
      : ui.tab === 'lab'
      ? lab()
      : `<div id="history-head">${historyHead()}</div>${ledger.markup(compareButton(), selectedRows())}`
    if (ui.tab === 'history') ledger.mount($('#ledger'))
  }
  const text = state.resident
    ? t('驻留', 'Loaded') + ' · ' + esc(state.resident.model)
    : t('模型未驻留', 'Weights unloaded')
  $('#footer').innerHTML = `<span>MLX HUD v${esc(state.version)} · MLX ${
    esc(state.device.mlx || dash)
  }</span><a class="button link project-star" href="https://github.com/FelixJiashengFu/apple-mlx-hud" target="_blank" rel="noopener noreferrer"><span class="amber" aria-hidden="true">★</span>${t('在 GitHub 上点星', 'Star on GitHub')}</a><span>${text} ${
    state.resident && !state.active ? button('release', t('释放内存', 'Unload'), 'link') : ''
  }</span>`
  renderCharts()
  startPreview()
}
// The request body and SSE stream may both announce the same completion.
let queuedSync
function sync() {
  if (!queuedSync) {
    queuedSync = new Promise((resolve) => setTimeout(resolve, 12)).then(() => {
      queuedSync = null
      return refreshState()
    })
  }
  return queuedSync
}
async function refreshState() {
  const n = ++syncNo
  const data = await (await request('/api/state?view=' + currentView())).json()
  if (n === syncNo) adopt(data)
}
function adopt(data) {
  const previous = state?.studies.find((s) => s.id === ui.study && s.status === 'done' && s.pairs)
  if (previous) data.studies = data.studies.map((s) => s.id === previous.id ? previous : s)
  state = data
  if (!modelBy(ui.model)) ui.model = state.default
  if (ui.tab === 'lab' && !state.studies.some((s) => s.id === ui.study)) ui.study = state.studies[0]?.id
  render(true)
  if (sheet.open && ui.drawer === 'settings') settings()
}
let pendingPaint = 0
function tick(phaseChanged = false) {
  if (ui.tab === 'mini') return miniTick()
  const a = state.active
  if (!a) return
  const r = a.row
  if (phaseChanged) {
    updateWide(r)
    if ($('#progress')) $('#progress').innerHTML = progress()
    if (ui.tab === 'monitor') {
      $('#model-title').innerHTML = modelTitle()
      $('#kpis').innerHTML = kpis(r)
      $('#prefix-info').innerHTML = prefixStrip(r)
      $('#plot-card').innerHTML = trace(r)
      renderCharts()
    } else settle()
    return
  }
  if (!r || pendingPaint || document.hidden) return
  pendingPaint = requestAnimationFrame(() => {
    pendingPaint = 0
    if (state.active?.row !== r) return
    if (ui.tab === 'monitor') {
      updateTrace(r)
      updateReadings(r)
    }
    updateWide(r)
    putText($('#progress .mono'), r.stamps.length + ' / ' + r.limit + ' tokens')
    const bar = $('#progress .track i')
    if (bar) bar.style.width = Math.min(100, 100 * r.stamps.length / r.limit) + '%'
  })
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && state) {
    if (ui.tab === 'mini') miniTick()
    else if (ui.tab === 'monitor') updateResources()
    if (state.active) tick(true)
  }
})
function connect() {
  stream = new EventSource('/api/events?view=' + currentView())
  stream.onmessage = async (ev) => {
    const data = JSON.parse(ev.data)
    if (data.event === 'ready') {
      ui.online = true
      if (data.view === currentView()) {
        syncNo++
        return adopt(data.state)
      }
      return sync().catch((err) => toast(err.message))
    }
    if (!state) return
    if (data.event === 'host') {
      state.host = data.point
      if (!document.hidden && $('#resources')) updateResources()
      if (!document.hidden && ui.tab === 'mini') miniTick()
    } else if (data.event === 'refresh') {
      await sync()
    } else if (data.event === 'phase') {
      const next = data.active
      if (next.phase === 'prefill' && state.active?.phase === 'prefill' &&
        next.key === state.active.key && next.row && next.row.id === state.active.row?.id &&
        next.stopping === state.active.stopping) {
        state.active.processed = next.processed
        if (document.hidden || ui.tab === 'mini') return
        putText($('#progress .mono'), next.processed + ' / ' + next.row.input_tokens)
        const bar = $('#progress .track i')
        if (bar) bar.style.width = Math.min(100, next.processed * 100 / next.row.input_tokens) + '%'
        return
      }
      const first = !state.active
      state.active = data.active
      if (first || ui.tab === 'lab' || ui.tab === 'mini') render()
      else tick(true)
    } else if (data.event === 'sample' && state.active?.key === data.key && state.active.row) {
      const r = state.active.row
      if (data.sample[0] <= r.stamps.length) return
      if (r.stamps.length + data.stamps.length !== data.sample[0]) return sync()
      r.stamps.push(...data.stamps)
      r.samples.push(data.sample)
      Object.assign(r, data.values)
      const changed = state.active.phase !== 'generating'
      state.active.phase = 'generating'
      tick(changed)
    } else if (data.event === 'study') {
      ui.study = data.study.id
      state.studies = [data.study, ...state.studies.filter((s) => s.id !== ui.study)]
      if (ui.tab === 'lab') render()
    } else if (data.event === 'result') {
      state.last = data.row
      if (state.active?.row?.id === data.row.id) state.active.row = data.row
      updateWide(data.row)
      state.runs = [data.row, ...state.runs.filter((r) => r.id !== data.row.id)].slice(0, 32)
      if ($('#recent-table')) $('#recent-table').innerHTML = table(state.runs.slice(0, 5))
    }
  }
  stream.onerror = () => {
    ui.online = false
    if (state) top()
  }
}
globalThis.addEventListener('hashchange', () => {
  if (sheet.open) sheet.close()
  ui.tab = navs.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'monitor'
  globalThis.webkit?.messageHandlers?.compact?.postMessage(ui.tab === 'mini')
  if (state) {
    syncNo++
    render()
    if (ui.tab !== 'history') sync().catch((err) => toast(err.message))
  }
  globalThis.scrollTo(0, 0)
})
globalThis.addEventListener('resize', () => requestAnimationFrame(renderCharts))
globalThis.addEventListener('pageshow', () => {
  if (!stream) connect()
})
globalThis.addEventListener('pagehide', () => {
  stream?.close()
  stream = null
})

const activeStudy = () => state.studies.find((s) => s.id === ui.study) || state.studies[0]
const studyLabel = (s) =>
  `${date(s.created)} ${clock(s.created)} · ${plain(s.config.model)} · ${task(s.config.task)} · ${
    mode(s.config)
  }`
let loadingStudy
async function hydrateStudy(id) {
  if (loadingStudy === id) return
  loadingStudy = id
  try {
    const detail = await (await request('/api/studies/' + id)).json()
    const current = state.studies.find((o) => o.id === id)
    if (current && !current.pairs) Object.assign(current, detail)
    if (ui.tab === 'lab' && ui.study === id) render()
  } catch (err) {
    toast(err.message)
  } finally {
    if (loadingStudy === id) loadingStudy = null
  }
}
function lab() {
  const s = activeStudy()
  const head = `<div class="heading"><div class="title-col"><h1>${t('对照实验', 'Experiments')}</h1>
    <div class="subtitle">${
    t('同一输入，交替测试 A / B。预热不计入配对结果。', 'Same input, alternating order. Warmups excluded.')
  }</div></div>
    ${titleActions(true)}</div><div id="progress">${progress()}</div>`
  if (!s) {
    return head +
      `<section class="card block empty">${icon('lab', 36)}<h2>${
        t('开始第一组对照', 'Start your first comparison')
      }</h2>
    <p>${
        t(
          '比较前缀复用、投机解码、KV 量化与预填分块对速度、内存和输出的影响。',
          'Test prefix reuse, speculative decoding, KV precision or prefill chunk size.',
        )
      }</p>
    ${button('new-lab', t('配置实验', 'Configure experiment'), 'primary')} ${
        button('sample', t('查看实测示例', 'View sample'), 'secondary')
      }</section>`
  }
  if (!s.pairs) {
    hydrateStudy(s.id)
    return head + '<div class="loading" role="status">' + t('读取实验中…', 'Loading experiment…') + '</div>'
  }
  const picker = `<div class="study-bar">
    <select id="studies" aria-label="${t('选择实验', 'Select experiment')}">${
    state.studies.map((o) => option(o.id, studyLabel(o), s.id)).join('')
  }</select>
    <span class="dim">${s.pairs.length} / ${s.requested} ${t('对', 'pairs')} · ${
    s.status === 'running' && state.active
      ? t('实验中', 'Running')
      : s.status === 'done'
      ? t('已完成', 'Complete')
      : t('已中断', 'Interrupted')
  }</span>
    ${
    button('lab-repeat', icon('refresh', 15) + t('复测', 'Retest'), 'link push', state.active ? 'disabled' : '')
  }</div>`
  return head + picker + studyBody(s, ui.batch, !!state.active)
}
function historyHead() {
  return `<div class="heading"><div class="title-col"><h1>${t('请求记录', 'Requests')}</h1>
    <div class="subtitle">${t(
      '检索全部本机记录。分布只统计已完成请求的有效读数。',
      'Search all local requests. Distributions use available readings from completed runs.',
    )}</div></div>
    ${titleActions()}</div><div id="progress">${progress()}</div>`
}
function compareButton() {
  return button(
    'compare',
    icon('compare') + t('对比', 'Compare') + ' ' + ui.selected.size + '/2',
    'secondary',
    ui.selected.size === 2 ? '' : 'disabled',
  ) +
    (ui.selected.size ? iconBtn('unpick', 'x', t('取消选择', 'Clear selection'), 'ghost') : '')
}
function selectedRows() {
  return [...ui.selected].map(([id, caption], i) => button(
    'deselect:' + id, `<b>${i ? 'B' : 'A'}</b> <span>${esc(caption)}</span>${icon('x', 13)}`,
    'selection-chip', `title="${t('移除', 'Remove')} #${id}"`,
  )).join('')
}
function updateSelection() {
  $('#compare-actions').innerHTML = compareButton()
  $('#picked').innerHTML = selectedRows()
  $$('.pick').forEach((node) => node.checked = ui.selected.has(node.value))
  settle()
}
function openSheet(key, title, content, wide = false) {
  const readout = key === 'output'
  if (sheet.open && (ui.drawer === 'output') !== readout) sheet.close()
  viewer?.destroy()
  viewer = null
  ui.drawer = key
  sheet.className = wide ? 'wide' : readout ? 'readout' : ''
  sheet.innerHTML = `<div class="sheet-head"><h2 id="sheet-title">${title}</h2>${
    iconBtn('close', 'x', t('关闭', 'Close'), 'ghost')
  }</div>
    <div class="sheet-body">${content}</div><div class="dialog-alert" role="alert" hidden></div>`
  sheet.setAttribute('aria-labelledby', 'sheet-title')
  if (!sheet.open) readout ? sheet.show() : sheet.showModal()
  sheet.scrollTop = 0
  if (!readout) sheet.querySelector('button')?.focus({ preventScroll: true })
  renderCharts()
}
function report(msg) {
  if (!sheet.open) return toast(msg)
  $('.dialog-alert').textContent = msg
  $('.dialog-alert').hidden = false
}
function runForm(bench, custom = {}) {
  if (!state.models.length) return settings()
  // The worker imports MLX while the form is open. No weights are read until a job is submitted.
  if (!state.active) request('/api/warm', {}).catch(() => {})
  const cfg = {
    model: ui.model,
    mode: bench ? (state.models.length >= 2 ? 'draft' : 'kv') : 'native',
    task: bench ? 'correction' : 'explain',
    limit: 128,
    draft_n: 3,
    kv_bits: 4,
    chunk: 128,
    temperature: 0,
    pairs: 3,
    ...custom,
  }
  if (!modelBy(cfg.model)) cfg.model = ui.model
  const taskOptions = ['explain', 'correction', 'json', 'lookup', 'custom'].map((k) =>
    option(k, task(k), cfg.task)
  ).join('')
  const modes = bench ? ['reuse', 'draft', 'kv', 'prefill'] : ['native', 'reuse', 'draft', 'kv']
  const modeOptions = modes.map((k) =>
    option(
      k,
      ({
        native: t('标准推理', 'Standard'),
        draft: t('投机解码', 'Speculative decoding'),
        kv: t('KV 缓存量化', 'KV quantization'),
        prefill: t('预填分块', 'Prefill chunking'),
        reuse: t('前缀复用', 'Prefix reuse'),
      })[k],
      cfg.mode,
    )
  ).join('')
  const label = (name, control, cl = '') => `<label class="field ${cl}"><span>${name}</span>${control}</label>`
  const sel = (key, opts) => `<select name="${key}">${opts}</select>`
  const input = (name, value, min, max, step = 1) =>
    `<input type="number" name="${name}" min="${min}" max="${max}" step="${step}" value="${value}" required>`
  const opts = (arr, cur) => arr.map((x) => option(x, x, cur)).join('')
  openSheet(
    bench ? 'bench' : 'run',
    icon(bench ? 'lab' : 'play', 19) +
      (bench ? t('新建对照实验', 'New comparison') : t('运行推理', 'Run inference')),
    `
    <form id="runner">
      ${label(t('主模型', 'Target model'), sel('model', choices(cfg.model)))}
      ${label(bench ? t('实验变量', 'Variable') : t('推理模式', 'Mode'), sel('mode', modeOptions))}
      <div class="fields" id="draft-fields">
        ${label(t('草稿模型', 'Draft model'), sel('draft', ''))}
        ${label(t('每轮候选数', 'Draft length'), input('draft_n', cfg.draft_n || 3, 1, 8))}
      </div>
      <div id="kv-fields">${
      label(
        t('KV 精度', 'KV precision'),
        sel('kv_bits', [4, 8].map((n) => option(n, n + '-bit', cfg.kv_bits || 4)).join('')),
      )
    }</div>
      <div id="chunk-fields">${
      label(
        t('B 组分块大小 · A 固定 512', 'B chunk size · A uses 512'),
        sel('chunk', opts([128, 256, 1024, 2048], cfg.chunk)),
      )
    }</div>
      ${label(t('任务', 'Task'), sel('task', taskOptions))}
      ${
      label(
        t('提示词', 'Prompt'),
        `<textarea name="prompt" rows="5" maxlength="65536" required placeholder="${
          t('输入要发给本机模型的内容', 'Enter a prompt for the local model')
        }">${esc(state.tasks[cfg.task])}</textarea>`,
      )
    }
      <div id="expected-field">${
      label(
        t('参考答案 · 可选，逐字核对', 'Reference · optional exact match'),
        '<textarea name="expected" rows="2" maxlength="16384"></textarea>',
      )
    }</div>
      <div class="fields equal">
        ${label(t('输出上限 · tokens', 'Max tokens'), input('max_tokens', cfg.limit, 1, 4096))}
        ${
      bench
        ? label(t('配对轮数', 'Pairs'), input('pairs', cfg.pairs || 3, 1, 10))
        : label(t('温度', 'Temperature'), input('temperature', cfg.temperature, 0, 2, .01))
    }
      </div>
      <div id="run-note"></div>
      ${
      note(
        t(
          '本机运行。历史记录不保存提示词和回答正文。',
          'Local processing. Prompts and answers stay out of history.',
        ),
      )
    }
      <div class="form-actions">${button('close', t('取消', 'Cancel'), 'secondary')}
        <button type="submit" class="primary" id="submit-run">${icon('play', 16)}${
      bench ? t('开始实验', 'Start experiment') : t('开始推理', 'Generate')
    }</button></div>
    </form>`,
  )
  const form = $('#runner'), f = form.elements
  function adapt(pick) {
    const model = modelBy(f.model.value)
    const drafts = state.models.filter((m) =>
      m.id !== model.id && (!m.vocab || !model.vocab || m.vocab === model.vocab)
    )
      .sort((a, b) => a.size - b.size)
    f.draft.innerHTML = drafts.map((m) => option(m.id, m.id, pick || f.draft.value)).join('')
    const type = f.mode.value, missing = type === 'draft' && !drafts.length
    $('#draft-fields').hidden = type !== 'draft'
    $('#kv-fields').hidden = type !== 'kv'
    $('#chunk-fields').hidden = type !== 'prefill'
    $('#expected-field').hidden = f.task.value !== 'custom'
    for (const el of form.querySelectorAll('input,select,textarea')) el.disabled = !!el.closest('[hidden]')
    $('#submit-run').disabled = missing || Boolean(state.active)
    const count = 2 * (1 + Number(f.pairs?.value || 0))
    if (type === 'reuse') {
      $('#run-note').innerHTML = note(
        bench
          ? t(
            `A 重新预填，B 复用相同输入的前缀。共 ${count} 次，含 2 次预热。实验结束后清除前缀。`,
            `A starts fresh. B reuses a matching prefix. ${count} runs include both warmups. The cache clears at the end.`,
          )
          : t(
            '适合反复询问同一份材料。只在内存中保留当前会话的一份前缀，最多 256 MiB。改用其他模式或释放模型会清空。',
            'For follow-up questions on the same text. Retains one in-memory prefix up to 256 MiB. Switching modes or unloading clears it.',
          ),
        'reuse-note',
      )
      return
    }
    $('#run-note').innerHTML = missing
      ? note(
        t(
          '还需要一个词表兼容的本地草稿模型。',
          'Another local model with a compatible vocabulary is required.',
        ),
        'amber',
      )
      : bench
      ? note(
        t(
          `A 为标准设置，B 为所选设置。共运行 ${count} 次，含 2 次预热。温度 0，种子 42，每次从空 KV 开始。`,
          `A is standard. B uses your change. ${count} runs include two warmups. Temperature 0, seed 42, fresh KV each run.`,
        ),
      )
      : ''
  }
  if (cfg.task === 'custom' && cfg.prompt) f.prompt.value = cfg.prompt
  adapt(cfg.draft)
  form.onkeydown = (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter' && !e.isComposing && !$('#submit-run').disabled) {
      e.preventDefault()
      form.requestSubmit()
    }
  }
  let taskChosen = false
  form.onchange = (e) => {
    if (
      !taskChosen && e.target === f.mode && f.mode.value === 'reuse' &&
      ['correction', 'explain'].includes(f.task.value) && !custom.task
    ) {
      f.task.value = 'lookup'
      f.prompt.value = state.tasks.lookup
    }
    if (e.target === f.task) {
      taskChosen = true
      f.prompt.value = state.tasks[f.task.value] || ''
      f.expected.value = ''
    }
    if ([f.task, f.model, f.mode, f.pairs].includes(e.target)) adapt()
  }
  f.prompt.oninput = () => {
    if (f.task.value !== 'custom') {
      f.task.value = 'custom'
      adapt()
    }
  }
  form.onsubmit = (e) => {
    e.preventDefault()
    const params = Object.fromEntries(new FormData(form))
    if (params.task !== 'custom') delete params.prompt
    if (!params.expected) delete params.expected
    if (!bench && params.mode === 'reuse') params.cache_scope = cacheScope
    for (const key of ['max_tokens', 'pairs', 'temperature', 'draft_n', 'kv_bits', 'chunk']) {
      if (key in params) params[key] = Number(params[key])
    }
    ui.model = params.model
    localStorage.setItem('model', ui.model)
    $('#submit-run').disabled = true
    submit(params, bench).catch((err) => {
      report(err.message)
      if ($('#submit-run')) $('#submit-run').disabled = false
    })
  }
}

async function submit(params, bench) {
  const res = await request('/api/' + (bench ? 'bench' : 'run'), params)
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  ui.text = ''
  ui.run = { model: params.model, status: 'running', bench }
  if (!bench && params.mode === 'reuse') {
    ui.run.edit = {
      model: params.model,
      mode: 'reuse',
      task: params.task,
      prompt: params.prompt,
      limit: params.max_tokens,
      temperature: params.temperature,
    }
  }
  if (bench) {
    sheet.close()
    location.hash = 'lab'
  } else {
    output()
    globalThis.scrollTo(0, 0)
  }
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += value
      const lines = buffer.split('\n')
      buffer = lines.pop()
      for (const line of lines) {
        if (!line) continue
        const d = JSON.parse(line)
        if (d.event === 'submitted') ui.run.key = d.key
        if (d.event === 'result') ui.run.row = d.row
        if (d.event === 'text') {
          ui.text += d.text
          showStreamText()
        } else if (d.event === 'complete') {
          ui.run.status = d.status
          ui.run.message = d.message
          if (ui.drawer === 'output') output()
          else if (d.status === 'error') report(d.message)
          else {toast(
              d.status === 'cancelled'
                ? t('已停止', 'Stopped')
                : bench
                ? t('对照实验已完成', 'Experiment complete')
                : t('推理已完成', 'Inference complete'),
            )}
        }
      }
    }
  } finally {
    if (ui.run.status === 'running') {
      ui.run.status = 'error'
      ui.run.message = t('连接中断，请检查本机服务。', 'Connection interrupted. Check local service.')
      if (ui.drawer === 'output') output()
    }
    await sync()
  }
}
let textFrame = 0
function showStreamText() {
  if (textFrame || ui.drawer !== 'output') return
  textFrame = requestAnimationFrame(() => {
    textFrame = 0
    const el = $('#answer')
    if (!el || ui.drawer !== 'output') return
    const pinned = el.scrollTop + el.clientHeight >= el.scrollHeight - 24
    const rendered = Number(el.dataset.rendered || 0)
    if (!rendered) el.replaceChildren(document.createTextNode(''))
    el.firstChild.appendData(ui.text.slice(rendered))
    el.dataset.rendered = String(ui.text.length)
    if (pinned) el.scrollTop = el.scrollHeight
  })
}
function output() {
  const run = ui.run
  if (!run || run.bench) return
  const working = run.status === 'running', r = run.row
  const head = `<span class="read-title">${t('推理输出', 'Output')}</span><span class="read-model">${
    esc(run.model)
  }</span>
    ${
    working
      ? tagged(t('运行中', 'Running'), 'mint')
      : r
      ? statusPill(r)
      : tagged(t('未完成', 'Incomplete'), 'rose')
  }`
  openSheet(
    'output',
    head,
    `
    <pre id="answer" tabindex="0" data-rendered="${ui.text.length}">${
      esc(
        ui.text || run.message ||
          (working ? t('正在准备模型…', 'Preparing model…') : t('没有可见文本', 'No visible text')),
      )
    }</pre>
    <div class="answer-foot">
      <span class="answer-metrics">${
      r
        ? `${num(r.decode_tps)} tok/s · TTFT ${ms(r.ttft_ms)} · ${ms(r.duration_ms)}`
        : t('只在本页显示', 'Visible only here')
    }</span>
      <div class="form-actions">
      ${
      run.edit && !working
        ? button('edit-run', icon('refresh', 14) + t('编辑重跑', 'Edit & rerun'), 'secondary')
        : ''
    }
      ${button('copy-output', icon('copy', 14) + t('复制', 'Copy'), 'secondary')}
      ${
      working
        ? button('stop', icon('stop', 13) + t('停止', 'Stop'), 'danger')
        : r
        ? button('detail:' + r.id, t('请求详情', 'Details'), 'secondary')
        : ''
    }
      ${button('close', working ? t('收起', 'Hide') : t('完成', 'Done'), 'primary')}</div></div>`,
  )
}

function modelInfo() {
  const m = modelBy(state.active?.model || state.last?.model || ui.model)
  if (!m) return settings()
  openSheet(
    'model-info',
    icon('cube') + esc(m.id),
    `<div class="section">
    ${kv(t('架构', 'Architecture'), esc(m.family))}${
      kv(t('权重精度', 'Weight precision'), m.bits ? m.bits + '-bit' : dash)
    }
    ${kv(t('权重文件', 'Weight files'), bytes(m.size))}${
      kv(t('Transformer 层数', 'Transformer layers'), m.layers ?? dash)
    }
    ${kv(t('KV 头数', 'KV heads'), m.heads ?? dash)}${kv(t('每头维度', 'Head dimension'), m.head_dim ?? dash)}
    ${kv(t('词表大小', 'Vocabulary size'), num(m.vocab, 0))}${
      kv(t('配置上下文上限', 'Model context'), num(m.context, 0))
    }
    ${kv(t('HUD 上限', 'HUD context cap'), num(Math.min(32768, m.context || 32768), 0))}
    </div>${
      note(
        t(
          '仅加载本机权重。草稿模型需要词表和结束标记与主模型一致。',
          'Local weights only. A draft model must match the vocabulary and stop tokens.',
        ),
      )
    }
    ${
      button(
        'new-run',
        icon('play', 14) + t('运行推理', 'Run inference'),
        'primary',
        state.active ? 'disabled' : '',
      )
    }`,
  )
}
async function detail(id) {
  const row = await (await request('/api/requests/' + encodeURIComponent(id) + '?baseline=1')).json()
  ui.detail = row
  showDetail(row)
}
function showDetail(r) {
  const timeDiff = r.first_text_ms == null ? dash : ms(r.first_text_ms)
  let draft = ''
  if (r.draft) {
    draft = `<div class="section">${subTitle('stack', t('投机解码', 'Speculation'))}
      ${kv(t('草稿模型', 'Draft model'), esc(r.draft))}
      ${
      kv(
        t('采纳 / 提出', 'Accepted / proposed'),
        (r.accepted ?? dash) + ' / ' + (r.proposed ?? dash) + ' · ' + pct(r.acceptance),
      )
    }
      <div class="draft-strip">${
      (r.verification || []).map(([offset, n, k]) =>
        `<span title="#${offset + 1} · ${k}/${n}">${'<i></i>'.repeat(k)}${
          '<i class="miss"></i>'.repeat(n - k)
        }</span>`
      ).join('')
    }</div>
      ${
      note(
        t(
          '每组对应一次主模型验稿，绿色为采纳，灰色为未采纳或停机时未用。',
          'Each group is a verification pass. Green is accepted, gray is rejected or unused at stop.',
        ),
      )
    }
    </div>`
  }
  openSheet(
    'detail',
    icon('history') + t('请求详情', 'Request details'),
    `
    <div class="row-head"><strong>${esc(r.model)} · ${mode(r)}</strong>${statusPill(r)}</div>
    <div class="dim mono small">${date(r.created)} ${clock(r.created)} · #${r.id}</div>
    <div class="section">
    ${kv(t('来源 / 任务', 'Source / task'), source(r) + ' · ' + task(r.task))}
    ${kv(t('输入 / 生成 / 上限', 'In / out / limit'), r.input_tokens + ' / ' + r.tokens + ' / ' + r.limit)}
    ${kv(t('温度 / 种子', 'Temperature / seed'), r.temperature + ' / ' + r.seed)}
    ${
      r.computed_tokens != null
        ? kv(
          t('前缀复用 / 新预填', 'Reused / new input'),
          num(r.reused_tokens, 0) + ' / ' + num(r.computed_tokens, 0) + ' tokens',
        ) +
          kv(t('前缀检查与整理', 'Cache bookkeeping'), ms((r.prefix_lookup_ms || 0) + (r.prefix_store_ms || 0)))
        : ''
    }
    ${kv(t('参考答案校验', 'Reference check'), checks(r))}
    ${kv(t('设备 / 运行时', 'Device / runtime'), esc(r.chip) + ' · MLX-LM ' + esc(r.mlx_lm))}
    </div>
    <div class="section">${subTitle('time', t('延迟与速度', 'Latency and speed'))}
    ${kv(t('模型加载 · 不计入推理', 'Loading · separate'), ms((r.load_ms || 0) + (r.draft_load_ms || 0)))}
    ${kv(t('推理耗时', 'Inference time'), ms(r.duration_ms))}
    ${kv('TTFT / ' + t('首段可见文本', 'first text'), ms(r.ttft_ms) + ' / ' + timeDiff)}
    ${kv(t('解码 / 全程', 'Decode / end-to-end'), num(r.decode_tps) + ' / ' + num(r.effective_tps) + ' tok/s')}
    ${kv(t('间隔 P95 / 最大值', 'P95 / max gap'), ms(r.gap_p95_ms) + ' / ' + ms(r.gap_max_ms))}</div>
    ${draft}<div class="section">${subTitle('chip', t('内存与能耗', 'Memory and energy'))}
    ${
      kv(
        t('MLX 峰值 / 结束活跃值', 'Peak / active at end'),
        bytes(r.peak_bytes) + ' / ' + bytes(r.active_bytes),
      )
    }
    ${kv(t('KV 分配 / 空闲缓存池', 'KV / buffer pool'), bytes(r.kv_bytes) + ' / ' + bytes(r.pool_bytes))}
    ${kv(t('整机 GPU 能耗估计', 'System GPU energy estimate'), energy(r.gpu_j))}
    ${kv(t('每焦耳生成量', 'Tokens per joule'), r.gpu_j ? num(r.tokens / r.gpu_j, 2) + ' tok/J' : dash)}</div>
    ${regression(r)}
    <div class="form-actions">${button('row-chart', icon('chart') + t('推理轨迹', 'Trace'), 'secondary')}
      ${r.study_id ? button('study:' + r.study_id, t('所属实验', 'Experiment'), 'secondary') : ''}
      ${button('retry', t('带入设置', 'Reuse settings'), 'primary', state.active ? 'disabled' : '')}</div>`,
  )
}

function regression(r) {
  if (r.task === 'custom' || !valid(r)) return ''
  const refs = r.prior_durations || []
  if (refs.length < 3) {
    return note(
      t(
        '同设置、同长度的历史样本不足 3 条，暂不判断回归。',
        'At least three earlier runs with matching settings and lengths are required.',
      ),
    )
  }
  const baseline = median(refs)
  const delta = (r.duration_ms - baseline) / baseline
  return `<div class="section">${subTitle('chart', t('历史对照', 'Historical baseline'))}
    ${kv(t('过去同条件中位数', 'Earlier median') + ' · n = ' + refs.length, ms(baseline))}
    ${
    kv(
      t('耗时变化', 'Duration change'),
      `<span class="${delta > .1 ? 'amber' : 'mint'}">${delta > 0 ? '+' : ''}${pct(delta)}</span>`,
    )
  }
    ${
    note(
      t(
        '相同预设、模型、版本、采样设置与输入输出长度。超过 10% 的变慢标为待复测。',
        'Same preset, model, runtime, settings and token counts. Slowdowns over 10% are flagged for retest.',
      ),
    )
  }</div>`
}
async function compareRequests(index) {
  const pair = index == null ? null : activeStudy().pairs[index]
  const ids = pair ? [pair.a.id, pair.b.id] : [...ui.selected.keys()]
  const [a, b] = await Promise.all(ids.map((id) =>
    request('/api/requests/' + encodeURIComponent(id)).then((res) => res.json())
  ))
  const label = pair ? t('配对', 'Pair') + ' #' + (index + 1) : t('请求对比', 'Compare requests')
  const identity = (r, side) => kv(side + ' · ' + date(r.created) + ' ' + clock(r.created),
    esc(r.model) + ' · ' + mode(r))
  const explanation = pair ? tagged(
    pair.same ? t('两份输出逐字相同', 'Outputs match') : t('输出不同', 'Different outputs'),
    pair.same ? 'mint' : 'rose',
  ) : note(t(
    '这是两条独立记录。输入和生成长度可能不同，评估提速请使用对照实验。',
    'Independent measurements can have different inputs and lengths. Use a paired experiment to assess speedup.',
  ))
  openSheet(
    'compare',
    icon('compare') + label,
    `<div id="local-replay"></div>
    <div class="compare-body"><section>
      ${compareGrid(a, b)}
    </section><section>
      ${identity(a, 'A')}${identity(b, 'B')}
      ${kv(t('输入 Token', 'Input tokens'), a.input_tokens + ' / ' + b.input_tokens)}
      ${kv(t('生成 Token', 'Output tokens'), a.tokens + ' / ' + b.tokens)}
      ${kv(t('与参考答案比较', 'Against reference'), checks(a) + ' / ' + checks(b))}
      ${pair && !pair.same ? kv(t('首个不同字符的位置', 'First differing character'), pair.first_diff + 1) : ''}
      ${b.proposed ? kv(t('B 组采纳 / 提出', 'B accepted / proposed'), b.accepted + ' / ' + b.proposed) : ''}
      ${explanation}
      <div class="form-actions">${button('detail:' + a.id, 'A · ' + t('请求详情', 'Details'), 'secondary')}
        ${button('detail:' + b.id, 'B · ' + t('请求详情', 'Details'), 'secondary')}</div>
    </section></div>`,
    true,
  )
  viewer = mountComparison($('#local-replay'), a, b, pair)
}
function settings() {
  const native = globalThis.webkit?.messageHandlers?.chooseModelFolder
  openSheet(
    'settings',
    icon('tune', 19) + t('模型与设置', 'Models and settings'),
    `
    <div class="row-head">${subTitle('cube', t('本地模型', 'Local models'))}${
      button('rescan', icon('refresh', 15) + t('重新扫描', 'Rescan'), 'link', state.active ? 'disabled' : '')
    }</div>
    <div class="model-list">${
      state.models.map((m) =>
        `<button type="button" data-do="choose" data-id="${esc(m.id)}">
      ${icon('cube', 20)}<span><b>${esc(m.id)}</b><small>${esc(m.family)} · ${bytes(m.size)} · ${
          num(m.context, 0)
        } ctx</small></span>
      ${ui.model === m.id ? icon('check', 17) : ''}</button>`
      ).join('') || note(t('未发现本地权重。', 'No weights found.'))
    }</div>
    ${
      native
        ? button(
          'folder',
          icon('folder') + t('添加模型文件夹', 'Add model folder'),
          'secondary',
          state.active ? 'disabled' : '',
        )
        : ''
    }
    ${
      note(
        t(
          '扫描项目的 .models、~/.mlx-hud/models、Hugging Face 和 LM Studio 本地目录。也可以启动时传入 --models。',
          'Scans .models, ~/.mlx-hud/models, Hugging Face and LM Studio caches. Additional locations can be specified with --models.',
        ),
      )
    }
    <div class="section">${subTitle('window', t('外观', 'Appearance'))}${appearance()}</div>
    <div class="section">${subTitle('chip', t('推理进程', 'Worker'))}
    ${kv(t('当前驻留', 'Loaded'), esc(state.resident?.model || t('无', 'None')))}
    ${
      state.resident?.prefix_tokens
        ? kv(
          t('已保留前缀', 'Saved prefix'),
          num(state.resident.prefix_tokens, 0) + ' tokens · ' + bytes(state.resident.prefix_bytes),
        )
        : ''
    }
    ${state.resident?.draft ? kv(t('草稿模型', 'Draft'), esc(state.resident.draft)) : ''}
    ${kv(t('空闲释放', 'Idle timeout'), state.idle ? state.idle + ' s' : t('关闭', 'Off'))}
    ${
      state.resident
        ? button('release', t('立即释放内存', 'Unload now'), 'secondary', state.active ? 'disabled' : '')
        : ''
    }
    </div><div class="section">
    ${kv(t('芯片', 'Chip'), esc(state.device.chip))}
    ${kv('macOS', esc(state.device.os))}
    ${kv('MLX / MLX-LM', esc(state.device.mlx) + ' / ' + esc(state.device.lm))}
    ${kv('MLX HUD', 'v' + esc(state.version))}
    </div><div class="form-actions">${button('guide', icon('book') + t('指标说明', 'Metrics'), 'secondary')}
    ${button('sample', icon('lab') + t('实测示例', 'Sample data'), 'secondary')}</div>`,
  )
}
function appearance() {
  const now = material()
  const names = { auto: t('跟随系统', 'System'), glass: t('液态玻璃', 'Liquid glass'), solid: t('纯色', 'Solid') }
  const options = Object.entries(names).map(([id, name]) =>
    button('material:' + id, name, '', `aria-pressed="${now === id}"`)
  ).join('')
  return `<div class="choice"><span>${t('面板材质', 'Panel material')}</span>
    <div class="seg" data-key="material" role="group" aria-label="${
    t('面板材质', 'Panel material')
  }">${options}</div></div>${
    now === 'auto' && systemPrefersSolid()
      ? note(
        t(
          '系统已开启“降低透明度”或“增强对比度”，因此显示纯色。选“液态玻璃”只改变这个应用。',
          'Your system reduces transparency or increases contrast, so panels are solid. Choosing liquid glass affects this app only.',
        ),
      )
      : ''
  }`
}
function apiDialog() {
  const url = location.origin + '/v1'
  const code = `curl ${url}/chat/completions \\
  -H "Content-Type: application/json" \\
  -d '${
    JSON.stringify({
      model: ui.model || 'MODEL_ID',
      messages: [{ role: 'user', content: 'Explain MLX in one sentence.' }],
      max_tokens: 96,
      stream: true,
    }).replaceAll("'", "'\\''")
  }'`
  openSheet(
    'api',
    icon('code', 19) + t('本地 API', 'Local API'),
    `
    ${
      note(
        t(
          '把下方地址填入客户端的 OpenAI 兼容 Base URL。只有经此服务发出的推理会进入请求记录。',
          'Set this as your client’s OpenAI-compatible base URL. Only requests routed through this service are profiled.',
        ),
      )
    }
    <div class="section">${kv('Base URL', esc(url))}${kv('Model ID', esc(ui.model || dash))}
    ${kv('API Key', t('本机无需密钥', 'Not required'))}</div>
    ${button('copy-url', icon('copy') + t('复制地址', 'Copy URL'), 'secondary')}
    <pre id="curl">${esc(code)}</pre>
    <details class="api-reuse"><summary>${t('如何开启前缀复用', 'Enable prefix reuse')}</summary>
    <p>${
      t(
        '在 JSON 请求中加入以下字段，每段独立对话选用不同的 cache_scope。命中数见 usage.prompt_tokens_details.cached_tokens。',
        'Add this field to your JSON body. Use a different cache_scope per conversation. Hit count is in usage.prompt_tokens_details.cached_tokens.',
      )
    }</p>
    <pre>"mlx_hud": { "mode": "reuse", "cache_scope": "notes-1" }</pre></details>
    ${button('copy-code', icon('copy') + t('复制示例', 'Copy example'), 'secondary')}
    ${
      note(
        t(
          '支持文本聊天、文本续写、模型列表和流式返回。服务只监听 127.0.0.1，每次接受一个推理任务。',
          'Text chat, completions, model list and streaming. Listens only on 127.0.0.1 and accepts one job at a time.',
        ),
      )
    }`,
  )
}

function guide() {
  const items = en
    ? [
      [
        'TTFT',
        'First token from MLX-LM, measured from generation start. Loading, template processing, network and queue time are separate. An emitted EOS counts as a step.',
      ],
      [
        'Decode rate',
        '(Steps − 1) / (last − first). The plot uses a trailing window of at least 135 ms when available. One-step runs or a single verification burst have no sustained rate.',
      ],
      [
        'Prefill and gaps',
        'Prefill is the prompt rate reported by MLX-LM. Speculation includes initial verification. P95 is nearest-rank across adjacent step times.',
      ],
      [
        'Prefix reuse',
        'Only identical input tokens in the same scope can be reused. The last token is recomputed. At most one 256 MiB cache is retained in the worker. Releasing the model clears it.',
      ],
      [
        'Memory',
        'MLX peak is reset per request. KV is allocated cache blocks, including any draft cache. It is part of active memory. The buffer pool holds reusable allocations.',
      ],
      [
        'System samples',
        'CPU, GPU and memory are host-wide readings, taken once per second while viewing. Unified memory is total minus available. GPU energy is an IOReport estimate, including background work. Unavailable counters show a dash.',
      ],
      [
        'Paired trials',
        'Strict comparison uses all characters. Equal outputs do not imply a correct answer. A recommendation requires three complete pairs, no truncation, matching references and a consistent winner.',
      ],
      [
        'History',
        'Tiny charts show up to 16 successful requests on the same model, across configurations. Only the main trace is per token.',
      ],
    ]
    : [
      [
        '首 Token 延迟',
        '从启动生成到 MLX-LM 返回首个 Token。加载、套用模板、网络与排队另计。结束标记 EOS 也计入生成步数。',
      ],
      [
        '解码速度',
        '（生成步数 − 1）÷ 首尾 Token 时间差。曲线尽可能用至少 135 毫秒的回看窗口。只有一个 Token 或单批验稿时不报稳态速度。',
      ],
      [
        '预填与间隔',
        '预填速度由 MLX-LM 报告，投机解码包含首次验稿的开销。间隔 P95 按相邻 Token 时间差排序后取第 95 百分位。',
      ],
      [
        '前缀复用',
        '只复用同一会话中从开头连续匹配的输入 Token，至少重算最后一个。最多保留一份 256 MiB 缓存。释放模型时清空。预填速度仅对应新处理的 Token。',
      ],
      [
        'MLX 内存',
        '每条请求开始前重置峰值。KV 是实际分配的缓存块，包含草稿缓存，已计入活跃内存。空闲缓存池保留可重用的分配。',
      ],
      [
        '系统采样',
        '查看时每秒采样一次。CPU、GPU 和统一内存是整机读数，已用内存按总量减可用量计算。GPU 能耗来自 IOReport 估计，包含其他程序。缺失值用横线表示。',
      ],
      [
        '配对校验',
        '逐字比较包含空格和换行。两组相同不代表回答正确。建议至少需要三对完整结果，且没有截断、参考答案均通过、每轮快慢方向一致。',
      ],
      ['指标小图', '按时间展示同模型最近 16 条已完成请求，可包含不同配置。大图展示单条请求的 Token 轨迹。'],
    ]
  openSheet(
    'guide',
    icon('book') + t('指标说明', 'Metrics'),
    items.map(([k, v]) => `<div class="help"><h3>${k}</h3><p>${v}</p></div>`).join(''),
  )
}
function exportDialog() {
  const s = ui.tab === 'lab' ? activeStudy() : null
  const links = (key, label) =>
    `<div class="section"><b>${label}</b><div class="form-actions">
    ${
      ['json', 'csv'].map((fmt) =>
        `<a class="button" download href="/api/export.${fmt}${key ? '?study=' + key : ''}">${
          icon('download')
        }${fmt.toUpperCase()}</a>`
      ).join('')
    }</div></div>`
  openSheet(
    'export',
    icon('download') + t('导出测量数据', 'Export data'),
    `
    ${s ? links(s.id, t('当前实验', 'Current experiment')) : ''}
    ${ui.tab === 'history' ? `<div class="section"><b>${t('当前筛选 · 所有页', 'Current filters · all pages')}</b>
      <div class="form-actions"><a class="button" download href="${esc(ledger.csv())}">${icon('download')}CSV</a></div></div>` : ''}
    ${links('', t('全部本机记录', 'All local records'))}
    ${
      note(
        t(
          'JSON 保留完整 Token 时间戳、内存采样、验稿分组和实验。CSV 每行一条请求。均不含提示词和回答正文。',
          'JSON includes step times, memory samples, draft rounds and studies. CSV includes one row per request. Neither contains prompts or responses.',
        ),
      )
    }`,
  )
}
function gapTools(r) {
  const stamps = r.stamps || []
  const gaps = longestGaps(stamps, 3)
  if (!gaps.length) return ''
  const jumps = gaps.map(({ n, gap }) => button('gap:' + n,
    `<span>#${n - 1} → #${n}</span> <b>${num(gap, 2)} ms</b>`, 'jump-gap',
    `aria-pressed="false" title="${t('定位 Token', 'Inspect token')} #${n}"`
  )).join('')
  return `<div class="gap-heading">${subTitle('time', t('最长 Token 间隔', 'Longest inter-token gaps'))}
    <span class="dim">${mode(r)} · ${num(stamps.length, 0)} tokens</span>
    ${button('unzoom', t('返回完整轨迹', 'Show full trace'), 'link push', 'hidden')}</div>
    <div class="gap-links">${jumps}</div>
    <p class="gap-caption">${t(
      '点选间隔定位到后一个 Token。左右键逐步查看，下方时间条始终保留完整时长。',
      'Select a gap to inspect the later token. Use arrow keys to step through the trace. The time bar covers the full run.',
    )}</p>`
}
function updateWide(r) {
  if (ui.drawer !== 'chart' || !r || r.id !== ui.detail?.id) return
  ui.detail = r
  updateTrace(r, $('#wide-plot'))
  if (r.status) $('#gap-tools').innerHTML = gapTools(r)
}
function jumpToGap(token) {
  const r = ui.detail
  if (ui.kind !== 'gap') {
    ui.kind = 'gap'
    $('#wide-plot').innerHTML = trace(r, 'wide-trace')
    if ($('#plot-card')) $('#plot-card').innerHTML = trace(rowForModel())
  }
  const host = $('#wide-trace')
  const zoom = token && r.stamps.length > 2
  if (zoom) host.dataset.zoom = token
  else delete host.dataset.zoom
  if (token) host.dataset.target = token
  delete host.dataset.selected
  const reset = $('#gap-tools [data-do=unzoom]')
  if (reset) reset.hidden = !token
  $$('#gap-tools .jump-gap').forEach((el) => el.setAttribute('aria-pressed', String(el.dataset.do === 'gap:' + token)))
  const focus = $('#wide-plot .focus-time')
  focus.hidden = !!zoom
  if (zoom) {
    $('#gap-tools .gap-caption').textContent = t(
      '局部视图显示所选间隔及前后各至多 12 步。横轴从标记的 Token 开始，时间条仍为全程。',
      'Zoomed to the selected gap and up to 12 steps on either side. The axis starts at the labeled token. The bar still covers the full run.',
    )
  } else if (!token) $('#gap-tools').innerHTML = gapTools(r)
  renderCharts()
  host.focus({ preventScroll: true })
}
function chartDialog(r, highlight = false) {
  if (!r) return guide()
  ui.detail = r
  openSheet(
    'chart',
    icon('chart') + labelModel(r.model) + ' · ' + clock(r.created),
    `<div id="wide-plot">${trace(r, 'wide-trace')}</div>
    <section id="gap-tools">${r.status ? gapTools(r) : ''}</section>`,
    true,
  )
  if (highlight && r.stamps?.length > 1) jumpToGap(longestGaps(r.stamps)[0].n)
}
let demoData, preview, viewer
function recordings() {
  if (!demoData) {
    demoData = Promise.all(
      ['/demo.json', '/demo-prefix.json', '/demo-traces.json'].map((url) => request(url).then((r) => r.json())),
    )
      .then(([base, reuse, traces]) => examples([...reuse.studies, ...base.studies], traces))
      .catch((err) => {
        demoData = null
        throw err
      })
  }
  return demoData
}
async function sample() {
  const data = await recordings()
  openSheet(
    'sample',
    icon('history') + t('实测回放', 'Recorded experiments'),
    '<div id="replay-view"></div>',
    true,
  )
  viewer = mountReplay($('#replay-view'), data, { initial: preview?.index || 0 })
}
function startPreview() {
  const el = $('#first-replay')
  if (!el) return
  recordings().then((data) => {
    if (el.isConnected) preview = mountReplay(el, data, { compact: true })
  }).catch((err) => toast(err.message))
}
async function copy(text, el) {
  await navigator.clipboard.writeText(text)
  if (el) {
    const html = el.innerHTML
    el.textContent = t('已复制', 'Copied')
    setTimeout(() => {
      el.innerHTML = html
    }, 1200)
  }
}
async function stop() {
  const key = state.active?.key || ui.run?.key
  if (key) await request('/api/stop', { key })
}
async function action(el) {
  const [op, arg] = el.dataset.do.split(':')
  switch (op) {
    case 'mini':
      location.hash = ui.tab === 'mini' ? 'monitor' : 'mini'
      return
    case 'new-run':
      return runForm(false)
    case 'edit-run':
      return runForm(false, ui.run?.edit || {})
    case 'prefix-test':
      return runForm(true, { mode: 'reuse', task: 'lookup', limit: 40, model: state.default || ui.model })
    case 'new-lab':
      return runForm(true)
    case 'stop':
      return stop()
    case 'close':
      return sheet.close()
    case 'output':
      return output()
    case 'settings':
      return settings()
    case 'api':
      return apiDialog()
    case 'model-info':
      return modelInfo()
    case 'lang':
      switchLanguage()
      return render()
    case 'export':
      return exportDialog()
    case 'sample':
      return sample()
    case 'guide':
      return guide()
    case 'expand':
      return chartDialog(rowForModel())
    case 'row-chart':
      return chartDialog(ui.detail)
    case 'all':
      location.hash = 'history'
      return
    case 'detail':
      return detail(arg)
    case 'pair':
      return compareRequests(+arg)
    case 'compare':
      return compareRequests()
    case 'unpick':
      ui.selected.clear()
      return updateSelection()
    case 'deselect':
      ui.selected.delete(arg)
      return updateSelection()
    case 'inspect': {
      const row = await (await request('/api/requests/' + encodeURIComponent(arg))).json()
      ui.kind = ledger.metric === 'gap_max_ms' ? 'gap' : ledger.metric === 'peak_bytes' ? 'memory' : 'speed'
      return chartDialog(row, ui.kind === 'gap')
    }
    case 'study':
      ui.study = arg
      sheet.close()
      location.hash = 'lab'
      return render()
    case 'lab-repeat':
      return runForm(true, { ...activeStudy().config, pairs: activeStudy().requested })
    case 'retry':
      return runForm(false, { ...ui.detail, mode: ui.detail.mode === 'prefill' ? 'native' : ui.detail.mode })
    case 'copy-url':
      return copy(location.origin + '/v1', el)
    case 'copy-code':
      return copy($('#curl').textContent, el)
    case 'copy-output':
      return copy(ui.text, el)
    case 'choose':
      ui.model = el.dataset.id
      localStorage.setItem('model', ui.model)
      render()
      return settings()
    case 'folder':
      return globalThis.webkit.messageHandlers.chooseModelFolder.postMessage('open')
    case 'rescan':
    case 'release':
      await request('/api/' + op, {})
      await sync()
      if (!sheet.open && op === 'release') toast(t('模型内存已释放', 'Model unloaded'))
      return
    case 'material': {
      glass.choose(arg)
      const at = sheet.scrollTop
      settings()
      sheet.scrollTop = at
      return
    }
    case 'gap':
      return jumpToGap(+arg)
    case 'unzoom':
      return jumpToGap(0)
    case 'focus-time':
      ui.focus = !ui.focus
      $$('.focus-time').forEach((node) => node.setAttribute('aria-pressed', String(ui.focus)))
      renderCharts()
      return
    case 'chart':
      ui.kind = arg
      if (ui.drawer === 'chart') {
        $('#wide-plot').innerHTML = trace(ui.detail, 'wide-trace')
        $('#gap-tools').innerHTML = ui.detail.status ? gapTools(ui.detail) : ''
      }
      if ($('#plot-card')) $('#plot-card').innerHTML = trace(rowForModel())
      renderCharts()
      return
  }
}

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-do]')
  if (el) action(el).catch((err) => report(err.message))
  else if (e.target.closest('[data-row]') && !e.target.closest('input')) {
    detail(e.target.closest('[data-row]').dataset.row).catch((err) => report(err.message))
  }
})
// The Mac window has no title bar of its own. Drag it by the empty part of the glass bar.
$('header').addEventListener('mousedown', (e) => {
  if (e.button === 0 && !e.target.closest('a,button')) {
    globalThis.webkit?.messageHandlers?.dragWindow?.postMessage(e.detail)
  }
})
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && sheet.open && ui.drawer === 'output' && !e.isComposing) sheet.close()
  if (e.key !== '/' || e.isComposing || e.altKey || e.ctrlKey || e.metaKey || sheet.open ||
    !state || ui.tab === 'mini' || e.target.closest('input,textarea,select,[contenteditable]')) return
  e.preventDefault()
  if (ui.tab === 'history') $('#query').select()
  else {
    globalThis.addEventListener('hashchange', () => $('#query')?.select(), { once: true })
    location.hash = 'history'
  }
})
sheet.addEventListener('close', () => {
  if (sheet.open) return
  viewer?.destroy()
  viewer = null
  ui.drawer = ''
  sheet.innerHTML = ''
  plotRows.delete('wide-trace')
  requestAnimationFrame(renderCharts)
})
sheet.addEventListener('click', (e) => {
  if (
    e.target === sheet &&
    (e.clientX < sheet.getBoundingClientRect().left || e.clientY < sheet.getBoundingClientRect().top)
  ) sheet.close()
})
document.addEventListener('change', (e) => {
  const el = e.target
  if (el.id === 'studies') {
    ui.study = el.value
    render()
  }
  if (el.matches('.pick')) {
    if (el.checked && ui.selected.size >= 2) {
      el.checked = false
      return toast(t('请先取消一条已选记录', 'Deselect one of the two requests first'))
    }
    if (el.checked) ui.selected.set(el.value, el.dataset.caption)
    else ui.selected.delete(el.value)
    updateSelection()
  }
})
document.addEventListener('input', (e) => {
  if (e.target.matches('.batch')) {
    const n = e.target.valueAsNumber, d = e.target.dataset
    const result = e.target.closest('.planner').querySelector('.net')
    if (n < 1 || n > 100000 || !Number.isInteger(n)) {
      result.textContent = dash
      return
    }
    ui.batch = n
    result.textContent = ms(n * +d.saved - Number(d.cost))
  }
})
globalThis.addEventListener('model-folder', async () => {
  await request('/api/rescan', {})
  await sync()
})

function mini() {
  return `<section class="mini-card"><div class="mini-head"><img src="/mark.svg" width="25" height="25" alt="">
    <b>MLX HUD</b><span id="mini-state" class="push">${miniStatus()}</span>
    ${iconBtn('mini', 'expand', t('返回完整面板', 'Expand dashboard'), 'ghost')}</div>
    <div id="mini-content">${miniContent()}</div></section>`
}
function miniStatus() {
  return tagged(
    !ui.online ? t('离线', 'Offline') : state.active ? stage(state.active) : t('空闲', 'Idle'),
    !ui.online ? 'rose' : state.active ? 'mint' : 'muted',
  )
}
function miniContent() {
  const r = rowForModel() || {}, host = state.host || {}
  const info = (name, val, color) => `<div><span>${name}</span><b class="${color}">${val}</b></div>`
  return `<div class="mini-model"><b>${labelModel(state.active?.model || r.model || ui.model)}</b>
    <span>${
    state.active
      ? mode(r) + ' · ' + (r.tokens || 0) + ' tok'
      : r.created
      ? t('上次 ', 'Last ') + clock(r.created)
      : dash
  }</span></div>
    <div class="mini-grid">${info('tok/s', num(r.decode_tps), 'mint')}${info('TTFT', ms(r.ttft_ms), 'sky')}${
    info(t('MLX 峰值', 'Peak'), bytes(r.peak_bytes), 'violet')
  }</div>
    <div class="mini-base"><span>GPU <b>${host.gpu != null ? num(host.gpu, 0) + '%' : dash}</b></span>
    <span>${t('内存 ', 'RAM ')}<b>${num(host.ram / 2 ** 30, 1)} / ${
    num(state.device.memory / 2 ** 30, 0)
  } GiB</b></span></div>
    <div class="track violet"><i style="width:${
    Number.isFinite(host.ram) ? 100 * host.ram / state.device.memory : 0
  }%"></i></div>`
}
function miniTick() {
  if (!$('#mini-content')) return
  const r = rowForModel() || {}, h = state.host || {}
  const status = $('#mini-state')
  const next = miniStatus()
  if (status.dataset.prev !== next) {
    status.innerHTML = next
    status.dataset.prev = next
  }
  putText(
    $('.mini-model b'),
    plain(state.active?.model || r.model || ui.model) || t('选择模型', 'Select model'),
  )
  putText(
    $('.mini-model span'),
    state.active
      ? mode(r) + ' · ' + (r.tokens || 0) + ' tok'
      : r.created
      ? t('上次 ', 'Last ') + clock(r.created)
      : dash,
  )
  const vals = [num(r.decode_tps), ms(r.ttft_ms), bytes(r.peak_bytes)]
  $$('.mini-grid b').forEach((el, i) => putText(el, vals[i]))
  const [gpu, ram] = $$('.mini-base b')
  putText(gpu, h.gpu == null ? dash : num(h.gpu, 0) + '%')
  putText(ram, num(h.ram / 2 ** 30, 1) + ' / ' + num(state.device.memory / 2 ** 30, 0) + ' GiB')
  $('#mini-content .track i').style.width = (Number.isFinite(h.ram) ? 100 * h.ram / state.device.memory : 0) +
    '%'
}
