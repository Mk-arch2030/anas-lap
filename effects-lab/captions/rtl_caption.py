#!/usr/bin/env python3
"""RTL-safe Arabic captions: our own layer, our own SRT, and a check that fails
loudly if the words ever come out in the wrong order.

Why this file exists: burning Arabic captions through libass (ffmpeg's
`subtitles`/`ass` filters) with an inline colour tag split the line into separate
runs, and libass laid those runs out in the wrong order. A line that reads
«وأياك تقول ما خلاص الوقت فات» came out on screen as
«ما تقول وأياك خلاص الوقت». Nothing warns you: the frame renders, the words are
just in the wrong order, and only reading the picture catches it.

So the caption layer is drawn here, with a real shaping and bidi engine
(HarfBuzz + FriBidi through Pillow's raqm build): every word is shaped on its own
and placed from the line's right edge in logical order, Latin runs keeping their
own direction. The layer is a transparent PNG that ffmpeg composites with
`overlay`, so no subtitle renderer ever touches the text.

    python3 rtl_caption.py --check                    # the self-check, exits 1 on failure
    python3 rtl_caption.py "وأياك تقول ما خلاص الوقت فات" --keyword وأياك --out cap.jpg
    python3 rtl_caption.py --lines lines.json --outdir out/ --frame frame.jpg --srt out.srt

`lines.json` is a list (or {"style": {...}, "lines": [...]}) of:

    {"text": "وأياك تقول ما خلاص الوقت فات",
     "keyword": "وأياك",
     "words": [{"w": "وأياك", "start": 0.0, "end": 0.42}, ...]}

`words` carries the per-word timings (absolute seconds in the clip) used for the
SRT; `keyword` is a word, an index, or a phrase, and is drawn in `keyword_fill`.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 720, 1280

FONTS = {
    1: "/usr/share/fonts/truetype/noto/NotoSansArabic-Black.ttf",
    2: "/usr/share/fonts/truetype/noto/NotoSansArabic-Black.ttf",
    3: "/usr/share/fonts/truetype/noto/NotoKufiArabic-Black.ttf",
    7: "/usr/share/fonts/truetype/noto/NotoSansArabic-Black.ttf",
}
FALLBACK = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

WHITE = (255, 255, 255, 255)
CYAN = (0, 229, 255, 255)
DARK = (10, 12, 18, 255)

SIZE = 58          # same default as pipeline/captions.py
BOTTOM = 1160      # same slot as the other caption presets
STROKE = 4
MAX_LINES = 2

# self-check thresholds: ours vs the correct ground truth must clear CORRECT_MIN,
# ours vs the reversed reference must stay under REVERSED_MAX.
CORRECT_MIN = 0.90
REVERSED_MAX = 0.60
MARGIN_MIN = 0.25

# the line that failed, and what libass actually put on screen
FAILURE_LINE = "وأياك تقول ما خلاص الوقت فات"
FAILURE_WRONG = "ما تقول وأياك خلاص الوقت"

TRIM = "،؛؟!.,:;\"'«»()[]…-–،"
MISSING = "\uffff"   # no font has this: whatever it draws is that font's tofu


# --------------------------------------------------------------------------- style

class Style:
    """Font, size, colours, stroke and position for the caption block."""

    def __init__(self, style=7, font=None, size=SIZE, fill=WHITE, keyword_fill=CYAN,
                 stroke=STROKE, stroke_fill=DARK, shadow=True, bottom=BOTTOM,
                 width=W, height=H, max_lines=MAX_LINES, tracking=1.0, line_gap=1.18,
                 floor=40):
        self.style = int(style)
        self.font = font or FONTS.get(self.style, FONTS[2])
        self.size = int(size)
        self.fill = colour(fill)
        self.keyword_fill = colour(keyword_fill)
        self.stroke = int(stroke)
        self.stroke_fill = colour(stroke_fill)
        self.shadow = bool(shadow)
        self.bottom = int(bottom)
        self.width = int(width)
        self.height = int(height)
        self.max_lines = int(max_lines)
        self.tracking = float(tracking)
        self.line_gap = float(line_gap)
        self.floor = int(floor)

    @classmethod
    def from_dict(cls, d):
        d = dict(d or {})
        if isinstance(d.get("font"), int):
            d["font"] = FONTS.get(d["font"], FONTS[2])
        return cls(**d)


def colour(value):
    """'#00E5FF' / '#00E5FFFF' / (r, g, b) / (r, g, b, a) -> an RGBA tuple."""
    if isinstance(value, str):
        v = value.lstrip("#")
        parts = [int(v[i:i + 2], 16) for i in range(0, len(v), 2)]
        if len(parts) == 3:
            parts.append(255)
        return tuple(parts)
    value = tuple(value)
    return value if len(value) == 4 else value + (255,)


_font_cache = {}
_glyph_cache = {}


def font_for(path, size):
    key = (path, int(size))
    if key not in _font_cache:
        if not os.path.exists(path):
            path = FALLBACK
        _font_cache[key] = ImageFont.truetype(path, int(size),
                                              layout_engine=ImageFont.Layout.RAQM)
    return _font_cache[key]


def _ink(font, ch):
    return np.asarray(font.getmask(ch), dtype=np.uint8).tobytes()


def has_glyph(font, ch):
    """Does this font actually have a glyph for the character, or only its tofu?

    The Arabic faces in this lab carry no Latin letters, so a Latin name inside an
    Arabic line used to come out as empty boxes. Comparing the drawn mask with the
    font's own tofu catches that without any extra dependency.
    """
    if ch.isspace():
        return True
    key = (font.path, font.size, ch)
    if key not in _glyph_cache:
        _glyph_cache[key] = (_ink(font, ch) != _ink(font, MISSING))
    return _glyph_cache[key]


def word_font(word, style, size):
    """The font that can draw this word: the style's face, or the Latin fallback."""
    primary = font_for(style.font, size)
    if all(has_glyph(primary, ch) for ch in word):
        return primary
    fallback = font_for(FALLBACK, size)
    if all(has_glyph(fallback, ch) for ch in word):
        return fallback
    return primary


