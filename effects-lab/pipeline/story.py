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

    start = float(sec["start"])
    end = float(sec["end"]) + float(args.tail)

    # Align inside the section window only. Aligning the whole song lets a chorus
    # line latch onto an earlier repeat of the same words, which put lines before
    # the section start and left the last one with no frames.
    win_start = float(args.from_word) if args.from_word is not None else max(0.0, start - 1.5)
    win_end = float(args.to_word) if args.to_word is not None else end + 1.5
    words = align.transcribe(song["track"], win_start, win_end)
    starts, hits = align.line_map(picked, words)

    dur = end - start
    vals = [None if s is None else s - start for s in starts]
    n = len(vals)
    known = [i for i in range(n) if vals[i] is not None]
    if not known:
        vals = [dur * i / max(1, n) for i in range(n)]
    else:
        for i in range(n):
            if vals[i] is not None:
                continue
            before = [j for j in known if j < i]
            after = [j for j in known if j > i]
            if before and after:
                a, b = before[-1], after[0]
                vals[i] = vals[a] + (vals[b] - vals[a]) * (i - a) / (b - a)
            elif before:
                vals[i] = vals[before[-1]] + 0.6 * (i - before[-1])
            else:
                vals[i] = max(0.0, vals[after[0]] - 0.6 * (after[0] - i))
    rel = [min(max(0.0, v), max(0.0, dur - 0.4)) for v in vals]
    for i in range(1, len(rel)):
        if rel[i] <= rel[i - 1]:
            rel[i] = rel[i - 1] + 0.35
    # A repeated chorus gives the aligner the same words several times over, so
    # matches dry up. When most lines missed, spread the section by word count
    # instead: every line gets time in proportion to what it has to sing.
    matched = sum(1 for h in (hits or []) if h)
    even = True
    if len(rel) > 2:
        gaps = [b - a for a, b in zip(rel, rel[1:])]
        mean = sum(gaps) / float(len(gaps))
        if mean > 0 and max(gaps) > 2.5 * mean:
            even = False
    if picked and (matched < 0.6 * len(picked) or not even):
        wc = [max(1, len(l.split())) for l in picked]
        total_w = float(sum(wc))
        raw = [dur * w / total_w for w in wc]
        # keep every cut inside a watchable range: no 0.6s flashes, no 6s stares
        lo, hi = 1.4, min(4.2, dur / 3.0)
        for _ in range(12):
            raw = [min(hi, max(lo, r)) for r in raw]
            k = dur / sum(raw)
            raw = [r * k for r in raw]
        acc, rel_w = 0.0, []
        for r in raw:
            rel_w.append(acc)
            acc += r
        rel = rel_w

    # The first sung line defines the section start, so it sits at 0.
    if rel:
        rel = [max(0.0, r - rel[0]) for r in rel]
    # If the alignment packed the lines into a shorter span than the section,
    # stretch them over it: the shots must cover the whole audio, not a slice.
    if len(rel) > 1 and rel[-1] < dur - 2.0:
        span = max(0.001, rel[-1])
        rel = [r * (dur - 2.0) / span for r in rel]
    if rel and rel[-1] > dur - 0.5:
        rel = [min(r * (dur - 0.5) / rel[-1], dur - 0.5) for r in rel]
    # The closing line is the one that lands: hold it longer than the rest.
    if len(rel) > 1:
        hold = min(5.0, max(2.5, dur * 0.16))
        if dur - rel[-1] < hold:
            rel[-1] = max(rel[-2] + 0.8, dur - hold)
    if args.snap is not None:
        rel = [round(r / args.snap) * args.snap for r in rel]

    per = max(1, int(args.per_photo))
    seen = {}
    kt = align.word_timings(picked, words) if args.karaoke else None
    info = {r["name"]: r for r in library.scan()}
    n_photos = (len(picked) + per - 1) // per
    names = photos_of(args.photos, n_photos)

    # frames per line, rounded so the boundaries land on whole frames
    bounds = [int(round(r * FPS)) for r in rel] + [int(round((end - start) * FPS))]
    shots = []
    for i, line in enumerate(picked):
        frames = bounds[i + 1] - bounds[i]
        if frames <= 0:
            raise SystemExit("line %d has no frames; check the section times" % (i + 1))
        photo = names[(i // per) % len(names)]
        rec = info.get(photo) or {}
        seen[photo] = seen.get(photo, 0) + 1
        turn = seen[photo] - 1
        centres = [None, 0.3, 0.7]
        if rec.get("pan"):
            # landscape source: pan across it instead of cutting a still slice
            src, prescale, move = rec["path"], [960, 1708], ("lr" if i % 2 == 0 else "rl")
        else:
            # a repeated photo comes back on a different crop, never the same frame
            src = os.path.relpath(library.plate(photo, 720, centres[turn % len(centres)]), ROOT)
            prescale, move = [720, 1280], ("in" if i % 2 == 0 else "out")
        shot = {
            "photo": src,
            "prescale": prescale,
            "frames": frames,
            "move": move,
            "noise": 6,
            "unsharp": 0.0,
            "grade": "none",
            "effects": [],
            "caption": line,
            "caption_motion": "karaoke" if args.karaoke else "word-pop",
            "caption_at": 0.0,
            "caption_delay": -0.1,
        }
        if args.karaoke and kt and i < len(kt):
            base_t = start + rel[i]
            words_rel = [{"w": w["w"],
                          "start": round(max(0.0, w["start"] - base_t), 3),
                          "end": round(max(0.0, w["end"] - base_t), 3)} for w in kt[i]]
            # a line the aligner could not place (a repeated chorus) still has to
            # light up: spread its words over the shot by how long each one is
            shot_dur = frames / float(FPS)
            unreliable = (not any(w["start"] > 0 for w in words_rel)
                          or any(w["start"] >= shot_dur for w in words_rel))
            if unreliable and frames > 0:
                weight = [max(1, len(w["w"])) for w in words_rel]
                tot = float(sum(weight))
                acc = 0.0
                for k, w in enumerate(words_rel):
                    w["start"] = round(shot_dur * acc / tot, 3)
                    acc += weight[k]
                    w["end"] = round(shot_dur * acc / tot, 3)
            shot["karaoke"] = words_rel
        if args.closing and i == len(picked) - 1:
            shot["effects"].append({"name": "closing-frame", "fade": 1.4})
        shots.append(shot)

    # Hard check: the shots must add up to the section, or the video comes out
    # shorter than its audio (this is what produced a 12.8s cut of a 33.84s section).
    want = int(round(dur * FPS))
    got = sum(sh["frames"] for sh in shots)
    if got != want:
        raise SystemExit("frames %d != section frames %d (%.2fs); check the alignment" % (got, want, dur))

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
    ap.add_argument("--karaoke", action="store_true", help="light each word as it is sung")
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
