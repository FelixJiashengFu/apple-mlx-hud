// Liquid glass for a profiler. No dependencies, MIT like the rest of the project.
//
// WebKit accepts `backdrop-filter: url(#svg)` but draws nothing, so the panels are refracted in
// WebGL2 instead. One canvas lies under the page and scrolls with it. It is drawn when the layout
// changes and never while tokens arrive: a HUD that animates its own GPU load measures itself.

const VERTEX = `#version 300 es
void main() {
  vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  gl_Position = vec4(p * 2. - 1., 0., 1.);
}`

const FRAGMENT = `#version 300 es
precision highp float;
uniform vec2 page;    // CSS pixels
uniform float ratio;  // device pixels per CSS pixel
uniform vec4 box;     // center, half size
uniform float radius;
uniform int pass;     // 0 scene, 1 shadow, 2 glass
out vec4 color;

const vec3 MINT = vec3(.20, .86, .66), SKY = vec3(.25, .56, 1.), VIOLET = vec3(.56, .42, 1.);
const float PERIOD = 640., BEVEL = 20., INDEX = 1.5;

// The backdrop is a function, not a texture. "soft" widens every line, which gives an exact blur.
vec3 scene(vec2 p, float soft) {
  float w = max(page.x, 760.);
  float x = p.x / w;
  vec3 c = mix(vec3(.034, .046, .066), vec3(.022, .029, .043), clamp(p.y / 1500., 0., 1.));
  float cell = floor(p.y / PERIOD);
  for (float k = cell - 1.; k <= cell + 1.; k++) {
    float side = mod(k, 2.);
    float at = k * PERIOD + 330. + 190. * sin(x * 3.1 + k * 2.4 + .5) - 230. * (x - .5) * (1. - 2. * side);
    vec3 hue = mix(mix(SKY, MINT, smoothstep(.1, .75, x)), mix(VIOLET, SKY, x), side);
    float far = (p.y - at) / 230.;
    c += hue * .105 * exp(-far * far);
    float open = 28. * length(vec2(sin(x * 2.6 + k * 1.7 + .4), .24));
    for (float i = -5.; i <= 5.; i++) {
      float y = at + i * open + 9. * sin(x * 9. + i * .55 + k);
      float width = 1.1 + soft;
      float d = (p.y - y) / width;
      c += hue * (.28 - .033 * abs(i)) * min(1., 2.6 / width) * exp(-d * d);
    }
  }
  return c;
}

float edge(vec2 p, vec2 half_, float r) {
  vec2 q = abs(p) - half_ + r;
  return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r;
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, page.y * ratio - gl_FragCoord.y) / ratio;
  // Half a level of noise hides banding in the dark gradients.
  float grain = (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - .5) / 255.;
  if (pass == 0) {
    color = vec4(scene(p, 0.) + grain, 1.);
    return;
  }
  vec2 q = p - box.xy;
  if (pass == 1) {
    float d = edge(q - vec2(0., 9.), box.zw, radius);
    color = vec4(0., 0., 0., .28 * exp(-max(d, 0.) * max(d, 0.) / 420.));
    return;
  }
  float d = edge(q, box.zw, radius);
  float cover = clamp(.5 - d * ratio, 0., 1.);
  if (cover == 0.) discard;
  vec2 e = vec2(.5, 0.);
  vec2 n = vec2(edge(q + e.xy, box.zw, radius) - edge(q - e.xy, box.zw, radius),
                edge(q + e.yx, box.zw, radius) - edge(q - e.yx, box.zw, radius));
  n /= max(length(n), 1e-4);

  // A flat slab whose rim falls away as a squircle. Snell's law gives the sideways shift of a ray
  // that enters at this slope and crosses the slab.
  float bevel = min(BEVEL, min(box.z, box.w));
  float t = clamp(-d / bevel, 0., 1.), u = 1. - t;
  float slope = u * u * u / pow(max(1. - u * u * u * u, 1e-3), .75);
  float into = atan(slope), through = asin(sin(into) / INDEX);
  vec2 shift = -n * 46. * tan(into - through);
  float soft = mix(.3, 12., smoothstep(.2, 1., t));
  vec3 bent = vec3(scene(p + shift * .93, soft).r, scene(p + shift, soft).g, scene(p + shift * 1.08, soft).b);

  vec3 body = mix(bent * 1.75, vec3(.078, .100, .133), mix(.22, .52, smoothstep(0., .9, t)));
  float lit = dot(n, normalize(vec2(-.55, -.84)));
  float rim = exp(-max(-d - .4, 0.) * 1.15);
  body += rim * (.10 + .50 * pow(max(lit, 0.), 2.) + .24 * pow(max(-lit, 0.), 3.));
  body += u * u * (.030 + .035 * max(lit, 0.));
  color = vec4((body + grain) * cover, cover);
}`

const LIMIT = 6e6 // Device pixels. Tall pages lose resolution, not memory.
const CALM = ['(prefers-reduced-transparency: reduce)', '(prefers-contrast: more)']
const asks = (query) => globalThis.matchMedia(query).matches

/** What the reader chose: `auto` follows the system's transparency and contrast settings. */
export function material() {
  try {
    const saved = localStorage.getItem('material')
    return ['glass', 'solid'].includes(saved) ? saved : 'auto'
  } catch {
    return 'auto' // File viewers may disable storage.
  }
}
export const systemPrefersSolid = () => CALM.some(asks)

function build(gl) {
  const program = gl.createProgram()
  for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const shader = gl.createShader(type)
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(program, shader)
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null
  gl.useProgram(program)
  gl.bindVertexArray(gl.createVertexArray())
  const at = {}
  for (const name of ['page', 'ratio', 'box', 'radius', 'pass']) at[name] = gl.getUniformLocation(program, name)
  return at
}

