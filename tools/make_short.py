#!/usr/bin/env python3
"""Song section(s) + photos -> a story config, with the timing rules fixed.

Why this exists: pipeline/story.py is a good generator but three of its rules
hurt a caption-synced short (they are documented in its own README as fallbacks):

  * the closing-hold rule pulls the last line's start earlier, which squeezes
    the shot before it (a 0.8s flash);
  * the "stretch to cover the audio" rule rescales EVERY line time by one
    factor as soon as the last line ends more than 2s before the audio does
    (so --tail desyncs the whole cut);
  * a repeated chorus makes the aligner match almost nothing, and the
    word-count fallback then drifts (measured: 5s off by the end of the chorus).

This builder keeps library.py / align.py / engine.py exactly as they are and
only replaces the timing decisions:

  * line starts come from the aligner, with the section's own lyrics fed to
    whisper as an initial_prompt (that is what turns 3/11 chorus lines into
    11/11);
  * no stretching: if the last line ends early, the shot is extended instead;
  * the closing line gets an explicit hold (default 4.2s) and is the longest;
  * every shot is checked for a minimum length before the config is written;
  * segments are invalidated when a shot's photo or caption changed (engine
    only compares frame counts, so a stale segment would silently survive).

    python3 tools/make_short.py --song songs/mdhsh.json --sections verse2,chorus2 \
        --photos order.txt --name mdhsh-v2 [--render] [--pin 126.7,128.9,130.9]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.isdir(os.path.join(ROOT, "effects-lab")):
    ROOT = os.path.join(ROOT, "effects-lab")     # tools/ sits next to effects-lab/
sys.path.insert(0, os.path.join(ROOT, "pipeline"))

import align      # noqa: E402
import library    # noqa: E402
import story      # noqa: E402

FPS = 30
MIN_SHOT = 1.4


def transcribe(track, start, end, prompt, tag, model="small"):
    """Word timings for one window, biased by the lyrics we already know."""
    cache = os.path.join(ROOT, "cache", "asr-prompt")
    os.makedirs(cache, exist_ok=True)
    out = os.path.join(cache, "%s.json" % tag)
    if os.path.exists(out):
        return json.load(open(out, encoding="utf-8"))
    wav = os.path.join(cache, "%s.wav" % tag)
    subprocess.run(["ffmpeg", "-v", "quiet", "-y", "-ss", "%.3f" % start,
                    "-t", "%.3f" % (end - start), "-i", track, "-ac", "1",
                    "-ar", "16000", wav], check=True)
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device="cpu", compute_type="int8")
    segs, _info = m.transcribe(wav, language="ar", beam_size=5, vad_filter=False,
                               word_timestamps=True, initial_prompt=prompt,
                               condition_on_previous_text=False,
                               temperature=[0.0, 0.2, 0.4])
    words = []
    for seg in segs:
        for w in seg.words:
            tok = w.word.strip()
            if tok:
                words.append({"start": round(w.start + start, 3),
                              "end": round(w.end + start, 3), "word": tok})
    os.remove(wav)
    json.dump(words, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    return words


def read_order(path):
    """order.txt: one photo per line, optionally 'name | centre'. Blank lines
    and '#' comments are skipped. Names are what library.scan() reports
    ('photos3/p1.jpg') or just the file name."""
    items = []
    for raw in open(path, encoding="utf-8"):
        line = raw.split("#")[0].strip()
        if not line:
            continue
        name, _, centre = line.partition("|")
        items.append((name.strip(), float(centre) if centre.strip() else None))
    return items


def run(cmd, what):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit("%s failed:\n%s" % (what, p.stderr[-3000:]))
    return p


def finish(master, cfg, base, args):
    """Fade the audio out at the end and bring the file under the size target.

    A hard cut on the last beat is what made the last clip feel chopped, so the
    music is faded, never stopped. The video stream is copied untouched.
    """
    out = master.replace("-720.mp4", "-720-final.mp4")
    dur = float(cfg["audio"]["duration"])
    fade = min(args.fade, dur * 0.4)
    run('ffmpeg -hide_banner -v error -y -i "%s" -c:v copy '
        '-af "afade=t=out:st=%.3f:d=%.3f" -c:a aac -b:a 192k -movflags +faststart "%s"'
        % (master, dur - fade, fade, out), "fading the audio out")
    size = os.path.getsize(out) / 1e6
    print("fade %.2fs -> %s (%.2f MB)" % (fade, out, size))
    crf = 29
    while size > args.max_mb and crf <= 36:
        tmp = out.replace("-final.mp4", "-final-%d.mp4" % crf)
        run('ffmpeg -hide_banner -v error -y -i "%s" -c:v libx264 -crf %d -preset medium '
            '-tune stillimage -pix_fmt yuv420p -x264-params "aq-mode=3:aq-strength=1.0:'
            'deblock=-1,-1" -c:a copy -movflags +faststart "%s"' % (out, crf, tmp),
            "re-encoding at crf %d" % crf)
        os.replace(tmp, out)
        size = os.path.getsize(out) / 1e6
        print("  crf %d -> %.2f MB" % (crf, size))
        crf += 2
    if size > args.max_mb:
        raise SystemExit("could not get under %.1f MB (%.2f)" % (args.max_mb, size))
    return out


def build(args):
    song = json.load(open(os.path.join(ROOT, args.song), encoding="utf-8"))
    lines = [l.strip() for l in open(os.path.join(ROOT, song["lyrics"]),
                                     encoding="utf-8") if l.strip()]
    track = song["track"] if os.path.isabs(song["track"]) else os.path.join(ROOT, song["track"])
    secs = {s["name"]: s for s in song["sections"]}

    names = [n.strip() for n in args.sections.split(",") if n.strip()]
    picked, starts, hits, kt = [], [], [], []
    for name in names:
        sec = secs[name]
        first, last = sec["lines"]
        pl = lines[first - 1:last]
        w = transcribe(track, max(0.0, float(sec["start"]) - 1.5), float(sec["end"]) + 1.5,
                       "، ".join(pl), "%s-%s" % (song["slug"], name), args.model)
        st, h = align.line_map(pl, w)
        picked += pl
        starts += st
        hits += h
        kt += align.word_timings(pl, w)

    # If the section opens with music before the first sung line, start the cut
    # on the voice: a shot that holds a still through a 5s intro reads as a
    # frozen frame. The first line is at 0 by definition.
    t0 = float(secs[names[0]]["start"])
    if starts and starts[0] is not None and starts[0] > t0 + 0.5:
        t0 = starts[0] - 0.1
    rel = [None if s is None else max(0.0, s - t0) for s in starts]
    # a line the aligner dropped: share the gap between its neighbours
    for i, v in enumerate(rel):
        if v is not None:
            continue
        prev = next((rel[k] for k in range(i - 1, -1, -1) if rel[k] is not None), None)
        nxt = next((rel[k] for k in range(i + 1, len(rel)) if rel[k] is not None), None)
        if prev is not None and nxt is not None:
            rel[i] = prev + (nxt - prev) * 0.5
        elif prev is not None:
            rel[i] = prev + 1.8
        else:
            rel[i] = 0.0
    rel[0] = 0.0
    for i in range(1, len(rel)):
        if rel[i] < rel[i - 1] + MIN_SHOT:
            rel[i] = rel[i - 1] + MIN_SHOT
    if args.pin:
        pins = [float(x) for x in args.pin.split(",") if x.strip()]
        for k, v in zip(range(-len(pins), 0), pins):
            rel[k] = v - t0
    end = float(secs[names[-1]]["end"])
    dur = (float(args.end) if args.end else max(end, rel[-1] + args.hold)) - t0
    if dur <= rel[-1]:
        raise SystemExit("the closing line starts at %.2fs but the audio ends at %.2fs"
                         % (rel[-1], dur))

    bounds = [int(round(r * FPS)) for r in rel] + [int(round(dur * FPS))]
    total = bounds[-1]

    order = read_order(os.path.join(ROOT, args.photos)) if os.path.isfile(
        os.path.join(ROOT, args.photos)) else None
    info = {r["name"]: r for r in library.scan()}
    shots = []
    for i, line in enumerate(picked):
        frames = bounds[i + 1] - bounds[i]
        if frames <= 0:
            raise SystemExit("line %d has no frames; check the section times" % (i + 1))
        if order:
            photo, centre = order[i % len(order)]
            photo = photo if photo in info else next(
                (k for k in info if k.endswith("/" + os.path.basename(photo))), photo)
        else:
            photo, centre = sorted(info)[i % max(1, len(info))], None
        rec = info.get(photo) or {}
        if rec.get("pan"):
            # a landscape still has to keep its aspect ratio: prescale resizes to
            # exactly the given box, so a fixed 960x1708 would squash it flat.
            h = 1708
            w = int(round(h * rec["width"] / float(rec["height"])))
            src, prescale, move = rec["path"], [w, h], ("lr" if i % 2 == 0 else "rl")
        else:
            src = os.path.relpath(library.plate(photo, 720, centre), ROOT)
            prescale, move = [720, 1280], ("in" if i % 2 == 0 else "out")
        base_t = t0 + rel[i]
        kws = [{"w": w["w"],
                "start": round(max(0.0, w["start"] - base_t), 3),
                "end": round(max(0.05, w["end"] - base_t), 3)}
               for w in (kt[i] if i < len(kt) else [])]
        shot = {"photo": src, "prescale": prescale, "frames": frames, "move": move,
                "noise": 6, "unsharp": 0.0, "grade": "none", "effects": [],
                "caption": line, "caption_motion": args.motion, "caption_at": 0.0,
                "caption_delay": -0.1}
        if args.motion == "karaoke":
            shot["karaoke"] = kws
        if i == len(picked) - 1:
            shot["effects"].append({"name": "closing-frame", "fade": args.closing_fade})
        shots.append(shot)

    want = int(round(dur * FPS))
    if sum(s["frames"] for s in shots) != want:
        raise SystemExit("frames do not add up: %d != %d" % (sum(s["frames"] for s in shots), want))

    outdir = os.path.join(ROOT, "config", "generated")
    os.makedirs(outdir, exist_ok=True)
    cfg = dict(story.STYLE)
    cfg.update({"name": args.name, "base": os.path.relpath(ROOT, outdir),
                "sheet_columns": args.sheet_columns,
                "audio": {"path": os.path.relpath(track, ROOT), "start": round(t0, 3),
                          "duration": round(dur, 3)},
                "outputs": {"audio": "out/%s-720.mp4" % args.name},
                "shots": shots})
    if args.silent:
        cfg["outputs"]["silent"] = "out/%s-720-silent.mp4" % args.name
    path = os.path.join(outdir, args.name + ".json")
    json.dump(cfg, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("%s: %d shots, %d frames (%.2fs), audio %.2f -> %.2f"
          % (args.name, len(shots), total, total / float(FPS), t0, t0 + dur))
    for i, (line, r, h, sh) in enumerate(zip(picked, rel, hits, shots), 1):
        print("  L%-2d %6.2f %4d fr %d/%d %s" % (i, r, sh["frames"], h,
                                                 len(line.split()), line))
    print("wrote", os.path.relpath(path, ROOT))

    if args.render:
        import engine
        work = os.path.join(ROOT, "out", "work-" + args.name)
        shots_dir = os.path.join(work, "shots")
        os.makedirs(shots_dir, exist_ok=True)
        # engine reuses a segment whenever its frame count matches, so a shot
        # whose photo or caption changed would silently keep the old render.
        import hashlib
        stamp = os.path.join(work, "shots.sig")
        sig = hashlib.sha1(json.dumps([{k: s[k] for k in ("photo", "frames", "caption",
                                                          "move", "prescale")}
                                       for s in shots], sort_keys=True).encode()).hexdigest()
        if os.path.exists(stamp) and open(stamp).read().strip() != sig:
            for fn in os.listdir(shots_dir):
                p_ = os.path.join(shots_dir, fn)
                if os.path.isdir(p_):
                    shutil.rmtree(p_)
                else:
                    os.remove(p_)
            print("shots changed - dropped the old segments")
        open(stamp, "w").write(sig)
        written = engine.build(path, work)
        base = os.path.normpath(os.path.join(os.path.dirname(path), cfg.get('base', '.')))
        finish(written[0], cfg, base, args)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--sections", required=True, help="one name, or a comma list to join")
    ap.add_argument("--photos", default="photos", help="order file (one photo per line)")
    ap.add_argument("--name", required=True)
    ap.add_argument("--hold", type=float, default=4.2, help="seconds the closing line holds")
    ap.add_argument("--end", type=float, default=None, help="absolute end time in the track")
    ap.add_argument("--pin", default=None, help="absolute starts for the last N lines, e.g. 126.7,128.9")
    ap.add_argument("--motion", default="karaoke")
    ap.add_argument("--model", default="small")
    ap.add_argument("--sheet-columns", type=int, default=5)
    ap.add_argument("--closing-fade", type=float, default=1.4)
    ap.add_argument("--silent", action="store_true", help="also write a silent copy")
    ap.add_argument("--fade", type=float, default=2.5, help="audio fade-out length, seconds")
    ap.add_argument("--max-mb", type=float, default=9.5, help="size target for the final file")
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)
    build(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
