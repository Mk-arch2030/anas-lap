#!/usr/bin/env python3
"""Cyan wash: a colour hit that lands just before a cut, so the cut feels punched."""
NAME = "wash"
STAGE = 50


def add(s, spec):
    at = float(spec.get("at", 3.85))
    hold = float(spec.get("duration", 0.50))
    colour = spec.get("colour", "0x00E5FF")
    idx = s.add_input('-f lavfi -i color=c=%s:s=%dx%d:r=%d:d=%.3f'
                      % (colour, s.W, s.H, s.fps, hold))
    s.push("[%d:v]format=rgba,fade=t=in:st=0:d=0.10:alpha=1,"
           "fade=t=out:st=0.10:d=0.34:alpha=1,setpts=PTS-STARTPTS+%.3f/TB[cw];"
           "[%s][cw]overlay=enable='between(t,%.3f,%.3f)':eof_action=pass[vwash]"
           % (idx, at, s.cur, at, at + hold - 0.05), "vwash")
