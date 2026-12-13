#!/usr/bin/env python3
"""Bottom gradient + caption plate. Always the last module of a shot, so the
words sit above every overlay the shot carries."""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import captions as caption_plates   # noqa: E402

NAME = "caption"
STAGE = 100


def gradient(s, cfg_key="gradient_top"):
    idx = s.loop_input(s.assets["gradient"])
    y = int(s.cfg.get(cfg_key, int(s.H * 0.729)))
    s.push("[%d:v]format=rgba,scale=%d:-1[gr];"
           "[%s][gr]overlay=x=0:y=%d:eof_action=pass[vog]" % (idx, s.W, s.cur, y), "vog")


def plate(s, png, width, bottom, fade_in_at, dur=None):
    dur = dur or s.dur
    idx = s.loop_input(png)
    s.push("[%d:v]format=rgba,scale=%d:-1,"
           "fade=t=in:st=%.2f:d=0.25:alpha=1,"
           "fade=t=out:st=%.3f:d=0.25:alpha=1,setpts=PTS-STARTPTS[plate];"
           "[%s][plate]overlay=x='(W-w)/2':y='%d-h-6*(t/%.3f)':eof_action=pass[vplate]"
           % (idx, width, fade_in_at, dur - 0.35, s.cur, bottom, dur), "vplate")


def add(s, spec):
    png = os.path.join(s.tmp, "%02d-caption.png" % (s.index + 1))
    caption_plates.render(spec["text"], s.cfg.get("caption_style", 2), png, width=s.W)
    gradient(s)
    plate(s, png, int(s.cfg.get("caption_width", s.W * 0.87)), int(s.cfg.get("caption_bottom", 1160)),
          float(spec.get("fade_in", 0.10)))