# ------------------------------------------------------------------------- layout

def word_direction(word):
    """'R' for Arabic/Hebrew, 'L' for Latin, 'N' when the word has no strong letter."""
    for ch in word:
        if ch.isalpha():
            return "R" if unicodedata.bidirectional(ch) in ("R", "AL") else "L"
    return "N"


def draw_order_indexes(words):
    """Indexes of the logical words in the order they are drawn, right edge first.

    An RTL line is drawn right to left in logical order. A run of Latin words is
    one unit that keeps its own left-to-right order, so inside such a run the
    words are taken in reverse; that is what FriBidi does with the same line.
    """
    units, cur = [], []
    for i, word in enumerate(words):
        if word_direction(word) == "L":
            cur.append(i)
        else:
            if cur:
                units.append(cur)
                cur = []
            units.append([i])
    if cur:
        units.append(cur)
    order = []
    for unit in units:
        order.extend(reversed(unit))
    return order


def draw_order(words):
    """draw_order_indexes, as words."""
    return [words[i] for i in draw_order_indexes(words)]


def keyword_indexes(words, keyword):
    """Which logical words the keyword covers: an index, a word, or a phrase."""
    if keyword is None:
        return []
    if isinstance(keyword, int):
        return [keyword] if 0 <= keyword < len(words) else []
    want = [w.strip(TRIM) for w in str(keyword).split()]
    got = [w.strip(TRIM) for w in words]
    for i in range(len(got) - len(want) + 1):
        if got[i:i + len(want)] == want:
            return list(range(i, i + len(want)))
    return [i for i, w in enumerate(got) if w and w in want]


class Line:
    """One row of the caption, laid out: word boxes and the font each word is drawn in."""

    def __init__(self, words, style, size):
        self.font = font_for(style.font, size)
        self.space = self.font.getlength(" ")
        self.boxes = []
        for word in words:
            font = word_font(word, style, size)
            self.boxes.append((word, font, font.getlength(word)))
        self.width = sum(b[2] for b in self.boxes) + self.space * max(len(self.boxes) - 1, 0)

    def place(self, hot_indexes):
        """[(word, font, x_from_left, width, is_keyword)] in logical order."""
        out, cursor = [], self.width
        for i in draw_order_indexes([b[0] for b in self.boxes]):
            word, font, width = self.boxes[i]
            out.append((word, font, cursor - width, width, i in hot_indexes))
            cursor -= width + self.space
        return out


