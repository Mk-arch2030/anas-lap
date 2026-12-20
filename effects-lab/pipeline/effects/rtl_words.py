#!/usr/bin/env python3
"""Arabic captions drawn by the RTL-safe renderer, revealed word by word.

The words, the face, the stroke and the bottom slot match caption style 2
(Noto Sans Arabic Black, keyword in cyan); the entrance is the word-pop the
videos use. Every word is shaped and placed by captions/rtl_caption.py, so the
line can never come out reversed.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

NAME = "rtl_words"
STAGE = 100

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.normpath(os.path.join(HERE, "..", ".."))
CAPTIONS = os.path.join(LAB, "captions")
if CAPTIONS not in sys.path:
    sys.path.insert(0, CAPTIONS)

import rtl_caption as R            # noqa: E402
from effects import caption as caption_effect   # noqa: E402

POP_FRAMES = 3


def _split(words, style):
    """Balanced wrap: one row when it fits, otherwise two rows of similar width."""
    maxw = int(style.width * 0.86)
    size = style.size
    while size >= style.floor:
        font = R.font_for(style.font, size)
        space = font.getlength(" ")
        widths = [R.word_font(w, style, size).getlength(w) for w in words]
        total = sum(widths) + space * max(len(words) - 1, 0)
        if total <= maxw:
            return [list(range(len(words)))], size
        best = None
        for i in range(1, len(words)):
            w1 = sum(widths[:i]) + space * (i - 1)
            w2 = sum(widths[i:]) + space * max(len(words) - i - 1, 0)
            if w1 <= maxw and w2 <= maxw:
                d = abs(w1 - w2)
                if best is None or d < best[0]:
                    best = (d, i)
        if best:
            i = best[1]
            return [list(range(i)), list(range(i, len(words)))], size
        size -= 2
    return [list(range(len(words)))], size


def _layout(text, style, keyword):
    words = text.split()
    rows_idx, size = _split(words, style)
    hot = set(R.keyword_indexes(words, keyword))
    out = []
    for idxs in rows_idx:
        row = [words[i] for i in idxs]
        line = R.Line(row, style, size)
        order = R.draw_order_indexes(row)
        placed = line.place({j for j, gi in enumerate(idxs) if gi in hot})
        items = []
        for pos, oi in enumerate(order):
            word, font, x, width, is_hot = placed[pos]
            items.append((idxs[oi], word, font, x, width, is_hot))
        out.append((items, line.width))
    return out, R.font_for(style.font, size), size


def _state(style, rows, font, size, k, pop):
    img = Image.new("RGBA", (style.width, style.height), (0, 0, 0, 0))
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dd = ImageDraw.Draw(img)
    ds = ImageDraw.Draw(shadow)
    asc, desc = font.getmetrics()
    line_h = int((asc + desc) * style.line_gap)
    top = max(style.bottom - line_h * len(rows), 0)
    for ri, (items, line_w) in enumerate(rows):
        x0 = (style.width - line_w) / 2.0
        base = top + ri * line_h + asc
        for gi, word, wfont, x, width, hot in items:
            if gi >= k:
                continue
            fresh = (gi == k - 1 and pop < POP_FRAMES)
            if fresh:
                sc = 0.87 + 0.13 * (pop + 1) / float(POP_FRAMES)
                f2 = R.word_font(word, style, max(10, int(round(size * sc))))
                w2 = f2.getlength(word)
                px = x0 + x + width / 2.0 - w2 / 2.0
                alpha = int(255 * (0.55 + 0.45 * (pop + 1) / float(POP_FRAMES)))
                fill = style.keyword_fill if hot else style.fill
                dd.text((px, base), word, font=f2, fill=(fill[0], fill[1], fill[2], alpha),
                        anchor="ls", stroke_width=style.stroke, stroke_fill=style.stroke_fill)
                ds.text((px, base + 5), word, font=f2, fill=(0, 0, 0, 160),
                        anchor="ls", stroke_width=style.stroke + 1, stroke_fill=(0, 0, 0, 160))
            else:
                fill = style.keyword_fill if hot else style.fill
                dd.text((x0 + x, base), word, font=wfont, fill=fill, anchor="ls",
                        stroke_width=style.stroke, stroke_fill=style.stroke_fill)
                ds.text((x0 + x, base + 5), word, font=wfont, fill=(0, 0, 0, 160),
                        anchor="ls", stroke_width=style.stroke + 1, stroke_fill=(0, 0, 0, 160))
    if style.shadow:
        shadow = shadow.filter(ImageFilter.GaussianBlur(5))
        img = Image.alpha_composite(shadow, img)
    return img


def add(s, spec):
    style = R.Style(style=2, size=int(spec.get("size", 56)),
                    bottom=int(spec.get("bottom", s.H - 118)),
                    width=s.W, height=s.H, max_lines=2, floor=38)
    rows, font, size = _layout(spec["text"], style, spec.get("keyword"))
    words = spec.get("words") or []
    starts = [float(w.get("start", 0.0)) for w in words]
    d = os.path.join(s.tmp, "%02d-rtlwords" % (s.index + 1))
    os.makedirs(d, exist_ok=True)
    cache = {}
    for i in range(s.frames):
        t = i / float(s.fps)
        k = sum(1 for st in starts if st <= t + 1e-6)
        pop = POP_FRAMES
        if k and k - 1 < len(starts):
            pop = min(POP_FRAMES, int(round((t - starts[k - 1]) * s.fps)))
        key = (k, pop)
        if key not in cache:
            cache[key] = _state(style, rows, font, size, k, pop)
        cache[key].save(os.path.join(d, "%04d.png" % i), compress_level=1)
    caption_effect.gradient(s)
    idx = s.add_input('-framerate %d -i "%s/%%04d.png"' % (s.fps, d))
    s.push("[%d:v]format=rgba,setpts=PTS-STARTPTS[cap];"
           "[%s][cap]overlay=0:0:eof_action=pass[vcap]" % (idx, s.cur), "vcap")
