#!/usr/bin/env python3
"""Caption presets: one line of Arabic set three ways, composited on a shot frame.

usage:  python3 render.py 1|2|3 "صاحبي الوحدة قتالة" out.jpg [frame.jpg]
style 1 = heavy face, white, dark outline + soft shadow
style 2 = same face, last word in cyan
style 3 = Noto Kufi Arabic Black, tighter tracking, cyan accent bar
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter


W, H = 720, 1280
import sys
STYLE = sys.argv[1] if len(sys.argv) > 1 else "1"
LINE = sys.argv[2] if len(sys.argv) > 2 else "صاحبي الوحدة قتالة"
OUTFILE = sys.argv[3] if len(sys.argv) > 3 else "caption.jpg"
FRAME = sys.argv[4] if len(sys.argv) > 4 else None
KEY = LINE.split()[-1]
CAP_BOTTOM = 1160
CYAN = (0, 229, 255, 255)
WARM = (255, 74, 92, 255)

SANS_BLACK = "/usr/share/fonts/truetype/noto/NotoSansArabic-Black.ttf"
SANS_XBOLD = "/usr/share/fonts/truetype/noto/NotoSansArabic-ExtraBold.ttf"
KUFI_BLACK = "/usr/share/fonts/truetype/noto/NotoKufiArabic-Black.ttf"

# ---- real shot frame: gym photo, the crop the video uses for that shot
if FRAME:
    src = Image.open(FRAME).convert("RGB")
    r = max(W / src.width, H / src.height)
    src = src.resize((int(src.width * r + 0.5), int(src.height * r + 0.5)), Image.LANCZOS)
    left = (src.width - W) // 2
    top = (src.height - H) // 2
    src = src.crop((left, top, left + W, top + H))
else:
    src = Image.new("RGB", (W, H), (24, 26, 32))

# ---- bottom gradient, same place the video puts it
g = np.zeros((H, W, 4), np.uint8)
y0 = 933
for y in range(y0, H):
    a = int(205 * ((y - y0) / (H - y0)) ** 1.4)
    g[y, :, 3] = a
grad = Image.fromarray(g, "RGBA")
base = Image.alpha_composite(src.convert("RGBA"), grad)


def text_layer(font, fill, stroke=0, stroke_fill=None, tracking=1.0, shadow=True,
               key_fill=None, key=None, bar=None):
    """Render the line centred in a layer the width of the frame."""
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    box = probe.textbbox((0, 0), LINE, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    pad = 40
    lw = int(tw * tracking) + pad * 2
    lh = th + pad * 2 + 30
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x = pad
    y = pad - box[1]

    if shadow:
        sh = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        ds = ImageDraw.Draw(sh)
        ds.text((x, y + 4), LINE, font=font, fill=(0, 0, 0, 150),
                stroke_width=stroke + 1, stroke_fill=(0, 0, 0, 150))
        sh = sh.filter(ImageFilter.GaussianBlur(5))
        layer = Image.alpha_composite(layer, sh)
        d = ImageDraw.Draw(layer)

    d.text((x, y), LINE, font=font, fill=fill, stroke_width=stroke,
           stroke_fill=stroke_fill)

    if key and key_fill:
        # RTL: the last logical word is the leftmost, so it starts at the line's left edge
        kw = probe.textbbox((0, 0), key, font=font)[2]
        d.text((x, y), key, font=font, fill=key_fill, stroke_width=stroke,
               stroke_fill=stroke_fill)

    if tracking != 1.0:
        layer = layer.resize((int(lw * tracking), lh), Image.LANCZOS)

    if bar:
        bw = int(layer.width * 0.42)
        bx = (layer.width - bw) // 2
        by = y + th + 34
        d2 = ImageDraw.Draw(layer)
        d2.rounded_rectangle([bx, by, bx + bw, by + 6], radius=3, fill=bar)
    bb = layer.getbbox()
    return layer.crop(bb) if bb else layer


def compose(layer, name):
    base2 = base.copy()
    x = (W - layer.width) // 2
    y = CAP_BOTTOM - layer.height
    base2.alpha_composite(layer, (x, max(y, 0)))
    base2.convert("RGB").save(name, quality=94)
    print(name, layer.size, "placed at", x, max(y, 0))


# 1. heavy face, white, thin dark outline + soft drop shadow
if STYLE == "1":
    f = ImageFont.truetype(SANS_BLACK, 62, layout_engine=ImageFont.Layout.RAQM)
    compose(text_layer(f, (255, 255, 255, 255), stroke=4, stroke_fill=(10, 12, 18, 255)),
            OUTFILE)
# 2. same heavy face, last word in cyan, rest white
elif STYLE == "2":
    f = ImageFont.truetype(SANS_BLACK, 62, layout_engine=ImageFont.Layout.RAQM)
    compose(text_layer(f, (255, 255, 255, 255), stroke=4, stroke_fill=(10, 12, 18, 255),
                       key=KEY, key_fill=CYAN), OUTFILE)
# 3. Noto Kufi Arabic Black, tighter tracking, accent bar beneath
elif STYLE == "3":
    f = ImageFont.truetype(KUFI_BLACK, 60, layout_engine=ImageFont.Layout.RAQM)
    compose(text_layer(f, (255, 255, 255, 255), stroke=3, stroke_fill=(10, 12, 18, 245),
                       tracking=0.94, bar=CYAN), OUTFILE)
else:
    raise SystemExit("style must be 1, 2 or 3")
