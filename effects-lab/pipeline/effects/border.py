#!/usr/bin/env python3
"""Neon perimeter border: cyan on top/left, red on bottom/right.

`"anim": true` draws it on at the start of the shot (horizontal bars first, then
the sides travel and close the frame) and hands over to the still border; other
shots get the still border for their whole length.
"""
NAME = "border"
STAGE = 60


def add(s, spec):
    if spec.get("anim"):
        idx = s.add_input('-framerate %d -i "%s/%%03d.png"' % (s.fps, s.assets["border_anim"]))
        s.push("[%d:v]format=rgba,setpts=PTS-STARTPTS[ba];"
               "[%s][ba]overlay=0:0:eof_action=pass[vba]" % (idx, s.cur), "vba")
    idx = s.loop_input(s.assets["border_static"])
    enable = ""
    if spec.get("anim"):
        enable = ":enable='gte(t,%.2f)'" % float(spec.get("handover", 1.0))
    s.push("[%d:v]format=rgba[bs];[%s][bs]overlay=0:0%s:eof_action=pass[vborder]"
           % (idx, s.cur, enable), "vborder")
