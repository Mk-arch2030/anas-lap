#!/usr/bin/env python3
"""Animated caption: the caption plate enters with one of the motion presets in
captions/motion.py (word-pop, rise-fade, keyword-punch) instead of a plain fade.

    "caption": "...", "caption_motion": "word-pop"

The words, the face, the size and the bottom slot are the same as the static
presets; only the entrance moves.
"""
import os
import sys

NAME = "motion_caption"
STAGE = 100

CAPTIONS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         "..", "..", "captions"))
if CAPTIONS not in sys.path:
    sys.path.insert(0, CAPTIONS)

import motion as caption_motion   # noqa: E402
from effects import caption as caption_effect   # noqa: E402


def add(s, spec):
    preset = spec.get("preset") or "word-pop"
    d = os.path.join(s.tmp, "%02d-motion-%s" % (s.index + 1, preset))
    if not os.path.exists(os.path.join(d, "001.png")):
        caption_motion.render_overlay(preset, spec["text"], d, delay=float(spec.get("delay", 0.0)))
    caption_effect.gradient(s)
    at = float(spec.get("at", 0.0))
    hold = max(s.dur - at, 0.5)
    idx = s.add_input('-framerate %d -i "%s/%%03d.png"' % (s.fps, d))
    s.push("[%d:v]format=rgba,tpad=stop_mode=clone:stop_duration=%.2f,"
           "setpts=PTS-STARTPTS+%.2f/TB[mcap];"
           "[%s][mcap]overlay=0:0:enable='between(t,%.2f,%.2f)':eof_action=pass[vmotion]"
           % (idx, hold, at, s.cur, at, s.dur - 0.05), "vmotion")
