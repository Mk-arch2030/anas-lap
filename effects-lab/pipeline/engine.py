#!/usr/bin/env python3
"""Story-video engine: one config in, one mp4 out.

    python3 pipeline/make_video.py config/wegz-ghasala.json

Each shot renders as its own segment (a single ffmpeg filter_complex), the
segments concatenate without re-encoding, then the audio is muxed twice: one
copy with sound, one silent. Every effect is a standalone module under
pipeline/effects/ that edits the shot's filter graph through a small context
object. This file knows nothing about what an effect looks like.

Every build also writes a review contact sheet and an .srt of the captions, so
the cut can be checked and the lines reused outside the pipeline.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import assets as assets_mod      # noqa: E402
import effects as fx             # noqa: E402

MOVES = ("in", "out", "lr", "rl")


def run(cmd, what):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write("ffmpeg failed while %s\n%s\n" % (what, p.stderr[-4000:]))
        raise SystemExit(1)
    return p


def frame_count(path):
    p = subprocess.run('ffprobe -v error -select_streams v:0 -count_frames '
                       '-show_entries stream=nb_read_frames -of csv=p=0 "%s"' % path,
                       shell=True, capture_output=True, text=True)
    try:
        return int(p.stdout.strip().split(",")[0].strip())
    except ValueError:
        return -1


class Shot:
    """Everything an effect module needs while it edits one shot's graph."""

    def __init__(self, cfg, spec, index, workdir, base):
        self.cfg = cfg
        self.spec = spec
        self.index = index
        self.workdir = workdir
        self.base = base
        self.W = int(cfg["width"])
        self.H = int(cfg["height"])
        self.fps = int(cfg.get("fps", 30))
        self.frames = int(spec["frames"])
        self.dur = self.frames / float(self.fps)
        self.inputs = []
        self.fc = []
        self.cur = None
        self.idx = 0
        self.assets = assets_mod.ensure(cfg, workdir)
        self.tmp = os.path.join(workdir, "shots")
        os.makedirs(self.tmp, exist_ok=True)

    # ---- graph helpers -------------------------------------------------
    def add_input(self, args):
        self.inputs.append(args)
        self.idx += 1
        return self.idx - 1

    def loop_input(self, path):
        """A still image held for the length of the shot, as an ffmpeg input."""
        return self.add_input('-loop 1 -framerate %d -t %.4f -i "%s"'
                              % (self.fps, self.dur + 0.2, path))

    def push(self, frag, label):
        self.fc.append(frag)
        self.cur = label

    def path(self, p):
        return p if os.path.isabs(p) else os.path.normpath(os.path.join(self.base, p))

    def out(self, name):
        return os.path.join(self.tmp, "%02d-%s" % (self.index + 1, name))


def shot_effects(cfg, spec, index):
    """The ordered effect list for one shot: declared effects plus caption/credit."""
    chain = list(spec.get("effects") or [])
    if spec.get("caption"):
        if spec.get("caption_motion") == "karaoke":
            chain.append({"name": "karaoke_caption", "text": spec["caption"],
                          "words": spec.get("karaoke") or [],
                          "bottom": spec.get("caption_bottom")})
        elif spec.get("caption_motion"):
            chain.append({"name": "motion_caption", "text": spec["caption"],
                          "preset": spec["caption_motion"],
                          "at": float(spec.get("caption_at", 0.0)),
                          "delay": float(spec.get("caption_delay", 0.0))})
        else:
            chain.append({"name": "caption", "text": spec["caption"]})
    credit = cfg.get("credit") or {}
    if credit and int(credit.get("shot", -1)) == index:
        chain.append({"name": "credit", "text": credit["text"]})
    specs = [e if isinstance(e, dict) else {"name": e} for e in chain]
    specs.sort(key=lambda e: fx.get(e["name"]).STAGE)
    return specs


def validate(cfg, base):
    """Catch config mistakes before a multi-minute render starts."""
    problems = []
    for key in ("width", "height", "shots"):
        if key not in cfg:
            problems.append("missing %r" % key)
    shots = cfg.get("shots") or []
    if not shots:
        problems.append("no shots")
    known = set(fx.names())
    for i, s in enumerate(shots):
        tag = "shot %d" % (i + 1)
        photo = s.get("photo")
        if not photo:
            problems.append("%s: no photo" % tag)
        elif not os.path.exists(photo if os.path.isabs(photo) else os.path.join(base, photo)):
            problems.append("%s: photo not found: %s" % (tag, photo))
        if int(s.get("frames", 0)) <= 0:
            problems.append("%s: frames must be positive" % tag)
        if s.get("caption_motion") and s["caption_motion"] not in ("word-pop", "rise-fade", "keyword-punch", "karaoke"):
            problems.append("%s: unknown caption_motion %r" % (tag, s["caption_motion"]))
        if s.get("move", "in") not in MOVES:
            problems.append("%s: move must be one of %s" % (tag, ", ".join(MOVES)))
        for e in s.get("effects") or []:
            name = e if isinstance(e, str) else e.get("name")
            if name not in known:
                problems.append("%s: unknown effect %r (known: %s)" % (tag, name, ", ".join(sorted(known))))
    credit = cfg.get("credit") or {}
    if credit and not (0 <= int(credit.get("shot", -1)) < len(shots)):
        problems.append("credit.shot is not a shot index")
    audio = cfg.get("audio") or {}
    if audio.get("path"):
        ap = audio["path"] if os.path.isabs(audio["path"]) else os.path.join(base, audio["path"])
        if not os.path.exists(ap):
            problems.append("audio not found: %s" % audio["path"])
    if problems:
        sys.stderr.write("config problems:\n  " + "\n  ".join(problems) + "\n")
        raise SystemExit(2)


