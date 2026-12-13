#!/usr/bin/env python3
"""Neon perimeter frame: cyan top/left, red bottom/right, bloom, draw-on frames.

usage: border.py OUTDIR            writes OUTDIR/border_static.png and OUTDIR/anim/001..030.png
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 720, 1280
SS = 2
w, h = W * SS, H * SS
INSET = 10 * SS
STR = 9 * SS
CORE = 3 * SS
RAMP = 90 * SS
CYA = np.array([0, 229, 255], np.float32)
RED = np.array([255, 0, 45], np.float32)
OUT = sys.argv[1] if len(sys.argv) > 1 else "out"
os.makedirs(OUT + "/anim", exist_ok=True)


def lerp(a, b, f):
    return a[None, :] * (1.0 - f[:, None]) + b[None, :] * f[:, None]


def build():
    rgb = np.zeros((h, w, 3), np.float32)
    mask = np.zeros((h, w), np.float32)
    xs = np.arange(w, dtype=np.float32)
    # top edge: cyan, running to red at the right corner
    y0, y1 = INSET - STR // 2, INSET + STR // 2
    f = np.clip((xs - (w - RAMP)) / RAMP, 0, 1) ** 1.5
    rgb[y0:y1] = lerp(CYA, RED, f)[None]
    mask[y0:y1] = 1
    # bottom edge: red, running to cyan at the left corner
    y0, y1 = h - INSET - STR // 2, h - INSET + STR // 2
    f = np.clip(1.0 - xs / RAMP, 0, 1) ** 1.5
    rgb[y0:y1] = lerp(CYA, RED, f)[None]
    mask[y0:y1] = 1
    # left edge cyan, right edge red
    rgb[:, INSET - STR // 2:INSET + STR // 2] = CYA
    mask[:, INSET - STR // 2:INSET + STR // 2] = 1
    rgb[:, w - INSET - STR // 2:w - INSET + STR // 2] = RED
    mask[:, w - INSET - STR // 2:w - INSET + STR // 2] = 1
    # white-hot core
    core = np.zeros((h, w), np.float32)
    c0, c1 = INSET - CORE // 2, INSET + CORE // 2
    core[c0:c1] = 1
    core[h - INSET - CORE // 2:h - INSET + CORE // 2] = 1
    core[:, c0:c1] = 1
    core[:, w - INSET - CORE // 2:w - INSET + CORE // 2] = 1
    g1 = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(6 * SS)), np.float32) / 255
    g2 = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(17 * SS)), np.float32) / 255
    alpha = np.clip(mask + 0.80 * g1 + 0.42 * g2, 0, 1)
    cw = np.asarray(Image.fromarray((core * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(1.2 * SS)), np.float32)[:, :, None] / 255 * 0.62
    col = rgb * (1 - cw) + 255.0 * cw
    return np.dstack([np.clip(col, 0, 255), alpha * 255]).astype(np.uint8)


def down(a):
    return Image.fromarray(a, "RGBA").resize((W, H), Image.LANCZOS)


full = build()
down(full).save(OUT + "/border_static.png")
fa = full.astype(np.float32)
for i in range(30):
    t = i / 30.0
    hbar = min(max((t - 0.07) / 0.06, 0.0), 1.0)
    u = min(max((t - 0.10) / 0.75, 0.0), 1.0)
    prog = 1.0 - (1.0 - u) ** 2
    a = fa.copy()
    if hbar <= 0:
        a[:, :, 3] = 0
    else:
        keep = np.zeros((h, 1), np.float32)
        keep[:INSET + STR] = hbar
        keep[h - INSET - STR:] = hbar
        keep[int(h * (1.0 - prog)):] = 1.0          # left edge grows up from bottom-left
        keep[:int(h * prog)] = 1.0                  # right edge grows down from top-right
        a[:, :, 3] *= keep
    down(a.astype(np.uint8)).save("%s/anim/%03d.png" % (OUT, i + 1))
print("border written to", OUT)
