"""The two doors the words come through: what is highlighted, and what is copied.

Linux has a real highlight a program may read. Windows and macOS do not, so
there the app uses the copy. Same app, one honest difference.
"""

import subprocess
import sys


def highlight() -> str:
    """What the mouse has highlighted, on Linux. Empty elsewhere."""
    if sys.platform != "linux":
        return ""
    for cmd in (["xclip", "-o", "-selection", "primary"],
                ["xsel", "-o", "--primary"]):
        try:
            done = subprocess.run(cmd, capture_output=True, timeout=2)
        except Exception:
            continue
        if done.returncode == 0:
            return done.stdout.decode("utf-8", "replace")
    return ""


def copied() -> str:
    """What is on the clipboard now.

    Read through a short command with a time limit on Linux. A program holding
    the clipboard can stop answering, and this is asked five times a second; a
    question with no time limit once froze the whole thing.
    """
    if sys.platform == "linux":
        for cmd in (["xclip", "-o", "-selection", "clipboard"],
                    ["xsel", "-o", "--clipboard"]):
            try:
                done = subprocess.run(cmd, capture_output=True, timeout=1)
            except Exception:
                continue
            if done.returncode == 0:
                return done.stdout.decode("utf-8", "replace")
        return ""
    try:
        import pyperclip
        return pyperclip.paste() or ""
    except Exception:
        return ""


def speakable(text: str) -> bool:
    """Words, not a picture or a strange blob."""
    if not text or len(text) > 20000:
        return False
    for ch in text:
        if ch in "\n\t\r":
            continue
        if ord(ch) < 32:
            return False
    return True


def _mouse_pressed_linux() -> bool:
    try:
        from Xlib import display
        d = getattr(_mouse_pressed_linux, "_display", None)
        if d is None:
            d = display.Display()
            _mouse_pressed_linux._display = d
        mask = d.screen().root.query_pointer().mask
        return bool(mask & 0x1F00)
    except Exception:
        return False


def _mouse_pressed_windows() -> bool:
    try:
        import ctypes
        for button in (0x01, 0x02, 0x04):  # left, right, middle
            if ctypes.windll.user32.GetAsyncKeyState(button) & 0x8000:
                return True
    except Exception:
        pass
    return False


def mouse_pressed() -> bool:
    """True if any mouse button is held right now."""
    if sys.platform == "linux":
        return _mouse_pressed_linux()
    if sys.platform == "win32":
        return _mouse_pressed_windows()
    return False


def cursor_pos():
    """Where the mouse is, in screen pixels."""
    if sys.platform == "win32":
        try:
            import ctypes
            import ctypes.wintypes
            point = ctypes.wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
            return (point.x, point.y)
        except Exception:
            return (0, 0)
    if sys.platform == "linux":
        try:
            from Xlib import display
            d = getattr(cursor_pos, "_display", None)
            if d is None:
                d = display.Display()
                cursor_pos._display = d
            p = d.screen().root.query_pointer()
            return (p.root_x, p.root_y)
        except Exception:
            return (0, 0)
    return (0, 0)


# Windows has no door to "what is highlighted", so the app asks the program
# for it, the same way a person does: it presses Ctrl+C. A terminal would take
# that as "stop everything", so there it keeps its hands off.
CONSOLE_CLASSES = {
    "ConsoleWindowClass",
    "CASCADIA_HOSTING_WINDOW_CLASS",
    "mintty",
    "PuTTY",
    "KiTTY",
}


def _windows_class() -> str:
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(256)
        ctypes.windll.user32.GetClassNameW(hwnd, buf, 256)
        return buf.value
    except Exception:
        return ""


def send_copy() -> bool:
    """Press Ctrl+C for the person, on Windows. Says whether it tried."""
    if sys.platform != "win32":
        return False
    if _windows_class() in CONSOLE_CLASSES:
        return False
    try:
        import ctypes
        user32 = ctypes.windll.user32
        VK_CONTROL, VK_C, UP = 0x11, 0x43, 0x0002
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        user32.keybd_event(VK_C, 0, 0, 0)
        user32.keybd_event(VK_C, 0, UP, 0)
        user32.keybd_event(VK_CONTROL, 0, UP, 0)
        return True
    except Exception:
        return False