function layer(root, select) {
  const canvas = document.createElement('canvas')
  const gl = canvas.getContext('webgl2', { alpha: false, antialias: false, powerPreference: 'low-power' })
  let at = gl && build(gl)
  if (!at) return null
  canvas.id = 'glass'
  canvas.setAttribute('aria-hidden', 'true')
  document.body.prepend(canvas)
  let drawn = '', frame = 0

  function draw() {
    frame = 0
    const w = canvas.clientWidth, h = canvas.clientHeight
    if (!w || !h || !at) return
    const top = canvas.getBoundingClientRect()
    const panels = [...root.querySelectorAll(select)].map((el) => {
      const b = el.getBoundingClientRect()
      const r = Math.min(parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0, b.width / 2, b.height / 2)
      return [b.left - top.left, b.top - top.top, b.width, b.height, r].map((v) => Math.round(v * 2) / 2)
    }).filter(([, , width, height]) => width && height)
    const dpr = globalThis.devicePixelRatio || 1
    const key = [w, h, dpr, panels].join()
    if (key === drawn) return
    drawn = key
    canvas.dataset.draws = Number(canvas.dataset.draws || 0) + 1
    const ratio = Math.min(dpr, Math.sqrt(LIMIT / (w * h)))
    canvas.width = Math.round(w * ratio)
    canvas.height = Math.round(h * ratio)
    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.uniform2f(at.page, w, canvas.height / ratio)
    gl.uniform1f(at.ratio, ratio)
    gl.uniform1i(at.pass, 0)
    gl.disable(gl.BLEND)
    gl.disable(gl.SCISSOR_TEST)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
    gl.enable(gl.BLEND)
    gl.enable(gl.SCISSOR_TEST)
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
    // Every shadow goes down before any glass, so neighbours never darken each other.
    for (const [pass, reach] of [[1, 60], [2, 1]]) {
      gl.uniform1i(at.pass, pass)
      for (const [x, y, width, height, r] of panels) {
        gl.uniform4f(at.box, x + width / 2, y + height / 2, width / 2, height / 2)
        gl.uniform1f(at.radius, r)
        gl.scissor(
          Math.floor((x - reach) * ratio),
          Math.floor(canvas.height - (y + height + reach) * ratio),
          Math.ceil((width + 2 * reach) * ratio),
          Math.ceil((height + 2 * reach) * ratio),
        )
        gl.drawArrays(gl.TRIANGLES, 0, 3)
      }
    }
  }
  const refresh = () => {
    if (!frame) frame = requestAnimationFrame(draw)
  }
  const sizes = new ResizeObserver(refresh)
  sizes.observe(canvas)
  sizes.observe(root)
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault()
    at = null
  })
  canvas.addEventListener('webglcontextrestored', () => {
    at = build(gl)
    drawn = ''
    refresh()
  })
  return {
    refresh,
    destroy() {
      cancelAnimationFrame(frame)
      sizes.disconnect()
      canvas.remove()
      gl.getExtension('WEBGL_lose_context')?.loseContext()
    },
  }
}

/** Refract the page backdrop through every element under `root` that matches `select`. */
export function mountGlass(root, select) {
  const style = document.documentElement.classList
  let active = null
  function apply() {
    const choice = material()
    const solid = choice === 'solid' || (choice === 'auto' && systemPrefersSolid())
    style.toggle('solid', solid)
    if (solid) {
      active?.destroy()
      active = null
    } else {
      active ??= layer(root, select)
      active?.refresh()
    }
    style.toggle('glass', Boolean(active))
  }
  for (const query of CALM) globalThis.matchMedia(query).addEventListener('change', apply)
  apply()
  return {
    refresh: () => active?.refresh(),
    choose(value) {
      try {
        localStorage.setItem('material', value)
      } catch { /* Not saved. The current choice stays. */ }
      apply()
    },
  }
}

const FLOW = 380
const places = new Map()
/**
 * Lay a lens under the current item of a group. When the selection changed it flows from the last
 * place, and carries on if the markup is replaced meanwhile. After a resize it just moves.
 */
export function glide(group, key) {
  group?.querySelector(':scope > .lens')?.remove()
  const on = group?.querySelector('[aria-current],[aria-pressed=true]')
  if (!on?.offsetWidth) {
    places.delete(key)
    return
  }
  const lens = document.createElement('span')
  lens.className = 'lens'
  const to = { left: on.offsetLeft, top: on.offsetTop, width: on.offsetWidth, height: on.offsetHeight }
  const px = (box) => Object.fromEntries(Object.entries(box).map(([k, v]) => [k, v + 'px']))
  Object.assign(lens.style, px(to))
  group.prepend(lens)
  const item = [...on.parentNode.children].indexOf(on)
  const last = places.get(key), now = performance.now()
  const { from, since } = last && last.item !== item ? { from: last.box, since: now } : last || {}
  places.set(key, { item, box: to, from, since })
  if (!from || now - since >= FLOW || asks('(prefers-reduced-motion: reduce)')) return
  const left = Math.min(from.left, to.left)
  const right = Math.max(from.left + from.width, to.left + to.width)
  const stretched = { ...to, left, width: right - left, top: to.top + 1.5, height: to.height - 3 }
  lens.animate(
    [{ ...px(from), easing: 'ease-in' }, { ...px(stretched), offset: .36, easing: 'cubic-bezier(.2,1.5,.45,1)' }, px(to)],
    FLOW,
  ).currentTime = now - since
}
