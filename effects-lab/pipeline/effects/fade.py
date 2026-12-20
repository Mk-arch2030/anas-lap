#!/usr/bin/env python3
"""Plain fade from black at the head of a shot, or to black at its tail."""
NAME = "fade"
STAGE = 85


def add(s, spec):
    parts = []
    fin = float(spec.get("in", 0) or 0)
    fout = float(spec.get("out", 0) or 0)
    if fin > 0:
        parts.append("fade=t=in:st=0:d=%.2f" % fin)
    if fout > 0:
        parts.append("fade=t=out:st=%.3f:d=%.2f" % (max(s.dur - fout, 0.0), fout))
    if parts:
        s.push("[%s]%s[vfade]" % (s.cur, ",".join(parts)), "vfade")
