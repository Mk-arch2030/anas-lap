#!/usr/bin/env python3
"""Make a story video from a config.

    python3 pipeline/make_video.py config/wegz-ghasala.json

The config names the photos, the audio (and where in the track to start), the
caption lines and the effects each shot carries. Everything the video needs is
in the config plus the media files it points at.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import engine   # noqa: E402


def main(argv):
    if len(argv) < 2:
        print("usage: make_video.py <config.json> [workdir]")
        return 2
    engine.build(argv[1], argv[2] if len(argv) > 2 else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
