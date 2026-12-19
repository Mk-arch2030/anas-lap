#!/usr/bin/env python3
"""One clip end to end: song section(s) + photos + a look -> a finished 720x1280 mp4.

This wraps tools/make_short.py (which owns the timing rules) so a clip can carry
a look: per-shot grade, a list of effects from pipeline/effects/, and the caption
motion. The plan is a small JSON so eight clips stay readable.

    python3 tools/make_clip.py --song songs/mdhsh.json --sections verse1 \
        --photos tools/orders/mdhsh-verse1.txt --plan tools/plans/neon.json \
        --name mdhsh-verse1 --render

Plan file
    {"caption_motion": "word-pop",
     "shots": [{"grade": "warm", "effects": [{"name": "flash", "at": 0.06}]}, ...]}

The shots list cycles if it is shorter than the clip. Times inside an effect are
relative to its shot; "wash" and "panels" default their timing to the shot length.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.isdir(os.path.join(ROOT, "effects-lab")):
    ROOT = os.path.join(ROOT, "effects-lab")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import engine          # noqa: E402
import make_short      # noqa: E402


def robust_transcribe(track, start, end, prompt, tag, model="small"):
    """make_short's prompted transcription, retried when whisper collapses.

    A sung window sometimes comes back as one degenerate token (a whisper
    repetition loop), which silently turns every line into the fallback spread.
    The result is cached, so the bad one has to be caught here: a good window
    has real words, none of them a hundred characters long.
    """
    import subprocess
    cache = os.path.join(ROOT, "cache", "asr-prompt")
    os.makedirs(cache, exist_ok=True)
    out = os.path.join(cache, "%s.json" % tag)

    def usable(words):
        return len(words) >= 8 and max((len(w["word"]) for w in words), default=0) <= 30

    if os.path.exists(out):
        words = json.load(open(out, encoding="utf-8"))
        if usable(words):
            return words
        os.remove(out)

    wav = os.path.join(cache, "%s.wav" % tag)
    subprocess.run(["ffmpeg", "-v", "quiet", "-y", "-ss", "%.3f" % start,
                    "-t", "%.3f" % (end - start), "-i", track, "-ac", "1",
                    "-ar", "16000", wav], check=True)
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device="cpu", compute_type="int8")
    tries = [dict(beam_size=5, vad_filter=False), dict(beam_size=5, vad_filter=True),
             dict(beam_size=8, vad_filter=False, temperature=0.0)]
    best = []
    for opts in tries:
        segs, _info = m.transcribe(wav, language="ar", word_timestamps=True,
                                   initial_prompt=prompt,
                                   condition_on_previous_text=False, **opts)
        words = [{"start": round(w.start + start, 3), "end": round(w.end + start, 3),
                  "word": w.word.strip()}
                 for seg in segs for w in seg.words if w.word.strip()]
        if usable(words):
            best = words
            break
        if len(words) > len(best):
            best = words
    os.remove(wav)
    if usable(best):
        json.dump(best, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print("  asr %s: %d words" % (tag, len(best)))
    return best


make_short.transcribe = robust_transcribe


def patch(cfg, plan):
    shots = cfg["shots"]
    fps = int(cfg.get("fps", 30))
    entries = plan.get("shots") or [{}]
    for i, shot in enumerate(shots):
        want = entries[i % len(entries)]
        dur = int(shot["frames"]) / float(fps)
        if plan.get("caption_motion"):
            shot["caption_motion"] = plan["caption_motion"]
        if want.get("motion"):
            shot["caption_motion"] = want["motion"]
        if want.get("grade"):
            shot["grade"] = want["grade"]
        if want.get("noise") is not None:
            shot["noise"] = want["noise"]
        effects = []
        for eff in want.get("effects") or []:
            eff = dict(eff)
            name = eff.get("name")
            if name == "wash" and "at" not in eff:
                eff["at"] = round(max(0.3, dur - float(eff.get("duration", 0.5)) - 0.15), 3)
            if name in ("panels", "triptych") and "to" not in eff:
                eff["to"] = round(max(1.6, dur - 0.2), 3)
                eff.setdefault("from", 0.9)
            if name == "flash" and "at" not in eff:
                eff["at"] = 0.06
            effects.append(eff)
        shot["effects"] = effects
    if plan.get("closing", True) and shots:
        shots[-1]["effects"].append({"name": "closing-frame", "fade": 1.4})
    return cfg


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--sections", required=True)
    ap.add_argument("--photos", required=True)
    ap.add_argument("--plan", default=None)
    ap.add_argument("--name", required=True)
    ap.add_argument("--hold", type=float, default=3.2)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--pin", default=None)
    ap.add_argument("--motion", default="word-pop")
    ap.add_argument("--model", default="small")
    ap.add_argument("--fade", type=float, default=2.2)
    ap.add_argument("--max-mb", type=float, default=8.5)
    ap.add_argument("--closing-fade", type=float, default=1.4)
    ap.add_argument("--render", action="store_true")
    a = ap.parse_args(argv)

    ms_args = argparse.Namespace(
        song=a.song, sections=a.sections, photos=a.photos, name=a.name,
        hold=a.hold, end=a.end, pin=a.pin, motion=a.motion, model=a.model,
        sheet_columns=5, closing_fade=a.closing_fade, silent=False,
        fade=a.fade, max_mb=a.max_mb, render=False)
    path = make_short.build(ms_args)

    if a.plan:
        plan = json.load(open(os.path.join(ROOT, a.plan), encoding="utf-8"))
        cfg = json.load(open(path, encoding="utf-8"))
        patch(cfg, plan)
        json.dump(cfg, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("look applied:", a.plan)

    if a.render:
        import hashlib
        import shutil
        work = os.path.join(ROOT, "out", "work-" + a.name)
        shots_dir = os.path.join(work, "shots")
        os.makedirs(shots_dir, exist_ok=True)
        cfg = json.load(open(path, encoding="utf-8"))
        # engine reuses a segment whenever its frame count matches, so anything
        # that changes the picture has to invalidate the cached segments first.
        sig = hashlib.sha1(json.dumps(
            [{k: s.get(k) for k in ("photo", "frames", "caption", "move", "prescale",
                                    "grade", "effects", "caption_motion", "karaoke")}
             for s in cfg["shots"]], sort_keys=True).encode()).hexdigest()
        stamp = os.path.join(work, "shots.sig")
        if os.path.exists(stamp) and open(stamp).read().strip() != sig:
            for fn in os.listdir(shots_dir):
                fp = os.path.join(shots_dir, fn)
                shutil.rmtree(fp) if os.path.isdir(fp) else os.remove(fp)
            print("shots changed - dropped the old segments")
        open(stamp, "w").write(sig)
        written = engine.build(path, work)
        cfg = json.load(open(path, encoding="utf-8"))
        base = os.path.normpath(os.path.join(os.path.dirname(path), cfg.get("base", ".")))
        make_short.finish(written[0], cfg, base, ms_args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
