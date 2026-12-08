"""Build the app logo and icons from the Wooden board's printed tiles.

Seven land tiles from apps/web/public/tiles/wood are cut into hexes and laid out as a small
island (the same arrangement as the old vector logo), with thin dark seams like the real
board. Icons put that island on a background; the in-app logo has none.

Usage: python3 -I scripts/make-wood-logo.py [--bg sea|table] [--out DIR] [--preview FILE]
"""

import argparse
import base64
import io
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
TILES = ROOT / 'apps/web/public/tiles/wood'
PUBLIC = ROOT / 'apps/web/public'
SS = 4  # supersampling for clean hex edges
SEAM = (29, 35, 33)

# Pointy-top axial offsets: centre, then clockwise from top-left.
LAYOUT = [
    ('fields', 0, 0),
    ('mountains', -0.5, -1),
    ('forest', 0.5, -1),
    ('hills', 1, 0),
    ('pasture', 0.5, 1),
    ('desert', -0.5, 1),
    ('forest', -1, 0),
]


def hex_points(cx, cy, r):
    return [(cx + r * math.cos(math.radians(60 * i - 90)), cy + r * math.sin(math.radians(60 * i - 90))) for i in range(6)]


def island(size, fill=0.84, seam=0.035):
    """The seven tiles on a transparent square of `size` px; the island spans `fill` of it."""
    S = size * SS
    w3 = math.sqrt(3)
    # Island is 3 hex widths across (3*sqrt3*r) and 4r tall; fit the larger.
    r = min(S * fill / (3 * w3), S * fill / 4)
    cx, cy = S / 2, S / 2
    out = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    under = Image.new('L', (S, S), 0)
    du = ImageDraw.Draw(under)
    centres = [(cx + dx * w3 * r, cy + dy * 1.5 * r) for _, dx, dy in LAYOUT]
    # Dark underlay a little larger than the hexes: it shows as seams and the outer rim.
    for x, y in centres:
        du.polygon(hex_points(x, y, r * (1 + seam)), fill=255)
    out.paste(Image.new('RGBA', (S, S), SEAM + (255,)), (0, 0), under)
    inner = r * (1 - seam * 0.6)
    for (land, _, _), (x, y) in zip(LAYOUT, centres):
        tile = Image.open(TILES / f'{land}.webp').convert('RGB')
        tw, th = int(round(w3 * inner)) + 2, int(round(2 * inner)) + 2
        tile = tile.resize((tw, th), Image.LANCZOS)
        # Soft wood shading: lighter at top-left, darker at bottom-right, like a lamp-lit board.
        grad = Image.linear_gradient('L').rotate(45, expand=True).resize((tw, th))
        light = Image.merge('RGB', [grad.point(lambda v: 255 - v // 7)] * 3)
        tile = ImageChops.multiply(tile, light)
        mask = Image.new('L', (S, S), 0)
        ImageDraw.Draw(mask).polygon(hex_points(x, y, inner), fill=255)
        layer = Image.new('RGBA', (S, S), (0, 0, 0, 0))
        layer.paste(tile, (int(round(x - tw / 2)), int(round(y - th / 2))))
        out.paste(layer, (0, 0), mask)
    return out.resize((size, size), Image.LANCZOS)


def sea_bg(size):
    # The sea picture is a photo: even out its light, then tile one 117x79 px wave repeat.
    src = Image.open(TILES / 'sea.webp').convert('RGB')
    a = np.asarray(src, dtype=float)
    blur = np.asarray(src.filter(ImageFilter.GaussianBlur(40)), dtype=float)
    flat = a * a.mean(axis=(0, 1)) / np.maximum(blur, 1)
    flat = Image.fromarray(np.clip(flat, 0, 255).astype(np.uint8))
    unit = flat.crop((40, 30, 40 + 117, 30 + 79))
    scale = size / 3 / unit.width
    unit = unit.resize((max(1, round(117 * scale)), max(1, round(79 * scale))), Image.LANCZOS)
    bg = Image.new('RGB', (size, size))
    for y in range(-unit.height // 2, size, unit.height):
        for x in range(-unit.width // 2, size, unit.width):
            bg.paste(unit, (x, y))
    return bg


def table_bg(size):
    # The board's own backdrop: radial #a8743d -> #6b4422.
    bg = Image.new('RGB', (size, size))
    px = bg.load()
    a, b = (0xA8, 0x74, 0x3D), (0x6B, 0x44, 0x22)
    for y in range(size):
        for x in range(size):
            d = min(1, math.hypot(x - size / 2, y - size * 0.4) / (size * 0.75))
            px[x, y] = tuple(int(a[i] + (b[i] - a[i]) * d) for i in range(3))
    return bg


def icon(size, bg, fill=0.84):
    base = (sea_bg if bg == 'sea' else table_bg)(size).convert('RGBA')
    isl = island(size, fill)
    # Drop shadow so the island sits on the background.
    sh = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    alpha = isl.split()[3].filter(ImageFilter.GaussianBlur(size / 60)).point(lambda v: v * 0.55)
    sh.putalpha(alpha)
    base.alpha_composite(sh, (int(size / 90), int(size / 60)))
    base.alpha_composite(isl)
    return base


def svg_wrap(png: Image.Image, view: int) -> str:
    buf = io.BytesIO()
    png.save(buf, 'WEBP', quality=90, method=6)
    data = base64.b64encode(buf.getvalue()).decode()
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'viewBox="0 0 {view} {view}"><image width="{view}" height="{view}" '
        f'href="data:image/webp;base64,{data}"/></svg>\n'
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bg', default='sea', choices=['sea', 'table'])
    ap.add_argument('--out', type=Path, default=PUBLIC)
    ap.add_argument('--preview', type=Path)
    args = ap.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)

    # In-app logo: island only, transparent, sized for 56 px at 3x.
    logo = island(192, fill=0.96)
    (out / 'logo.svg').write_text(svg_wrap(logo, 192))
    # Tab icon: a little tighter so it reads at 16-32 px.
    (out / 'favicon.svg').write_text(svg_wrap(icon(96, args.bg, fill=0.94), 96))
    icon(48, args.bg, fill=0.94).convert('RGB').save(out / 'favicon-48.png', optimize=True)
    icon(180, args.bg).convert('RGB').save(out / 'apple-touch-icon.png', optimize=True)
    icon(192, args.bg).convert('RGB').save(out / 'icon-192.png', optimize=True)
    icon(512, args.bg).convert('RGB').save(out / 'icon-512.png', optimize=True)
    # Maskable: launchers may crop to a circle, so keep the island inside the 80% safe zone.
    icon(512, args.bg, fill=0.66).convert('RGB').save(out / 'icon-maskable-512.png', optimize=True)
    (out / 'icon.svg').write_text(svg_wrap(icon(256, args.bg), 256))

    if args.preview:
        preview(args.bg, args.preview)


def preview(bg, path):
    W, H = 1000, 420
    sheet = Image.new('RGB', (W, H), (244, 241, 232))
    big = icon(300, bg)
    mask = Image.new('L', (300, 300), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 299, 299), 66, fill=255)
    sheet.paste(big, (30, 40), mask)
    # Home-screen sizes, rounded like a phone.
    x = 360
    for s in (120, 60):
        im = icon(s, bg)
        m = Image.new('L', (s, s), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, s - 1, s - 1), int(s * 0.22), fill=255)
        sheet.paste(im, (x, 40 + (120 - s)), m)
        x += s + 30
    # Maskable cropped to a circle.
    mk = icon(120, bg, fill=0.66)
    m = Image.new('L', (120, 120), 0)
    ImageDraw.Draw(m).ellipse((0, 0, 119, 119), fill=255)
    sheet.paste(mk, (x, 40), m)
    # Browser tab strip.
    d = ImageDraw.Draw(sheet)
    d.rounded_rectangle((360, 200, 700, 240), 8, fill=(222, 225, 230))
    fav = icon(96, bg, fill=0.94).resize((24, 24), Image.LANCZOS)
    sheet.paste(fav, (372, 208))
    d.text((406, 213), 'Colonizers', fill=(40, 40, 40))
    for i, s in enumerate((32, 16)):
        sheet.paste(icon(96, bg, fill=0.94).resize((s, s), Image.LANCZOS), (720 + i * 50, 204))
    # In-app home header: logo at 56 px and in-game at 28 px.
    d.rounded_rectangle((360, 270, 970, 390), 12, fill=(255, 255, 255))
    lg = island(192, fill=0.96)
    sheet.paste(lg.resize((56, 56), Image.LANCZOS), (380, 302), lg.resize((56, 56), Image.LANCZOS))
    d.text((450, 322), 'Colonizers  (home screen, 56 px)', fill=(30, 30, 30))
    sm = lg.resize((28, 28), Image.LANCZOS)
    sheet.paste(sm, (700, 316), sm)
    d.text((736, 323), 'in game, 28 px', fill=(30, 30, 30))
    sheet.save(path)


if __name__ == '__main__':
    main()
