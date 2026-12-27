import { icon } from './icons.js'
import { bytes, esc, mode, ms, num, pct, t, task, verdict } from './copy.js'
import { button, dash, energy, kv, labelModel, note, subTitle, tagged } from './parts.js'
export function studyBody(s, batch, running, readonly = false) {
  const stats = s.stats, c = s.config
  const tags = `<div class="study-config">
    <span class="sky">A</span> ${c.mode === 'prefill' ? '512 tokens' : t('标准推理', 'Standard')}
    <span class="mint">B</span> ${mode(c)} ${c.draft ? ' · ' + labelModel(c.draft) + ' × ' + c.draft_n : ''}
    <span class="push dim">${s.input_tokens} in · ${c.limit} max · T = 0 · ${esc(s.chip)}</span>
    </div>`
  if (!stats?.a) {
    return tags +
      `<div class="empty card">${
        s.status === 'running' && running
          ? t('预热与配对测试中…', 'Warming up and pairing…')
          : t('没有完整配对', 'No complete pairs')
      }</div>`
  }
  const a = stats.a, b = stats.b
  const reused = s.pairs[0]?.b.reused_tokens || 0
  const changed = stats.verdict === 'changed'
  const saving = a.kv_bytes > 0 && b.kv_bytes != null ? 1 - b.kv_bytes / a.kv_bytes : null
  const tone = changed ? 'rose' : stats.verdict === 'faster' ? 'mint' : 'amber'
  const elapsed = t('各轮 A ÷ B 耗时比的中位数', 'Median of paired A / B time ratios')
  const stat = (cap, val, detail, cls) =>
    `<div class="lab-stat"><div class="dim">${cap}</div><strong class="${cls}">${val}</strong><small>${detail}</small></div>`
  const summary = `<section class="card block lab-summary">
    <div class="row-head"><h2 class="${tone}">${icon(changed ? 'warning' : 'lab', 19)}${
    verdict(stats.verdict)
  }</h2>${tagged(task(c.task))}</div>
    <div class="stat-grid">
      ${
    stat(
      t('配对加速比', 'Paired speedup'),
      num(stats.speedup, 2) + '×',
      elapsed,
      stats.speedup > 1 ? 'mint' : 'amber',
    )
  }
      ${
    stat(
      t('单次时间差', 'Time saved'),
      (stats.saved_ms > 0 ? '+' : '') + ms(stats.saved_ms),
      t('A − B · 正值代表 B 更快', 'A − B · positive favors B'),
      'sky',
    )
  }
      ${
    c.mode === 'reuse'
      ? stat(
        t('输入复用率', 'Prefix hit rate'),
        pct(reused / s.input_tokens),
        num(reused, 0) + ' / ' + num(s.input_tokens, 0) + ' tokens',
        'violet',
      )
      : c.draft
      ? stat(
        t('草稿采纳率', 'Draft acceptance'),
        pct(stats.acceptance),
        (stats.accepted ?? dash) + ' / ' + (stats.proposed ?? dash) + ' tokens',
        'violet',
      )
      : stat(
        t('KV 节省比例', 'KV reduction'),
        pct(saving),
        bytes(a.kv_bytes) + ' → ' + bytes(b.kv_bytes),
        'violet',
      )
  }
      ${
    stat(
      t('输出一致', 'Identical pairs'),
      stats.matches + ' / ' + s.pairs.length,
      (stats.checks
        ? t('参考答案通过 ', 'Passed ') + stats.correct + ' / ' + stats.checks
        : t('未设置参考答案', 'No reference')) +
        (stats.clipped ? ' · ' + stats.clipped + t(' 次达上限', ' clipped') : ''),
      changed ? 'rose' : '',
    )
  }
    </div></section>`
  const metrics = `<section class="card block compare-card">
    <div class="row-head">${subTitle('compare', t('指标中位数', 'Median metrics'))}
      <span class="dim">${t('完整配对', 'Complete pairs')} · n = ${s.pairs.length}</span></div>
    ${compareGrid(a, b)}</section>`
  const body = `<section class="card block pair-card"><div class="row-head">${
    subTitle('chart', t('逐对耗时', 'Time per pair'))
  }
    <span class="dim">${t('单位', 'Unit')} · ms</span></div>
    ${pairChart(s, readonly)}
    ${attribution(s)}
    ${
    !readonly ? note(t('点选配对可核对实际输出是否相同。', 'Select a pair to check the output match.')) : ''
  }</section>`
  const plan = c.mode === 'draft' ? planner(s, batch) : `<section class="card block method">
    ${subTitle('info', t('如何读这组结果', 'Reading this comparison'))}
    <p>${
    c.mode === 'reuse'
      ? t(
        'A 从空 KV 重算，B 使用相同提示词的缓存。保留最后一个输入 Token 来产生首个预测。更换材料或缓存已释放时需要重新预填。',
        'A starts with an empty cache. B reuses an identical prompt up to its last token, which produces the first prediction. New or evicted material must be processed again.',
      )
      : c.mode === 'kv'
      ? t(
        'KV 统计实际分配的缓存块，MLX 峰值还包括模型和计算中间量。降低缓存精度可能改变输出，也未必降低总峰值。',
        'KV measures allocated cache blocks. MLX peak also includes weights and temporary tensors. Lower precision can change the output and may not reduce peak memory.',
      )
      : t(
        '预填分块大小主要影响长输入。若输入短于两种分块设置，分块的差异可能没有被实际触发。',
        'Prefill chunking primarily affects long inputs. Short prompts may not exercise the different settings.',
      )
  }</p>
    </section>`
  return tags + summary + '<div class="lab-grid">' + body + metrics + '</div>' + plan
}
export function compareGrid(a, b) {
  const values = [
    [t('总耗时', 'Duration'), 'duration_ms', ms],
    [t('首 Token', 'First token'), 'ttft_ms', ms],
    [t('解码速度', 'Decode'), 'decode_tps', (v) => v == null ? dash : num(v) + ' tok/s'],
    [t('间隔 P95', 'P95 gap'), 'gap_p95_ms', ms],
    [t('KV 缓存', 'KV cache'), 'kv_bytes', bytes],
    [t('MLX 峰值', 'MLX peak'), 'peak_bytes', bytes],
    [t('整机 GPU 能耗', 'System GPU energy'), 'gpu_j', energy],
  ]
  return `<div class="comparison"><div></div><b class="sky">A</b><b class="mint">B</b>
    ${
    values.map(([label, key, fmt]) => `<span>${label}</span><b>${fmt(a[key])}</b><b>${fmt(b[key])}</b>`).join(
      '',
    )
  }</div>`
}

