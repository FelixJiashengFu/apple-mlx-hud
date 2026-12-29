import { longestGaps, steps, timeline } from '../mlx_hud/web/timeline.js'
import { points } from '../mlx_hud/web/charts.js'

function equal(actual, expected) {
  if (JSON.stringify(actual) !== JSON.stringify(expected)) {
    throw Error(`Expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`)
  }
}

Deno.test('alignment keeps recorded units, simultaneous steps and the final tail', () => {
  const a = { stamps: [80, 100, 100, 102], duration_ms: 104 }
  const b = { stamps: [10, 15, 20], duration_ms: 21 }
  const elapsed = timeline({ a, b }, false)
  equal([elapsed.firstFinish, elapsed.end], [21, 104])
  equal(elapsed.step(100, -1), 80)
  equal(elapsed.step(100, 1), 102)
  equal(elapsed.step(101.4, -1), 100)
  equal(elapsed.step(0, -1), 0)
  equal(elapsed.step(104, 1), 104)
  const relative = timeline({ a, b }, true)
  equal([relative.firstFinish, relative.end], [11, 24])
  equal(relative.rows[0].stamps, [0, 20, 20, 22])
  equal(steps(relative.rows[0].stamps, 20), 3)
  equal(relative.step(11, 1), 20)
  equal(relative.rows[0].gapTime, 20)
  equal(a.stamps, [80, 100, 100, 102])
  equal(longestGaps(b.stamps, 2).map((v) => v.n), [2, 3])
})

Deno.test('rounded single-token measurements have no fictitious gap or negative tail', () => {
  const a = { stamps: [30.0004], duration_ms: 30 }
  const line = timeline({ a, b: a }, true)
  equal(line.rows[0].gap, undefined)
  equal(line.end, 0)
  equal(line.step(0, 1), 0)
  equal(line.step(0, -1), 0)
  equal(steps(line.rows[0].stamps, 0), 1)
})

Deno.test('incremental metrics follow the original window formula over 4096 steps', () => {
  for (const kind of ['speed', 'gap', 'memory']) {
    for (const draft of [true, false]) {
      const row = { stamps: [], samples: [], draft }
      const expected = []
      let left = 0
      for (let i = 0; i < 4096; i++) {
        const x = (row.stamps.at(-1) ?? 722) + [0, .02, 2, 8, 24, 18, 146][i % 7]
        row.stamps.push(x)
        const n = i + 1
        if (kind === 'memory' && n % 8 === 0) {
          row.samples.push([n, n * 2 ** 20])
          expected.push({ x, y: n / 1024, n })
        } else if (kind === 'gap' && i) expected.push({ x, y: x - row.stamps[i - 1], n })
        else if (kind === 'speed' && i) {
          while (left < i - 1 && x - row.stamps[left + 1] >= 135) left++
          const span = x - row.stamps[left]
          if (span >= (draft ? 12 : 1)) expected.push({ x, y: 1000 * (i - left) / span, n })
        }
        if (n % 8 === 0) {
          const result = points(row, kind)
          equal(result.length, expected.length)
          equal(result.at(-1), expected.at(-1))
        }
      }
      equal(points(row, kind), expected)
      row.stamps = []
      row.samples = []
      equal(points(row, kind), [])
    }
  }
})
