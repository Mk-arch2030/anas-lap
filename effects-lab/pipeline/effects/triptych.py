#!/usr/bin/env python3
"""Triptych: three strips of the same shot with pale gaps; the middle strip is
desaturated and lifted, so the picture reads as three panels, not one photo."""
NAME = "triptych"
STAGE = 30


def add(s, spec):
    w = lambda v: int(round(s.W * v / 720.0))   # noqa: E731 - authored at 720 wide
    strip = w(232)
    gap = spec.get("gap_colour", "0xEDEDED")
    lift = float(spec.get("lift", 0.04))
    s.push("[%s]split=4[ta][tb][tc][td];"
           "[ta]crop=%d:%d:0:0[ts1];"
           "[tb]crop=%d:%d:%d:0,hue=s=0.30,eq=brightness=%.2f[ts2];"
           "[tc]crop=%d:%d:%d:0[ts3];"
           "[td]drawbox=c=%s:t=fill[tbase];"
           "[tbase][ts1]overlay=0:0[t1];"
           "[t1][ts2]overlay=%d:%d[t2];"
           "[t2][ts3]overlay=%d:0[vtriptych]"
           % (s.cur, strip, s.H, strip, s.H, w(244), lift, strip, s.H, w(488),
              gap, w(244), w(-18), w(488)), "vtriptych")
