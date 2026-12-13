#!/usr/bin/env python3
"""Story-video engine: one config in, one mp4 out.

    python3 pipeline/make_video.py config/wegz-ghasala.json

Each shot renders as its own segment (a single ffmpeg filter_complex), the
segments concatenate without re-encoding, then the audio is muxed twice: one
copy with sound, one silent. Every effect is a standalone module under
pipeline/effects/ that edits the shot's filter graph through a small context
object. This file knows nothing about what an effect looks like.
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


def run(cmd, what):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write("ffmpeg failed while %s\n%s\n" % (what, p.stderr[-4000:]))
        raise SystemExit(1)
    return p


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
        chain.append({"name": "caption", "text": spec["caption"]})
    credit = cfg.get("credit") or {}
    if credit and int(credit.get("shot", -1)) == index:
        chain.append({"name": "credit", "text": credit["text"]})
    specs = [e if isinstance(e, dict) else {"name": e} for e in chain]
    specs.sort(key=lambda e: fx.get(e["name"]).STAGE)
    return specs


def render_shot(cfg, spec, index, workdir, base, reuse=True):
    s = Shot(cfg, spec, index, workdir, base)
    out = s.out("seg.mp4")
    if reuse and os.path.exists(out):
        print("  shot %02d  reused" % (index + 1))
        return out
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


def mux(video_only, cfg, base, with_audio):
    audio = cfg.get("audio") or {}
    final = cfg.get("final_encode", {})
    crf = final.get("crf", 24)
    preset = final.get("preset", "veryfast")
    out = cfg["outputs"]["audio" if with_audio else "silent"]
    out = out if os.path.isabs(out) else os.path.normpath(os.path.join(base, out))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    if with_audio:
        src = audio["path"] if os.path.isabs(audio["path"]) else os.path.normpath(os.path.join(base, audio["path"]))
        start = float(audio.get("start", 0.0))
        dur = audio.get("duration")
        tail = ("-t %.3f " % float(dur)) if dur else ""
        cmd = ('ffmpeg -hide_banner -v error -y -i "%s" -ss %.3f -i "%s" -map 0:v -map 1:a '
               '-c:v libx264 -crf %s -preset %s -pix_fmt yuv420p -c:a aac -b:a 192k %s'
               '-shortest -movflags +faststart "%s"'
               % (video_only, start, src, crf, preset, tail, out))
        run(cmd, "muxing audio")
    else:
        run('ffmpeg -hide_banner -v error -y -i "%s" -c:v libx264 -crf %s -preset %s '
            '-pix_fmt yuv420p -an -movflags +faststart "%s"'
            % (video_only, crf, preset, out), "writing the silent copy")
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
    written = []
    if (cfg.get("audio") or {}).get("path"):
        written.append(mux(video_only, cfg, base, True))
    written.append(mux(video_only, cfg, base, False))
    for path in written:
        print("%s\n  %s" % (path, probe(path)))
    return written


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: make_video.py <config.json>")
    build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
