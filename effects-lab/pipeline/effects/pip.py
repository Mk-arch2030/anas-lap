#!/usr/bin/env python3
"""Picture in picture: a second photo lives inside the frame as a small inset.

Use it when a shot only has two photos to work with — the second one sits in a
corner over the first, framed by a thin bright border.

    "effects": [{"name": "pip", "photo": "media/photos/p2.jpg",
                 "corner": "tr", "width": 0.34, "border": "#00E5FF",
                 "from": 0.8, "to": 6.2, "entrance": "scale"}]

Options
    photo      the inset picture (required)
    corner     tl, tr, bl, br          (default tr)
    width      inset width as a fraction of the frame width (default 0.34)
    margin     distance from the frame edge, px (default 34)
    border     border colour, or null for none (default the caption cyan)
    border_px  border thickness, px (default 4)
    from/to    when it appears and disappears, seconds into the shot
    entrance   scale, slide or none (default scale)
    enter      entrance length, seconds (default 0.45)

The inset is a crop-and-fit of the photo at its own aspect ratio: nothing is
stretched, and the border is drawn outside the picture so no pixels are lost.
"""
import os

from PIL import Image

NAME = "pip"
STAGE = 45

CYAN = (0, 229, 255, 255)


def _colour(value, default=CYAN):
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        v = list(value) + [255] * (4 - len(value))
        return tuple(int(x) for x in v[:4])
    s = str(value).strip().lstrip("#")
    if len(s) == 6:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), 255)
    if len(s) == 8:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), int(s[6:8], 16))
    return default


def _plate(s, spec):
    """The inset as one RGBA PNG: the photo at its own aspect, plus its border."""
    src = s.path(spec["photo"])
    width = max(48, int(round(s.W * float(spec.get("width", 0.34)))))
    bpx = int(spec.get("border_px", 4))
    colour = _colour(spec.get("border"), CYAN)
    key = "%02d-pip-%s-%d-%d-%s.png" % (s.index + 1, os.path.basename(src).replace(".", "_"),
                                        width, bpx, "b" if colour else "n")
    out = os.path.join(s.tmp, key)
    if os.path.exists(out):
        return out, width
    im = Image.open(src).convert("RGB")
    h = max(48, int(round(width * im.height / float(im.width))))
    im = im.resize((width, h), Image.LANCZOS)
    if not colour or bpx <= 0:
        im.save(out)
        return out, width
    pad = bpx
    plate = Image.new("RGBA", (width + pad * 2, h + pad * 2), colour)
    plate.paste(im, (pad, pad))
    plate.save(out)
    return out, width


def add(s, spec):
    plate, width = _plate(s, spec)
    idx = s.loop_input(plate)
    corner = str(spec.get("corner", "tr")).lower()
    margin = int(spec.get("margin", 34))
    frm = float(spec.get("from", 0.6))
    to = float(spec.get("to", s.dur))
    entrance = str(spec.get("entrance", "scale")).lower()
    enter = max(0.05, float(spec.get("enter", 0.45)))

    if entrance == "scale":
        # grow from 86% to full size; x/y follow the overlay's own width (w)
        size = "scale=w='%d*(0.86+0.14*min(t/%.3f\\,1))':h=-2:eval=frame" % (width, enter)
        ease = "min(t/%.3f\\,1)" % enter
        dx = "0"
    elif entrance == "slide":
        size = "scale=w=%d:h=-2" % width
        ease = "min(t/%.3f\\,1)" % enter
        dx = "(%d*(1-%s))" % (min(width, 140), ease)
    else:
        size = "scale=w=%d:h=-2" % width
        ease = "1"
        dx = "0"

    if corner in ("tl", "bl"):
        x = "%d - %s" % (margin, dx)
    else:
        x = "W-w-%d + %s" % (margin, dx)
    y = "%d" % margin if corner in ("tl", "tr") else "H-h-%d" % margin

    s.push("[%d:v]format=rgba,%s,setsar=1[pipsrc];"
           "[%s][pipsrc]overlay=x='%s':y='%s':enable='between(t,%.3f,%.3f)':eof_action=pass[vpip]"
           % (idx, size, s.cur, x, y, frm, to), "vpip")
