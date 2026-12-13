#!/usr/bin/env python3
"""Closing credit plate («ويجز - الغسالة»): same bottom slot as a caption, fades
in a little later and carries no accent word."""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import captions as caption_plates   # noqa: E402
from effects import caption as caption_effect   # noqa: E402

NAME = "credit"
STAGE = 101


def add(s, spec):
    png = os.path.join(s.tmp, "%02d-credit.png" % (s.index + 1))
    caption_plates.render_credit(spec["text"], s.cfg.get("caption_style", 2), png, width=s.W)
    caption_effect.gradient(s)
    caption_effect.plate(s, png, int(s.cfg.get("caption_width", s.W * 0.87)),
                         int(s.cfg.get("caption_bottom", 1160)),
                         float(spec.get("fade_in", 0.45)))
