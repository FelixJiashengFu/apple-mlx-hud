// This view reads token timestamps. It has no network or database access.
import { esc, mode, ms, num, plain, t, task } from './copy.js'
import { icon } from './icons.js'
import { option } from './parts.js'
import { compareGrid, studyBody } from './lab.js'

const MAX_FILE = 32 * 1024 * 1024
const colors = ['sky', 'mint']
const fields = ['duration_ms', 'ttft_ms', 'decode_tps', 'gap_p95_ms', 'peak_bytes', 'kv_bytes', 'gpu_j']
const asLabel = (x) => typeof x === 'string' ? x.slice(0, 128) : ''
function cleanRun(raw) {
  if (!raw || raw.status !== 'done' || !Array.isArray(raw.stamps)) return null
  const stamps = raw.stamps
  if (
    !stamps.length || stamps.length !== raw.tokens || stamps.length > 4096 ||
    !Number.isFinite(raw.duration_ms) || raw.duration_ms <= 0 || raw.duration_ms > 86400000 ||
    !Number.isFinite(raw.ttft_ms) || Math.abs(stamps[0] - raw.ttft_ms) > .01
  ) return null
  if (
    !stamps.every((n, i) =>
      Number.isFinite(n) && n >= 0 && n <= raw.duration_ms + .01 && (!i || n >= stamps[i - 1])
    )
  ) return null
  const run = { stamps, tokens: raw.tokens, check: typeof raw.check === 'boolean' ? raw.check : null }
  for (const key of fields) run[key] = Number.isFinite(raw[key]) && raw[key] >= 0 ? raw[key] : null
  return run
}

// Only normalized, linked A/B pairs can be imported. Local files never supply markup or UI controls.
export function fromExport(data) {
  if (data?.format !== 'mlx-hud/1' || !Array.isArray(data.runs) || !Array.isArray(data.studies)) {
    throw Error('format')
  }
  const records = new Map()
  for (const item of data.runs) {
    if (!asLabel(item?.id)) continue
    if (records.has(item.id)) throw Error('duplicate')
    records.set(item.id, item)
  }
  const studies = []
  for (const study of data.studies) {
    if (!asLabel(study?.id) || !Array.isArray(study.pairs) || study.pairs.length > 1000) continue
    const config = study.config || {}
    const variant = ['draft', 'kv', 'prefill', 'reuse'].includes(config.mode) ? config.mode : 'custom'
    const normalized = {
      model: asLabel(config.model),
      mode: variant,
      kv_bits: [4, 8].includes(config.kv_bits) ? config.kv_bits : 0,
      task: ['json', 'lookup', 'explain', 'correction'].includes(config.task) ? config.task : 'custom',
      chunk: Number.isSafeInteger(config.chunk) ? config.chunk : 0,
    }
    const pairs = []
    for (const pair of study.pairs) {
      const a = records.get(pair?.a?.id), b = records.get(pair?.b?.id)
      if (
        !a || !b || a.study_id !== study.id || b.study_id !== study.id || a.side !== 'A' || b.side !== 'B' ||
        a.pair !== b.pair || a.model !== b.model || a.model !== normalized.model ||
        a.input_tokens !== b.input_tokens || a.warmup || b.warmup
      ) continue
      const left = cleanRun(a), right = cleanRun(b)
      if (left && right) {
        pairs.push({ a: left, b: right, same: typeof pair.same === 'boolean' ? pair.same : null })
      }
    }
    if (pairs.length) studies.push({ config: normalized, chip: asLabel(study.chip), pairs })
  }
  if (!studies.length) throw Error('empty')
  return studies
}

export function examples(studies, traces) {
  return studies.map((s) => ({
    ...s,
    pairs: s.pairs.map((pair) => ({
      ...pair,
      a: { ...pair.a, stamps: traces[pair.a.id] },
      b: { ...pair.b, stamps: traces[pair.b.id] },
    })),
  }))
}

