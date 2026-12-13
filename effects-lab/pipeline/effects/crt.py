#!/usr/bin/env python3
"""Closing fade: the last shot sinks to black before the loop restarts."""
NAME = "crt"
STAGE = 70


def add(s, spec):
    hold = float(spec.get("hold", 0.95))
    fade = float(spec.get("fade", 0.90))
    st = max(s.dur - hold, 0.0)
    s.push("[%s]fade=t=out:st=%.3f:d=%.3f[vcrt]" % (s.cur, st, fade), "vcrt")
