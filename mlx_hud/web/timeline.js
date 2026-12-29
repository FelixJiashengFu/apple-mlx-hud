// Only the time origin changes. Raw stamps, first-token waits and totals remain intact.
export function longestGaps(stamps, count = 1) {
  const top = []
  for (let i = 1; i < stamps.length; i++) {
    const gap = stamps[i] - stamps[i - 1]
    if (top.length === count && gap <= top.at(-1).gap) continue
    top.push({ n: i + 1, gap, time: stamps[i] })
    top.sort((a, b) => b.gap - a.gap)
    if (top.length > count) top.pop()
  }
  return top
}

export function steps(stamps, at) {
  let lo = 0, hi = stamps.length
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (stamps[mid] <= at) lo = mid + 1
    else hi = mid
  }
  return lo
}

export function timeline(pair, alignFirst) {
  const rows = [pair.a, pair.b].map((r) => {
    const origin = alignFirst ? r.stamps[0] : 0
    const stamps = origin ? r.stamps.map((s) => s - origin) : r.stamps
    const duration = Math.max(0, r.duration_ms - origin)
    const gap = longestGaps(r.stamps)[0]
    return { r, stamps, duration, gap, gapTime: gap && stamps[gap.n - 1] }
  })
  const durations = rows.map((row) => row.duration)
  const end = Math.max(...durations)
  // The ledger rounds duration to 3 decimal places and stamps to 4.
  const marks = [
    ...new Set([0, ...durations, ...rows.flatMap((row) => row.stamps.map((s) => Math.min(s, row.duration)))]),
  ].sort((x, y) => x - y)
  return {
    rows,
    end,
    firstFinish: Math.min(...durations),
    step(at, direction) {
      const i = steps(marks, at)
      if (direction > 0) return marks[i] ?? end
      return marks[marks[i - 1] === at ? i - 2 : i - 1] ?? 0
    },
  }
}