function steps(stamps, at) {
  let lo = 0, hi = stamps.length
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (stamps[mid] <= at) lo = mid + 1
    else hi = mid
  }
  return lo
}
function trigger(id, text, classes = 'ghost', extra = '') {
  return `<button type="button" class="${classes}" data-replay="${id}" ${extra}>${text}</button>`
}
function lane(row, label, index, end) {
  const color = colors[index], name = index ? 'B' : 'A'
  const width = row.duration_ms / end * 100
  const first = Math.min(row.ttft_ms / row.duration_ms * 100, 100)
  // Retain exact timestamps for stepping. At most one tick per 1/1000 of the common time span.
  const ticks = [...new Set(row.stamps.map((v) => Math.round(v / end * 1000)))].map((n) => `M${n} 0v24`).join(
    '',
  )
  return `<div class="rp-lane ${color}">
    <div class="rp-head"><b>${name}</b><strong>${esc(label)}</strong>
      <span class="rp-status"></span>
      <span class="rp-count"><em>0</em> / ${num(row.tokens, 0)} tok</span>
    </div>
    <div class="rp-scale" aria-hidden="true">
      <div class="rp-track" style="width:${width}%"><i style="width:${first}%"></i></div>
      <svg width="100%" height="100%" viewBox="0 0 1000 24" preserveAspectRatio="none"><path d="${ticks}" stroke="var(--bg)" stroke-width="1.4"/></svg>
      <div class="rp-future"></div><span class="rp-cursor"></span>
    </div>
    <div class="rp-labels"><span>TTFT <b>${ms(row.ttft_ms)}</b></span>
      <span>${t('总耗时', 'Duration')} <b>${ms(row.duration_ms)}</b></span></div>
    </div>`
}
export function mountReplay(root, builtIn, { compact = false, initial = 0 } = {}) {
  let list = builtIn,
    source = '',
    index = initial,
    trial = 0,
    at = 0,
    end = 0,
    frame = 0,
    rate = 1,
    batch = 20,
    started = false,
    alive = true,
    epoch = 0
  const $ = (s) => root.querySelector(s)
  const $$ = (s) => [...root.querySelectorAll(s)]
  const current = () => list[index].pairs[trial]
  const title = (s) => [plain(s.config.model), task(s.config.task), mode(s.config)].join('  ·  ')
  function stop() {
    if (frame) cancelAnimationFrame(frame)
    frame = 0
    const play = $('[data-replay="play"]')
    if (play) {
      play.innerHTML = icon('play', 14) + t('播放', 'Play')
      play.setAttribute('aria-pressed', 'false')
    }
  }
  function seek(time) {
    at = Math.min(end, Math.max(0, time))
    const pos = (at / end * 100).toFixed(4) + '%'
    $('.rp-board').style.setProperty('--progress', pos)
    const slider = $('input[type="range"]')
    slider.value = at
    slider.setAttribute('aria-valuetext', ms(at))
    $('.rp-stamp').textContent = ms(at)
    const pair = current()
    $$('.rp-lane').forEach((el, i) => {
      const r = i ? pair.b : pair.a
      const n = at >= r.duration_ms ? r.tokens : steps(r.stamps, at)
      const status = at >= r.duration_ms
        ? t('已完成', 'Done')
        : !n
        ? t('等首 Token', 'Waiting')
        : t('生成中', 'Decoding')
      el.querySelector('em').textContent = num(n, 0)
      el.querySelector('.rp-status').textContent = status
    })
  }
  function start() {
    if (frame) {
      stop()
      return
    }
    if (at >= end || !started) seek(0)
    started = true
    const play = $('[data-replay="play"]')
    play.innerHTML = icon('stop', 13) + t('暂停', 'Pause')
    play.setAttribute('aria-pressed', 'true')
    let last = performance.now()
    const advance = (now) => {
      if (!root.isConnected || !alive || document.hidden) {
        stop()
        return
      }
      if (now - last >= 25 || at + (now - last) * rate >= end) {
        seek(at + (now - last) * rate)
        last = now
      }
      if (at >= end) stop()
      else frame = requestAnimationFrame(advance)
    }
    frame = requestAnimationFrame(advance)
  }
  function render() {
    stop()
    const s = list[index], p = current(), a = p.a, b = p.b
    const firstEnd = Math.min(a.duration_ms, b.duration_ms)
    end = Math.max(a.duration_ms, b.duration_ms)
    started = false
    const choices = list.map((e, i) => option(i, title(e), index)).join('')
    const pairs = s.pairs.map((_, i) =>
      option(i, t(`第 ${i + 1} / ${s.pairs.length} 对`, `Pair ${i + 1} / ${s.pairs.length}`), trial)
    ).join('')
    const checks = [p.a.check, p.b.check]
    const note = p.same === false || checks.includes(false)
      ? t('输出或参考不符', 'Mismatch')
      : p.same === true
      ? (checks.every((x) => x === true) ? t('两份均通过', 'Both verified') : t('文本相同', 'Text match'))
      : t('未核验', 'Unchecked')
    root.innerHTML = `<section class="replay">
    <div class="rp-picker">
      <select id="${compact ? 'first-sample-list' : 'sample-list'}" class="rp-study" aria-label="${
      t('选择实验', 'Experiment')
    }">${choices}</select>
      <select class="rp-trial" aria-label="${t('选择配对', 'Pair')}">${pairs}</select>
      ${
      !compact
        ? `<div class="rp-import">
      ${source ? trigger('reset', t('返回示例', 'Examples'), 'secondary') : ''}
      ${trigger('import', icon('folder', 16) + t('打开 JSON', 'Open JSON'), 'secondary')}
      <input type="file" accept=".json,application/json" hidden></div>`
        : ''
    }
    </div>
    <div class="rp-warning" role="alert" hidden></div>
    <div class="rp-origin">${icon('history', 15)} <span>${
      source ? esc(source) : t('Apple M2 实测记录', 'Recorded on Apple M2')
    }</span> · ${t('只读回放', 'Read-only replay')} · ${
      t('两次请求按开始时间对齐', 'Aligned at request start')
    }</div>
    <section class="card rp-board">
      <div class="rp-heading"><h2>${icon('compare', 18)}${t('逐 Token 回放', 'Token replay')}</h2>
      <span class="rp-result ${checks.includes(false) || p.same === false ? 'amber' : 'mint'}">${note}</span>
      <strong>${num(a.duration_ms / b.duration_ms, 2)}×</strong></div>
      <div class="rp-lanes">
        ${lane(a, s.config.mode === 'prefill' ? '512 tokens' : t('标准推理', 'Standard'), 0, end)}
        ${lane(b, mode(s.config), 1, end)}
      </div>
      <div class="rp-controls">
        ${trigger('play', icon('play', 14) + t('播放', 'Play'), 'primary', 'aria-pressed="false"')}
        <output class="rp-stamp" aria-live="off"></output>
        <input type="range" min="0" max="${end}" step="0.0001" aria-label="${t('回放时间', 'Replay position')}">
        <span class="rp-end">${ms(end)}</span>
        <select class="rp-rate" aria-label="${t('播放倍速', 'Playback rate')}">${
      [0.25, 0.5, 1, 2, 4].map((x) => option(x, x + '×', rate)).join('')
    }</select>
      </div>
      <div class="rp-shortcuts">
        <span>${t('跳到', 'Jump to')}</span>
        ${trigger('first-a', 'A · TTFT')}
        ${trigger('first-b', 'B · TTFT')}
        ${trigger('fast', t('较快组完成', 'First finish'))}
        ${trigger('end', t('结束', 'End'))}
      </div>
    </section>
    ${
      compact
        ? ''
        : source
        ? `<section class="block card"><h2>${t('本对实测值', 'This pair')}</h2>${compareGrid(a, b)}</section>`
        : `<h2 class="rp-overview">${t('全部配对', 'All pairs')} · ${s.pairs.length}</h2>${
          studyBody(s, batch, false, true)
        }`
    }
    </section>`
    seek(firstEnd)
  }
  function changeTrial() {
    trial = 0
    render()
  }
  async function load(file) {
    const sequence = ++epoch
    stop()
    try {
      if (!file || file.size > MAX_FILE) throw Error('size')
      const records = fromExport(JSON.parse(await file.text()))
      if (!alive || sequence !== epoch) return
      source = file.name
      list = records
      index = 0
      changeTrial()
    } catch {
      if (!alive || sequence !== epoch) return
      const warning = $('.rp-warning')
      warning.hidden = false
      warning.textContent = t(
        '请选择包含完整配对与逐 Token 时间戳的 HUD JSON 导出（最大 32 MiB）。',
        'Choose a HUD JSON export with complete pairs and token timestamps, up to 32 MiB.',
      )
    }
  }
  root.onclick = (e) => {
    const op = e.target.closest('[data-replay]')?.dataset.replay
    if (!op) return
    if (op === 'play') return start()
    if (op === 'import') return root.querySelector('input[type=file]').click()
    if (op === 'reset') {
      epoch++
      source = ''
      list = builtIn
      index = 0
      changeTrial()
      return
    }
    stop()
    started = true
    const { a, b } = current()
    seek(
      {
        'first-a': a.stamps[0],
        'first-b': b.stamps[0],
        fast: Math.min(a.duration_ms, b.duration_ms),
        end,
      }[op] ?? 0,
    )
  }
  root.onchange = (e) => {
    const field = e.target
    if (field.matches('.rp-study')) {
      index = Number(field.value)
      changeTrial()
    }
    if (field.matches('.rp-trial')) {
      trial = Number(field.value)
      render()
    }
    if (field.matches('.rp-rate')) rate = Number(field.value)
    if (field.type === 'file' && field.files.length) {
      load(field.files[0])
      field.value = ''
    }
  }
  root.onkeydown = (e) => {
    if (e.target.type !== 'range' || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return
    e.preventDefault()
    stop()
    started = true
    const { a, b } = current()
    const marks = Array.from(new Set([0, ...a.stamps, ...b.stamps, a.duration_ms, b.duration_ms])).sort((
      x,
      y,
    ) => x - y)
    const next = e.key === 'ArrowRight' ? marks.find((n) => n > at) : marks.findLast((n) => n < at)
    seek(next ?? at)
  }
  root.oninput = (e) => {
    if (e.target.type === 'range') {
      stop()
      started = true
      seek(e.target.valueAsNumber)
    }
    if (e.target.matches('.batch')) {
      e.stopPropagation()
      const n = e.target.valueAsNumber, d = e.target.dataset
      const valid = Number.isInteger(n) && n > 0 && n <= 100000
      if (valid) batch = n
      $('.net').textContent = valid ? ms(batch * Number(d.saved) - Number(d.cost)) : '—'
    }
  }
  render()
  return {
    destroy() {
      alive = false
      stop()
      root.onclick =
        root.onchange =
        root.oninput =
        root.onkeydown =
          null
    },
    redraw() {
      const saved = at
      render()
      seek(saved)
      started = true
    },
    get index() {
      return index
    },
  }
}
