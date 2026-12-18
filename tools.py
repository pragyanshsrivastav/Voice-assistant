import ctypes, datetime, subprocess, threading, webbrowser, winsound
from urllib.parse import quote_plus
import psutil, pyautogui, pyperclip
import pygetwindow as gw

pyautogui.FAILSAFE = True     # slam the mouse into the top-left corner to abort
confirm_fn = lambda prompt: False   # set by voicechat.py

# Add your own apps here (name -> command or full path)
APPS = {
    "chrome": "chrome", "edge": "msedge", "notepad": "notepad",
    "calculator": "calc", "file explorer": "explorer",
    "vscode": "code", "terminal": "wt", "word": "winword",
    "excel": "excel", "powerpoint": "powerpnt",
    # "freecad": r"C:\Program Files\FreeCAD 1.0\bin\FreeCAD.exe",
}
ALIASES = {"vscode": "visual studio code", "code": "visual studio code",
           "explorer": "file explorer", "browser": "edge"}


def switch_window(name: str) -> str:
    """Bring an open window to the front by app name or part of its title.

    Args:
        name: App name or part of the window title, e.g. 'chrome', 'notepad'.
    """
    key = ALIASES.get(name.lower().strip(), name.lower().strip())
    for w in gw.getAllWindows():
        if w.title and key in w.title.lower():
            try:
                if w.isMinimized:
                    w.restore()
                try:
                    w.activate()
                except Exception:
                    pyautogui.press("alt")   # Windows focus-lock workaround
                    w.activate()
                return f"Switched to {w.title}"
            except Exception as e:
                return f"Found '{w.title}' but could not focus it: {e}"
    return f"No open window matching '{name}'."


def list_windows() -> str:
    """List the titles of all open windows."""
    titles = [w.title for w in gw.getAllWindows() if w.title.strip()]
    return "; ".join(titles[:15]) or "No windows found."


def next_window() -> str:
    """Switch to the previously used window (like Alt+Tab)."""
    pyautogui.hotkey("alt", "tab")
    return "Done"


def snap_window(side: str) -> str:
    """Snap the current window to one side of the screen.

    Args:
        side: 'left' or 'right'.
    """
    pyautogui.hotkey("win", "left" if side == "left" else "right")
    return f"Snapped {side}"


def show_desktop() -> str:
    """Minimize everything and show the desktop (or restore it)."""
    pyautogui.hotkey("win", "d")
    return "Done"


def minimize_window() -> str:
    """Minimize the current window."""
    pyautogui.hotkey("win", "down")
    return "Minimized"


def close_window() -> str:
    """Close the current window. Asks the user to confirm first."""
    if not confirm_fn("Close the current window?"):
        return "Cancelled by user."
    pyautogui.hotkey("alt", "f4")
    return "Closed"


def open_app(name: str) -> str:
    """Open an application.

    Args:
        name: App name such as 'chrome', 'notepad', 'calculator', 'vscode'.
    """
    target = APPS.get(name.lower().strip())
    if not target:
        return f"I don't know an app called '{name}'."
    subprocess.Popen(["cmd", "/c", "start", "", target])
    return f"Opening {name}"


def open_website(url: str) -> str:
    """Open a website in the default browser.

    Args:
        url: Address such as 'youtube.com'.
    """
    if not url.startswith("http"):
        url = "https://" + url
    webbrowser.open(url)
    return f"Opened {url}"


def web_search(query: str) -> str:
    """Search Google for something in the browser.

    Args:
        query: What to search for.
    """
    webbrowser.open("https://www.google.com/search?q=" + quote_plus(query))
    return f"Searching for {query}"


def set_volume(action: str) -> str:
    """Control system volume.

    Args:
        action: 'up', 'down' or 'mute'.
    """
    key = {"up": "volumeup", "down": "volumedown", "mute": "volumemute"}.get(action)
    if not key:
        return "Unknown action."
    for _ in range(1 if action == "mute" else 5):
        pyautogui.press(key)
    return f"Volume {action}"


def media_control(action: str) -> str:
    """Control media playback.

    Args:
        action: 'playpause', 'next' or 'previous'.
    """
    key = {"playpause": "playpause", "next": "nexttrack",
           "previous": "prevtrack"}.get(action)
    if not key:
        return "Unknown action."
    pyautogui.press(key)
    return "Done"


def type_text(text: str) -> str:
    """Type text into the currently focused window (works for Hindi too).

    Args:
        text: The text to type.
    """
    pyperclip.copy(text)
    pyautogui.hotkey("ctrl", "v")
    return "Typed"


def take_screenshot() -> str:
    """Take a screenshot and save it to the Pictures folder."""
    import os
    path = os.path.join(os.path.expanduser("~"), "Pictures",
                        datetime.datetime.now().strftime("shot_%Y%m%d_%H%M%S.png"))
    pyautogui.screenshot(path)
    return f"Saved to {path}"


def get_time() -> str:
    """Get the current date and time."""
    return datetime.datetime.now().strftime("%A, %d %B %Y, %I:%M %p")


def system_info() -> str:
    """Report battery, CPU and RAM usage."""
    b = psutil.sensors_battery()
    batt = f"{b.percent:.0f}% {'charging' if b.power_plugged else 'on battery'}" if b else "n/a"
    return (f"Battery {batt}, CPU {psutil.cpu_percent(interval=0.5):.0f}%, "
            f"RAM {psutil.virtual_memory().percent:.0f}%")


def set_timer(minutes: float, label: str) -> str:
    """Set a timer that beeps when done.

    Args:
        minutes: Duration in minutes.
        label: What the timer is for.
    """
    def ring():
        print(f"\n[TIMER] {label} is done!")
        for _ in range(4):
            winsound.Beep(1000, 400)
    threading.Timer(minutes * 60, ring).start()
    return f"Timer set for {minutes} minutes: {label}"


def lock_pc() -> str:
    """Lock the computer."""
    ctypes.windll.user32.LockWorkStation()
    return "Locked"


ALL = [switch_window, list_windows, next_window, snap_window, show_desktop,
       minimize_window, close_window, open_app, open_website, web_search,
       set_volume, media_control, type_text, take_screenshot, get_time,
       system_info, set_timer, lock_pc]