def render_shot(cfg, spec, index, workdir, base, reuse=True):
    s = Shot(cfg, spec, index, workdir, base)
    out = s.out("seg.mp4")
    if reuse and os.path.exists(out):
        got = frame_count(out)
        if got == s.frames:
            print("  shot %02d  reused (%d frames)" % (index + 1, got))
            return out
        print("  shot %02d  stale segment (%d of %d frames) - re-rendering"
              % (index + 1, got, s.frames))
        os.remove(out)
    fx.get("footage").add(s, spec)
    for e in shot_effects(cfg, spec, index):
        fx.get(e["name"]).add(s, e)

    enc = cfg.get("segment_encode", {})
    cmd = ('ffmpeg -hide_banner -v error -y %s -filter_complex "%s" -map "[%s]" '
           '-c:v libx264 -preset %s -crf %s -pix_fmt yuv420p -r %d -g 60 '
           '-x264-params keyint=60:min-keyint=60:scenecut=0 '
           '-video_track_timescale 15360 -frames:v %d -an "%s"'
           % (" ".join(s.inputs), ";".join(s.fc), s.cur,
              enc.get("preset", "fast"), enc.get("crf", 18), s.fps, s.frames, out))
    run(cmd, "rendering shot %d" % (index + 1))
    got = frame_count(out)
    if got != s.frames:
        sys.stderr.write("shot %d rendered %d frames, expected %d\n" % (index + 1, got, s.frames))
        raise SystemExit(1)
    print("  shot %02d  %3d frames  %s" % (index + 1, s.frames,
                                           " ".join(e["name"] for e in shot_effects(cfg, spec, index))))
    return out


def concat(segments, workdir):
    listing = os.path.join(workdir, "concat.txt")
    with open(listing, "w") as fh:
        for p in segments:
            fh.write("file '%s'\n" % p)
    out = os.path.join(workdir, "video-only.mp4")
    run('ffmpeg -hide_banner -v error -y -f concat -safe 0 -i "%s" -c copy "%s"'
        % (listing, out), "concatenating segments")
    return out


def out_path(cfg, base, key):
    p = cfg["outputs"][key]
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))


def mux(video_only, cfg, base, with_audio):
    audio = cfg.get("audio") or {}
    final = cfg.get("final_encode", {})
    crf = final.get("crf", 24)
    preset = final.get("preset", "veryfast")
    extra = ""
    if final.get("profile"):
        extra += "-profile:v %s " % final["profile"]
    if final.get("tune"):
        extra += "-tune %s " % final["tune"]
    if final.get("x264_params"):
        extra += '-x264-params "%s" ' % final["x264_params"]
    out = out_path(cfg, base, "audio" if with_audio else "silent")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    if with_audio:
        src = audio["path"] if os.path.isabs(audio["path"]) else os.path.normpath(os.path.join(base, audio["path"]))
        start = float(audio.get("start", 0.0))
        dur = audio.get("duration")
        tail = ("-t %.3f " % float(dur)) if dur else ""
        # optional loudness normalisation (opt-in: it changes the level of the track)
        af = ""
        if audio.get("loudness"):
            af = '-af "loudnorm=I=%s:TP=-1.5:LRA=11" ' % audio["loudness"]
        cmd = ('ffmpeg -hide_banner -v error -y -i "%s" -ss %.3f -i "%s" -map 0:v -map 1:a '
               '-c:v libx264 -crf %s -preset %s -pix_fmt yuv420p %s%s-c:a aac -b:a 192k %s'
               '-shortest -movflags +faststart "%s"'
               % (video_only, start, src, crf, preset, extra, af, tail, out))
        run(cmd, "muxing audio")
    else:
        run('ffmpeg -hide_banner -v error -y -i "%s" -c:v libx264 -crf %s -preset %s '
            '-pix_fmt yuv420p %s-an -movflags +faststart "%s"'
            % (video_only, crf, preset, extra, out), "writing the silent copy")
    return out


