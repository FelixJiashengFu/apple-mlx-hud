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

// MLX can return several accepted tokens in a single verification pass. A one-token
// reciprocal would draw fictitious rates. Use a trailing time window for throughput.
export function points(row, kind) {
  const s = row.stamps || []
  if (kind === 'memory') return (row.samples || []).map(([n, a]) => ({ x: s[n - 1], y: a / (2 ** 30), n }))
  const data = []
  let left = 0
  for (let i = 1; i < s.length; i++) {
    if (kind === 'gap') data.push({ x: s[i], y: s[i] - s[i - 1], n: i + 1 })
    else {
      while (left < i - 1 && s[i] - s[left + 1] >= 135) left++
      const dur = s[i] - s[left]
      if (dur >= 1 && (!row.draft || dur >= 12)) data.push({ x: s[i], y: 1000 * (i - left) / dur, n: i + 1 })
    }
  }
  return data
}
export const unit = (k) => k === 'memory' ? 'GiB' : k === 'gap' ? 'ms' : 'tok/s'
const hue = (k) => k === 'memory' ? 'violet' : k === 'gap' ? 'sky' : 'mint'
export function draw(host, row, kind = 'speed', focus = false) {
  if (!host) return
  const data = points(row, kind)
  const first = row.stamps?.[0] || 0
  const origin = focus ? first : 0
  const duration = Math.max(1, (row.duration_ms || 0) - origin, (row.stamps?.at(-1) || 0) - origin)
  if (!data.length) {
    host.onpointermove =
      host.onpointerleave =
      host.onblur =
      host.onkeydown =
        null
    host.innerHTML = `<div class="empty-plot">${
      row.stamps?.length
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
  const ys = data.map((p) => p.y), ymax = Math.max(...ys), ymin = Math.min(...ys)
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
  const px = (v) => v.toFixed(2)
  const ref = kind === 'gap' ? row.gap_p95_ms : kind === 'memory' ? null : row.decode_tps
  // Keep the SVG and focus target while data arrives. Only change geometry and labels.
  const nx = Math.min(8, Math.max(3, Math.floor((r - l) / (focus ? 74 : 65))))
  const tx = X(first)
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
      grid += `<text class="abscissa" x="${l + i / nx * (r - l)}" y="${h - 3}" text-anchor="${anchor}"></text>`
    }
    host.innerHTML = `<svg width="100%" height="100%" class="plot ${hue(kind)}" role="img">
    <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
    <stop stop-color="currentColor" stop-opacity=".32"/><stop offset="1" stop-color="currentColor" stop-opacity=".025"/></linearGradient></defs>
    ${grid}
    <path class="lead"/><path class="tt-line"/>
    ${flag ? `<text class="flag" y="${b - 10}" text-anchor="middle">TTFT</text>` : ''}
    <path class="refline"/>
    <path class="area" fill="url(#${id})"/>
    <path class="series" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <g class="end-mark"><circle r="6" fill="currentColor" opacity=".14"/><circle r="3" fill="currentColor"/></g>
    <g class="probe" opacity="0"><path stroke="currentColor" stroke-dasharray="3 3"/>
    <circle r="4" stroke="currentColor" stroke-width="2" fill="var(--panel)"/></g></svg><div class="tip" hidden></div>`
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
    text(el, i ? (focus ? '+' : '') + time : focus ? 'TTFT' : '0')
  })
  const path = data.map(({ x, y }, i) => `${i ? 'L' : 'M'}${px(X(x))},${px(Y(y))}`).join('')
  const ax = X(data[0].x), zx = X(data.at(-1).x), zy = Y(data.at(-1).y)
  attr('.lead', 'd', `M${l},${top}H${tx}V${b}H${l}Z`)
  attr('.tt-line', 'd', `M${tx},${top - 4}V${b}`)
  if (flag) attr('.flag', 'x', l + (tx - l) / 2)
  attr('.refline', 'd', ref != null && ref >= floor && ref <= ceil ? `M${tx},${Y(ref)}H${r}` : '')
  attr('.area', 'd', path + `L${zx},${b}L${ax},${b}Z`)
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
  if (host.dataset.selected !== undefined) show(Number(host.dataset.selected))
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
    if (['ArrowRight', 'ArrowLeft'].includes(e.key)) {
      e.preventDefault()
      show(selected + (e.key === 'ArrowRight' ? 1 : -1))
    }
    if (e.key === 'Escape') hide()
  }
}
