"""Build the self-contained README artwork from the app mark and the published M2 pairs."""

import json
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/readme"
DATA = ROOT / "docs/benchmarks"
FONT = "Inter, -apple-system, BlinkMacSystemFont, Helvetica Neue, Arial, PingFang SC, Microsoft YaHei, sans-serif"
MONO = "SFMono-Regular, Menlo, Consolas, monospace"
MINT = "#63efbf"
BLUE = "#7bbfff"
WHITE = "#f3f7fb"
MUTED = "#a6b7c9"


def txt(x, y, body, size, fill=WHITE, weight=500, anchor="start", mono=False, spacing=0):
    family = MONO if mono else FONT
    return f'<text x="{x}" y="{y}" fill="{fill}" font-family="{family}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" letter-spacing="{spacing}">{escape(str(body))}</text>'


def save(file, w, h, title, body):
    content = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}">
<title>{escape(title)}</title>
{body}
</svg>
'''
    ET.fromstring(content)
    (OUT / file).write_text(content, encoding="utf-8")


def banner(lang):
    zh = lang == "zh"
    mark = ET.parse(ROOT / "mlx_hud/web/mark.svg").getroot()
    edges = [item.attrib["d"] for item in mark]
    tagline = (
        "在 Apple 芯片上分析本地模型推理" if zh else "Profile local inference on Apple silicon"
    )
    scene = [
        """<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="0.55"><stop stop-color="#101722"/><stop offset=".58" stop-color="#101e28"/><stop offset="1" stop-color="#09262b"/></linearGradient>
<radialGradient id="light"><stop stop-color="#24bd92" stop-opacity=".24"/><stop offset="1" stop-color="#35c9b3" stop-opacity="0"/></radialGradient>
<linearGradient id="front" x1=".4" y1="0" x2=".6" y2="1"><stop stop-color="#bcffe1"/><stop offset=".52" stop-color="#60f6c6"/><stop offset="1" stop-color="#26cda3"/></linearGradient>
<linearGradient id="fold" x1=".1" y1="0" x2=".8" y2="1"><stop stop-color="#10a98c"/><stop offset=".55" stop-color="#217b78"/><stop offset="1" stop-color="#2c9bad"/></linearGradient>
<pattern id="dots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.35" fill="#72cebf" opacity=".22"/></pattern>
<clipPath id="clip"><rect width="1200" height="250" rx="21"/></clipPath>
</defs>
<g clip-path="url(#clip)"><rect width="1200" height="250" fill="url(#bg)"/>
<ellipse cx="935" cy="112" rx="340" ry="280" fill="url(#light)"/>
<rect x="602" y="0" width="598" height="250" fill="url(#dots)"/>"""
    ]
    for i in range(22, 0, -1):
        x = 846 - 7.9 * i
        y = -6 + 3.9 * i
        opacity = 0.066 + 0.42 * (1 - i / 23) ** 2
        scene.append(
            f'<g transform="translate({x:.1f} {y:.1f}) scale(6.35)" stroke="{MINT if i < 9 else BLUE}" stroke-opacity="{opacity:.3f}" stroke-width=".19" fill="none">'
        )
        scene.extend(f'<path d="{d}"/>' for d in edges)
        scene.append("</g>")
    scene.append('<g transform="translate(846 -6) scale(6.35)">')
    for d, shade in zip(edges, ("front", "fold", "front", "fold"), strict=True):
        scene.append(f'<path fill="url(#{shade})" d="{d}"/>')
    scene.append(
        '</g><path d="M55 42h26" stroke="#61efbf" stroke-width="4" stroke-linecap="round"/>'
    )
    scene.extend(
        [
            txt(97, 48, "MLX-LM   /   METAL", 17, MUTED, 600, mono=True, spacing=1.7),
            txt(50, 143, "MLX", 85, WHITE, 750, spacing=-4.4),
            txt(236, 143, "HUD", 85, MINT, 750, spacing=-4.4),
            txt(55, 202, tagline, 29, WHITE, 530, spacing=-0.45),
            '</g><rect x=".8" y=".8" width="1198.4" height="248.4" rx="21" fill="none" stroke="#335459" stroke-width="1.6"/>',
        ]
    )
    save("wordmark-" + lang + ".svg", 1200, 250, "MLX HUD · " + tagline, "\n".join(scene))


def download(lang):
    title = "下载 macOS 版" if lang == "zh" else "Download for Mac"
    w = 386 if lang == "zh" else 428
    split = w - 130
    save(
        "download-" + lang + ".svg",
        w,
        68,
        title + " · arm64",
        f'''<rect width="{w}" height="68" rx="14" fill="{MINT}"/>
    <path d="M37 20v20m-9-8 9 9 9-9M23 39v8h28v-8" stroke="#07372a" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="3.5"/>
    {txt(65, 43, title, 24, "#092d26", 690)}
    <path d="M{split} 15v38" stroke="#239677" stroke-width="1.7"/>
    {txt(split + 65, 42, "ARM64", 22, "#104f3f", 650, "middle", True)}''',
    )


def latency(lang):
    pairs = json.loads((DATA / "prefix-changed.json").read_text())["pairs"]
    zh = lang == "zh"
    title = "同一份材料，四个不同问题" if zh else "One document, four different questions"
    ratios = [p["fresh"]["duration_ms"] / p["reuse"]["duration_ms"] for p in pairs]

    def x(ms):
        return 144 + ms / 12000 * 780

    scene = [
        """<rect x="1" y="1" width="1118" height="458" rx="19" fill="#10161f" stroke="#2b3645" stroke-width="2"/>""",
        txt(44, 55, title, 32, WHITE, 680, spacing=-0.65),
        txt(1072, 61, f"{median(ratios):.2f}×", 43, MINT, 700, "end", spacing=-1.4),
        txt(1072, 99, "配对加速比中位数" if zh else "Median paired speedup", 19, MUTED, 500, "end"),
        f'<circle cx="53" cy="91" r="8" fill="{BLUE}"/>',
        txt(72, 98, "完整预填" if zh else "Full prefill", 21, BLUE, 550),
        f'<path d="M233 81l10 10-10 10-10-10z" fill="{MINT}"/>',
        txt(254, 98, "复用前缀" if zh else "Prefix reuse", 21, MINT, 550),
        '<path d="M44 125H1076" stroke="#293542" stroke-width="1.5"/>',
    ]
    for sec in range(0, 13, 2):
        col = x(sec * 1000)
        scene.extend(
            [
                f'<path d="M{col:.2f} 146V391" stroke="#2b394a" stroke-width="1.35" stroke-dasharray="4 6"/>',
                txt(col, 423, f"{sec} s", 18, MUTED, 470, "middle", True),
            ]
        )
    for index, (pair, ratio) in enumerate(zip(pairs, ratios, strict=True)):
        assert pair["same"] and pair["fresh"]["check"] and pair["reuse"]["check"]
        a, b = pair["fresh"]["duration_ms"], pair["reuse"]["duration_ms"]
        left, right = x(b), x(a)
        y = 171 + index * 64
        scene.extend(
            [
                txt(44, y + 8, f"S{pair['question']:03d}", 23, WHITE, 560, mono=True),
                f'<path d="M{left + 101:.2f} {y}H{right - 108:.2f}" stroke="#465468" stroke-width="2.5"/>',
                f'<path d="M{left:.2f} {y - 10}l10 10-10 10-10-10z" fill="{MINT}"/>',
                txt(round(left + 17, 2), y + 7, f"{b / 1000:.2f} s", 20, MINT, 550, mono=True),
                txt(round(right - 16, 2), y + 7, f"{a / 1000:.2f} s", 20, BLUE, 550, "end", True),
                f'<circle cx="{right:.2f}" cy="{y}" r="8" fill="{BLUE}"/>',
                txt(1072, y + 8, f"{ratio:.2f}×", 23, WHITE, 590, "end", True),
            ]
        )
    scene.append(txt(1072, 423, "耗时比" if zh else "Speedup", 18, MUTED, 500, "end"))
    save("latency-" + lang + ".svg", 1120, 460, title, "\n".join(scene))


def replay_link(lang):
    label = "离线回放" if lang == "zh" else "Open replay"
    width = 220 if lang == "zh" else 252
    save(
        "try-" + lang + ".svg",
        width,
        68,
        label,
        f"""<rect x="1" y="1" width="{width - 2}" height="66" rx="13" fill="#142535" stroke="#456479" stroke-width="2"/>
    <path d="M29 20l22 14-22 14z" fill="{MINT}"/>
    {txt((width + 47) / 2, 43, label, 25, WHITE, 640, "middle")}""",
    )


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    for version in ["en", "zh"]:
        banner(version)
        download(version)
        replay_link(version)
        latency(version)