def _fit(words, style):
    """Break the line into as few rows as `max_lines` allows, shrinking to fit."""
    size = style.size
    maxw = int(style.width * 0.86)
    while True:
        font = font_for(style.font, size)
        space = font.getlength(" ")
        rows, cur, cur_w = [], [], 0.0
        for word in words:
            w = word_font(word, style, size).getlength(word)
            add = w if not cur else w + space
            if cur and cur_w + add > maxw:
                rows.append(cur)
                cur, cur_w = [word], w
            else:
                cur.append(word)
                cur_w += add
        if cur:
            rows.append(cur)
        if len(rows) <= style.max_lines or size <= style.floor:
            return rows, size
        size -= 3


def layout(text, style, keyword=None):
    """The caption block: rows of (word, font, x_from_left, width, is_keyword)."""
    words = text.split()
    rows, size = _fit(words, style)
    hot = set(keyword_indexes(words, keyword))
    out, first = [], 0
    for row in rows:
        line = Line(row, style, size)
        hot_here = {i - first for i in hot if first <= i < first + len(row)}
        out.append(line.place(hot_here))
        first += len(row)
    return out, font_for(style.font, size)


def _plate(text, style, keyword=None):
    """One caption block as a cropped RGBA image."""
    rows, font = layout(text, style, keyword)
    asc, desc = font.getmetrics()
    line_h = int((asc + desc) * style.line_gap)
    width = int(max(sum(b[3] for b in row) + font.getlength(" ") * max(len(row) - 1, 0)
                    for row in rows)) + style.stroke * 4
    height = line_h * len(rows) + style.stroke * 4
    pad = 26
    layer = Image.new("RGBA", (width + pad * 2, height + pad * 2), (0, 0, 0, 0))

    def draw(target, dy, shadow_pass):
        for li, row in enumerate(rows):
            base = pad + li * line_h + asc + dy
            for word, wfont, x, _w, hot in row:
                if shadow_pass:
                    fill, stroke_fill, sw = (0, 0, 0, 150), (0, 0, 0, 150), style.stroke + 1
                else:
                    fill = style.keyword_fill if hot else style.fill
                    stroke_fill, sw = style.stroke_fill, style.stroke
                target.text((pad + x, base), word, font=wfont, fill=fill, anchor="ls",
                            stroke_width=sw, stroke_fill=stroke_fill)

    if style.shadow:
        shadow = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        draw(ImageDraw.Draw(shadow), 5, True)
        shadow = shadow.filter(ImageFilter.GaussianBlur(5))
        shadow.putalpha(shadow.split()[3].point(lambda v: int(v * 0.62)))
        layer = Image.alpha_composite(layer, shadow)

    draw(ImageDraw.Draw(layer), 0, False)

    if style.tracking != 1.0:
        layer = layer.resize((int(layer.width * style.tracking), layer.height), Image.LANCZOS)
    box = layer.getbbox()
    return (layer.crop(box) if box else layer), rows, font


def _active(line, t):
    words = line.get("words") or []
    if not words:
        return True
    return float(words[0]["start"]) <= t <= float(words[-1]["end"])


def render_lines(lines, style, t=None):
    """A full frame (W x H) RGBA layer holding the caption, one line at a time."""
    frame = Image.new("RGBA", (style.width, style.height), (0, 0, 0, 0))
    for line in lines:
        if t is not None and not _active(line, t):
            continue
        plate, _, _ = _plate(line["text"], style, line.get("keyword"))
        x = (style.width - plate.width) // 2
        y = max(style.bottom - plate.height, 0)
        frame.alpha_composite(plate, (x, y))
        break
    return frame


# -------------------------------------------------------------------------- burn

def _frame_image(path, style):
    if not path:
        return Image.new("RGBA", (style.width, style.height), (24, 26, 32, 255))
    src = Image.open(path).convert("RGB")
    r = max(style.width / src.width, style.height / src.height)
    src = src.resize((int(src.width * r + 0.5), int(src.height * r + 0.5)), Image.LANCZOS)
    left = (src.width - style.width) // 2
    top = (src.height - style.height) // 2
    return src.crop((left, top, left + style.width, top + style.height)).convert("RGBA")


def burn_preview(lines, style, out_path, frame=None, at=None):
    """A still: the shot frame with the caption layer composited on top."""
    base = _frame_image(frame, style)
    if at is None:
        words = (lines[0].get("words") or []) if lines else []
        at = (float(words[0]["start"]) + float(words[-1]["end"])) / 2 if words else 0.0
    base.alpha_composite(render_lines(lines, style, t=at))
    base.convert("RGB").save(out_path, quality=94)
    return out_path


