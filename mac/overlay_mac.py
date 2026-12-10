"""macOS entry for the shared overlay UI.

The overlay code is shared with Windows; the only platform difference is how
the window is placed on the desktop, which ``ui.overlay`` resolves at runtime.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.overlay import Overlay, DayDetailDialog, ScreenEyedropper, _font  # noqa: F401
