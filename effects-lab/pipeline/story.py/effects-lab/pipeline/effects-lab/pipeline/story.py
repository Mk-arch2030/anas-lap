#!/usr/bin/env python3
"""One song in, one story config out.

A "song" file names the track, the lyric lines and the sung sections. This turns
any section of any song into an engine config: real word timings from
pipeline/align.py, true 9:16 plates from pipeline/library.py, one photo per N
lines, one shot per line.

    python3 pipeline/story.py --song songs/sultan.json --section chorus \
        --photos photos3 --name chorus-demo --render

Add a second song by dropping its mp3 in media/audio/, its lines in lyrics/ and
a small JSON in songs/ — nothing else in the pipeline changes.

Song file
    {"slug": "...", "title": "...", "track": "media/audio/x.mp3",
     "lyrics": "lyrics/x.txt",
     "sections": [{"name": "verse1", "start": 12.94, "end": 58.36, "lines": [1, 8]}]}
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import align      # noqa: E402
import library    # noqa: E402

FPS = 30
STYLE = {
    "width": 720,
    "height": 1280,
    "fps": FPS,
    "caption_style": 2,
    "caption_bottom": 1160,
    "caption_width": 627,
    "gradient_top": 933,
    "segment_encode": {"preset": "fast", "crf": 16},
    "final_encode": {"preset": "medium", "crf": 25, "tune": "stillimage",
                     "x264_params": "aq-mode=3:aq-strength=1.0:deblock=-1,-1"},
}


def load_song(path):
    song = json.load(open(path, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(path))
    for key in ("track", "lyrics"):
        p = song[key]
        if not os.path.isabs(p):
            song[key] = os.path.normpath(os.path.join(ROOT, p))
    return song, base


def section_of(song, name):
    for sec in song["sections"]:
        if sec["name"] == name:
            return sec
    raise SystemExit("no section %r in %s (have: %s)"
                     % (name, song.get("slug"), ", ".join(s["name"] for s in song["sections"])))


def photos_of(spec, count):
    """'photos3' -> its images in order; or a comma list of names; repeated to fit."""
    if "," in spec:
        names = [p.strip() for p in spec.split(",") if p.strip()]
    else:
        names = [e["name"] for e in library.scan() if e["name"].startswith(spec.rstrip("/") + "/")]
    if not names:
        raise SystemExit("no photos matched %r" % spec)
    out = []
    i = 0
    while len(out) < count:
        out.append(names[i % len(names)])
        i += 1
    return out


def build(args):
    song, _base = load_song(args.song)
    sec = section_of(song, args.section)
    lines = [l.strip() for l in open(song["lyrics"], encoding="utf-8") if l.strip()]
    first, last = sec.get("lines", [1, len(lines)])
    picked = lines[first - 1:last]

    words = align.transcribe(song["track"], args.from_word or None, args.to_word or None)
    starts, hits = align.line_map(lines, words)
    abs_starts = starts[first - 1:last]

    start = float(sec["start"])
    end = float(sec["end"]) + float(args.tail)
    rel = [max(0.0, s - start) for s in abs_starts]
    if args.snap is not None:
        rel = [round(r / args.snap) * args.snap for r in rel]

    per = max(1, int(args.per_photo))
    n_photos = (len(picked) + per - 1) // per
    names = photos_of(args.photos, n_photos)

    # frames per line, rounded so the boundaries land on whole frames
    bounds = [int(round(r * FPS)) for r in rel] + [int(round((end - start) * FPS))]
    shots = []
    for i, line in enumerate(picked):
        frames = bounds[i + 1] - bounds[i]
        if frames <= 0:
            raise SystemExit("line %d has no frames; check the section times" % (i + 1))
        photo = names[min(i // per, len(names) - 1)]
        shot = {
            "photo": os.path.relpath(library.plate(photo, 720), ROOT),
            "prescale": [720, 1280],
            "frames": frames,
            "move": "in" if i % 2 == 0 else "out",
            "noise": 6,
            "unsharp": 0.0,
            "grade": "none",
            "effects": [],
            "caption": line,
            "caption_motion": "word-pop",
            "caption_at": 0.0,
            "caption_delay": -0.1,
        }
        if args.closing and i == len(picked) - 1:
            shot["effects"].append({"name": "closing-frame", "fade": 1.4})
        shots.append(shot)

    name = args.name or ("%s-%s" % (song["slug"], sec["name"]))
    outdir = os.path.join(ROOT, "config", "generated")
    os.makedirs(outdir, exist_ok=True)
    cfg = dict(STYLE)
    cfg.update({
        "name": name,
        "base": os.path.relpath(ROOT, outdir),
        "sheet_columns": min(4, max(2, n_photos)),
        "audio": {"path": os.path.relpath(song["track"], ROOT),
                  "start": round(start, 3),
                  "duration": round(end - start, 3)},
        "outputs": {"audio": "out/%s-720.mp4" % name},
        "shots": shots,
    })
    path = os.path.join(outdir, name + ".json")
    json.dump(cfg, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("%s: %s %s -> %s (%.2fs, %d lines, %d photos)"
          % (name, song.get("title", song["slug"]), sec["name"], name, end - start, len(picked), n_photos))
    for i, (line, r, h) in enumerate(zip(picked, rel, hits[first - 1:last]), 1):
        print("  L%-2d %7.2f  %d/%d  %s" % (i, r, h, len(line.split()), line))
    print("wrote", os.path.relpath(path, ROOT))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--section", required=True)
    ap.add_argument("--photos", default="photos3", help="folder name under media/, or a comma list")
    ap.add_argument("--per-photo", type=int, default=2, help="lines per photo (default 2)")
    ap.add_argument("--tail", type=float, default=0.0, help="seconds of music after the last word")
    ap.add_argument("--snap", type=float, default=None, help="round line starts to this grid, e.g. 0.0333")
    ap.add_argument("--closing", action="store_true", help="warm glow on the last shot")
    ap.add_argument("--name", default=None)
    ap.add_argument("--from-word", type=float, default=None, help="only transcribe from here (seconds)")
    ap.add_argument("--to-word", type=float, default=None, help="only transcribe up to here")
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)
    path = build(args)
    if args.render:
        import engine
        engine.build(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
