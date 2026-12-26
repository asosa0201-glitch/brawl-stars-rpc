"""Opens the app when you sign in to Windows."""
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "BrawlStarsRPC"


def command():
    if getattr(sys, "frozen", False):  # the built .exe
        return f'"{sys.executable}" --tray'
    python = Path(sys.executable).with_name("pythonw.exe")  # no black window
    return f'"{python}" "{Path(__file__).resolve().with_name("app.py")}" --tray'


def set_enabled(enabled):
    """Returns True if Windows accepted the change."""
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if enabled:
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
            else:
                try:
                    winreg.DeleteValue(key, NAME)
                except FileNotFoundError:
                    pass
        return True
    except (ImportError, OSError) as e:
        print("Could not change the startup setting:", e)
        return False
