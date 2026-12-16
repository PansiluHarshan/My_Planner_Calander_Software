"""
My Planner — Personal calendar for you! (desktop app).

Wraps the calendar (index.html) in a native window using pywebview,
so it runs as a standalone Windows app instead of a browser tab.

Reminders and "My plans" are kept in the page's own localStorage
(same as the web version) AND mirrored out to plain JSON files
(reminders.json / plans.json, in the same shared data folder
notifier.py uses) every time something changes. That mirror is what
lets notifier.py send you emails about upcoming reminders even when
this app isn't open.

While the app is open, each reminder pops up at its time (9:00 AM by
default, editable per reminder) with a ringing tone and Snooze /
Dismiss buttons.

Sign in with Google (cloud.py) syncs everything to your Firebase
account, so the same Gmail shows the same data on any PC, and emails
you when a reminder rings.
"""
import json
import os
import socket
import sys
import threading
import webview

import cloud


def _cloud_call(fn, *args):
    """Run a cloud.py function and turn errors into a dict the page can show."""
    try:
        result = fn(*args)
        return {"ok": True, "result": result}
    except cloud.CloudError as e:
        return {"ok": False, "error": str(e), "offline": e.offline, "reauth": e.reauth,
                "locked": e.locked}
    except Exception as e:  # never let an unexpected error break the page
        return {"ok": False, "error": f"Unexpected error: {e}", "offline": False, "reauth": False}

# Shared folder both this app and notifier.py read/write to.
DATA_DIR = os.path.join(os.path.expanduser("~"), ".sl_holiday_calendar")
REMINDERS_FILE = os.path.join(DATA_DIR, "reminders.json")
PLANS_FILE = os.path.join(DATA_DIR, "plans.json")

APP_VERSION = "1.3.0"
PREFS_FILE = os.path.join(DATA_DIR, "prefs.json")
INSTANCE_PORT = 47653           # used to make sure only one My Planner runs at a time
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

_main_window = None  # set in main(); kept outside Api so pywebview doesn't try to expose it


def resource_path(relative_path: str) -> str:
    """Resolve a bundled file's path, whether running from source or
    from a PyInstaller-built .exe (which unpacks to a temp folder)."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def _write_json(path: str, text: str) -> bool:
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return False
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return True


def _read_text(path: str, default: str) -> str:
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


class Api:
    """Exposed to the page's JavaScript as window.pywebview.api.*"""

    def sync_reminders(self, reminders_json: str) -> bool:
        return _write_json(REMINDERS_FILE, reminders_json)

    def load_reminders_file(self) -> str:
        return _read_text(REMINDERS_FILE, "{}")

    def sync_plans(self, plans_json: str) -> bool:
        return _write_json(PLANS_FILE, plans_json)

    def load_plans_file(self) -> str:
        return _read_text(PLANS_FILE, "[]")

    def bring_to_front(self) -> bool:
        """Called when a reminder fires, so the pop-up isn't hidden behind
        other windows or minimised to the taskbar."""
        w = _main_window
        if w is None:
            return False
        for action in (w.restore, w.show):
            try:
                action()
            except Exception:
                pass
        try:
            w.on_top = True
            w.on_top = False
        except Exception:
            pass
        return True

    def get_prefs(self):
        p = _load_prefs()
        p["startWithWindows"] = _startup_enabled()
        p["trayAvailable"] = _tray is not None
        p["version"] = APP_VERSION
        return p

    def set_prefs(self, closeToTray=None, startWithWindows=None):
        p = _load_prefs()
        if closeToTray is not None:
            p["closeToTray"] = bool(closeToTray)
            _save_prefs(p)
        if startWithWindows is not None:
            _set_startup(bool(startWithWindows))
        return self.get_prefs()

    def delete_account(self):
        return _cloud_call(cloud.delete_account)

    def export_backup(self, backup_json: str, filename: str) -> bool:
        """Settings → Export: ask where to save, then write the backup file."""
        w = _main_window
        if w is None:
            return False
        save_dialog = getattr(getattr(webview, "FileDialog", None), "SAVE", None) or webview.SAVE_DIALOG
        result = w.create_file_dialog(
            save_dialog,
            save_filename=filename,
            file_types=("Backup files (*.json)", "All files (*.*)"),
        )
        if not result:
            return False
        path = result if isinstance(result, str) else result[0]
        with open(path, "w", encoding="utf-8") as f:
            f.write(backup_json)
        return True

    def import_backup(self) -> str:
        """Settings → Import: pick a backup file and hand its text to the page."""
        w = _main_window
        if w is None:
            return ""
        open_dialog = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        result = w.create_file_dialog(
            open_dialog,
            allow_multiple=False,
            file_types=("Backup files (*.json)", "All files (*.*)"),
        )
        if not result:
            return ""
        path = result if isinstance(result, str) else result[0]
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    # ---- Google account + cloud sync + Gmail alerts (see cloud.py) ----
    def get_account(self):
        return {"account": cloud.public_account(), "setup": cloud.setup_status(),
                "gmailReady": cloud.gmail_ready(),
                "encrypted": cloud.encryption_on_this_pc()}

    def google_sign_in(self):
        return _cloud_call(cloud.google_sign_in)

    def sign_out(self):
        return _cloud_call(cloud.sign_out)

    def cloud_pull(self):
        return _cloud_call(cloud.pull)

    def cloud_push(self, data_json: str):
        return _cloud_call(cloud.push, data_json)

    def enable_encryption(self, passphrase: str, data_json: str):
        return _cloud_call(cloud.enable_encryption, passphrase, data_json)

    def unlock_encryption(self, secret: str):
        return _cloud_call(cloud.unlock_encryption, secret)

    def change_passphrase(self, passphrase: str):
        return _cloud_call(cloud.change_passphrase, passphrase)

    def disable_encryption(self, data_json: str):
        return _cloud_call(cloud.disable_encryption, data_json)

    def enable_email_alerts(self):
        return _cloud_call(cloud.enable_email_alerts)

    def send_alert_email(self, subject: str, body: str):
        return _cloud_call(cloud.send_email, subject, body)

    def beep(self) -> bool:
        """Fallback alarm sound if the page's own audio is blocked."""
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            return True
        except Exception:
            return False


