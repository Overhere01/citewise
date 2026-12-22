"""Builds a poster: 64 stock festival posters blended to their exact mean
(layer k at opacity 1/k), with sharp type laid over the blur."""
import os
import random

random.seed(7)
W, H = 400, 600
N = 64
ACTS = ["THE SUNSETS", "NEON HEARTS", "DJ ECHO", "GOLDEN HOUR", "WILD COAST",
        "LUNA PARK", "THE VIBES", "STATIC BLOOM", "SUMMER CLUB", "MIDNIGHT"]
TITLES = ["SUMMER FEST", "SOUNDWAVE", "SUNSET BEATS", "HARMONY", "ECHOES",
          "VIBES FEST", "GOLDEN SOUNDS", "ELECTRIC SKY"]

def hsl(h, s, l):
    return f"hsl({h:.0f},{s:.0f}%,{l:.0f}%)"

defs, layers = [], []
for k in range(1, N + 1):
    h1 = random.uniform(-20, 40) % 360   # orange / pink top or bottom
    h2 = random.uniform(260, 330)        # purple / magenta
    top, bot = (h2, h1) if random.random() < 0.7 else (h1, h2)
    gid = f"g{k}"
    defs.append(
        f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{hsl(top, 80, random.uniform(20, 45))}"/>'
        f'<stop offset="1" stop-color="{hsl(bot, 90, random.uniform(50, 65))}"/>'
        f'</linearGradient>')
    cx = 200 + random.gauss(0, 12)
    cy = random.uniform(220, 300)
    r = random.uniform(70, 110)
    title = random.choice(TITLES)
    ty = random.uniform(90, 130)
    acts = random.sample(ACTS, 3)
    ly = random.uniform(440, 490)
    parts = [
        f'<rect width="{W}" height="{H}" fill="url(#{gid})"/>',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{hsl(random.uniform(30, 55), 100, 65)}"/>',
        f'<rect y="{cy + r * 0.3:.1f}" width="{W}" height="{H}" fill="{hsl(random.uniform(250, 290), 50, 15)}" opacity="0.85"/>',
        f'<text x="200" y="{ty:.1f}" text-anchor="middle" font-family="Helvetica, Arial" '
        f'font-weight="800" font-size="{random.uniform(40, 54):.0f}" fill="#fff">{title}</text>',
    ]
    for i, a in enumerate(acts):
        parts.append(f'<text x="200" y="{ly + i * 28:.1f}" text-anchor="middle" '
                     f'font-family="Helvetica, Arial" font-weight="700" font-size="20" fill="#fff">{a}</text>')
    layers.append(f'<g opacity="{1 / k:.4f}">' + "".join(parts) + "</g>")

MONO = "Menlo, 'DejaVu Sans Mono', monospace"
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>
{"".join(defs)}
<filter id="lens" x="-5%" y="-5%" width="110%" height="110%">
  <feGaussianBlur stdDeviation="2.2"/>
</filter>
<filter id="grain" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="3"/>
  <feColorMatrix values="0 0 0 0 0.5  0 0 0 0 0.5  0 0 0 0 0.5  0 0 0 0.10 0"/>
</filter>
<radialGradient id="falloff" cx="0.5" cy="0.45" r="0.75">
  <stop offset="0.55" stop-color="#000" stop-opacity="0"/>
  <stop offset="1" stop-color="#000" stop-opacity="0.55"/>
</radialGradient>
</defs>
<g filter="url(#lens)">
{"".join(layers)}
</g>
<rect width="{W}" height="{H}" fill="url(#falloff)"/>
<text x="24" y="40" font-family="{MONO}" font-size="12.5" fill="#f4f1ff">{N} stock festival posters,</text>
<text x="24" y="57" font-family="{MONO}" font-size="12.5" fill="#f4f1ff">blended into their average.</text>
<text x="22" y="528" font-family="{MONO}" font-weight="700" font-size="44" fill="#ffffff" letter-spacing="-1.5">antialgorithm</text>
<text x="24" y="556" font-family="{MONO}" font-size="12.5" fill="#f4f1ff">names this picture first, then leaves it.</text>
<text x="24" y="580" font-family="{MONO}" font-size="11.5" fill="#ffd37a">npx skills add mankidev/antialgorithm</text>
</svg>'''

import subprocess, base64, io
import numpy as np
from PIL import Image
ghost_svg = svg.split('<text x="24" y="40"')[0] + "</svg>"
open("/tmp/antialgorithm-ghost.svg", "w").write(ghost_svg)
png = subprocess.run(["rsvg-convert", "-z", "1.5", "/tmp/antialgorithm-ghost.svg"],
                     capture_output=True, check=True).stdout
img = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(np.float32)
rng = np.random.default_rng(11)
lum = img.mean(axis=2, keepdims=True) / 255
noise = rng.normal(0, 1, img.shape[:2])[..., None] * (4 + 8 * (1 - lum))  # more grain in shadows
img = np.clip(img + noise, 0, 255).astype(np.uint8)
buf = io.BytesIO(); Image.fromarray(img).save(buf, "JPEG", quality=72)
b64 = base64.b64encode(buf.getvalue()).decode()
texts = svg[svg.index('<text x="24" y="40"'):]
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">\n'
       f'<image width="{W}" height="{H}" href="data:image/jpeg;base64,{b64}"/>\n' + texts)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "antialgorithm-poster.svg")
open(out, "w").write(svg)
print(out, len(svg) // 1024, "KB")
