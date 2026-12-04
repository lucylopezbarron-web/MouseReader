"""The part that watches, waits, and speaks. No window here, so it can be tested alone."""

import sys
import threading
import time

from . import doors
from .audio import Player
from .clean import clean
from .paths import state_dir
from .voice import Voice

MIN_CHARS = 2
MAX_CHARS = 8000
POLL = 0.2
CLICK_POLL = 0.02
# Only stops the same words being said twice by accident, in the same instant.
# Saying it again on purpose must always work.
SAME_TEXT_SECONDS = 1.0


def log(line: str):
    try:
        with open(state_dir() / "log.txt", "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%H:%M:%S"), line))
    except Exception:
        pass


def squeeze(text: str) -> str:
    return " ".join((text or "").split())


SENTENCE_ENDS = ".!?\u2026\n\u3002\uff01\uff1f"
# A comma is a natural place to breathe, and cutting there keeps the first
# piece small enough to be ready in a blink.
BREATH_MARKS = ",;:\u2014\u2013"
PIECE_CHARS = 110


def pieces(text: str):
    """Cut words into sentences, so the first sound comes in a blink.

    The whole paragraph is never made in one go: the first sentence is made and
    played, and the next is made while the person is already listening.
    """
    out, buf = [], ""
    for ch in text:
        buf += ch
        if ch in SENTENCE_ENDS and len(buf.strip()) >= 2:
            out.append(buf.strip())
            buf = ""
        elif ch in BREATH_MARKS and len(buf.strip()) >= 40:
            out.append(buf.strip())
            buf = ""
        elif len(buf) >= PIECE_CHARS:
            cut = buf.rfind(" ")
            if cut > 0:
                out.append(buf[:cut].strip())
                buf = buf[cut + 1:]
    if buf.strip():
        out.append(buf.strip())
    return [p for p in out if p] or ([text] if text else [])


