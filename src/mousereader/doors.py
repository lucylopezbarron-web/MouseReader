"""The two doors the words come through: what is highlighted, and what is copied.

Linux has a real highlight a program may read. Windows and macOS do not, so
there the app uses the copy. Same app, one honest difference.
"""

import os
import subprocess
import sys
import threading


def highlight() -> str:
    """What the mouse has highlighted, on Linux. Empty elsewhere."""
    if sys.platform != "linux":
        return ""
    cmds = []
    if os.environ.get("WAYLAND_DISPLAY"):
        cmds.append(["wl-paste", "--primary", "--no-newline"])
    cmds += (["xclip", "-o", "-selection", "primary"],
             ["xsel", "-o", "--primary"])
    for cmd in cmds:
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
        cmds = []
        if os.environ.get("WAYLAND_DISPLAY"):
            cmds.append(["wl-paste", "--no-newline"])
        cmds += (["xclip", "-o", "-selection", "clipboard"],
                 ["xsel", "-o", "--clipboard"])
        for cmd in cmds:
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
    # Under X11, ask the X server.
    try:
        from Xlib import display
        d = getattr(_mouse_pressed_linux, "_display", None)
        if d is None:
            d = display.Display()
            _mouse_pressed_linux._display = d
        mask = d.screen().root.query_pointer().mask
        if mask & 0x1F00:
            return True
        # On a real X11 session mask would be nonzero while pressed; a zero
        # mask here usually means we are under Wayland/XWayland, where Xlib
        # cannot see buttons. Fall through to evdev.
        if not os.environ.get("WAYLAND_DISPLAY"):
            return False
    except Exception:
        pass
    # Wayland: read button state straight from the kernel's mouse devices.
    try:
        import evdev
        from evdev import ecodes
        devs = getattr(_mouse_pressed_linux, "_evdev_devs", None)
        if devs is None:
            devs = []
            for path in evdev.list_devices():
                try:
                    dev = evdev.InputDevice(path)
                except Exception:
                    continue
                caps = dev.capabilities()
                keys = caps.get(ecodes.EV_KEY, [])
                if ecodes.BTN_LEFT in keys:
                    devs.append(dev)
            _mouse_pressed_linux._evdev_devs = devs
        for dev in devs:
            try:
                if ecodes.BTN_LEFT in dev.active_keys() \
                        or ecodes.BTN_RIGHT in dev.active_keys() \
                        or ecodes.BTN_MIDDLE in dev.active_keys():
                    return True
            except Exception:
                continue
    except Exception:
        pass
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


def _mouse_pressed_mac() -> bool:
    """macOS: ask the system whether a button is down right now.

    This asks for the button's state, it does not watch the clicks as they
    happen, so the person is not asked to grant anything for it.
    """
    try:
        import Quartz
        state = getattr(Quartz, "kCGEventSourceStateCombinedSessionState", 0)
        for button in (0, 1, 2):  # left, right, middle
            if Quartz.CGEventSourceButtonState(state, button):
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
    if sys.platform == "darwin":
        return _mouse_pressed_mac()
    return False


def ours_at(point) -> bool:
    """Is the window under this point one of MouseReader's own?"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        import ctypes.wintypes
        user32 = ctypes.windll.user32
        user32.WindowFromPoint.restype = ctypes.c_void_p
        here = ctypes.wintypes.POINT(int(point[0]), int(point[1]))
        hwnd = user32.WindowFromPoint(here)
        if not hwnd:
            return False
        apart = ctypes.wintypes.DWORD()
        user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(apart))
        return apart.value == os.getpid()
    except Exception:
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


# ----- Windows: the system says when the mouse is pressed, anywhere -------
WH_MOUSE_LL = 14
WM_MOUSE_PRESSES = (0x0201, 0x0204, 0x0207)  # left, right, middle going down
_HOOKS = {}  # the hook has to stay alive, or Windows forgets it


def click_hook(on_click) -> bool:
    """Windows: ask the system to say every time the mouse is pressed.

    Asking the button "are you down?" five hundred times a second can miss a
    quick click, and can answer "up" for a press that is happening. The
    system's own low-level watch sees each press as it happens, in any
    program. Says whether the watch is running.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return False

    ready = threading.Event()
    state = {"ok": False}

    def watch():
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            procedure = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                           wintypes.WPARAM, wintypes.LPARAM)
            user32.SetWindowsHookExW.restype = ctypes.c_void_p
            user32.SetWindowsHookExW.argtypes = [ctypes.c_int, procedure,
                                                 ctypes.c_void_p, wintypes.DWORD]
            user32.CallNextHookEx.restype = ctypes.c_ssize_t
            user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                              wintypes.WPARAM, wintypes.LPARAM]
            user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG),
                                           ctypes.c_void_p, wintypes.UINT, wintypes.UINT]

            def pressed(code, what, where):
                if code >= 0 and what in WM_MOUSE_PRESSES:
                    try:
                        on_click()
                    except Exception:
                        pass
                return user32.CallNextHookEx(None, code, what, where)

            callback = procedure(pressed)
            _HOOKS["callback"] = callback
            hook = user32.SetWindowsHookExW(WH_MOUSE_LL, callback, None, 0)
            if not hook:
                ready.set()
                return
            _HOOKS["hook"] = hook
            state["ok"] = True
            ready.set()
            # A watch is answered by the thread that set it, and only while
            # that thread is taking messages. This is what takes them.
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass
        except Exception:
            ready.set()

    threading.Thread(target=watch, daemon=True).start()
    ready.wait(2.0)
    return state["ok"]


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
