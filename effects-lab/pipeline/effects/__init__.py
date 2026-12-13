#!/usr/bin/env python3
"""Effect registry.

Every module in this package declares:

    NAME   the name a config uses in a shot's "effects" list
    STAGE  when it runs in the shot (lower = earlier); caption/credit are last
    add(shot, spec)  edits the shot's filter graph

Adding an effect means dropping a file here with those three things. Nothing
else in the pipeline changes.
"""
import importlib
import os

_PKG = os.path.basename(os.path.dirname(os.path.abspath(__file__)))
_SKIP = {"__init__"}
_cache = {}


def modules():
    if not _cache:
        here = os.path.dirname(os.path.abspath(__file__))
        for fn in sorted(os.listdir(here)):
            if not fn.endswith(".py") or fn[:-3] in _SKIP:
                continue
            mod = importlib.import_module("%s.%s" % (_PKG, fn[:-3]))
            if getattr(mod, "NAME", None):
                _cache[mod.NAME] = mod
    return _cache


def get(name):
    mods = modules()
    if name not in mods:
        raise KeyError("unknown effect %r (available: %s)" % (name, ", ".join(sorted(mods))))
    return mods[name]


def names():
    return sorted(modules())
