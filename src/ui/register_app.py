"""Make the app show up in the Start menu / Spotlight when it is not running.

On Windows a shortcut is written to the user's Start Menu Programs folder.
Windows Search indexes that folder, so typing the app name finds it.
On macOS a link is added to ~/Applications, which Spotlight indexes.

When the app was put on the computer by the installer
(installer/DesktopCalendar.iss), the installer owns the Start menu entry,
the uninstaller and the start-up entry, and this module only tidies up
shortcuts left by older versions. The portable exe still registers itself.

Nothing here blocks start-up: every step is best-effort and silent on
failure.
"""
import os
import sys
import subprocess
import tempfile

# Keeps PowerShell from flashing a console window.
_NO_WINDOW = 0x08000000


def is_installed():
    """True when running from the installer's folder (it has an uninstaller)."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    folder = os.path.dirname(sys.executable)
    try:
        return any(name.lower().startswith("unins") and name.lower().endswith(".exe")
                   for name in os.listdir(folder))
    except OSError:
        return False


def _points_here(blob):
    """True when raw shortcut bytes contain the running exe's path."""
    if not getattr(sys, "frozen", False):
        return False
    exe = sys.executable.lower()
    for enc in ("utf-16-le", "mbcs" if sys.platform == "win32" else "latin-1"):
        try:
            if exe.encode(enc) in blob.lower():
                return True
        except Exception:
            pass
    return False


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


def _is_bad_windows_shortcut(lnk_path):
    """True when a shortcut points at Python or a missing target."""
    try:
        import subprocess as _sp
        # Read the target via a tiny PowerShell script.
        ps = (
            "$ws = New-Object -ComObject WScript.Shell\n"
            "$sc = $ws.CreateShortcut('{lnk}')\n"
            "Write-Output $sc.TargetPath\n"
            "Write-Output $sc.Arguments\n"
        ).format(lnk=lnk_path.replace("'", "''"))
        out = _sp.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-Command", ps],
            capture_output=True, text=True, timeout=15,
            creationflags=_NO_WINDOW)
        lines = [l.strip() for l in (out.stdout or "").splitlines()]
        target = lines[0] if lines else ""
        args = lines[1] if len(lines) > 1 else ""
        low = (target + " " + args).lower()
        if "python" in low or "main.py" in low or ".py" in low:
            return True
        if target and not os.path.exists(target):
            return True
        return False
    except Exception:
        return False


def _remove_stale_windows_shortcuts():
    """Delete any Start Menu shortcut that points at Python or a dead target.

    Old versions (before v1.3.6) registered a shortcut that ran
    ``python.exe ...\\main.py``, which opens a console window. Remove all
    of them, whatever their file name, so they can never resurface.
    """
    roots = []
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        roots.append(os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs"))
    programdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    if programdata:
        roots.append(os.path.join(programdata, "Microsoft", "Windows", "Start Menu", "Programs"))
    for programs in roots:
        if not os.path.isdir(programs):
            continue
        for dirpath, _dirs, files in os.walk(programs):
            for name in files:
                if not name.lower().endswith(".lnk"):
                    continue
                full = os.path.join(dirpath, name)
                lower = name.lower()
                # Anything that looks like our app, or any shortcut to a python
                # script, is a candidate for removal.
                candidate = ("desktop calendar" in lower or "desktopcalendar" in lower
                             or "desktop_calendar" in lower)
                # Fast check: read the raw shortcut bytes for a Python/main.py
                # target, without shelling out to PowerShell for every file.
                suspicious = False
                try:
                    with open(full, "rb") as f:
                        blob = f.read()
                except OSError:
                    blob = b""
                # Never remove a shortcut to the app that is running now: that
                # is the installer's Start menu entry, or our own.
                if blob and _points_here(blob):
                    continue
                if not candidate and blob:
                    lowblob = blob.lower()
                    # Only treat as stale if it references our own script.
                    if b"main.py" in lowblob or (
                            getattr(sys, "frozen", False)
                            and (b"desktopcalendar" in lowblob
                                 or b"desktop calendar" in lowblob)):
                        suspicious = True
                if candidate and not getattr(sys, "frozen", False):
                    # Run from source: only shortcuts that start Python are
                    # stale. One to an installed DesktopCalendar.exe is the
                    # user's Start menu entry and must stay.
                    lowblob = blob.lower()
                    py = any(n.encode(enc) in lowblob
                             for n in ("python", "main.py")
                             for enc in ("utf-16-le", "latin-1"))
                    candidate = py
                try:
                    if candidate or suspicious:
                        os.remove(full)
                except OSError:
                    pass


def _register_windows():
    # Only register a real app, not a Python script run from source. A script
    # shortcut would show a Python icon and open a console window.
    if not getattr(sys, "frozen", False):
        # Still clean up any stale shortcut left by an older source run.
        _remove_stale_windows_shortcuts()
        return False

    appdata = os.environ.get("APPDATA", "")
    programs = os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs")
    if not os.path.isdir(programs):
        return False

    # Remove every stale shortcut first, including ones from older versions
    # that may have a different file name.
    _remove_stale_windows_shortcuts()

    lnk = os.path.join(programs, "Desktop Calendar.lnk")
    if is_installed():
        # The installer made the Start menu entry and the App Paths key.
        return True
    if os.path.exists(lnk):
        try:
            with open(lnk, "rb") as f:
                if _points_here(f.read()):
                    return True
        except OSError:
            pass
    target, args, workdir, icon = _target_and_args()

    # Write the shortcut via a temp PowerShell script. This avoids the quoting
    # problems that come from passing code on the command line, which is what
    # caused stale/broken shortcuts in the past.
    script = (
        "$ws = New-Object -ComObject WScript.Shell\n"
        "$sc = $ws.CreateShortcut('{lnk}')\n"
        "$sc.TargetPath = '{target}'\n"
        "$sc.Arguments = '{args}'\n"
        "$sc.WorkingDirectory = '{workdir}'\n"
        "$sc.IconLocation = '{icon},0'\n"
        "$sc.Description = 'Desktop Calendar'\n"
        "$sc.WindowStyle = 1\n"
        "$sc.Save()\n"
    ).format(
        lnk=lnk.replace("'", "''"),
        target=target.replace("'", "''"),
        args=args.replace("'", "''"),
        workdir=workdir.replace("'", "''"),
        icon=icon.replace("'", "''"),
    )

    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(suffix=".ps1")
        with os.fdopen(fd, "w") as f:
            f.write(script)
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", tmp],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=30, creationflags=_NO_WINDOW)
    except Exception:
        pass
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass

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
    # Remove a stale link and recreate it, so upgrades always point at the
    # current bundle.
    try:
        if os.path.lexists(link) or os.path.islink(link):
            if os.path.isdir(link) and not os.path.islink(link):
                pass
            else:
                os.remove(link)
    except OSError:
        pass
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
            if not getattr(sys, "frozen", False):
                _remove_stale_windows_shortcuts()
            return _register_windows()
        return _register_mac()
    except Exception:
        return False
