"""Renders every picture the landing page uses from the FDA Food Code PDF
(a US government work, public domain): the six hero layers in a landscape
(d) and a portrait (m) cut, the answer-reel stills and the share image.

Run from the repo root with the project's Python (it has pypdfium2 and Pillow):

    .venv/bin/python site/scripts/make_media.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
PDF = ROOT / "data/raw/fda-food-code-2026.pdf"
OUT = ROOT / "site/public"

INK = (7, 9, 13)          # page ground, matches --color-ink
MARK = (255, 222, 74)     # highlighter, matches --color-mark

CUTS = {"d": (2688, 1520), "m": (1080, 2160)}

doc = pdfium.PdfDocument(str(PDF))
N_PAGES = len(doc)


# ---------------------------------------------------------------- rendering

def render(i: int, height: int) -> Image.Image:
    """Page i (0-based) rendered to the given pixel height."""
    page = doc[i]
    _, h = page.get_size()
    return page.render(scale=height / h).to_pil().convert("RGB")


def line_boxes(i: int, needle: str, lines: int = 1) -> list[tuple[float, float, float, float]]:
    """Boxes (l, top, r, bottom in PDF points from the top) of the whole
    text lines starting at the first match of `needle` on page i."""
    page = doc[i]
    _, ph = page.get_size()
    tp = page.get_textpage()
    text = tp.get_text_range()
    at = text.find(needle)
    if at < 0:
        raise SystemExit(f"'{needle}' not found on page {i + 1}")
    start = text.rfind("\n", 0, at) + 1
    boxes = []
    pos = start
    for _ in range(lines):
        end = text.find("\r", pos)
        end = len(text) if end < 0 else end
        ls, ts, rs, bs = [], [], [], []
        for c in range(pos, end):
            if text[c].isspace():
                continue
            l, b, r, t = tp.get_charbox(c)
            ls.append(l); rs.append(r); ts.append(ph - t); bs.append(ph - b)
        if ls:
            boxes.append((min(ls), min(ts), max(rs), max(bs)))
        pos = text.find("\n", end) + 1
        if pos <= 0:
            break
    return boxes


def highlighted(i: int, height: int, needle: str, lines: int = 1) -> tuple[Image.Image, list]:
    """Page i with the matched lines marked in highlighter, as a pen would."""
    img = render(i, height)
    _, ph = doc[i].get_size()
    s = height / ph
    mark = Image.new("RGB", img.size, (255, 255, 255))
    d = ImageDraw.Draw(mark)
    px = []
    for l, t, r, b in line_boxes(i, needle, lines):
        pad = (b - t) * 0.28
        box = (l * s - pad * s, t * s - pad * s, r * s + pad * s, b * s + pad * s)
        d.rectangle(box, fill=MARK)
        px.append(box)
    return ImageChops.multiply(img, mark), px


def with_shadow(page: Image.Image, blur: int, alpha: int = 150) -> Image.Image:
    """RGBA page with a soft drop shadow around it."""
    pad = blur * 3
    w, h = page.size
    out = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle((pad, pad + blur // 2, pad + w, pad + h + blur // 2), fill=(0, 0, 0, alpha))
    out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(blur)))
    out.paste(page.convert("RGBA"), (pad, pad))
    return out


def place(canvas: Image.Image, sprite: Image.Image, cx: float, cy: float, angle: float = 0) -> None:
    if angle:
        sprite = sprite.rotate(angle, resample=Image.BICUBIC, expand=True)
    canvas.alpha_composite(sprite, (int(cx - sprite.width / 2), int(cy - sprite.height / 2)))


def dim(img: Image.Image, k: float) -> Image.Image:
    return ImageEnhance.Brightness(img).enhance(k)


# ---------------------------------------------------------------- the stack

THUMB_CACHE: dict[int, Image.Image] = {}


def thumb(i: int, h: int) -> Image.Image:
    key = (i, h)
    if key not in THUMB_CACHE:
        THUMB_CACHE[key] = render(i, h)
    return THUMB_CACHE[key]


def layer_wall(W: int, H: int) -> Image.Image:
    """Every page of the Food Code, small, in reading order, dim: the corpus."""
    img = Image.new("RGBA", (W, H), INK + (255,))
    cols = 48 if W > H else 24
    gap = 0.18
    cw = W / (cols + gap)
    th = int(cw * (1 - gap) * 11 / 8.5)
    rows = int(H / (th + cw * gap)) + 1
    x0 = cw * gap
    for k in range(cols * rows):
        r, c = divmod(k, cols)
        page = thumb(k % N_PAGES, th)
        page = dim(page, 0.20 + 0.06 * ((k * 7919) % 5) / 4)
        img.paste(page, (int(x0 + c * cw), int(cw * gap + r * (th + cw * gap))))
    # Light falls off toward the edges.
    v = Image.radial_gradient("L").resize((W, H))
    v = v.point(lambda p: int(min(255, p * 1.15)))
    black = Image.new("RGBA", (W, H), INK + (255,))
    return Image.composite(black, img, v)


def layer_page91(W: int, H: int) -> tuple[Image.Image, dict]:
    """Page 91, the cited page, with the poultry rule marked."""
    ph = int(H * (0.80 if W > H else 0.56))
    page, boxes = highlighted(90, ph, "(165", lines=2)
    sprite = with_shadow(page, blur=max(18, ph // 40), alpha=170)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx, cy = W / 2, H * (0.49 if W > H else 0.40)
    place(img, sprite, cx, cy)
    # Where the highlight sits on the canvas, for the record.
    pad = (sprite.width - page.width) / 2
    left = cx - sprite.width / 2 + pad
    top = cy - sprite.height / 2 + pad
    mark = [(round((left + b[0]) / W, 3), round((top + b[1]) / H, 3), round((left + b[2]) / W, 3), round((top + b[3]) / H, 3)) for b in boxes]
    return img, {"page_box": [round(left / W, 3), round(top / H, 3), round((left + page.width) / W, 3), round((top + page.height) / H, 3)], "mark": mark}


def scatter(W: int, H: int, n: int, y0: float, y1: float, size: tuple[float, float], bright: float, blur: float, seed: int, spread=(0.0, 1.0)) -> Image.Image:
    rnd = random.Random(seed)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for _ in range(n):
        ph = int(H * rnd.uniform(*size))
        page = dim(thumb(rnd.randrange(N_PAGES), ph), bright * rnd.uniform(0.85, 1.05))
        sprite = with_shadow(page, blur=max(6, ph // 30), alpha=200)
        if blur:
            sprite = sprite.filter(ImageFilter.GaussianBlur(blur))
        place(img, sprite, W * rnd.uniform(*spread), H * rnd.uniform(y0, y1), rnd.uniform(-28, 28))
    return img


def layer_heap(W: int, H: int) -> Image.Image:
    """A heap of loose pages across the lower third; page 91 rises from behind it."""
    tall = W < H
    return scatter(W, H, 34 if not tall else 26, 0.90 if not tall else 0.86, 1.08, (0.22, 0.34) if not tall else (0.12, 0.18), 0.62, 0, 3, (-0.05, 1.05))


def layer_edges(W: int, H: int) -> Image.Image:
    """Two big pages close to the lens, out of focus, closing in from the sides."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tall = W < H
    ph = int(H * (1.15 if not tall else 0.62))
    # In the portrait cut the pages sit further out, so page 91 stays clear.
    xs = (-0.06, 1.06) if not tall else (-0.42, 1.42)
    for i, (x, a, pg) in enumerate([(xs[0], 9, 61), (xs[1], -11, 233)]):
        page = dim(render(pg, ph), 0.42)
        sprite = with_shadow(page, blur=40, alpha=220).filter(ImageFilter.GaussianBlur(16))
        place(img, sprite, W * x, H * (0.55 if not tall else 0.5), a)
    return img


