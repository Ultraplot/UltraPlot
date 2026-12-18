#!/usr/bin/env python3
"""
Utilities for manging context.
"""

import sys

from . import ic  # noqa: F401


def _called_from_seaborn() -> bool:
    """
    Return True when the first caller outside ``ultraplot`` and ``matplotlib``
    lives inside ``seaborn`` (without importing seaborn if not already loaded).
    """
    if "seaborn" not in sys.modules:
        return False
    try:
        frame = sys._getframe(1)
    except (AttributeError, ValueError):
        return False
    try:
        while frame is not None:
            mod = frame.f_globals.get("__name__", "")
            if (
                mod == "ultraplot"
                or mod.startswith("ultraplot.")
                or mod == "matplotlib"
                or mod.startswith("matplotlib.")
            ):
                frame = frame.f_back
                continue
            return mod == "seaborn" or mod.startswith("seaborn.")
        return False
    finally:
        del frame


class _empty_context(object):
    """
    A dummy context manager.
    """

    def __init__(self):
        pass

    def __enter__(self):
        pass

    def __exit__(self, *args):  # noqa: U100
        pass


class _state_context(object):
    """
    Temporarily modify attribute(s) for an arbitrary object.
    """

    def __init__(self, obj, **kwargs):
        self._obj = obj
        self._attrs_new = kwargs
        self._attrs_prev = {
            key: getattr(obj, key) for key in kwargs if hasattr(obj, key)
        }

    def __enter__(self):
        for key, value in self._attrs_new.items():
            setattr(self._obj, key, value)

    def __exit__(self, *args):  # noqa: U100
        for key in self._attrs_new.keys():
            if key in self._attrs_prev:
                setattr(self._obj, key, self._attrs_prev[key])
            else:
                delattr(self._obj, key)
