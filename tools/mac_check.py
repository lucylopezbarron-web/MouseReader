"""A look at the app on a real Mac, so nobody needs to own one to know.

Run by the Mac builder on GitHub:

    PYTHONPATH=src python tools/mac_check.py

Every check prints one line. A line starting with FAIL is something wrong;
SKIP means this machine could not answer the question, and the reason is given.
The script ends with a bad code if anything failed, so the build goes red.
"""

import os
import platform
import sys
import time
import traceback

# The builder has no screen. The window still has to be built and behave, so
# Qt is asked to draw into nothing at all.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

FAILED = []


class SkipAlert(Exception):
    """Something this machine cannot do, not something the app got wrong."""


def check(name, fn):
    started = time.time()
    try:
        detail = fn() or ""
        print("OK    %-24s %-6s %s" % (name, "%.1fs" % (time.time() - started), detail), flush=True)
    except Exception as e:
        print("FAIL  %-24s %-6s %s" % (name, "%.1fs" % (time.time() - started), e), flush=True)
        traceback.print_exc()
        FAILED.append(name)


def skip(name, why):
    print("SKIP  %-24s %s" % (name, why), flush=True)


def post_click(down=True):
    """A real mouse press, put into the system the way a mouse would."""
    import Quartz
    where = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    kind = Quartz.kCGEventLeftMouseDown if down else Quartz.kCGEventLeftMouseUp
    event = Quartz.CGEventCreateMouseEvent(None, kind, where, Quartz.kCGMouseButtonLeft)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def let_go(doors):
    """Make sure the button is up before the next check, or nothing sees a press."""
    post_click(False)
    for _ in range(200):
        if not doors.mouse_pressed():
            return True
        time.sleep(0.01)
    return False


class FakeVoice:
    """A voice that is instant, so the checks do not wait for a sentence."""

    def warm(self):
        return self

    def names(self):
        return ["af_heart", "am_michael"]

    def say(self, text, voice, speed=1.0):
        import numpy as np
        return np.zeros(16000 * 3, dtype=np.float32), 16000


class FakePlayer:
    """Plays nothing, keeps saying it is playing for as long as told."""

    def __init__(self, seconds=6.0):
        self._until = 0.0
        self._seconds = seconds
        self.stopped = False

    def play(self, samples, rate, volume=0.8):
        self._until = time.time() + self._seconds
        self.stopped = False

    def playing(self):
        return time.time() < self._until and not self.stopped

    def stop(self):
        self.stopped = True


def main():
    print("MouseReader on this machine: %s / %s" % (platform.platform(), sys.version.split()[0]), flush=True)

    from mousereader import audio, clean, doors, ears, settings as settings_mod, spell, watcher, window

    test_settings = settings_mod.Settings()
    test_settings.values["greet"] = False
    test_settings.values["read_highlight"] = False

    def imports():
        names = [m.__name__ for m in (audio, clean, doors, ears, spell, watcher, window)]
        return ", ".join(n.split(".")[-1] for n in names)

    def mac_doors():
        if doors.highlight() != "":
            raise AssertionError("a Mac has no highlight door, this should be empty")
        return "highlight door empty, as expected"

    def clipboard():
        import pyperclip
        pyperclip.copy("mouse reader checks the clipboard")
        time.sleep(0.2)
        got = doors.copied()
        if "mouse reader checks the clipboard" not in got:
            raise AssertionError("read back %r" % got[:60])
        return "copy and read back"

    def mouse_state():
        if doors.mouse_pressed():
            raise AssertionError("said a button was down while nothing is pressed")
        return "nothing pressed, says nothing pressed"

    def click_seen():
        try:
            post_click(True)
        except Exception as e:
            raise SkipAlert("could not put a click into this machine: %s" % e)
        seen = False
        try:
            for _ in range(100):
                if doors.mouse_pressed():
                    seen = True
                    break
                time.sleep(0.01)
        finally:
            let_go(doors)
        if not seen:
            raise AssertionError("a real click went in and the app did not see it")
        return "a real click was seen"

    def click_stops():
        if not let_go(doors):
            raise SkipAlert("the mouse button would not come back up")
        player = FakePlayer()
        w = watcher.Watcher(test_settings, voice=FakeVoice(), player=player)
        try:
            w.start()
            w.speech_now("this is being read out loud right now")
            for _ in range(200):
                if w._talking:
                    break
                time.sleep(0.01)
            if not w._talking:
                raise AssertionError("never started talking")
            post_click(True)
            held = False
            for _ in range(100):
                if doors.mouse_pressed():
                    held = True
                    break
                time.sleep(0.01)
            if not held:
                raise AssertionError("the click never showed as pressed")
            stopped = False
            for _ in range(300):
                if player.stopped and not w._talking:
                    stopped = True
                    break
                time.sleep(0.02)
            if not stopped:
                raise AssertionError("a click did not stop the talking")
            return "a click stopped the talking"
        finally:
            let_go(doors)
            w.stop()

    def window_builds():
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv[:1])
        w = window.Window(test_settings, watcher.Watcher(test_settings, voice=FakeVoice(), player=FakePlayer()), FakeVoice())
        w.show()
        app.processEvents()
        from PySide6.QtWidgets import QTabWidget
        found = w.findChildren(QTabWidget)
        tabs = [found[0].tabText(i) for i in range(found[0].count())] if found else []
        w.close()
        return "window built, tabs: %s" % (", ".join(tabs) or "none found")

    def voice():
        from mousereader.voice import Voice
        v = Voice()
        if not v.names():
            raise AssertionError("the voice would not load")
        started = time.time()
        sound, rate = v.say("Mouse reader is working on this machine.", test_settings["voice"], 1.0)
        if len(sound) < rate // 2:
            raise AssertionError("made almost no sound")
        return "%.1fs of sound at %d Hz in %.1fs, %d voices" % (
            len(sound) / rate, rate, time.time() - started, len(v.names()))

    def sound_plays():
        from mousereader.voice import Voice
        from mousereader.audio import Player
        sound, rate = Voice().say("Playing.", test_settings["voice"], 1.0)
        p = Player()
        try:
            p.play(sound, rate, 0.5)
        except Exception as e:
            raise SkipAlert("this machine has no sound output: %s" % e)
        if not p.playing():
            raise AssertionError("the player never started")
        waited = 0.0
        while p.playing() and waited < 30:
            time.sleep(0.05)
            waited += 0.05
        if p.playing():
            raise AssertionError("the sound never finished")
        return "played and finished in %.1fs" % waited

    only_on_mac = {"mac doors", "a click is seen", "a click stops it"}
    for name, fn in (
        ("imports", imports),
        ("window builds", window_builds),
        ("clipboard", clipboard),
        ("mac doors", mac_doors),
        ("mouse state", mouse_state),
        ("a click is seen", click_seen),
        ("a click stops it", click_stops),
        ("voice makes sound", voice),
        ("sound plays", sound_plays),
    ):
        if name in only_on_mac and sys.platform != "darwin":
            skip(name, "only a Mac can answer this")
            continue
        try:
            check(name, fn)
        except SkipAlert as e:
            skip(name, str(e))

    print("", flush=True)
    if FAILED:
        print("FAILED: %s" % ", ".join(FAILED), flush=True)
        return 1
    print("All checks passed on %s." % platform.platform(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
