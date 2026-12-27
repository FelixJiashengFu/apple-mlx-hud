# 液态玻璃 · Liquid glass

[English below](#english)

![Mac 窗口。背景线条在面板边缘弯折，在面板内部散开。](glass.png)

面板由 [`glass.js`](../mlx_hud/web/glass.js) 和 [`glass.css`](../mlx_hud/web/glass.css) 绘制，MIT 许可，无依赖，不加载外部资源。

- **折射**。每块面板按一块边缘收圆的平板玻璃计算。光线以折射率 1.5 穿过边缘，偏移后再取背景颜色，红绿蓝的偏移略有不同。WebKit 接受 `backdrop-filter: url(#svg)` 却不绘制任何东西，桌面版正好使用 WebKit，所以这里用 WebGL2 完成。
- **不干扰测量**。画布只在布局变化时重绘，收 Token 时不重绘。请求计时期间，顶栏和浮层的背景模糊也会关闭。
- **跟随系统**。系统开启“降低透明度”或“增强对比度”时显示纯色。可在「设置 → 外观」里只为本应用改成液态玻璃或纯色。
- **迷你窗**。macOS 26 及以上使用系统的 `NSGlassEffectView`，较早的系统使用 `NSVisualEffectView`。系统材质始终服从系统的透明度设置。

浏览器不支持 WebGL2 时，面板退回半透明底色，功能不变。面板只折射应用自己的背景，顶栏和浮层对滚动内容只做模糊，不做折射。

## 在其他页面使用

```html
<style>
  body { position: relative; isolation: isolate }
  #glass { position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1; pointer-events: none }
</style>
<main><section class="card" style="border-radius: 24px">…</section></main>
<script type="module">
  import { mountGlass } from './glass.js'
  const glass = mountGlass(document.querySelector('main'), '.card')
  // 面板移动但页面尺寸没变时调用。位置没变则不会重绘。
  glass.refresh()
</script>
```

检查：`python3 tests/ui_glass.py`

## English

Panels are drawn by [`glass.js`](../mlx_hud/web/glass.js) and [`glass.css`](../mlx_hud/web/glass.css). MIT, no dependencies, nothing loaded from elsewhere.

- **Refraction.** Each panel is a flat slab with a rounded-off rim. Rays bend at the rim with an index of 1.5, and the backdrop is sampled where they land, slightly apart for red, green and blue. WebKit accepts `backdrop-filter: url(#svg)` but draws nothing. The Mac app runs on WebKit, so this uses WebGL2.
- **Out of the way of measurements.** The canvas is redrawn when the layout changes, not when tokens arrive. While a request is timed, the blur behind the bar and sheets is off as well.
- **Follows the system.** Panels are solid when macOS reduces transparency or increases contrast. **Settings → Appearance** overrides this for the app only.
- **Compact window.** Uses the system's `NSGlassEffectView` on macOS 26 and later, `NSVisualEffectView` before that. System materials always follow the system's transparency setting.

Without WebGL2, panels fall back to a translucent fill. Panels refract the app's own backdrop. The bar and sheets blur the content that scrolls beneath them, without bending it.

To use it elsewhere, copy `glass.js` and the snippet above. Call `refresh()` when a panel moved but the page kept its size. Nothing is redrawn if no panel moved.
