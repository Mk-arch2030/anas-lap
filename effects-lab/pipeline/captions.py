#!/usr/bin/env python3
"""Arabic caption plates as transparent PNGs, in the three preset styles.

    from captions import render, render_credit
    render("صاحبي الوحدة قتالة", 2, "cap.png", width=720)

style 1 = heavy face, white, dark outline + soft shadow
style 2 = same face, last word in the border cyan (the style that shipped)
style 3 = Noto Kufi Arabic Black, tighter tracking, cyan bar underneath

The text is drawn word by word from the line's right edge, which keeps Arabic
word order right without shaping across word boundaries.
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont, ImageFilter

FONTS = {
    1: "/usr/share/fonts/truetype/noto/NotoSansArabic-Black.ttf",
    2: "/usr/share/fonts/truetype/noto/NotoSansArabic-Black.ttf",
    3: "/usr/share/fonts/truetype/noto/NotoKufiArabic-Black.ttf",
}
FALLBACK = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
CYAN = (0, 229, 255, 255)
WHITE = (255, 255, 255, 255)
DARK = (10, 12, 18, 255)
STROKE = 4


def _font(style, size):
    path = FONTS.get(style, FONTS[2])
    if not os.path.exists(path):
        path = FALLBACK
    return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)


def _wrap(words, font, maxw, probe):
    lines, cur = [], []
    for w in words:
        trial = " ".join(cur + [w])
        if probe.textlength(trial, font=font) <= maxw or not cur:
            cur.append(w)
        else:
            lines.append(cur)
            cur = [w]
    if cur:
        lines.append(cur)
    return lines


def _draw(d, lines, font, probe, ox, oy, line_h, tw, accent_last, accent_colour):
    space = probe.textlength(" ", font=font)
    for li, line in enumerate(lines):
        lw = probe.textlength(" ".join(line), font=font)
        x = ox + (tw - lw) / 2 + lw
        for wi, word in enumerate(line):
            ww = probe.textlength(word, font=font)
            last = accent_last and li == len(lines) - 1 and wi == len(line) - 1
            d.text((x - ww, oy + li * line_h), word, font=font,
                   fill=accent_colour if last else WHITE,
                   stroke_width=STROKE, stroke_fill=DARK)
            x -= ww + space


def render(text, style, out_png, width=720, max_lines=2, size=58,
           accent_last=None, tracking=1.0, bar=False, floor=40):
    """Lay out one caption block and save it as a transparent PNG."""
    style = int(style)
    if accent_last is None:
        accent_last = style == 2
    if style == 3:
        tracking, bar = (0.94, True) if tracking == 1.0 and not bar else (tracking, bar)
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    maxw = int(width * 0.86)
    words = text.split()
    while True:
        font = _font(style, size)
        lines = _wrap(words, font, maxw, probe)
        if len(lines) <= max_lines or size <= floor:
            break
        size -= 3

    asc, desc = font.getmetrics()
    line_h = int((asc + desc) * 1.18)
    tw = int(max(probe.textlength(" ".join(l), font=font) for l in lines)) + STROKE * 4
    th = line_h * len(lines) + STROKE * 4
    pad = 26
    layer = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))

    shadow = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    _draw(ImageDraw.Draw(shadow), lines, font, probe, pad, pad + 5, line_h, tw,
          accent_last, WHITE)
    shadow = shadow.filter(ImageFilter.GaussianBlur(5))
    shadow.putalpha(shadow.split()[3].point(lambda v: int(v * 0.62)))
    layer = Image.alpha_composite(layer, shadow)

    _draw(ImageDraw.Draw(layer), lines, font, probe, pad, pad, line_h, tw,
          accent_last, CYAN)

    if bar:
        d = ImageDraw.Draw(layer)
        bw = int(layer.width * 0.42)
        bx = (layer.width - bw) // 2
        by = pad + th + 6
        d.rounded_rectangle([bx, by, bx + bw, by + 6], radius=3, fill=CYAN)

    if tracking != 1.0:
        layer = layer.resize((int(layer.width * tracking), layer.height), Image.LANCZOS)
    bb = layer.getbbox()
    out = layer.crop(bb) if bb else layer
    out.save(out_png, "PNG")
    return out_png, out.size


def render_credit(text, style, out_png, width=720, size=34):
    """The closing credit: one line, no accent word, smaller than a caption."""
    return render(text, style, out_png, width=width, max_lines=1, size=size,
                  accent_last=False, floor=22)


if __name__ == "__main__":
    import sys
    text = sys.argv[1] if len(sys.argv) > 1 else "صاحبي الوحدة قتالة"
    for st in (1, 2, 3):
        print(render(text, st, "caption-%d.png" % st))
