"""Make the app show up in the Start menu / Spotlight when it is not running.

On Windows a shortcut is written to the user's Start Menu Programs folder.
Windows Search indexes that folder, so typing the app name finds it.
On macOS a link is added to ~/Applications, which Spotlight indexes.

Nothing here blocks start-up: every step is best-effort and silent on
failure.
"""
import os
import sys
import subprocess


def is_available():
    return sys.platform in ("win32", "darwin")


def _target_and_args():
    """Return (target_path, arguments, working_dir, icon_path)."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        return exe, "", os.path.dirname(exe), exe
    main_py = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "main.py")
    return sys.executable, '"%s"' % main_py, os.path.dirname(main_py), sys.executable


def _register_windows():
    # Only register a real app, not a Python script run from source. A script
    # shortcut would show a Python icon and open a console window.
    if not getattr(sys, "frozen", False):
        return False
    appdata = os.environ.get("APPDATA", "")
    programs = os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs")
    if not os.path.isdir(programs):
        return False
    lnk = os.path.join(programs, "Desktop Calendar.lnk")
    target, args, workdir, icon = _target_and_args()

    ps = (
        "$ws = New-Object -ComObject WScript.Shell\n"
        "$sc = $ws.CreateShortcut('{lnk}')\n"
        "$sc.TargetPath = '{target}'\n"
        "$sc.Arguments = '{args}'\n"
        "$sc.WorkingDirectory = '{workdir}'\n"
        "$sc.IconLocation = '{icon},0'\n"
        "$sc.Description = 'Desktop Calendar'\n"
        "$sc.Save()\n"
    ).format(lnk=lnk, target=target, args=args, workdir=workdir, icon=icon)

    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-Command", ps],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=15)
    except Exception:
        return False

    # Also register an App Paths entry so the Run dialog can find it.
    try:
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\App Paths\DesktopCalendar.exe"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, target)
            winreg.SetValueEx(k, "Path", 0, winreg.REG_SZ, workdir)
    except Exception:
        pass
    return os.path.exists(lnk)


def _register_mac():
    if not getattr(sys, "frozen", False):
        return False
    exe = sys.executable
    # Find the .app bundle that contains the executable.
    app_bundle = None
    parts = exe.split(os.sep)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i].endswith(".app"):
            app_bundle = os.sep.join(parts[:i + 1])
            break
    if not app_bundle or not os.path.isdir(app_bundle):
        return False
    dest_dir = os.path.expanduser("~/Applications")
    try:
        os.makedirs(dest_dir, exist_ok=True)
    except OSError:
        return False
    link = os.path.join(dest_dir, "Desktop Calendar.app")
    if os.path.lexists(link):
        return True
    try:
        os.symlink(app_bundle, link)
        return os.path.lexists(link)
    except OSError:
        return False


def ensure_registered():
    """Create the Start menu / Spotlight entry. Returns True on success."""
    if not is_available():
        return False
    try:
        if sys.platform == "win32":
            # Remove a stale shortcut left by an older source run.
            if not getattr(sys, "frozen", False):
                appdata = os.environ.get("APPDATA", "")
                lnk = os.path.join(appdata, "Microsoft", "Windows",
                                    "Start Menu", "Programs",
                                    "Desktop Calendar.lnk")
                try:
                    if os.path.exists(lnk):
                        os.remove(lnk)
                except OSError:
                    pass
            return _register_windows()
        return _register_mac()
    except Exception:
        return False