#!/usr/bin/env python3
"""Karaoke caption: the whole line sits on screen dim, and each word lights up
on its own timestamp as it is sung.

    karaoke.render_line("لو هدوا الدنيا أنا متهدش", words, outdir, dur=4.2)

`words` is [{"w","start","end"}] with times relative to the shot. The last word
of the line turns cyan when it lights, same accent as the other presets.
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import motion

W, H, BOTTOM, SIZE, STROKE, FONT = motion.W, motion.H, motion.BOTTOM, motion.SIZE, motion.STROKE, motion.FONT
WHITE, CYAN, DARK = motion.WHITE, motion.CYAN, motion.DARK
DIM = (255, 255, 255, 105)


def _plates(text, size=None, bottom=None):
    """(word, dim image, lit image, x, y) for every word, wrapped and right aligned."""
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    words = text.split()
    max_width = int(W * 0.92)
    size = size or SIZE
    while size > 34:
        font = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)
        space = probe.textlength(" ", font=font)
        widths = [probe.textlength(w, font=font) for w in words]
        if sum(widths) + space * (len(words) - 1) + 10 * len(words) <= max_width:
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
    out = []
    k = 0
    for li, (line, lw) in enumerate(lines):
        y_base = (BOTTOM if bottom is None else bottom) - (len(lines) - li) * line_h
        x = (W + lw - 10) / 2.0
        for w, wd in line:
            last = (k == len(words) - 1)
            dim = _word_image(probe, w, font, DIM, last, lit=False)
            lit = _word_image(probe, w, font, CYAN if last else WHITE, last, lit=True)
            out.append((dim, lit, int(round(x - dim.width)), int(round(y_base))))
            x -= wd + space
            k += 1
    return out


def _word_image(probe, word, font, colour, last, lit):
    bb = probe.textbbox((0, 0), word, font=font, stroke_width=STROKE)
    im = Image.new("RGBA", (bb[2] - bb[0] + 10, bb[3] - bb[1] + 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((5 - bb[0], 5 - bb[1]), word, font=font, fill=colour,
           stroke_width=STROKE, stroke_fill=DARK)
    if lit:
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((0, 0, 0, 150), (0, 0), im)
        sh = sh.filter(ImageFilter.GaussianBlur(4))
        sh.putalpha(sh.split()[3].point(lambda v: int(v * 0.6)))
        base = Image.new("RGBA", im.size, (0, 0, 0, 0))
        base = Image.alpha_composite(base, sh)
        im = Image.alpha_composite(base, im)
    return im


def render_line(text, words, outdir, dur, fps=30, bottom=None):
    """Write one transparent PNG per frame: words light up on their timestamps."""
    os.makedirs(outdir, exist_ok=True)
    plates = _plates(text, bottom=bottom)
    starts = [float(w.get("start", 0.0)) for w in words]
    n = max(1, int(round(dur * fps)))
    for i in range(n):
        t = i / float(fps)
        lit = sum(1 for s in starts if t + 1e-6 >= s)
        frame = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for k, (dim, litimg, px, py) in enumerate(plates):
            frame.alpha_composite(litimg if k < lit else dim, (px, py))
        frame.save(os.path.join(outdir, "%03d.png" % (i + 1)))
    return outdir, n


def render(text, frame_path, out_mp4, out_jpg, seconds=3.0, fps=30):
    """A demo clip + still of the karaoke line over a frame (words spread evenly)."""
    import shutil
    import subprocess
    import tempfile
    words = text.split()
    weight = [max(1, len(w)) for w in words]
    tot = float(sum(weight))
    acc, times = 0.0, []
    for k, w in enumerate(words):
        times.append({"w": w, "start": seconds * acc / tot, "end": 0.0})
        acc += weight[k]
    tmp = tempfile.mkdtemp(prefix="karaoke-")
    try:
        d = os.path.join(tmp, "f")
        render_line(text, times, d, dur=seconds, fps=fps)
        base = motion.base_plate(frame_path) if frame_path else Image.new("RGBA", (W, H), (0, 0, 0, 255))
        for i, fn in enumerate(sorted(os.listdir(d))):
            fr = base.copy()
            fr.alpha_composite(Image.open(os.path.join(d, fn)).convert("RGBA"))
            fr.convert("RGB").save(os.path.join(tmp, "%03d.png" % (i + 1)))
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(fps),
                        "-i", os.path.join(tmp, "%03d.png"), "-c:v", "libx264", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_mp4], check=True)
        mid = int(len(os.listdir(d)) * 0.55)
        fr = base.copy()
        fr.alpha_composite(Image.open(os.path.join(d, sorted(os.listdir(d))[mid])).convert("RGBA"))
        fr.convert("RGB").save(out_jpg, quality=94)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out_mp4, out_jpg


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 4:
        raise SystemExit("usage: karaoke.py <text> <out.mp4> <out.jpg> [frame.jpg]")
    render(sys.argv[1], sys.argv[4] if len(sys.argv) > 4 else None, sys.argv[2], sys.argv[3])
