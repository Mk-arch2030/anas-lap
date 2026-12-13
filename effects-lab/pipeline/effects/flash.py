#!/usr/bin/env python3
"""White flash: a bright hit that fades out over a fraction of a second."""
NAME = "flash"
STAGE = 20


def add(s, spec):
    at = float(spec.get("at", 0.10))
    hold = float(spec.get("duration", 0.14))
    fade = float(spec.get("fade", 0.11))
    idx = s.add_input('-f lavfi -i color=white:s=%dx%d:r=%d:d=%.3f'
                      % (s.W, s.H, s.fps, hold))
    s.push("[%d:v]format=rgba,fade=t=out:st=0:d=%.3f:alpha=1,setpts=PTS-STARTPTS+%.3f/TB[fl];"
           "[%s][fl]overlay=enable='between(t,%.3f,%.3f)':eof_action=pass[vflash]"
           % (idx, fade, at, s.cur, at, at + hold + 0.01), "vflash")
