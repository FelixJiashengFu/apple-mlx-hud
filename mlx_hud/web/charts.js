import { bytes, esc, ms, num, t } from './copy.js'

export function spark(values, color, label) {
  const v = values.filter(Number.isFinite).slice(-18)
  if (v.length < 2) return ''
  const max = Math.max(...v), min = Math.min(...v), span = max - min
  const pts = v.map((x, i) => [1 + i * 88 / (v.length - 1), span ? 30 - (x - min) / span * 25 : 17])
  const d = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
  const id = 's' + color
  return `<svg class="spark ${color}" viewBox="0 0 92 38" role="img" aria-label="${esc(label)}">
    <title>${esc(label)}</title>
    <defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1">
      <stop stop-color="currentColor" stop-opacity=".23"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/>
    </linearGradient></defs>
    <path d="${d} L89,38 L1,38Z" fill="url(#${id})"/>
    <path d="${d}" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" fill="none"/>
    <circle cx="89" cy="${pts.at(-1)[1]}" r="2.25" fill="currentColor"/></svg>`
}

// Worker traces are append-only. Keep SVG coordinates in milliseconds and metric units
// so extending the time axis doesn't require formatting all previous points again.
const traces = new WeakMap()
function series(row, kind) {
  const stamps = row.stamps || [], samples = row.samples || []
  const source = kind === 'memory' ? samples : stamps
  let cached = traces.get(row)
  if (!cached || cached.kind !== kind || cached.source !== source || source.length < cached.cursor) {
    cached = { kind, source, cursor: 0, left: 0, path: '', data: [], min: Infinity, max: -Infinity }
    traces.set(row, cached)
  }
  const add = (n, y) => {
    const x = stamps[n - 1]
    if (!Number.isFinite(x) || !Number.isFinite(y)) return
    cached.data.push({ x, y, n })
    cached.path += `${cached.path ? 'L' : 'M'}${x},${-y}`
    cached.min = Math.min(cached.min, y)
    cached.max = Math.max(cached.max, y)
  }
  for (let i = cached.cursor; i < source.length; i++) {
    if (kind === 'memory') {
      const [n, bytes] = samples[i]
      add(n, bytes / 2 ** 30)
    } else if (i && kind === 'gap') add(i + 1, stamps[i] - stamps[i - 1])
    else if (i) {
      // Accepted draft tokens can arrive together. Use a trailing window, never 1/gap.
      while (cached.left < i - 1 && stamps[i] - stamps[cached.left + 1] >= 135) cached.left++
      const dur = stamps[i] - stamps[cached.left]
      if (dur >= 1 && (!row.draft || dur >= 12)) add(i + 1, 1000 * (i - cached.left) / dur)
    }
  }
  cached.cursor = source.length
  return cached
}
export function points(row, kind) {
  return series(row, kind).data
}
export const unit = (k) => k === 'memory' ? 'GiB' : k === 'gap' ? 'ms' : 'tok/s'
const hue = (k) => k === 'memory' ? 'violet' : k === 'gap' ? 'sky' : 'mint'
export function draw(host, row, kind = 'speed', focus = false) {
  if (!host) return
  const trace = series(row, kind)
  const center = kind === 'gap' && Number(host.dataset.zoom)
  const zoom = center >= 2 && center <= trace.data.length + 1 && trace.data.length > 1
  const data = zoom ? trace.data.slice(Math.max(0, center - 14), center + 11) : trace.data
  const first = row.stamps?.[0] || 0
  const origin = zoom ? row.stamps[data[0].n - 2] : focus ? first : 0
  const duration = zoom
    ? Math.max(.001, data.at(-1).x - origin)
    : Math.max(1, (row.duration_ms || 0) - origin, (row.stamps?.at(-1) || 0) - origin)
  if (!data.length) {
    host.onpointermove =
      host.onpointerleave =
      host.onblur =
      host.onkeydown =
        null
    delete host.dataset.selected
    host.innerHTML = `<div class="empty-plot">${
      row.status
        ? t('这次请求的有效样本不足，无法绘制此曲线', 'Not enough samples to plot this metric')
        : row.stamps?.length
        ? t('等待足够的 Token 样本', 'Waiting for more token samples')
        : row.id
        ? t('正在处理输入…', 'Processing input…')
        : t('运行一次推理即可查看时间曲线', 'Run an inference to see its trace')
    }</div>`
    return
  }
  const w = host.clientWidth, h = host.clientHeight, small = w < 480
  if (!w || !h) return
  const r = w - 14, top = 16, b = h - 26
  const ymax = zoom ? Math.max(...data.map((p) => p.y)) : trace.max
  const ymin = zoom ? Math.min(...data.map((p) => p.y)) : trace.min
  const margin = Math.max(ymax * .055, (ymax - ymin) * .15, .01)
  const low = Math.max(0, ymin - margin * 2)
  const raw = (ymax + margin - low) / 4
  const order = 10 ** Math.floor(Math.log10(raw))
  const step = ([1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 7.5, 8, 10].find((x) => x * order >= raw) || 10) * order
  const floor = Math.max(0, Math.floor((ymax + margin - 4 * step) / step) * step)
  const count = floor + 4 * step >= ymax ? 4 : 5
  const ceil = floor + count * step
  const digits =
    [0, 1, 2, 3, 4, 5].find((d) => Math.abs(step * (10 ** d) - Math.round(step * (10 ** d))) < 1e-7) ?? 5
  const l = Math.max(small ? 32 : 40, num(ceil, digits).length * 6.5 + 11)
  const X = (x) => l + (x - origin) / duration * (r - l),
    Y = (y) => b - (y - floor) / (ceil - floor) * (b - top)
  const ref = kind === 'gap' ? row.gap_p95_ms : kind === 'memory' ? null : row.decode_tps
  // Keep the SVG and focus target while data arrives. Only change geometry and labels.
  const nx = Math.min(8, Math.max(3, Math.floor((r - l) / (focus ? 74 : 65))))
  const tx = zoom ? l : X(first)
  const flag = !focus && tx - l > (small ? 30 : 38)
  const key = [w, h, l, kind, count, nx, flag].join('/')
  if (host.dataset.shape !== key || !host.querySelector('svg')) {
    const id = 'grad-' + host.id
    let grid = ''
    for (let i = 0; i <= count; i++) {
      const y = b - i / count * (b - top)
      grid += `<path class="gridline" d="M${l},${y}H${r}"/><text class="ordinate" x="${l - 10}" y="${
        y + 4
      }" text-anchor="end"></text>`
    }
    for (let i = 0; i <= nx; i++) {
      const anchor = i === 0 ? 'start' : i === nx ? 'end' : 'middle'
      grid += `<text class="abscissa" x="${l + i / nx * (r - l)}" y="${
        h - 3
      }" text-anchor="${anchor}"></text>`
    }
    host.innerHTML = `<svg width="100%" height="100%" class="plot ${hue(kind)}" role="img">
    <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
    <stop stop-color="currentColor" stop-opacity=".32"/><stop offset="1" stop-color="currentColor" stop-opacity=".025"/></linearGradient></defs>
    ${grid}
    <path class="lead"/><path class="tt-line"/>
    ${flag ? `<text class="flag" y="${b - 10}" text-anchor="middle">TTFT</text>` : ''}
    <path class="refline"/>
    <g class="coordinates">
      <path class="area" fill="url(#${id})"/>
      <path class="series" fill="none" stroke="currentColor" vector-effect="non-scaling-stroke" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    </g>
    <g class="end-mark"><circle r="6" fill="currentColor" opacity=".14"/><circle r="3" fill="currentColor"/></g>
    <g class="probe" opacity="0"><path stroke="currentColor" stroke-dasharray="3 3"/>
    <circle r="4" stroke="currentColor" stroke-width="2" fill="var(--panel)"/></g></svg><div class="tip" role="status" hidden></div>`
    host.dataset.shape = key
  }
  const attr = (selector, name, value) => {
    const el = host.querySelector(selector)
    if (el.getAttribute(name) !== String(value)) el.setAttribute(name, value)
  }
  const text = (el, v) => {
    if (el.textContent !== v) el.textContent = v
  }
  const label = kind === 'speed'
    ? t('滑动解码速度', 'Rolling decode rate')
    : kind === 'memory'
    ? t('MLX 活跃内存', 'MLX active memory')
    : t('相邻 Token 间隔', 'Inter-token gap')
  attr('svg', 'aria-label', `${label} ${num(ymin, 2)} – ${num(ymax, 2)} ${unit(kind)}`)
  host.querySelectorAll('.ordinate').forEach((el, i) => text(el, num(floor + step * i, digits)))
  host.querySelectorAll('.abscissa').forEach((el, i) => {
    const v = duration * i / nx
    const time = duration >= 1000
      ? num(v / 1000, duration >= 8000 ? 1 : 2) + 's'
      : num(v, duration < 12 ? 1 : 0) + 'ms'
    text(el, i ? (focus || zoom ? '+' : '') + time : zoom ? '#' + (data[0].n - 1) : focus ? 'TTFT' : '0')
  })
  const path = zoom ? data.map(({ x, y }, i) => `${i ? 'L' : 'M'}${x},${-y}`).join('') : trace.path
  const zx = X(data.at(-1).x), zy = Y(data.at(-1).y)
  const sx = (r - l) / duration, sy = (b - top) / (ceil - floor)
  attr('.coordinates', 'transform', `matrix(${sx} 0 0 ${sy} ${l - origin * sx} ${b + floor * sy})`)
  attr('.lead', 'd', `M${l},${top}H${tx}V${b}H${l}Z`)
  attr('.tt-line', 'd', zoom ? '' : `M${tx},${top - 4}V${b}`)
  if (flag) attr('.flag', 'x', l + (tx - l) / 2)
  attr('.refline', 'd', ref != null && ref >= floor && ref <= ceil ? `M${tx},${Y(ref)}H${r}` : '')
  attr('.area', 'd', path + `L${data.at(-1).x},${-floor}L${data[0].x},${-floor}Z`)
  attr('.series', 'd', path)
  attr('.end-mark', 'transform', `translate(${zx} ${zy})`)
  const probe = host.querySelector('.probe'), tip = host.querySelector('.tip')
  let selected = data.length - 1
  function hide() {
    probe.setAttribute('opacity', '0')
    tip.hidden = true
    delete host.dataset.selected
  }
  function show(i) {
    selected = Math.min(data.length - 1, Math.max(0, i))
    host.dataset.selected = String(selected)
    const p = data[selected], x = X(p.x), y = Y(p.y)
    probe.setAttribute('opacity', '1')
    probe.firstElementChild.setAttribute('d', `M${x},${top}V${b}`)
    probe.lastElementChild.setAttribute('cx', x)
    probe.lastElementChild.setAttribute('cy', y)
    tip.innerHTML = `#${p.n} · ${ms(p.x)}<br><b>${
      kind === 'memory' ? bytes(p.y * 2 ** 30) : num(p.y, 2) + ' ' + unit(kind)
    }</b>`
    tip.hidden = false
    tip.style.left = Math.max(2, Math.min(w - tip.offsetWidth - 3, x + 12)) + 'px'
    tip.style.top = Math.max(1, y - tip.offsetHeight - 6) + 'px'
  }
  if (host.dataset.target) {
    const index = data.findIndex((p) => p.n === Number(host.dataset.target))
    if (index >= 0) show(index)
    delete host.dataset.target
  } else if (host.dataset.selected !== undefined) show(Number(host.dataset.selected))
  host.onpointermove = (e) => {
    const x = e.clientX - host.getBoundingClientRect().left
    let lo = 0, hi = data.length - 1
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (X(data[mid].x) < x) lo = mid + 1
      else hi = mid
    }
    if (lo > 0 && Math.abs(X(data[lo - 1].x) - x) < Math.abs(X(data[lo].x) - x)) lo--
    show(lo)
  }
  host.onpointerleave = host.onblur = hide
  host.onkeydown = (e) => {
    const steps = { ArrowRight: 1, ArrowLeft: -1, Home: -data.length, End: data.length }
    if (Object.hasOwn(steps, e.key)) {
      e.preventDefault()
      show(selected + steps[e.key])
    }
    if (e.key === 'Escape') hide()
  }
}