class Watcher:
    def __init__(self, settings, voice=None, player=None, on_state=None, on_text=None):
        self.settings = settings
        self.voice = voice or Voice()
        self.player = player or Player()
        self.on_state = on_state or (lambda state: None)
        self.on_text = on_text or (lambda text: None)

        self._stop = threading.Event()
        self._halt = threading.Event()
        self._queue = []
        self._thread = None
        self._clicks = None
        self._said = {}
        self._talking = False
        self._last_text = ""
        self._last_copy = ""

    # ----- what the window asks for -------------------------------------
    @property
    def talking(self) -> bool:
        """True while words are being said, so the window can leave it alone."""
        return self._talking

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._clicks = threading.Thread(target=self._watch_clicks, daemon=True)
        self._clicks.start()
        if sys.platform == "win32":
            hooked = doors.click_hook(self._click_stopped)
            log("click watch: %s" % ("system hook" if hooked else "polling only"))
        if sys.platform == "win32":
            threading.Thread(target=self._watch_selection, daemon=True).start()
        threading.Thread(target=self._warm, daemon=True).start()

    def stop(self):
        self._stop.set()
        self.hush("shutting down")

    def forget_copy(self, text: str):
        """Do not read back what the app itself just put on the clipboard."""
        self._last_copy = squeeze(text)

    def speech_now(self, text: str):
        """Speak this because the person asked, not because they highlighted."""
        text = squeeze(text)
        if text:
            threading.Thread(target=self._speak, args=(text, "asked"), daemon=True).start()

    def hush(self, why: str):
        self._halt.set()
        self._queue.clear()
        try:
            self.player.stop()
        except Exception:
            pass
        if self._talking:
            self._talking = False
            log("stopped (%s)" % why)
            self.on_state("idle")

    # ----- the loop ------------------------------------------------------
    def _warm(self):
        try:
            self.voice.warm()
            log("voice loaded")
        except Exception as e:
            log("voice failed: %s" % e)
            self.on_state("error: %s" % e)

    def _run(self):
        seen = squeeze(doors.highlight()) if self.settings["read_highlight"] else ""
        # Words already highlighted when the app opens are read like any other:
        # otherwise the first thing a person tries never happens.
        spoken = None
        changed = time.time()
        self._last_copy = squeeze(doors.copied()) if self.settings["read_copy"] else ""

        while not self._stop.wait(POLL):
            time.sleep(0)  # let other threads breathe
            if not self.settings["on"]:
                seen = squeeze(doors.highlight()) if self.settings["read_highlight"] else ""
                self._last_copy = squeeze(doors.copied()) if self.settings["read_copy"] else ""
                spoken = seen or None
                self._queue.clear()
                continue

            now = time.time()
            key = squeeze(doors.highlight()) if self.settings["read_highlight"] else ""
            copy = squeeze(doors.copied()) if self.settings["read_copy"] else ""

            if key != seen:
                seen = key
                changed = now
                if key and self._talking and self.settings["queue"]:
                    # Multiple: do not cut the voice off, let the new words wait
                    # their turn. This is the whole of the feature.
                    spoken = key
                    if len(key) >= MIN_CHARS and len(self._queue) < 20:
                        self._queue.append(key)
                elif self._talking:
                    self.hush("new words")
                if not key:
                    # The words are gone from the screen, so they are gone from
                    # here too: nothing is kept to be read again later.
                    spoken = None
                    self._said.clear()
                    self.on_text("")
            elif (key and key != spoken and len(key) >= MIN_CHARS and not self._talking
                    and now - changed >= float(self.settings["wait"])):
                spoken = key
                if not self._recently_said(key, now):
                    self._start_speaking(key, "highlight")

            if copy != self._last_copy:
                self._last_copy = copy
                if (copy and len(copy) >= MIN_CHARS and copy != seen
                        and doors.speakable(copy) and not self._recently_said(copy, now)):
                    if self._talking and self.settings["queue"]:
                        if len(self._queue) < 20:
                            self._queue.append(copy)
                    else:
                        self._start_speaking(copy, "copy")

            if self.settings["queue"] and self._queue and not self._talking:
                self._start_speaking(self._queue.pop(0), "queued")

    def _recently_said(self, key, now):
        when = self._said.get(key)
        return when is not None and now - when < SAME_TEXT_SECONDS

    def _start_speaking(self, text, why):
        # Stars, links, code and faces are for the eyes. Only words are spoken.
        text = clean(text,
                     links=self.settings["skip_links"],
                     code=self.settings["skip_code"],
                     emoji=self.settings["skip_emoji"])
        if not text:
            log("nothing left to read (%s)" % why)
            return
        self._said[text] = time.time()
        if len(self._said) > 40:
            for old in sorted(self._said, key=self._said.get)[:20]:
                self._said.pop(old, None)
        if self._talking:
            self.hush("new words")
        threading.Thread(target=self._speak, args=(text[:MAX_CHARS], why), daemon=True).start()

    def _speak(self, text, why):
        self._halt.clear()
        self._talking = True
        self.on_text(text)
        self.on_state("thinking")
        try:
            parts = pieces(text)
            voice, speed = self.settings["voice"], self.settings["speed"]
            started = time.time()
            audio, rate = self.voice.say(parts[0], voice, speed)
            if self._halt.is_set():
                self._talking = False
                return
            made = time.time() - started
            self.player.play(audio, rate, self.settings["volume"])
            self.on_state("speaking")
            log("reading (%s) %d words, first sentence ready in %.1fs, %d parts"
                % (why, len(text.split()), made, len(parts)))
            for part in parts[1:]:
                if self._halt.is_set() or self._stop.is_set():
                    break
                nxt, nrate = self.voice.say(part, voice, speed)  # made while the last plays
                while self.player.playing() and not self._halt.is_set() and not self._stop.is_set():
                    time.sleep(0.05)
                if self._halt.is_set() or self._stop.is_set():
                    break
                self.player.play(nxt, nrate, self.settings["volume"])
                if self._halt.is_set() or self._stop.is_set():
                    # The stop came in the instant the next piece was starting.
                    self.player.stop()
                    break
            while self.player.playing() and not self._halt.is_set() and not self._stop.is_set():
                time.sleep(0.05)
        except Exception as e:
            log("could not speak: %s" % e)
            self.on_state("error: %s" % e)
            self._talking = False
            return
        self._talking = False
        if not self._halt.is_set():
            self.on_state("idle")

    def _click_stopped(self):
        """A press anywhere while words are being said stops them.

        This is asked both by the fast watch and by the system's own watch on
        Windows, so the second to ask finds nothing left to do and says nothing.
        """
        # A click is a person saying "stop", so it stops, even while other
        # words are lined up waiting. The line-up is dropped with it.
        if self._talking and self.settings["click_stops"]:
            log("click seen")
            self.hush("mouse click")

    def _watch_clicks(self):
        """A click anywhere stops the talking. Watching only; never grabbing."""
        was_down = doors.mouse_pressed()
        said = False
        down_streak = 1 if was_down else 0
        while not self._stop.wait(CLICK_POLL):
            try:
                down = doors.mouse_pressed()
                # A click while words are being said stops them, even if the
                # sound for the next piece is still being made. A click that
                # only queues the next thing never stops anything.
                if down:
                    down_streak += 1
                else:
                    down_streak = 0
                if down_streak == 2 and not was_down:
                    self._click_stopped()
                was_down = down_streak >= 2
            except Exception as e:
                # Asking about the mouse can fail for a moment. The watch has to
                # outlive that, or clicking stops working for the rest of the run.
                if not said:
                    said = True
                    log("click watch stumbled: %s" % e)
                time.sleep(0.05)

    def _watch_selection(self):
        """On Windows: a drag across words is a highlight, so read it.

        The program that owns the words is asked for them the way a person
        would ask: Ctrl+C. Nothing is taken from it by force, and a terminal is
        left alone, where that key means "stop".
        """
        was_down = doors.mouse_pressed()
        start = doors.cursor_pos()
        since = time.time()
        on_ours = True
        while not self._stop.wait(CLICK_POLL):
            down = doors.mouse_pressed()
            if down and not was_down:
                start = doors.cursor_pos()
                since = time.time()
                # A press that starts on our own window is moving the window,
                # not choosing words. Nothing there should be copied.
                on_ours = doors.ours_at(start)
            elif was_down and not down:
                here = doors.cursor_pos()
                moved = abs(here[0] - start[0]) + abs(here[1] - start[1])
                held = time.time() - since
                # A small, quick press is a click, not a highlight. Only a real
                # drag asks the program for its words.
                if (not on_ours and self.settings["read_highlight"]
                        and (moved > 40 or held > 0.5)):
                    before = squeeze(doors.copied())
                    time.sleep(0.05)
                    if doors.send_copy():
                        time.sleep(0.12)
                        text = squeeze(doors.copied())
                        self._last_copy = text
                        # The same copy as before means nothing was highlighted:
                        # a window was being moved, or a click slipped. That is
                        # only read when nothing is being said, so it can never
                        # talk over a stop.
                        if (text and len(text) >= MIN_CHARS
                                and (text != before or not self._talking)
                                and doors.speakable(text)
                                and not self._recently_said(text, time.time())):
                            self._start_speaking(text, "highlight")
            was_down = down
