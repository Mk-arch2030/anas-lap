#!/usr/bin/env python3
"""The shot itself: crop, Ken Burns move, grain, grade. Always the first module.

A shot's photo is never altered beyond crop, zoom/pan and colour grade.
"""
import os

from PIL import Image

NAME = "footage"
STAGE = 10

# named grades; a raw ffmpeg filter string also works ("colorbalance=...").
GRADES = {
    "none": "",
    "warm": "colorbalance=rs=0.22:rm=0.12:bs=-0.18:bm=-0.08,eq=brightness=0.03:saturation=1.12",
    "warm_cool": "colorbalance=rs=0.20:rm=0.10:bs=-0.16:bm=-0.06,eq=brightness=-0.03:contrast=1.05",
    "mono": "hue=s=0.35,eq=contrast=1.06",
    "cool": "colorbalance=bs=0.28:bm=0.18:rs=-0.14,eq=saturation=1.15",
    "mono_soft": "hue=s=0.40,eq=brightness=-0.01",
    "cool_soft": "colorbalance=bs=0.15:bm=0.10,eq=brightness=0.03:saturation=1.10",
    "red_hot": "colorbalance=rs=0.32:rm=0.18:bs=-0.25:bm=-0.12,eq=saturation=1.25",
    "teal": "colorbalance=bs=0.12:bm=0.08,eq=brightness=0.01",
    "mono_deep": "hue=s=0.35,eq=brightness=-0.02:contrast=1.05",
    "cool_bright": "colorbalance=bs=0.22:bm=0.14:rs=-0.10,eq=saturation=1.12:brightness=0.02",
    "bright": "eq=brightness=0.04:contrast=1.05",
    "crt": ("colorbalance=bs=0.45:bm=0.30:bh=0.18:rs=-0.18,"
            "eq=saturation=1.35:contrast=1.10,"
            "drawgrid=w=iw:h=3:t=1:c=black@0.22"),
}


def grade_filter(grade):
    if not grade:
        return ""
    if "=" in grade:
        return grade
    if grade not in GRADES:
        raise KeyError("unknown grade %r (known: %s)" % (grade, ", ".join(sorted(GRADES))))
    return GRADES[grade]


def move_exprs(move, frames, amp=0.08):
    n = max(frames - 1, 1)
    if move == "in":
        return "1+%.4f*in/%d" % (amp, n), "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if move == "out":
        return "%.4f-%.4f*in/%d" % (1.0 + amp, amp, n), "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if move == "lr":
        return "1.10", "(iw-iw/zoom)/2+(in/%d-0.5)*iw*0.06" % n, "ih/2-(ih/zoom/2)"
    if move == "rl":
        return "1.10", "(iw-iw/zoom)/2-(in/%d-0.5)*iw*0.06" % n, "ih/2-(ih/zoom/2)"
    raise ValueError("unknown move %r (in, out, lr, rl)" % move)


def prescale(s, spec):
    """Crop the photo and scale it once, so zoompan works on a clean source."""
    src = s.path(spec["photo"])
    crop = spec.get("crop")
    target = spec.get("prescale") or [int(round(s.W * 4 / 3.0)), int(round(s.H * 4 / 3.0)) + 1]
    key = "%02d-%s" % (s.index + 1, os.path.basename(src).replace(".", "_"))
    out = os.path.join(s.tmp, key + ".png")
    if os.path.exists(out):
        return out
    im = Image.open(src).convert("RGB")
    if crop:
        w, h, x, y = [int(v) for v in crop]
        im = im.crop((x, y, x + w, y + h))
    im = im.resize((int(target[0]), int(target[1])), Image.LANCZOS)
    im.save(out)
    return out


def tail(s, spec, parts):
    """The look that every shot shares, whatever the camera move was."""
    if float(spec.get("unsharp", 0.0)) > 0:
        parts.append("unsharp=5:5:%s:5:5:0.0" % spec["unsharp"])
    parts.append("noise=alls=%d:allf=t+u" % int(spec.get("noise", 0)))
    parts.append("eq=contrast=1.07:saturation=1.12:brightness=0.005")
    parts.append("vignette=a=PI/4.9")
    parts.append("unsharp=7:7:0.8:5:5:0.0")
    parts.append("eq=contrast=1.03")
    g = grade_filter(spec.get("grade"))
    if g:
        parts.append(g)
    parts.append("scale=%d:%d:flags=lanczos,setsar=1" % (s.W, s.H))
    parts.append("format=rgba")
    return parts


def add(s, spec):
    pan = spec.get("pan")
    if pan:
        # A slide across a still that is wider than 9:16: the window itself moves,
        # so the frame is a real vertical slice the whole way and nothing is stretched.
        w, h = [int(v) for v in pan["win"]]
        y = int(pan.get("y", 0))
        x0, x1 = int(pan["x0"]), int(pan["x1"])
        src = s.path(spec["photo"])
        idx = s.add_input('-loop 1 -framerate %d -t %.4f -i "%s"' % (s.fps, s.dur + 0.2, src))
        if idx != 0:
            raise RuntimeError("footage must be the first module of a shot")
        n = max(s.frames - 1, 1)
        parts = ["[%d:v]setsar=1,crop=w=%d:h=%d:x=%d+(%d-%d)*n/%d:y=%d,"
                 "scale=%d:%d:flags=lanczos,trim=end_frame=%d,setpts=PTS-STARTPTS"
                 % (idx, w, h, x0, x1, x0, n, y, s.W, s.H, s.frames)]
        s.push(",".join(tail(s, spec, parts)) + "[vbase]", "vbase")
        return
    img = prescale(s, spec)
    idx = s.add_input('-loop 1 -framerate %d -t %.4f -i "%s"' % (s.fps, s.dur + 0.2, img))
    if idx != 0:
        raise RuntimeError("footage must be the first module of a shot")
    z, xe, ye = move_exprs(spec.get("move", "in"), s.frames, float(spec.get("zoom", 0.08)))
    parts = ["[%d:v]setsar=1,zoompan=z='%s':x='%s':y='%s':d=1:s=%dx%d:fps=%d,"
             "trim=end_frame=%d,setpts=PTS-STARTPTS"
             % (idx, z, xe, ye, s.W, s.H, s.fps, s.frames)]
    s.push(",".join(tail(s, spec, parts)) + "[vbase]", "vbase")