def burn_clip(lines, style, out_path, frame=None, fps=30, seconds=None):
    """A burned clip: our layer at every frame, composited by ffmpeg overlay."""
    if seconds is None:
        seconds = max([float(ln["words"][-1]["end"]) for ln in lines if ln.get("words")] or [3.0])
    tmp = tempfile.mkdtemp(prefix="rtl-caption-")
    try:
        total = max(int(round(seconds * fps)), 1)
        for i in range(total):
            render_lines(lines, style, t=i / float(fps)).save(os.path.join(tmp, "%04d.png" % i))
        if frame:
            _frame_image(frame, style).convert("RGB").save(os.path.join(tmp, "base.jpg"),
                                                           quality=95)
            src = '-loop 1 -framerate %d -i "%s/base.jpg"' % (fps, tmp)
        else:
            src = '-f lavfi -i color=c=0x181a20:s=%dx%d:r=%d' % (style.width, style.height, fps)
        cmd = ('ffmpeg -hide_banner -v error -y %s -framerate %d -i "%s/%%04d.png" '
               '-filter_complex "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[v]" '
               '-map "[v]" -frames:v %d -c:v libx264 -preset veryfast -crf 23 -r %d "%s"'
               % (src, fps, tmp, total, fps, out_path))
        subprocess.run(cmd, shell=True, check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out_path


# --------------------------------------------------------------------------- srt

def stamp(seconds):
    ms = int(round(max(seconds, 0.0) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def srt_text(line, style, colour_keyword=True):
    """The cue text in logical order, with the keyword coloured if asked."""
    text = line["text"]
    if not colour_keyword:
        return text
    words = text.split()
    hot = keyword_indexes(words, line.get("keyword"))
    if not hot:
        return text
    head = " ".join(words[:hot[0]])
    body = " ".join(words[hot[0]:hot[-1] + 1])
    tail = " ".join(words[hot[-1] + 1:])
    hexcol = "#%02X%02X%02X" % style.keyword_fill[:3]
    return " ".join(p for p in (head, '<font color="%s">%s</font>' % (hexcol, body), tail) if p)


def to_srt(lines, style, colour_keyword=True, min_dur=0.4):
    """SubRip for the same lines. Nothing is reordered here: SRT carries logical
    order and the player does the bidi."""
    out = []
    for i, line in enumerate(lines, 1):
        words = line.get("words") or []
        start = float(words[0]["start"]) if words else 0.0
        end = float(words[-1]["end"]) if words else start + min_dur
        out.append("%d\n%s --> %s\n%s\n" % (i, stamp(start), stamp(max(end, start + min_dur)),
                                            srt_text(line, style, colour_keyword)))
    return "\n".join(out)


def write_srt(lines, path, style=None, colour_keyword=True):
    style = style or Style()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(to_srt(lines, style, colour_keyword))
    return path


# ------------------------------------------------------------------- self-check

def _alpha(img):
    return np.asarray(img.convert("RGBA").split()[3], dtype=np.float32) / 255.0


def _overlap(a, b):
    """How much of the two text shapes is the same shape, 0..1 (IoU of coverage)."""
    A, B = _alpha(a), _alpha(b)
    if A.shape != B.shape:
        B = np.asarray(Image.fromarray((B * 255).astype(np.uint8)).resize(
            (A.shape[1], A.shape[0]), Image.LANCZOS), dtype=np.float32) / 255.0
    inter = float(np.minimum(A, B).sum())
    union = float(np.maximum(A, B).sum())
    return inter / union if union else 1.0


def _ground_truth(text, style):
    """What FriBidi + HarfBuzz say the line looks like: one shaped draw per row.

    Rows are broken the same way our layout breaks them, so the comparison is
    between the same geometry and only the word order can differ. Only usable for
    a line one font can draw; a mixed Arabic/Latin line is checked by order.
    """
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    words = text.split()
    rows, size = _fit(words, style)
    font = word_font(text, style, size)
    asc, desc = font.getmetrics()
    line_h = int((asc + desc) * style.line_gap)
    width = int(max(probe.textlength(" ".join(r), font=font) for r in rows)) + 80
    img = Image.new("RGBA", (width, line_h * len(rows) + 80), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, row in enumerate(rows):
        d.text((40, 40 + i * line_h + asc), " ".join(row), font=font, fill=WHITE, anchor="ls")
    box = img.getbbox()
    return img.crop(box)


def _ours(text, style):
    """Our word-by-word layer with the decorations off, cropped to the text."""
    bare = Style(style=style.style, font=style.font, size=style.size, fill=WHITE,
                 keyword_fill=WHITE, stroke=0, stroke_fill=(0, 0, 0, 0), shadow=False,
                 bottom=style.bottom, width=style.width, height=style.height,
                 max_lines=style.max_lines, tracking=1.0, line_gap=style.line_gap)
    return _plate(text, bare, None)[0]


def _reverse_words(text):
    return " ".join(reversed(text.split()))


def selfcheck(proof=None, out=sys.stdout):
    """Render known lines and prove the order is right.

    For every pixel case our layer must match the ground truth of the correct line
    and must NOT match the ground truth of the reversed one. A run that matches
    the reversed reference fails, which is the whole point.
    """
    style = Style()
    pixel_cases = [
        ("the line that failed", FAILURE_LINE, FAILURE_WRONG),
        ("the same line, long", FAILURE_LINE + " و عدت", _reverse_words(FAILURE_LINE + " و عدت")),
        ("a lyric from the lab", "صاحبي الوحدة قتالة", _reverse_words("صاحبي الوحدة قتالة")),
        ("numbers inside the line", "الوقت 2026 خلاص", _reverse_words("الوقت 2026 خلاص")),
    ]
    rows, ok = [], True
    for label, correct, reversed_ in pixel_cases:
        mine = _ours(correct, style)
        good = _overlap(mine, _ground_truth(correct, style))
        bad = _overlap(mine, _ground_truth(reversed_, style))
        passed = good >= CORRECT_MIN and bad <= REVERSED_MAX and good - bad >= MARGIN_MIN
        ok = ok and passed
        rows.append((label, correct, good, bad, passed))

    # the drawn order is what the eye reads: first logical word rightmost, and a
    # Latin run keeps its own order inside an Arabic line
    order_ok = (draw_order(["صاحبي", "Mohamed", "Kamel", "خلاص"])
                == ["صاحبي", "Kamel", "Mohamed", "خلاص"])
    order_ok = order_ok and draw_order(["وأياك", "تقول", "ما"]) == ["وأياك", "تقول", "ما"]
    # a mixed line: the Arabic words run right to left, the Latin run keeps its own
    # order, and every word is drawn in a face that actually has its letters
    wide = Style(width=1400, max_lines=1)
    row = layout("صاحبي Mohamed Kamel خلاص", wide)[0][0]
    visual = [b[0] for b in sorted(row, key=lambda b: b[2])]
    latin_ok = visual == ["خلاص", "Mohamed", "Kamel", "صاحبي"]
    latin_ok = latin_ok and all((b[1].path == FALLBACK) == (word_direction(b[0]) == "L")
                                for b in row)
    latin_ok = latin_ok and _overlap(_ours("Mohamed", style),
                                     _ground_truth("Mohamed", style)) >= CORRECT_MIN

    # colouring the keyword must not move a single pixel
    plain, _, _ = _plate(FAILURE_LINE, Style(), None)
    hot, _, _ = _plate(FAILURE_LINE, Style(), "وأياك")
    recolour_ok = plain.size == hot.size and np.array_equal(_alpha(plain), _alpha(hot))
    if recolour_ok:
        diff = np.abs(np.asarray(plain, dtype=np.int16) - np.asarray(hot, dtype=np.int16))
        touched = np.argwhere(diff.sum(axis=2) > 0)
        recolour_ok = touched.size > 0 and int(
            touched[:, 1].max() - touched[:, 1].min()) < plain.width * 0.45

    # the SRT keeps logical order and carries the keyword
    lines = [{"text": FAILURE_LINE, "keyword": "وأياك",
              "words": [{"w": w, "start": i * 0.4, "end": i * 0.4 + 0.4}
                        for i, w in enumerate(FAILURE_LINE.split())]}]
    srt = to_srt(lines, Style(), colour_keyword=True)
    cue = srt.strip().split("\n")[2]
    plain_cue = re.sub(r"</?font[^>]*>", "", cue)
    srt_ok = plain_cue == FAILURE_LINE and '<font color="#00E5FF">وأياك</font>' in cue
    srt_plain_ok = to_srt(lines, Style(), colour_keyword=False).strip().split("\n")[2] == FAILURE_LINE

    if proof:
        _write_proof(proof, pixel_cases, style)

    print("rtl caption self-check", file=out)
    for label, text, good, bad, passed in rows:
        print("  %-22s %-40s correct %.2f  reversed %.2f  %s"
              % (label, text, good, bad, "ok" if passed else "FAIL"), file=out)
    for label, value in (("drawn order", order_ok), ("latin run order", latin_ok),
                         ("keyword recolour", recolour_ok),
                         ("srt logical order", srt_ok and srt_plain_ok)):
        print("  %-22s %s" % (label, "ok" if value else "FAIL"), file=out)
    passed_all = ok and order_ok and latin_ok and recolour_ok and srt_ok and srt_plain_ok
    print("  %s" % ("PASS" if passed_all
                    else "FAIL - refusing to pass a caption whose order is wrong"), file=out)
    return {"ok": passed_all, "cases": rows, "order": order_ok, "latin": latin_ok,
            "recolour": recolour_ok, "srt": srt_ok and srt_plain_ok}


def _write_proof(path, cases, style):
    """correct ground truth | our layer | reversed ground truth, one row per case."""
    pad = 20
    rows = [[_ground_truth(c, style), _ours(c, style), _ground_truth(r, style)]
            for _, c, r in cases]
    widths = [max(row[i].width for row in rows) + pad * 2 for i in range(3)]
    height = sum(max(im.height for im in row) + pad for row in rows) + pad
    canvas = Image.new("RGB", (sum(widths), height), (18, 20, 26))
    y = pad // 2
    for row in rows:
        x = 0
        for i, im in enumerate(row):
            canvas.paste(im, (x + (widths[i] - im.width) // 2, y))
            x += widths[i]
        y += max(im.height for im in row) + pad
    canvas.save(path)
    return path


# --------------------------------------------------------------------------- cli

def load_lines(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    style = Style.from_dict(data.get("style")) if isinstance(data, dict) else Style()
    items = data.get("lines", []) if isinstance(data, dict) else data
    lines = []
    for item in items:
        if isinstance(item, str):
            item = {"text": item}
        lines.append({"text": item["text"], "keyword": item.get("keyword"),
                      "words": item.get("words") or []})
    return lines, style


def main(argv):
    args = argv[1:]
    if not args:
        print(__doc__.strip())
        return 0
    if args[0] in ("--check", "-c"):
        proof = args[args.index("--proof") + 1] if "--proof" in args else None
        return 0 if selfcheck(proof=proof)["ok"] else 1
    if "--lines" in args:
        lines, style = load_lines(args[args.index("--lines") + 1])
        outdir = args[args.index("--outdir") + 1] if "--outdir" in args else "."
        frame = args[args.index("--frame") + 1] if "--frame" in args else None
        os.makedirs(outdir, exist_ok=True)
        print("still", burn_preview(lines, style, os.path.join(outdir, "caption.jpg"), frame=frame))
        print("srt", write_srt(lines, os.path.join(outdir, "caption.srt"), style))
        print("srt", write_srt(lines, os.path.join(outdir, "caption.plain.srt"), style,
                              colour_keyword=False))
        if "--clip" in args:
            print("clip", burn_clip(lines, style, os.path.join(outdir, "caption.mp4"), frame=frame))
        return 0

    text = args[0]
    keyword = args[args.index("--keyword") + 1] if "--keyword" in args else None
    out = args[args.index("--out") + 1] if "--out" in args else "caption.jpg"
    frame = args[args.index("--frame") + 1] if "--frame" in args else None
    seconds = float(args[args.index("--seconds") + 1]) if "--seconds" in args else 3.0
    style = Style()
    if out.endswith(".png"):
        plate, _, _ = _plate(text, style, keyword)
        plate.save(out)
        print(out, plate.size)
        return 0
    words = text.split()
    step = seconds / max(len(words), 1)
    line = {"text": text, "keyword": keyword,
            "words": [{"w": w, "start": i * step, "end": (i + 1) * step}
                      for i, w in enumerate(words)]}
    if out.endswith(".mp4"):
        print(burn_clip([line], style, out, frame=frame, seconds=seconds))
    else:
        print(burn_preview([line], style, out, frame=frame))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
