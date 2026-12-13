#!/usr/bin/env python3
"""The photo library: every still we work with, indexed and ready as 9:16 plates.

    python3 pipeline/library.py            # index + table
    python3 pipeline/library.py --json     # machine readable

Every photo in media/photos* is listed with its real size. `plate()` then cuts a
true 9:16 frame out of it (never stretched, never letterboxed) at a chosen
horizontal centre and caches the result under media/plates/, which is what the
configs point at.

A landscape photo cannot give a 9:16 frame that holds two things far apart; the
`pan` option in pipeline/effects/footage.py is the answer there, and `wide()`
reports which photos need it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MEDIA = os.path.join(ROOT, "media")
PLATES = os.path.join(MEDIA, "plates")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")


def scan():
    """Every still in the media folders, with its size and what it can become."""
    out = []
    for folder in sorted(os.listdir(MEDIA)):
        d = os.path.join(MEDIA, folder)
        if not os.path.isdir(d) or not folder.startswith("photos"):
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.lower().endswith(IMAGE_EXT):
                continue
            path = os.path.join(d, fn)
            try:
                w, h = Image.open(path).size
            except Exception:
                continue
            out.append({
                "name": "%s/%s" % (folder, fn),
                "path": os.path.relpath(path, ROOT),
                "width": w,
                "height": h,
                "aspect": round(w / float(h), 4),
                "portrait": h > w,
                "nine16": abs(w / float(h) - 9 / 16.0) < 0.01,
                "pan": w > h,          # landscape: a still 9:16 slice, or a pan
            })
    return out


def find(name):
    """Look a photo up by 'photos3/p1.jpg', by stem ('p1') or by full path."""
    if os.path.isabs(name) and os.path.exists(name):
        return name
    direct = os.path.join(ROOT, name)
    if os.path.exists(direct):
        return direct
    for entry in scan():
        stem = os.path.splitext(os.path.basename(entry["name"]))[0]
        if name in (entry["name"], stem):
            return os.path.join(ROOT, entry["path"])
    raise KeyError("no photo called %r in the library" % name)


def plate(name, width=720, centre=None):
    """A 9:16 plate of this photo at `width`, cached. centre is 0..1 across the frame."""
    src = find(name)
    im = Image.open(src).convert("RGB")
    w, h = im.size
    target_h = int(round(width * 16 / 9.0))
    if w / float(h) > 9 / 16.0:                     # wider than 9:16: crop the sides
        cw = max(2, int(round(h * 9 / 16.0)))
        cx = 0 if centre is None else int(round((w - cw) * max(0.0, min(1.0, centre))))
        box = (cx, 0, cx + cw, h)
    else:                                           # taller: crop top/bottom
        ch = max(2, int(round(w * 16 / 9.0)))
        cy = 0 if centre is None else int(round((h - ch) * max(0.0, min(1.0, centre))))
        box = (0, cy, w, cy + ch)
    os.makedirs(PLATES, exist_ok=True)
    stem = os.path.splitext(os.path.basename(src))[0]
    tag = "c" if centre is None else ("c%d" % int(round(centre * 100)))
    out = os.path.join(PLATES, "%s-%d-%s.jpg" % (stem, width, tag))
    if not os.path.exists(out):
        im.crop(box).resize((width, target_h), Image.LANCZOS).save(out, quality=95)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    entries = scan()
    if args.json:
        print(json.dumps(entries, ensure_ascii=False, indent=1))
        return 0
    print("%-22s %10s %6s  %s" % ("photo", "size", "aspect", "note"))
    for e in entries:
        note = "pan / wide" if e["pan"] else ("9:16 already" if e["nine16"] else "")
        print("%-22s %4dx%-5d %6.2f  %s" % (e["name"], e["width"], e["height"], e["aspect"], note))
    print("\n%d photos. plates: python3 -c \"import sys;sys.path.insert(0,'pipeline');"
          "import library;print(library.plate('%s'))\"" % (len(entries), entries[0]["name"] if entries else "p1"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
