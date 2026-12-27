// Bundled offline. This entry point never imports the HTTP/SSE application.
import { en, switchLanguage, t } from '../mlx_hud/web/copy.js'
import { mountGlass } from '../mlx_hud/web/glass.js'
import { examples, mountReplay } from '../mlx_hud/web/replay.js'
const el = (id) => document.getElementById(id)
const { studies, traces } = JSON.parse(el('measurements').textContent)
const app = mountReplay(el('viewer'), examples(studies, traces))
mountGlass(el('viewer'), '.card')
function words() {
  document.documentElement.lang = en ? 'en' : 'zh-CN'
  el('subtitle').textContent = t('离线回放', 'Offline replay')
  el('lang').textContent = en ? '中文' : 'English'
  el('summary').textContent = t('怎么看时间轴？', 'How to read the timeline')
  el('method').textContent = t(
    '两次实测的起点对齐为 0。斜线段表示等待首个 Token，后面的刻线标记生成时刻。起始画面停在较快一组完成的瞬间。拖动时间轴可查看同一时刻的累计 Token 数。',
    'Both measurements start at zero. Hatching marks the wait for the first token. Ticks mark generation steps. The initial cursor sits at the faster finish. Scrub to compare how many tokens each run had produced by then.',
  )
  el('local').textContent = t(
    '打开含完整配对的 MLX HUD JSON 导出文件（最多 32 MiB）可检查自己的结果。文件仅在当前页面解析，刷新即清空。这个回放器不运行模型。',
    'Open an MLX HUD JSON export with complete pairs (up to 32 MiB) to inspect your own runs. Files stay in this page until reload. No model runs here.',
  )
  el('privacy').textContent = t('本地文件 · 无需联网', 'Local file · Works offline')
}
el('lang').onclick = () => {
  switchLanguage()
  words()
  app.redraw()
}
words()