def layer_near(W: int, H: int) -> Image.Image:
    """A few pages nearer still, low in the frame."""
    tall = W < H
    return scatter(W, H, 7, 0.93, 1.1, (0.42, 0.55) if not tall else (0.22, 0.28), 0.34, 6, 11)


def layer_ground(W: int, H: int) -> Image.Image:
    """The nearest sheets, in shadow; an ink apron below hands over to the page."""
    img = scatter(W, H, 8, 1.0, 1.12, (0.5, 0.62) if W > H else (0.26, 0.32), 0.16, 10, 23, (-0.1, 1.1))
    # Fade into the ink over the bottom fifth, so the apron below has no seam.
    fade = Image.linear_gradient("L").resize((W, int(H * 0.22)))
    band = Image.new("RGBA", fade.size, INK + (255,))
    band.putalpha(fade)
    img.alpha_composite(band, (0, H - band.height))
    return img


# ---------------------------------------------------------------- reel stills

REEL = [
    # (0-based page, text to find, lines, file)
    (69, "(B) Unless wearing intact gloves", 2, "a1-polish"),
    (99, "(2) At 5", 1, "a2-cold"),
    (79, "shall be maintained by retaining", 2, "a3-shellfish"),
]


def still(i: int, needle: str, lines: int, name: str) -> None:
    W, H = 840, 1120
    page, boxes = highlighted(i, 2600, needle, lines)
    cy = (boxes[0][1] + boxes[-1][3]) / 2
    cx = page.width / 2
    # Crop a 3:4 window around the mark, a little wider than the text column.
    cw = page.width * 0.78
    ch = cw * H / W
    top = max(0, min(page.height - ch, cy - ch * 0.45))
    left = max(0, min(page.width - cw, cx - cw / 2))
    crop = page.crop((int(left), int(top), int(left + cw), int(top + ch))).resize((W, H), Image.LANCZOS)
    crop.save(OUT / f"media/cards/{name}.webp", quality=82)


