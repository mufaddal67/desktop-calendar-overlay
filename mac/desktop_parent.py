"""Kept for older scripts: the macOS desktop code lives in src/macos/desktop.py."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from macos.desktop import set_level  # noqa: E402


def set_desktop_level(qwidget):
    return set_level(qwidget, True)
