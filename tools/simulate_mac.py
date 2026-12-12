"""Simulate the macOS run on any computer.

It fakes PyObjC, so the macOS desktop code path runs, then draws the overlay
off-screen at MacBook screen size and saves PNG images for a visual check.

Run:  python tools/simulate_mac.py
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "mac"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# ---- fake PyObjC -----------------------------------------------------------
calls = []


class FakeWindow:
    def __init__(self):
        self.level = None
        self.collection = None
        self.key = None
        self.main = None

    def setLevel_(self, level):
        self.level = level
        calls.append(("setLevel", level))

    def setCollectionBehavior_(self, value):
        self.collection = value
        calls.append(("setCollectionBehavior", value))

    def setCanBecomeKeyWindow_(self, value):
        self.key = value

    def setCanBecomeMainWindow_(self, value):
        self.main = value

    def setHidesOnDeactivate_(self, value):
        calls.append(("setHidesOnDeactivate", value))


FAKE_WINDOW = FakeWindow()


class FakeView:
    def window(self):
        return FAKE_WINDOW


class FakeObjc:
    @staticmethod
    def objc_object(c_void_p=0):
        return FakeView()


class FakeCocoa:
    class NSView:
        pass

    class NSApp:
        @staticmethod
        def windows():
            return [FAKE_WINDOW]


sys.modules.setdefault("objc", FakeObjc())
sys.modules.setdefault("Cocoa", FakeCocoa())

# ---- start the app ---------------------------------------------------------
import datetime  # noqa: E402
import json  # noqa: E402

tmp = tempfile.mkdtemp(prefix="calm_sim_")
os.environ["HOME"] = tmp
os.environ["USERPROFILE"] = tmp

import config  # noqa: E402
import storage  # noqa: E402

config.CONFIG_PATH = os.path.join(tmp, "config.json")
storage.STORE_PATH = os.path.join(tmp, "tasks.json")

today = datetime.date.today()
sample = {
    today.isoformat(): [
        {"title": "Stand-up", "time": "09:30", "color": "#7aa2f7", "done": False},
        {"title": "Design review", "time": "11:00", "color": "#9ece6a", "done": False},
        {"title": "Lunch with Ana", "time": "13:00", "color": "#e0af68", "done": True},
    ],
}
with open(storage.STORE_PATH, "w") as f:
    json.dump(sample, f)

from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)

from ui.overlay import Overlay  # noqa: E402

real_platform = sys.platform
sys.platform = "darwin"
try:
    cfg = config.load()
    cfg["layout"] = "fullwall"
    config.save(cfg)

    ov = Overlay(desktop_mode=True)
    ov.resize(1512, 982)          # MacBook Pro 14" logical size
    ov.showNormal()
    ov.resize(1512, 982)
    app.processEvents()

    print("macOS window level set to:", FAKE_WINDOW.level)
    print("macOS desktop parenting calls:", calls)

    out = []
    for name in ("corner", "fullwall"):
        ov.cfg["layout"] = name
        ov.layout_mode = name
        if name == "corner":
            ov.resize(460, 440)
        else:
            ov.showNormal()
            ov.resize(1512, 982)
        app.processEvents()
        pix = ov.grab()
        path = os.path.join(tmp, f"mac_{name}.png")
        pix.save(path)
        out.append(path)
        print("saved", path, pix.width(), "x", pix.height())

    print("OK" if FAKE_WINDOW.level is not None and FAKE_WINDOW.level < 0
          else "WARN: desktop level not applied")
    print("images:", "; ".join(out))
finally:
    sys.platform = real_platform
