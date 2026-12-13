#!/usr/bin/env python3
"""Put real word timings on a song's lyrics.

Sung Arabic comes out of any ASR mangled ("ماتردش" -> "مفروض"), so transcribing
and reading the words back is not enough. The lyrics are known, so the job is to
line up the known words against the ASR's timed tokens and keep the times.

    python3 pipeline/align.py media/audio/sultan.mp3 lyrics/sultan.txt --from 12.8 --to 60

Prints one line per lyric line: index, absolute start, relative start, text, and
how many of its words found a home. The cache under cache/asr/ means a track is
only transcribed once, whatever sections you ask for later.

Ideas taken from m-bain/whisperX (word-level alignment rather than trusting
whisper's own segment times); this version aligns known text with a monotonic
dynamic programme, so it needs no torch and no phoneme model.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CACHE = os.path.join(ROOT, "cache", "asr")

DIACRITICS = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
PUNCT = re.compile(r"[^\w\s\u0600-\u06ff]", re.UNICODE)
NORMALISE = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه",
                           "ؤ": "و", "ئ": "ي", "گ": "ك", "ڤ": "ف"})


def norm(word):
    w = DIACRITICS.sub("", word)
    w = PUNCT.sub("", w)
    return w.translate(NORMALISE).strip()


def decode(track, start=None, end=None, sr=16000):
    cmd = ["ffmpeg", "-v", "quiet", "-y"]
    if start is not None:
        cmd += ["-ss", "%.3f" % start]
    if end is not None:
        cmd += ["-t", "%.3f" % (end - start)]
    cmd += ["-i", track, "-ar", str(sr), "-ac", "1", "-f", "wav", "-"]
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def transcribe(track, start=None, end=None, model="small"):
    """Word timings for one stretch of a track, cached on disk."""
    os.makedirs(CACHE, exist_ok=True)
    key = "%s-%s-%s-%s.json" % (hashlib.sha1(os.path.abspath(track).encode()).hexdigest()[:10],
                                "%.2f" % (start or 0), "%.2f" % (end or 0), model)
    out = os.path.join(CACHE, key)
    if os.path.exists(out):
        return json.load(open(out))

    from faster_whisper import WhisperModel
    wav = decode(track, start, end)
    path = os.path.join(CACHE, key.replace(".json", ".wav"))
    with open(path, "wb") as fh:
        fh.write(wav)
    m = WhisperModel(model, device="cpu", compute_type="int8")
    segs, _info = m.transcribe(path, language="ar", beam_size=5, vad_filter=False,
                               word_timestamps=True, condition_on_previous_text=False,
                               temperature=[0.0, 0.2, 0.4])
    base = start or 0.0
    words = []
    for seg in segs:
        for w in seg.words:
            tok = w.word.strip()
            if not tok:
                continue
            words.append({"start": round(w.start + base, 3), "end": round(w.end + base, 3), "word": tok})
    os.remove(path)
    json.dump(words, open(out, "w"), ensure_ascii=False)
    return words


def import_words(track, path, model="small"):
    """Seed the cache with word timings made elsewhere (another machine, an older run)."""
    os.makedirs(CACHE, exist_ok=True)
    key = "%s-0.00-0.00-%s.json" % (hashlib.sha1(os.path.abspath(track).encode()).hexdigest()[:10], model)
    words = json.load(open(path))
    json.dump(words, open(os.path.join(CACHE, key), "w"), ensure_ascii=False)
    return os.path.join(CACHE, key)


def align(lyric_lines, words, gap=-0.55, floor=0.45):
    """Monotonic alignment of the lyric words to the timed tokens.

    Returns (per-word match index or None, score). Words that the ASR merged or
    dropped fall on a gap and are interpolated by the caller.
    """
    lw = [(li, wi, norm(w)) for li, line in enumerate(lyric_lines) for wi, w in enumerate(line.split())]
    aw = [norm(w["word"]) for w in words]
    n, m = len(lw), len(aw)
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    back = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        score[i][0] = score[i - 1][0] + gap
        back[i][0] = "up"
    for j in range(1, m + 1):
        score[0][j] = score[0][j - 1] + gap
        back[0][j] = "left"
    for i in range(1, n + 1):
        a = lw[i - 1][2]
        for j in range(1, m + 1):
            b = aw[j - 1]
            sim = 1.0 if a == b else difflib.SequenceMatcher(None, a, b).ratio()
            diag = score[i - 1][j - 1] + (sim * 2.0 if sim >= floor else -0.4)
            up = score[i - 1][j] + gap
            left = score[i][j - 1] + gap
            best = max(diag, up, left)
            score[i][j] = best
            back[i][j] = "diag" if best == diag else ("up" if best == up else "left")
    match = [None] * n
    i, j = n, m
    while i > 0 and j > 0:
        step = back[i][j]
        if step == "diag":
            a, b = lw[i - 1][2], aw[j - 1]
            sim = 1.0 if a == b else difflib.SequenceMatcher(None, a, b).ratio()
            if sim >= floor:
                match[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif step == "up":
            i -= 1
        else:
            j -= 1
    return match, score[n][m]


def line_map(lyric_lines, words):
    """One entry per lyric line: absolute start of its first word, and the hits."""
    match, _score = align(lyric_lines, words)
    flat = [(li, wi) for li, line in enumerate(lyric_lines) for wi, _ in enumerate(line.split())]
    starts = [None] * len(lyric_lines)
    hits = [0] * len(lyric_lines)
    for idx, (li, wi) in enumerate(flat):
        if match[idx] is None:
            continue
        hits[li] += 1
        if wi == 0 and starts[li] is None:
            starts[li] = words[match[idx]]["start"]
    # the ASR often swallows a line's opening syllable into the token before it
    # ("وماتنساش" arrives as "ويما"+"تنسى"): if that token is unused and close, start there
    used = {m for m in match if m is not None}
    for li, line in enumerate(lyric_lines):
        if starts[li] is None:
            continue
        idx = flat.index((li, 0))
        j = match[idx]
        if j is None or j == 0:
            continue
        prev = j - 1
        if prev in used:
            continue
        if words[j]["start"] - words[prev]["start"] <= 1.6 and words[prev]["start"] < starts[li]:
            starts[li] = words[prev]["start"]

    # a line whose first word was swallowed: back off from its first matched word
    for li, line in enumerate(lyric_lines):
        if starts[li] is not None:
            continue
        for wi in range(1, len(line.split())):
            idx = flat.index((li, wi))
            if match[idx] is not None:
                starts[li] = max(0.0, words[match[idx]]["start"] - 0.32 * wi)
                break
    # still nothing: share the gap between the neighbours
    for li in range(len(lyric_lines)):
        if starts[li] is not None:
            continue
        prev = next((starts[k] for k in range(li - 1, -1, -1) if starts[k] is not None), None)
        nxt = next((starts[k] for k in range(li + 1, len(lyric_lines)) if starts[k] is not None), None)
        if prev is not None and nxt is not None:
            starts[li] = prev + (nxt - prev) / 2.0
        elif prev is not None:
            starts[li] = prev + 2.0
        elif nxt is not None:
            starts[li] = max(0.0, nxt - 2.0)
        else:
            starts[li] = 0.0
    return starts, hits


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("track")
    ap.add_argument("lyrics", help="text file, one lyric line per line")
    ap.add_argument("--from", dest="start", type=float, default=None)
    ap.add_argument("--to", dest="end", type=float, default=None)
    ap.add_argument("--model", default="small")
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--words-json", default=None, help="use word timings already saved to this file")
    args = ap.parse_args(argv)

    lines = [l.strip() for l in open(args.lyrics, encoding="utf-8") if l.strip()]
    words = (json.load(open(args.words_json)) if args.words_json
             else transcribe(args.track, args.start, args.end, args.model))
    starts, hits = line_map(lines, words)
    base = args.start or 0.0
    out = []
    for i, (line, st, h) in enumerate(zip(lines, starts, hits), 1):
        out.append({"i": i, "start": round(st, 3), "rel": round(st - base, 3),
                    "hits": h, "words": len(line.split()), "text": line})
        print("L%-2d %8.3f  rel %7.3f  %d/%d  %s" % (i, st, st - base, h, len(line.split()), line))
    if args.json_out:
        json.dump({"track": os.path.abspath(args.track), "from": args.start, "to": args.end,
                   "words": len(words), "lines": out}, open(args.json_out, "w"), ensure_ascii=False, indent=1)
        print("wrote", args.json_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