def contact_sheet(video, cfg, base, workdir):
    """One frame per shot, tiled, so a build can be checked at a glance."""
    shots = cfg["shots"]
    fps = int(cfg.get("fps", 30))
    d = os.path.join(workdir, "sheet")
    os.makedirs(d, exist_ok=True)
    t = 0.0
    files = []
    for i, s in enumerate(shots):
        mid = t + (int(s["frames"]) / float(fps)) / 2.0
        p = os.path.join(d, "%03d.jpg" % (i + 1))
        run('ffmpeg -hide_banner -v error -y -ss %.3f -i "%s" -frames:v 1 -q:v 3 "%s"'
            % (mid, video, p), "sampling shot %d" % (i + 1))
        files.append(p)
        t += int(s["frames"]) / float(fps)
    cols = int(cfg.get("sheet_columns", 5))
    rows = (len(files) + cols - 1) // cols
    out = os.path.join(os.path.dirname(out_path(cfg, base, "audio")),
                       cfg.get("name", "video") + "-sheet.jpg")
    run('ffmpeg -hide_banner -v error -y -i "%s/%%03d.jpg" -frames:v 1 '
        '-vf "scale=288:-1,tile=%dx%d:margin=4:padding=4" -q:v 3 "%s"'
        % (d, cols, rows, out), "building the contact sheet")
    return out


def subtitles(cfg, base):
    """An .srt of the caption lines, timed to the shots that carry them."""
    fps = int(cfg.get("fps", 30))
    lines = []
    t = 0.0
    n = 0
    for s in cfg["shots"]:
        dur = int(s["frames"]) / float(fps)
        if s.get("caption"):
            n += 1
            lines.append((n, t + 0.10, t + max(dur - 0.35, 0.4), s["caption"]))
        t += dur
    if not lines:
        return None
    def stamp(sec):
        h, rem = divmod(sec, 3600)
        m, s = divmod(rem, 60)
        return ("%02d:%02d:%06.3f" % (int(h), int(m), s)).replace(".", ",")
    out = os.path.join(os.path.dirname(out_path(cfg, base, "audio")),
                       cfg.get("name", "video") + ".srt")
    with open(out, "w", encoding="utf-8") as fh:
        for i, a, b, text in lines:
            fh.write("%d\n%s --> %s\n%s\n\n" % (i, stamp(a), stamp(b), text))
    return out


def probe(path):
    p = subprocess.run(
        'ffprobe -v error -select_streams v:0 -show_entries stream=width,height,nb_frames,duration '
        '-show_entries format=size -of default=nw=1 "%s"' % path,
        shell=True, capture_output=True, text=True)
    return p.stdout.strip().replace("\n", "  ")


def build(config_path, workdir=None):
    config_path = os.path.abspath(config_path)
    with open(config_path) as fh:
        cfg = json.load(fh)
    # relative paths in a config resolve from its directory, or from "base" when set
    base = os.path.normpath(os.path.join(os.path.dirname(config_path), cfg.get("base", ".")))
    validate(cfg, base)

    workdir = workdir or os.path.join(base, "..", "out", "work-" + cfg.get("name", "video"))
    workdir = os.path.abspath(workdir)
    reuse = not os.environ.get("FRESH")
    if os.path.isdir(workdir) and not reuse:
        shutil.rmtree(workdir)
    os.makedirs(workdir, exist_ok=True)

    shots = cfg["shots"]
    total = sum(int(s["frames"]) for s in shots)
    print("%s: %d shots, %d frames (%.3fs at %sfps), %dx%d"
          % (cfg.get("name", "video"), len(shots), total, total / float(cfg.get("fps", 30)),
             cfg.get("fps", 30), cfg["width"], cfg["height"]))

    segments = [render_shot(cfg, spec, i, workdir, base, reuse) for i, spec in enumerate(shots)]
    video_only = concat(segments, workdir)
    if frame_count(video_only) != total:
        sys.stderr.write("concatenated video has %d frames, expected %d\n"
                         % (frame_count(video_only), total))
        raise SystemExit(1)

    written = []
    if (cfg.get("audio") or {}).get("path"):
        written.append(mux(video_only, cfg, base, True))
    # the silent copy is opt-in now: a config without outputs.silent writes only the scored file
    silent = None
    if (cfg.get("outputs") or {}).get("silent"):
        silent = mux(video_only, cfg, base, False)
        written.append(silent)

    extras = []
    export = cfg.get("export") or {}
    if export.get("sheet", True):
        extras.append(contact_sheet(silent or written[0], cfg, base, workdir))
    if export.get("srt", True):
        s = subtitles(cfg, base)
        if s:
            extras.append(s)

    for path in written:
        print("%s\n  %s" % (path, probe(path)))
    for path in extras:
        print("%s" % path)
    return written


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: make_video.py <config.json> [workdir]")
    build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