def still_refusal() -> None:
    """The question the Food Code doesn't cover: the pages, and no mark on any."""
    W, H = 840, 1120
    img = Image.new("RGB", (W, H), INK)
    cols, gap = 6, 10
    tw = (W - gap * (cols + 1)) / cols
    th = int(tw * 11 / 8.5)
    k = 0
    for r in range(int(H / (th + gap)) + 1):
        for c in range(cols):
            img.paste(dim(thumb((k * 37) % N_PAGES, th), 0.38), (int(gap + c * (tw + gap)), int(gap + r * (th + gap))))
            k += 1
    img.save(OUT / "media/cards/a4-refusal.webp", quality=80)


# ---------------------------------------------------------------- main

def main() -> None:
    (OUT / "media/cards").mkdir(parents=True, exist_ok=True)
    notes = {}
    for cut, (W, H) in CUTS.items():
        (OUT / f"layers/{cut}").mkdir(parents=True, exist_ok=True)
        p91, info = layer_page91(W, H)
        layers = {
            "wall": layer_wall(W, H),
            "page": p91,
            "heap": layer_heap(W, H),
            "edges": layer_edges(W, H),
            "near": layer_near(W, H),
            "ground": layer_ground(W, H),
        }
        for name, im in layers.items():
            im.save(OUT / f"layers/{cut}/{name}.webp", quality=80, method=6)
        notes[cut] = info
        if cut == "d":
            flat = Image.new("RGBA", (W, H), INK + (255,))
            for name in ("wall", "page", "heap", "edges", "near", "ground"):
                flat.alpha_composite(layers[name])
            flat.convert("RGB").resize((1200, 679), Image.LANCZOS).crop((0, 25, 1200, 655)).save(OUT / "media/og.jpg", quality=84)
    for args in REEL:
        still(*args)
    still_refusal()
    (ROOT / "site/scripts/layout.json").write_text(json.dumps(notes, indent=2))
    print(json.dumps(notes, indent=2))


if __name__ == "__main__":
    main()
