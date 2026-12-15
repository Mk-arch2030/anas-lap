#!/usr/bin/env python3
"""Karaoke caption: the line is on screen dim and each word lights on its own
timestamp as it is sung.

    "caption": "...", "caption_motion": "karaoke",
    "karaoke": [{"w": "لو", "start": 0.0, "end": 0.42}, ...]

Times are relative to the shot. The face, size and bottom slot are the same as
the other caption presets; only the lighting changes.
"""
import os
import sys

NAME = "karaoke_caption"
STAGE = 100

CAPTIONS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         "..", "..", "captions"))
if CAPTIONS not in sys.path:
    sys.path.insert(0, CAPTIONS)

import karaoke  # noqa: E402
from effects import caption as caption_effect  # noqa: E402


def add(s, spec):
    d = os.path.join(s.tmp, "%02d-karaoke" % (s.index + 1))
    if not os.path.exists(os.path.join(d, "001.png")):
        karaoke.render_line(spec["text"], spec.get("words") or [], d,
                            dur=s.dur, fps=s.fps, bottom=spec.get("bottom"))
    caption_effect.gradient(s)
    idx = s.add_input('-framerate %d -i "%s/%%03d.png"' % (s.fps, d))
    s.push("[%d:v]format=rgba,tpad=stop_mode=clone:stop_duration=%.2f,"
           "setpts=PTS-STARTPTS[mcap];"
           "[%s][mcap]overlay=0:0:enable='between(t,0,%.2f)':eof_action=pass[vk]"
           % (idx, s.dur, s.cur, s.dur - 0.05), "vk")
