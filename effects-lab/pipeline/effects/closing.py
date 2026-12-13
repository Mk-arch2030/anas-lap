#!/usr/bin/env python3
"""Closing frame: a warm golden glow that settles around the last shot.

Not a drawn rectangle — a soft light that sits on the inside edge of the frame,
strongest at the border and fading inwards, then fades in as the closing shot
starts and stays to the end.

    "effects": [{"name": "closing-frame", "fade": 1.4, "start": 0.0}]

Options
    fade     seconds the glow takes to come up (default 1.4)
    start    when it starts coming up, seconds into the shot (default 0.0)
    colour   glow colour as #rrggbb (default #FFB347, warm gold)
    depth    how far the glow reaches inwards, fraction of the short side (default 0.10)
    strength 0..1 peak opacity at the very edge (default 0.85)
"""
import os

import numpy as np
from PIL import Image

NAME = "closing-frame"
STAGE = 70


def _hex(value, default=(255, 179, 71)):
    s = str(value or "").strip().lstrip("#")
    if len(s) != 6:
        return default
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _glow(s, spec):
    colour = _hex(spec.get("colour"), (255, 179, 71))
    depth = max(0.02, float(spec.get("depth", 0.10)))
    strength = min(1.0, max(0.0, float(spec.get("strength", 0.85))))
    key = "%02d-closing-%s-%d-%d.png" % (s.index + 1, "%02x%02x%02x" % colour,
                                         int(depth * 1000), int(strength * 100))
    out = os.path.join(s.tmp, key)
    if os.path.exists(out):
        return out

    w, h = s.W, s.H
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.minimum(np.minimum(x, w - 1 - x), np.minimum(y, h - 1 - y))
    reach = depth * min(w, h)
    # soft falloff inwards, plus a slightly hotter first few pixels at the edge
    alpha = np.exp(-(d / reach) ** 2)
    alpha = alpha * (0.72 + 0.28 * np.exp(-(d / (reach * 0.18)) ** 2))
    alpha = np.clip(alpha * strength, 0.0, 1.0)

    img = np.zeros((h, w, 4), dtype=np.uint8)
    img[:, :, 0] = colour[0]
    img[:, :, 1] = colour[1]
    img[:, :, 2] = colour[2]
    img[:, :, 3] = (alpha * 255).astype(np.uint8)
    Image.fromarray(img, "RGBA").save(out)
    return out


def add(s, spec):
    png = _glow(s, spec)
    idx = s.loop_input(png)
    start = max(0.0, float(spec.get("start", 0.0)))
    fade = max(0.05, float(spec.get("fade", 1.4)))
    s.push("[%d:v]format=rgba,fade=t=in:st=%.3f:d=%.3f:alpha=1[glow];"
           "[%s][glow]overlay=0:0:eof_action=pass[vclose]"
           % (idx, start, fade, s.cur), "vclose")
