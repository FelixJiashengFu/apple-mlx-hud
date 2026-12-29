// This view reads token timestamps. It has no network or database access.
import { esc, mode, ms, num, plain, t, task } from './copy.js'
import { steps, timeline } from './timeline.js'
import { icon } from './icons.js'
import { option } from './parts.js'
import { compareGrid, studyBody } from './lab.js'

const MAX_FILE = 32 * 1024 * 1024
const colors = ['sky', 'mint']
const relativeTime = (v) => v < 1000 ? num(v, 2) + ' ms' : ms(v)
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

function trigger(id, text, classes = 'ghost', extra = '') {
  return `<button type="button" class="${classes}" data-replay="${id}" ${extra}>${text}</button>`
}
function lane({ r, stamps, duration }, label, index, end, alignFirst) {
  const color = colors[index], name = index ? 'B' : 'A'
  const width = end ? duration / end * 100 : 0
  const first = duration ? Math.min(stamps[0] / duration * 100, 100) : 0
  // Retain exact timestamps for stepping. At most one tick per 1/1000 of the common time span.
  const ticks = [...new Set(stamps.map((v) => end ? Math.min(1000, Math.round(v / end * 1000)) : 0))].map((
    n,
  ) => `M${n} 0v24`).join(
    '',
  )
  return `<div class="rp-lane ${color}">
    <div class="rp-head"><b>${name}</b><strong>${esc(label)}</strong>
      <span class="rp-status"></span>
      <span class="rp-count"><em>0</em> / ${num(r.tokens, 0)} tok</span>
    </div>
    <div class="rp-scale" aria-hidden="true">
      <div class="rp-track" style="width:${width}%"><i style="width:${first}%"></i></div>
      <svg width="100%" height="100%" viewBox="0 0 1000 24" preserveAspectRatio="none"><path d="${ticks}" stroke="var(--bg)" stroke-width="1.4"/></svg>
      <div class="rp-future"></div><span class="rp-cursor"></span>
    </div>
    <div class="rp-labels"><span>TTFT <b>${ms(r.ttft_ms)}</b></span>
      <span class="rp-delta"></span>
      <span>${alignFirst ? t('首个 Token 后', 'After first') : t('总耗时', 'Duration')} <b>${
    alignFirst ? relativeTime(duration) : ms(duration)
  }</b></span></div>
    </div>`
}
export function mountComparison(root, a, b, paired) {
  const left = cleanRun(a), right = cleanRun(b)
  if (!left || !right) {
    root.textContent = t(
      '回放需要两条已完成且时间戳完整的请求。下方保留可用读数。',
      'Replay needs two completed traces. Available readings are shown below.',
    )
    return null
  }
  const pair = { a: left, b: right, same: paired?.same }
  const labels = [a, b].map((r) => r.model + ' · ' + mode(r))
  return mountReplay(root, [{ pairs: [pair], config: b }], { labels, independent: !paired })
}