# ------------------------------------------------------------ preferences / startup

def _load_prefs() -> dict:
    prefs = {"closeToTray": True}
    try:
        with open(PREFS_FILE, "r", encoding="utf-8") as f:
            prefs.update(json.load(f))
    except (OSError, ValueError):
        pass
    return prefs


def _save_prefs(prefs: dict):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(PREFS_FILE, "w", encoding="utf-8") as f:
        json.dump(prefs, f, indent=2)


def _startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --background'
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pyw}" "{os.path.abspath(__file__)}" --background'


def _startup_enabled() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "MyPlanner")
            return True
    except Exception:
        return False


def _set_startup(enable: bool):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                winreg.SetValueEx(k, "MyPlanner", 0, winreg.REG_SZ, _startup_command())
            else:
                try:
                    winreg.DeleteValue(k, "MyPlanner")
                except FileNotFoundError:
                    pass
    except Exception:
        pass


# ------------------------------------------------------------ single instance + tray

_tray = None
_quitting = False
_tray_hint_shown = False


def _show_window():
    w = _main_window
    if w is None:
        return
    for action in (w.show, w.restore):
        try:
            action()
        except Exception:
            pass
    try:
        w.on_top = True
        w.on_top = False
    except Exception:
        pass


def _claim_instance():
    """Return a listening socket if we're the first copy; otherwise ask the
    running copy to show its window and return None."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", INSTANCE_PORT))
    except OSError:
        try:
            with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=2) as c:
                c.sendall(b"show")
        except OSError:
            pass
        return None
    s.listen(2)
    return s


def _instance_listener(s):
    while True:
        try:
            conn, _ = s.accept()
            with conn:
                if conn.recv(16) == b"show":
                    _show_window()
        except OSError:
            return


def _quit():
    global _quitting
    _quitting = True
    try:
        if _tray:
            _tray.stop()
    except Exception:
        pass
    try:
        _main_window.destroy()
    except Exception:
        pass


def _start_tray():
    try:
        import pystray
        from PIL import Image
        icon_img = Image.open(resource_path("icon.png"))
        menu = pystray.Menu(
            pystray.MenuItem("Open My Planner", lambda i, item: _show_window(), default=True),
            pystray.MenuItem("Quit", lambda i, item: _quit()),
        )
        icon = pystray.Icon("MyPlanner", icon_img, "My Planner", menu)
        icon.run_detached()
        return icon
    except Exception:
        return None  # no tray available: closing the window just quits


def _on_closing():
    """Closing the window hides it to the tray so reminders keep ringing."""
    global _tray_hint_shown
    if _quitting or _tray is None or not _load_prefs().get("closeToTray", True):
        return True
    try:
        _main_window.hide()
        if not _tray_hint_shown:
            _tray_hint_shown = True
            _tray.notify("My Planner is still running, so your reminders will ring. "
                         "Right-click this icon to quit.", "My Planner")
    except Exception:
        return True
    return False


def main():
    global _main_window, _tray
    instance = _claim_instance()
    if instance is None:        # already running: it was told to show itself
        return
    threading.Thread(target=_instance_listener, args=(instance,), daemon=True).start()

    # Let the reminder tone play before any click, and keep timers running when the window is hidden.
    extra = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
    for flag in ("--autoplay-policy=no-user-gesture-required",
                 "--disable-background-timer-throttling",
                 "--disable-renderer-backgrounding"):
        if flag.split("=")[0] not in extra:
            extra = (extra + " " + flag).strip()
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = extra

    html_file = resource_path("index.html")
    api = Api()
    _tray = _start_tray()
    # launched by Windows at login: start hidden in the tray (only if a tray icon exists)
    start_hidden = "--background" in sys.argv and _tray is not None
    _main_window = webview.create_window(
        "My Planner – Personal calendar for you!",
        html_file,
        width=1200,
        height=820,
        min_size=(480, 600),
        js_api=api,
        hidden=start_hidden,
    )
    _main_window.events.closing += _on_closing
    # Keep localStorage between launches (pywebview defaults to private mode).
    webview.start(private_mode=False, storage_path=os.path.join(DATA_DIR, "webview"))
    if _tray:
        try:
            _tray.stop()
        except Exception:
            pass


if __name__ == "__main__":
    main()