function attribution(study) {
  const s = study.stats
  if (s.total_saved_ms == null) return ''
  const parts = [[t('首 Token', 'First token'), s.ttft_saved_ms], [
    t('后续生成', 'Generation'),
    s.decode_saved_ms,
  ], [t('合计', 'Overall'), s.total_saved_ms]]
  return `<div class="attribution">
    <p>${t('全部配对累计耗时差 · B 相对 A', 'Total elapsed time change · B vs A')}</p>
    <div>${
    parts.map(([label, v]) =>
      `<div><span>${label}</span><b class="${v > 0 ? 'mint' : v < 0 ? 'amber' : ''}">${
        v > 0 ? t('省 ', 'Saved ') : v < 0 ? t('多 ', 'Extra ') : ''
      }${ms(Math.abs(v))}</b></div>`
    ).join('')
  }</div>
    </div>`
}
function pairChart(s, readonly) {
  const max = Math.max(...s.pairs.flatMap((p) => [p.a.duration_ms, p.b.duration_ms]))
  const bar = (side, row) =>
    `<span class="pair-line ${
      side === 'A' ? 'sky' : 'mint'
    }"><b>${side}</b><span class="bar-slot"><i style="width:${row.duration_ms / max * 100}%"></i></span><span>${
      num(row.duration_ms, 0)
    }</span></span>`
  return `<div class="pairs">${
    s.pairs.map((p, index) => {
      const inner = `<span class="dim mono">#${index + 1}</span><span class="pair-bars">${bar('A', p.a)}${
        bar('B', p.b)
      }</span>
      <span class="pair-ratio">${num(p.speedup, 2)}×<small class="${p.same ? 'dim' : 'rose'}">${
        p.same ? t('一致', 'Equal') : t('不同', 'Changed')
      }</small></span>`
      return readonly ? '<div class="pair">' + inner + '</div>' : button('pair:' + index, inner, 'pair')
    }).join('')
  }</div>`
}
function planner(s, batch) {
  const k = s.stats.saved_ms
  const startup = (s.draft_load_ms || 0) + (s.warmup_ms.B || 0)
  const breakeven = k > 0 ? Math.floor(startup / k) + 1 : null
  const allowed = s.stats.verdict === 'faster' && s.status === 'done'
  return `<section class="card block planner">
    <div class="row-head">${subTitle('time', t('批次回本估算', 'Batch break-even'))}
    <label class="flex">${
    t('请求数', 'Requests')
  } <input class="batch" type="number" min="1" max="100000" value="${batch}" data-cost="${startup}" data-saved="${k}"></label></div>
    <div class="plan-text">
      ${kv(t('额外准备', 'Extra setup'), ms(startup))}
      ${
    kv(t('预计回本', 'Break-even'), breakeven ? breakeven + t(' 条', ' requests') : t('未回本', 'No savings'))
  }
      ${kv(t('预计净节省', 'Net time saved'), `<span class="net">${ms(batch * k - startup)}</span>`)}
    </div>
    ${
    note(
      (allowed ? '' : t('结果未达到推荐条件。', 'No recommendation. ')) +
        t(
          '假设 A 已预热。准备成本为本次草稿加载和 B 的一次预热。两组计时期间均保留草稿权重。仅适用于同类输入。',
          'Assumes a warm A. Setup is draft loading plus one B warmup. Both timed arms keep draft weights resident. Same workload only.',
        ),
    )
  }
    </section>`
}