export function mountReplay(
  root,
  builtIn,
  { compact = false, initial = 0, labels, independent = false } = {},
) {
  let axis, alignFirst = false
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
    const pos = (end ? at / end * 100 : 0).toFixed(4) + '%'
    $('.rp-board').style.setProperty('--progress', pos)
    const slider = $('input[type="range"]')
    slider.value = at
    slider.setAttribute('aria-valuetext', ms(at))
    $('.rp-stamp').textContent = ms(at)
    $$('.rp-lane').forEach((el, i) => {
      const { r, stamps, duration } = axis.rows[i]
      const n = at >= duration ? r.tokens : steps(stamps, at)
      const status = at >= duration
        ? t('已完成', 'Done')
        : n === r.tokens
        ? t('收尾中', 'Finishing')
        : !n
        ? t('等首 Token', 'Waiting')
        : t('生成中', 'Decoding')
      el.querySelector('em').textContent = num(n, 0)
      el.querySelector('.rp-status').textContent = status
      el.querySelector('.rp-delta').textContent = n > 1
        ? `#${n} · Δ ${ms(r.stamps[n - 1] - r.stamps[n - 2])}`
        : ''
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
    axis = timeline(p, alignFirst)
    end = axis.end
    started = false
    const choices = list.map((e, i) => option(i, title(e), index)).join('')
    const pairs = s.pairs.map((_, i) =>
      option(i, t(`第 ${i + 1} / ${s.pairs.length} 对`, `Pair ${i + 1} / ${s.pairs.length}`), trial)
    ).join('')
    const checks = [p.a.check, p.b.check]
    const note = independent
      ? t('独立请求', 'Independent runs')
      : p.same === false || checks.includes(false)
      ? t('输出或参考不符', 'Mismatch')
      : p.same === true
      ? (checks.every((x) => x === true) ? t('两份均通过', 'Both verified') : t('文本相同', 'Text match'))
      : t('未核验', 'Unchecked')
    const align = compact
      ? ''
      : `<div class="rp-align" role="group" aria-label="${t('对齐方式', 'Alignment')}">
      ${trigger('align-start', t('请求开始', 'Request start'), '', `aria-pressed="${!alignFirst}"`)}
      ${trigger('align-first', t('首个 Token', 'First token'), '', `aria-pressed="${alignFirst}"`)}</div>`
    const jumps = compact ? '' : axis.rows.map(({ gap }, i) =>
      gap
        ? trigger(
          'gap-' + i,
          (i ? 'B' : 'A') + ' · ' + t('最长间隔', 'Max gap'),
          'ghost',
          `title="#${gap.n} · ${ms(gap.gap)}"`,
        )
        : ''
    ).join('')
    root.innerHTML = `<section class="replay">
    ${
      labels ? '' : `<div class="rp-picker">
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
        alignFirst
          ? t('对齐首个 Token，横轴不含预填等待', 'Aligned at first token, excluding the initial wait')
          : t('两次请求按开始时间对齐', 'Aligned at request start')
      }</div>`
    }
    <section class="card rp-board">
      <div class="rp-heading"><h2>${icon('compare', 18)}${t('逐 Token 回放', 'Token replay')}</h2>
      ${align}
      <span class="rp-result ${
      independent ? 'dim' : checks.includes(false) || p.same === false ? 'amber' : 'mint'
    }">${note}</span>
      ${
      independent
        ? ''
        : `<strong>${alignFirst ? `<small>${t('总耗时比', 'Overall')}</small> ` : ''}${
          num(a.duration_ms / b.duration_ms, 2)
        }×</strong>`
    }</div>
      <div class="rp-lanes">
        ${
      lane(
        axis.rows[0],
        labels?.[0] ?? (s.config.mode === 'prefill' ? '512 tokens' : t('标准推理', 'Standard')),
        0,
        end,
        alignFirst,
      )
    }
        ${lane(axis.rows[1], labels?.[1] ?? mode(s.config), 1, end, alignFirst)}
      </div>
      <div class="rp-controls">
        ${
      trigger(
        'play',
        icon('play', 14) + t('播放', 'Play'),
        'primary',
        'aria-pressed="false"' + (end ? '' : ' disabled'),
      )
    }
        <output class="rp-stamp" aria-live="off"></output>
        <input type="range" min="0" max="${end || 1}" ${end ? '' : 'disabled'} step="0.0001" aria-label="${
      t('回放时间', 'Replay position')
    }">
        <span class="rp-end">${ms(end)}</span>
        <select class="rp-rate" aria-label="${t('播放倍速', 'Playback rate')}">${
      [0.25, 0.5, 1, 2, 4].map((x) => option(x, x + '×', rate)).join('')
    }</select>
      </div>
      <div class="rp-shortcuts">
        <span>${t('跳到', 'Jump to')}</span>
        ${
      alignFirst
        ? trigger('start', t('起点', 'Start'))
        : trigger('first-a', 'A · TTFT') + trigger('first-b', 'B · TTFT')
    }
        ${jumps}
        ${trigger('fast', t('较快组完成', 'First finish'))}
        ${trigger('end', t('结束', 'End'))}
      </div>
    </section>
    ${
      compact || labels
        ? ''
        : source
        ? `<section class="block card"><h2>${t('本对实测值', 'This pair')}</h2>${compareGrid(a, b)}</section>`
        : `<h2 class="rp-overview">${t('全部配对', 'All pairs')} · ${s.pairs.length}</h2>${
          studyBody(s, batch, false, true)
        }`
    }
    </section>`
    seek(axis.firstFinish)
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
    if (op === 'align-first' || op === 'align-start') {
      const next = op === 'align-first'
      if (next === alignFirst) return
      alignFirst = next
      render()
      $(`[data-replay="${op}"]`).focus({ preventScroll: true })
      return
    }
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
    const [a, b] = axis.rows
    seek(
      {
        'first-a': a.stamps[0],
        'first-b': b.stamps[0],
        'gap-0': a.gapTime,
        'gap-1': b.gapTime,
        fast: axis.firstFinish,
        end,
      }[op] ?? 0,
    )
  }
  function scrub(e, track) {
    const box = track.getBoundingClientRect()
    if (box.width) seek((e.clientX - box.left) / box.width * end)
  }
  root.onpointerdown = (e) => {
    const track = e.target.closest('.rp-scale')
    if (!track || e.button !== 0 || !e.isPrimary) return
    stop()
    started = true
    track.setPointerCapture(e.pointerId)
    scrub(e, track)
  }
  root.onpointermove = (e) => {
    if (e.target.matches('.rp-scale') && e.target.hasPointerCapture(e.pointerId)) scrub(e, e.target)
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
    seek(axis.step(at, e.key === 'ArrowRight' ? 1 : -1))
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
        root.onpointerdown =
        root.onpointermove =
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
