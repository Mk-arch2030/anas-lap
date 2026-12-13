#!/usr/bin/env python3
"""Generated assets the effects share: the neon border frames.

The gradient and the light streak are plain PNGs shipped in pipeline/assets/.
The border is generated here so its colours and thickness come from the config
instead of being baked into a file.
"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")


def _rgb(hex_colour):
    h = hex_colour.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def _lerp(a, b, f):
    return a[None, :] * (1.0 - f[:, None]) + b[None, :] * f[:, None]


def build_border(W, H, colour_a, colour_b, inset=10, thickness=9, core=3, ramp=90, ss=2):
    """The full border at supersampled size: colour_a on top/left, colour_b on bottom/right."""
    w, h = W * ss, H * ss
    inset *= ss
    thickness *= ss
    core *= ss
    ramp *= ss
    ca, cb = _rgb(colour_a), _rgb(colour_b)

    rgb = np.zeros((h, w, 3), np.float32)
    mask = np.zeros((h, w), np.float32)
    xs = np.arange(w, dtype=np.float32)

    y0, y1 = inset - thickness // 2, inset + thickness // 2
    f = np.clip((xs - (w - ramp)) / ramp, 0.0, 1.0) ** 1.5
    rgb[y0:y1, :, :] = _lerp(ca, cb, f)[None, :, :]
    mask[y0:y1, :] = 1.0

    yb = h - inset
    y0, y1 = yb - thickness // 2, yb + thickness // 2
    f = np.clip(1.0 - xs / ramp, 0.0, 1.0) ** 1.5
    rgb[y0:y1, :, :] = _lerp(ca, cb, f)[None, :, :]
    mask[y0:y1, :] = 1.0

    x0, x1 = inset - thickness // 2, inset + thickness // 2
    rgb[:, x0:x1, :] = ca
    mask[:, x0:x1] = 1.0

    xr = w - inset
    x0, x1 = xr - thickness // 2, xr + thickness // 2
    rgb[:, x0:x1, :] = cb
    mask[:, x0:x1] = 1.0

    core_m = np.zeros((h, w), np.float32)
    c0, c1 = inset - core // 2, inset + core // 2
    core_m[c0:c1, :] = 1.0
    core_m[h - inset - core // 2:h - inset + core // 2, :] = 1.0
    core_m[:, c0:c1] = 1.0
    core_m[:, w - inset - core // 2:w - inset + core // 2] = 1.0

    g1 = np.asarray(Image.fromarray((mask * 255).astype(np.uint8))
                    .filter(ImageFilter.GaussianBlur(6 * ss)), np.float32) / 255.0
    g2 = np.asarray(Image.fromarray((mask * 255).astype(np.uint8))
                    .filter(ImageFilter.GaussianBlur(17 * ss)), np.float32) / 255.0
    alpha = np.clip(mask + 0.80 * g1 + 0.42 * g2, 0.0, 1.0)

    hot = np.asarray(Image.fromarray((core_m * 255).astype(np.uint8))
                     .filter(ImageFilter.GaussianBlur(1.2 * ss)), np.float32)[:, :, None] / 255.0
    hot = np.clip(hot * 0.62, 0.0, 1.0)
    col = rgb * (1.0 - hot) + 255.0 * hot
    out = np.dstack([np.clip(col, 0, 255), alpha * 255.0]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def draw_on_frames(full, W, H, count, fps):
    """The draw-on: horizontal bars first, then the sides travel and close the frame."""
    arr = np.asarray(full, np.float32)
    h, w = arr.shape[:2]
    inset = 10 * (w // W)
    thickness = 9 * (w // W)
    frames = []
    for i in range(count):
        t = i / float(fps)
        hbar = float(np.clip((t - 0.07) / 0.06, 0.0, 1.0))
        u = float(np.clip((t - 0.10) / 0.75, 0.0, 1.0))
        prog = 1.0 - (1.0 - u) ** 2
        a = arr.copy()
        if hbar <= 0.0:
            a[:, :, 3] = 0.0
        else:
            keep = np.zeros((h, 1), np.float32)
            keep[:inset + thickness, 0] = hbar
            keep[h - inset - thickness:, 0] = hbar
            keep[int(h * (1.0 - prog)):, 0] = 1.0
            keep[:int(h * prog), 0] = 1.0
            a[:, :, 3] = a[:, :, 3] * keep
        frames.append(Image.fromarray(a.astype(np.uint8), "RGBA").resize((W, H), Image.LANCZOS))
    return frames


def ensure(cfg, workdir):
    """Paths to every shared asset, generating the border once per build."""
    b = cfg.get("border") or {}
    W, H = int(cfg["width"]), int(cfg["height"])
    fps = int(cfg.get("fps", 30))
    key = "%dx%d-%s-%s-%s-%s" % (W, H, b.get("top", "#00E5FF"), b.get("bottom_right", "#FF002D"),
                                 b.get("inset", 10), b.get("thickness", 9))
    d = os.path.join(workdir, "border", key)
    static = os.path.join(d, "border_static.png")
    anim = os.path.join(d, "anim")
    if not os.path.exists(static):
        os.makedirs(anim, exist_ok=True)
        full = build_border(W, H, b.get("top", "#00E5FF"), b.get("bottom_right", "#FF002D"),
                            inset=int(b.get("inset", 10)), thickness=int(b.get("thickness", 9)),
                            core=int(b.get("core", 3)), ramp=int(b.get("ramp", 90)))
        full.resize((W, H), Image.LANCZOS).save(static)
        count = int(b.get("anim_frames", 30))
        for i, im in enumerate(draw_on_frames(full, W, H, count, fps)):
            im.save(os.path.join(anim, "%03d.png" % (i + 1)))
    return {
        "gradient": os.path.join(ASSETS, "gradient.png"),
        "streak": os.path.join(ASSETS, "streak.png"),
        "border_static": static,
        "border_anim": anim,
    }
