#!/usr/bin/env python3
"""Diagonal light sweep: a soft streak crosses the frame once per shot."""
NAME = "sheen"
STAGE = 40


def add(s, spec):
    travel = float(spec.get("seconds", 0.55))
    span = float(spec.get("span", 1720))
    start = float(spec.get("from", -1000))
    idx = s.loop_input(s.assets["streak"])
    s.push("[%d:v]format=rgba[st];"
           "[%s][st]overlay=x='%.0f+%.0f*min(t/%.3f,1)':y=0:eof_action=pass[vsheen]"
           % (idx, s.cur, start, span, travel), "vsheen")
