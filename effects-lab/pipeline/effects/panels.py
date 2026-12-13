#!/usr/bin/env python3
"""Split panels: the frame breaks into three vertical strips with pale gaps.

Only for busy shots (the kids photo, the comic); never over a face close-up.
"""
NAME = "panels"
STAGE = 30


def add(s, spec):
    t0 = float(spec.get("from", 1.4))
    t1 = float(spec.get("to", 3.0))
    w = lambda v: int(round(s.W * v / 720.0))   # noqa: E731 - authored at 720 wide
    strip = w(236)
    s.push("[%s]split=2[pmsrc][pmres];[pmsrc]split=4[pa][pb][pc][pd];"
           "[pa]crop=%d:%d:0:0[ps1];"
           "[pb]crop=%d:%d:%d:0[ps2];"
           "[pc]crop=%d:%d:%d:0[ps3];"
           "[pd]colorlevels=rimax=0.22:gimax=0.22:bimax=0.22,hue=s=0.5[pbase];"
           "[pbase][ps1]overlay=0:0[p1];"
           "[p1][ps2]overlay=%d:%d[p2];"
           "[p2][ps3]overlay=%d:0[pfull];"
           "[pmres][pfull]overlay=0:0:enable='between(t,%.2f,%.2f)'[vpanels]"
           % (s.cur, strip, s.H, strip, s.H, w(242), strip, s.H, w(484),
              w(242), w(-12), w(484), t0, t1), "vpanels")
