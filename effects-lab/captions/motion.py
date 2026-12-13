#!/usr/bin/env python3
"""Caption motion presets: the same line, same font, same spot, three movements.

    python3 motion.py word-pop      "صاحبي الوحدة قتالة" out.mp4 out.jpg [frame.jpg]
    python3 motion.py rise-fade     ...
    python3 motion.py keyword-punch ...

Every preset draws the words at the same size, in the same place, in the same
face (Noto Sans Arabic Black, last word cyan). Only the motion differs.
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 720, 1280
FPS = 30
SECONDS = 2.4
BOTTOM = 1160
SIZE = 58
STROKE = 4
FONT = "/usr/share/fonts/truetype/noto/NotoSansArabic-Black.ttf"
CYAN = (0, 229, 255, 255)
WHITE = (255, 255, 255, 255)
DARK = (10, 12, 18, 255)
def _asset(name):
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(here, "assets", name),
              os.path.join(here, "..", "pipeline", "assets", name),
              os.path.join(here, "..", "..", "pipeline", "assets", name)):
        if os.path.exists(p):
            return p
    return os.path.join(here, "assets", name)


GRADIENT = _asset("gradient.png")


def ease_out(p):
    p = max(0.0, min(1.0, p))
    return 1.0 - (1.0 - p) ** 3


def word_images(text, max_width=None):
    """Word plates laid out right to left, wrapped to fit, in reading order."""
    max_width = max_width or int(W * 0.92)
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    words = text.split()
    size = SIZE
    while size > 34:
        font = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)
        space = probe.textlength(" ", font=font)
        widths = [probe.textlength(w, font=font) for w in words]
        total = sum(widths) + space * (len(words) - 1) + 10 * len(words)
        if total <= max_width:
            break
        size -= 2
    font = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)
    space = probe.textlength(" ", font=font)
    widths = [probe.textlength(w, font=font) for w in words]

    lines, cur, cur_w = [], [], 0.0
    for w, wd in zip(words, widths):
        add = wd if not cur else wd + space
        if cur and cur_w + add + 10 > max_width:
            lines.append((cur, cur_w))
            cur, cur_w = [(w, wd)], wd + 10
        else:
            cur.append((w, wd))
            cur_w += add + 10
    if cur:
        lines.append((cur, cur_w))

    asc, desc = font.getmetrics()
    line_h = int((asc + desc) * 1.16)
    plates = []
    for li, (line, lw) in enumerate(lines):
        y_base = BOTTOM - (len(lines) - li) * line_h
        built = []
        for wi, (w, wd) in enumerate(line):
            colour = CYAN if (li == len(lines) - 1 and wi == len(line) - 1) else WHITE
            bb = probe.textbbox((0, 0), w, font=font, stroke_width=STROKE)
            im = Image.new("RGBA", (bb[2] - bb[0] + 10, bb[3] - bb[1] + 10), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.text((5 - bb[0], 5 - bb[1]), w, font=font, fill=colour,
                   stroke_width=STROKE, stroke_fill=DARK)
            sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
            sh.paste((0, 0, 0, 150), (0, 0), im)
            sh = sh.filter(ImageFilter.GaussianBlur(4))
            sh.putalpha(sh.split()[3].point(lambda v: int(v * 0.6)))
            out = Image.new("RGBA", im.size, (0, 0, 0, 0))
            out = Image.alpha_composite(out, sh)
            out = Image.alpha_composite(out, im)
            built.append(out)
        total = sum(im.width for im in built) + space * (len(built) - 1)
        x = (W + total) / 2.0
        for im in built:
            plates.append((im, int(round(x - im.width)), int(round(y_base))))
            x -= im.width + space
    return plates, len(lines)


def scaled(im, s):
    if abs(s - 1.0) < 1e-3:
        return im, (0, 0)
    w, h = max(1, int(im.width * s)), max(1, int(im.height * s))
    out = im.resize((w, h), Image.LANCZOS)
    return out, ((w - im.width) // 2, (h - im.height) // 2)


def frame_word_pop(base, plates, t, delay=0.0):
    frame = base.copy()
    for k, (im, px, py) in enumerate(plates):
        local = (t - delay - 0.16 * k) / 0.20
        if local <= 0:
            continue
        p = min(local, 1.0)
        s = 0.55 + 0.45 * ease_out(p) + 0.08 * math.sin(math.pi * p)
        img, (dx, dy) = scaled(im, s)
        layer = img.copy()
        layer.putalpha(layer.split()[3].point(lambda v: int(v * min(1.0, p * 2.2))))
        frame.alpha_composite(layer, (px + dx, py + dy))
    return frame


def frame_rise_fade(base, plates, t):
    p = ease_out((t - 0.05) / 0.55)
    dy = int(round(46 * (1.0 - p)))
    alpha = p
    blur = 3.0 * (1.0 - p)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for im, px, py in plates:
        layer.alpha_composite(im, (px, py + dy))
    if blur > 0.2:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    if alpha < 1.0:
        layer.putalpha(layer.split()[3].point(lambda v: int(v * alpha)))
    frame = base.copy()
    frame.alpha_composite(layer)
    return frame


def frame_keyword_punch(base, plates, t):
    frame = base.copy()
    appear = min(1.0, t / 0.18)
    for k, (im, px, py) in enumerate(plates):
        last = k == len(plates) - 1
        s = 1.0
        if last:
            p = (t - 0.55) / 0.42
            if p > 0:
                s = 1.0 + 0.26 * math.sin(math.pi * min(p, 1.0)) * (1.0 - 0.12 * min(p, 1.0))
        img, (dx, dy) = scaled(im, s)
        layer = img.copy()
        if appear < 1.0:
            layer.putalpha(layer.split()[3].point(lambda v: int(v * appear)))
        if last and s > 1.02:
            glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            halo = Image.new("RGBA", img.size, (0, 0, 0, 0))
            halo.paste((0, 229, 255, 90), (0, 0), img)
            halo = halo.filter(ImageFilter.GaussianBlur(9))
            glow.alpha_composite(halo, (px + dx, py + dy))
            frame.alpha_composite(glow)
        frame.alpha_composite(layer, (px + dx, py + dy))
    return frame


STILL_AT = {"word-pop": 0.40, "rise-fade": 0.22, "keyword-punch": 0.78}

PRESETS = {
    "word-pop": frame_word_pop,
    "rise-fade": frame_rise_fade,
    "keyword-punch": frame_keyword_punch,
}


def base_plate(frame_path):
    bg = Image.open(frame_path).convert("RGBA")
    if bg.size != (W, H):
        bg = bg.resize((W, H), Image.LANCZOS)
    grad = Image.open(GRADIENT).convert("RGBA")
    grad = grad.resize((W, int(grad.height * W / grad.width)), Image.LANCZOS)
    base = bg.copy()
    base.alpha_composite(grad, (0, 933))
    return base


def render_overlay(preset, text, outdir, seconds=SECONDS, delay=0.0):
    """Transparent frames of the motion, for the pipeline to overlay on a shot."""
    if preset not in PRESETS:
        raise SystemExit("unknown motion %r (choose from %s)" % (preset, ", ".join(PRESETS)))
    os.makedirs(outdir, exist_ok=True)
    plates, _lines = word_images(text)
    base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    n = int(round(seconds * FPS))
    for i in range(n):
        fn = PRESETS[preset]
        fr = fn(base, plates, i / float(FPS), delay) if preset == "word-pop" else fn(base, plates, i / float(FPS))
        fr.save(os.path.join(outdir, "%03d.png" % (i + 1)))
    return outdir, n


def render(preset, text, frame_path, out_mp4, out_jpg, seconds=SECONDS):
    if preset not in PRESETS:
        raise SystemExit("unknown motion %r (choose from %s)" % (preset, ", ".join(PRESETS)))
    base = base_plate(frame_path)
    plates, _lines = word_images(text)
    tmp = tempfile.mkdtemp(prefix="capmotion-")
    n = int(round(seconds * FPS))
    try:
        for i in range(n):
            fr = PRESETS[preset](base, plates, i / float(FPS))
            fr.convert("RGB").save(os.path.join(tmp, "%03d.png" % (i + 1)))
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS),
                        "-i", os.path.join(tmp, "%03d.png"), "-c:v", "libx264", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_mp4], check=True)
        mid = PRESETS[preset](base, plates, STILL_AT.get(preset, 0.5))
        mid.convert("RGB").save(out_jpg, quality=94)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out_mp4, out_jpg


if __name__ == "__main__":
    if len(sys.argv) < 5:
        raise SystemExit("usage: motion.py <preset> <text> <out.mp4> <out.jpg> [frame.jpg]")
    frame = sys.argv[5] if len(sys.argv) > 5 else sys.argv[4]
    print(render(sys.argv[1], sys.argv[2], frame, sys.argv[3], sys.argv[4]))
