"""The window: small, plain, and everything in one place."""

import sys
import threading
import time

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction, QColor, QIcon, QKeySequence, QPainter, QPixmap, QSyntaxHighlighter,
    QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout,
    QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow, QMenu, QPlainTextEdit,
    QPushButton, QSlider, QSystemTrayIcon, QTabWidget, QVBoxLayout, QWidget,
)

from . import ears
from .paths import assets_dir
from .spell import WORD, Speller
from .voice import Voice, nice_name
from .watcher import Watcher, log


def _icon() -> QIcon:
    # icon.png is the head alone, cropped square, so it still reads in a
    # taskbar. logo.png is the whole mouse and is only used inside the window.
    for name in ("icon.png", "logo.png"):
        picture = assets_dir() / name
        if not picture.exists():
            continue
        icon = QIcon(str(picture))
        if not icon.isNull():
            return icon
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#2f6fed"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(10, 10, 44, 44)
    p.setBrush(QColor("white"))
    p.drawEllipse(26, 24, 12, 20)
    p.end()
    return QIcon(pix)


class SpellHighlighter(QSyntaxHighlighter):
    """A red line under words the dictionary does not know."""

    def __init__(self, document, speller: Speller):
        super().__init__(document)
        self.speller = speller
        self.mark = QTextCharFormat()
        self.mark.setUnderlineStyle(QTextCharFormat.SpellCheckUnderline)
        self.mark.setUnderlineColor(QColor("#d9534f"))

    def highlightBlock(self, text):
        for found in WORD.finditer(text):
            word = found.group(0)
            if len(word) < 2 or word.isupper() or self.speller.known(word):
                continue
            self.setFormat(found.start(), len(word), self.mark)


class TalkBox(QPlainTextEdit):
    """The box you talk into: red lines, and right-click to fix one."""

    def __init__(self, speller: Speller):
        super().__init__()
        self.speller = speller
        self.marks = SpellHighlighter(self.document(), speller)
        self._word_cursor = None
        self.on_copy = None
        self.setPlaceholderText("What I hear appears here. You can fix it before copying.")

    def keyPressEvent(self, event):
        if self.on_copy is not None and (
            event.matches(QKeySequence.Copy) or event.matches(QKeySequence.Cut)
        ):
            self.on_copy(self.textCursor().selectedText())
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        cursor = self.cursorForPosition(event.pos())
        cursor.select(QTextCursor.WordUnderCursor)
        word = cursor.selectedText().strip()
        menu = QMenu(self)
        if word and not self.speller.known(word):
            self._word_cursor = cursor
            guesses = self.speller.suggestions(word)
            if guesses:
                for guess in guesses:
                    action = menu.addAction(guess)
                    action.triggered.connect(lambda _=False, g=guess: self._use(g))
                menu.addSeparator()
        standard = self.createStandardContextMenu()
        menu.addActions(standard.actions())
        menu.exec(event.globalPos())

    def _use(self, word):
        if self._word_cursor is not None:
            self._word_cursor.insertText(word)


class Window(QMainWindow):
    state_changed = Signal(str)
    text_changed = Signal(str)
    heard_text = Signal(str)
    talk_state = Signal(str)
    live_text = Signal(str)

    def __init__(self, settings, watcher: Watcher, voice: Voice):
        super().__init__()
        self.settings = settings
        self.watcher = watcher
        self.voice = voice
        self.setWindowTitle("MouseReader")
        self.setWindowIcon(_icon())
        self.setMinimumWidth(380)

        self.state_changed.connect(self._show_state)
        self.text_changed.connect(self._show_text)
        self.heard_text.connect(self._show_heard)
        self.talk_state.connect(self._show_talk_state)
        self.live_text.connect(self._show_live)

        self.speller = Speller()
        self._last_touch = time.time()
        self._last_pointer = None
        self._faded = False
        if settings["on_top"]:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        self.ears = ears.Ears()
        self._live_busy = False
        self._live_words = ""
        self._heard_until = 0
        self._listen_timer = QTimer(self)
        self._listen_timer.timeout.connect(self.ears.pour)
        self._live_timer = QTimer(self)
        self._live_timer.timeout.connect(self._live_tick)

        read_page = QWidget()
        layout = QVBoxLayout(read_page)

        logo = assets_dir() / "logo.png"
        if logo.exists():
            picture = QLabel()
            picture.setAlignment(Qt.AlignCenter)
            picture.setPixmap(QPixmap(str(logo)).scaledToWidth(140, Qt.SmoothTransformation))
            layout.addWidget(picture)

        row = QHBoxLayout()
        self.test = QPushButton("Voice Test")
        self.test.clicked.connect(self._on_test)
        row.addWidget(self.test)
        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(lambda: self.watcher.hush("stop button"))
        row.addWidget(self.stop_button)
        layout.addLayout(row)

        self.power = QCheckBox("Reading out loud")
        self.power.setChecked(bool(settings["on"]))
        self.power.toggled.connect(self._on_power)
        layout.addWidget(self.power)

        form = QFormLayout()

        self.voice_box = QComboBox()
        self._fill_voices()
        self.voice_box.currentIndexChanged.connect(self._on_voice)
        form.addRow("Voice", self.voice_box)

        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.5, 2.0)
        self.speed.setSingleStep(0.05)
        self.speed.setValue(float(settings["speed"]))
        self.speed.valueChanged.connect(self._on_speed)
        form.addRow("Speed", self.speed)

        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(int(float(settings["volume"]) * 100))
        self.volume.valueChanged.connect(self._on_volume)
        form.addRow("Volume", self.volume)

        self.wait = QDoubleSpinBox()
        self.wait.setRange(0.5, 10.0)
        self.wait.setSingleStep(0.5)
        self.wait.setSuffix(" s")
        self.wait.setValue(float(settings["wait"]))
        self.wait.valueChanged.connect(self._on_wait)
        form.addRow("Waits before speaking", self.wait)

        layout.addLayout(form)

        self.door_highlight = QCheckBox("What I highlight")
        self.door_highlight.setChecked(bool(settings["read_highlight"]))
        if sys.platform == "win32":
            self.door_highlight.setText("What I highlight (I press copy for you)")
        elif sys.platform != "linux":
            self.door_highlight.setEnabled(False)
            self.door_highlight.setText("What I highlight (not on this system)")
        self.door_highlight.toggled.connect(self._on_highlight)
        layout.addWidget(self.door_highlight)

        self.door_copy = QCheckBox("What I copy")
        self.door_copy.setChecked(bool(settings["read_copy"]))
        self.door_copy.setToolTip("Untick this and copying stays silent. Highlighting keeps working.")
        self.door_copy.toggled.connect(self._on_copy)
        layout.addWidget(self.door_copy)

        copy_hint = QLabel("Untick this if you do not want what you copy read out loud.")
        copy_hint.setWordWrap(True)
        copy_hint.setStyleSheet("color: #777; font-size: 11px; margin-left: 20px;")
        layout.addWidget(copy_hint)

        self.click_stops = QCheckBox("A mouse click stops it")
        self.click_stops.setChecked(bool(settings["click_stops"]))
        self.click_stops.toggled.connect(self._on_click_stops)
        layout.addWidget(self.click_stops)

        self.multiple = QCheckBox("Multiple (they wait their turn)")
        self.multiple.setChecked(bool(settings["queue"]))
        self.multiple.setToolTip(
            "Highlight another thing while it is already reading, and that one is read next "
            "instead of cutting the voice off."
        )
        self.multiple.toggled.connect(self._on_multiple)
        layout.addWidget(self.multiple)

        leave_out = QLabel("Leave out of the reading:")
        leave_out.setStyleSheet("color: #777; font-size: 11px;")
        layout.addWidget(leave_out)

        box_row = QHBoxLayout()
        self.links_box = QCheckBox("Links")
        self.code_box = QCheckBox("Code")
        self.emoji_box = QCheckBox("Emojis")
        for box, key, tip in (
            (self.links_box, "skip_links", "Do not read web addresses out loud."),
            (self.code_box, "skip_code", "Do not read code blocks and backticks."),
            (self.emoji_box, "skip_emoji", "Do not read emojis and the stars around words."),
        ):
            box.setChecked(bool(settings[key]))
            box.setToolTip(tip)
            box.toggled.connect(lambda on, k=key: self._on_left_out(k, on))
            box_row.addWidget(box)
        layout.addLayout(box_row)

        self.greet = QCheckBox("Say hello when it starts")
        self.greet.setChecked(bool(settings["greet"]))
        self.greet.toggled.connect(self._on_greet)
        layout.addWidget(self.greet)

        self.state = QLabel("idle")
        self.state.setWordWrap(True)
        layout.addWidget(self.state)

        why = QLabel(
            "The first sentence starts right away. The next ones are made while "
            "you listen, so nothing waits. The voice runs on this computer."
        )
        why.setWordWrap(True)
        why.setStyleSheet("color: #777; font-size: 11px;")
        layout.addWidget(why)

        self.last = QLabel("")
        self.last.setWordWrap(True)
        self.last.setStyleSheet("color: #666;")
        layout.addWidget(self.last)

        stay = QCheckBox("Stay on top of other windows")
        stay.setChecked(bool(settings["on_top"]))
        stay.toggled.connect(self._on_top)
        layout.addWidget(stay)

        self.shrink_box = QCheckBox("Shrink to the taskbar after a minute")
        self.shrink_box.setChecked(bool(settings["auto_min"]))
        self.shrink_box.toggled.connect(self._on_shrink)
        layout.addWidget(self.shrink_box)

        self.fade_box = QCheckBox("Fade a little when I stop using it")
        self.fade_box.setChecked(bool(settings["fade"]))
        self.fade_box.setToolTip("Dims the window a little after a few quiet seconds. Any move brings it back.")
        self.fade_box.toggled.connect(self._on_fade)
        layout.addWidget(self.fade_box)

        tabs = QTabWidget()
        tabs.addTab(read_page, "Read")
        tabs.addTab(self._build_talk(), "Talk")
        self.setCentralWidget(tabs)

        # Fading the whole window needs the desktop to blend windows, and some
        # Linux desktops do not. Fading the contents always shows.
        self._fade_effect = QGraphicsOpacityEffect(self)
        self._fade_effect.setOpacity(1.0)
        tabs.setGraphicsEffect(self._fade_effect)
        self._make_tray()

        self._idle_timer = QTimer(self)
        self._idle_timer.timeout.connect(self._check_idle)
        self._idle_timer.start(1000)
        QApplication.instance().installEventFilter(self)

    # ----- staying on top, fading, shrinking -----------------------------
    def _on_top(self, on):
        self.settings["on_top"] = bool(on)
        shown = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(on))
        if shown:
            self.show()

    def _on_fade(self, on):
        self.settings["fade"] = bool(on)
        if not on:
            self._wake()

    def _on_shrink(self, on):
        self.settings["auto_min"] = bool(on)

    def _wake(self):
        self._last_touch = time.time()
        if self._faded:
            self._faded = False
            self.setWindowOpacity(1.0)
            self._fade_effect.setOpacity(1.0)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.MouseMove:
            # Only real movement counts. A window that redraws under a still
            # mouse sends these, and the window would never fade.
            try:
                where = event.globalPosition().toPoint()
            except Exception:
                where = None
            if where is not None and where == self._last_pointer:
                return False
            self._last_pointer = where
            self._wake()
        elif kind in (QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Wheel,
                      QEvent.FocusIn, QEvent.Enter):
            self._wake()
            if kind == QEvent.MouseButtonPress:
                # A click on the app itself always stops the voice. This does not
                # depend on the system telling us about the mouse.
                self.watcher.hush("clicked the window")
        return False

    def _check_idle(self):
        if not self.isVisible() or self.isMinimized():
            return
        idle = time.time() - self._last_touch
        # Never shrink away while it is reading: the words on screen are the
        # one place a person can see what is being said.
        if self.settings["auto_min"] and idle >= 60 and not self.watcher.talking:
            self._wake()
            self.showMinimized()
            log("window shrunk to the taskbar")
            return
        if self.settings["fade"]:
            if idle >= 5 and not self._faded:
                self._faded = True
                self.setWindowOpacity(0.7)
                self._fade_effect.setOpacity(0.75)
                log("window faded")
            elif idle < 5 and self._faded:
                self._wake()

    # ----- the Talk tab --------------------------------------------------
    def _build_talk(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        talk_logo = assets_dir() / "talk_logo.png"
        if talk_logo.exists():
            picture = QLabel()
            picture.setAlignment(Qt.AlignCenter)
            picture.setPixmap(QPixmap(str(talk_logo)).scaledToWidth(140, Qt.SmoothTransformation))
            layout.addWidget(picture)

        hint = QLabel("Press Talk, say your piece, press Stop. Then Copy and paste it anywhere.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #777; font-size: 11px;")
        layout.addWidget(hint)

        self.talk = QPushButton("Talk")
        self.talk.setCheckable(True)
        self.talk.setMinimumHeight(46)
        self.talk.setStyleSheet("font-size: 15px;")
        self.talk.toggled.connect(self._on_talk)
        layout.addWidget(self.talk)

        self.heard = TalkBox(self.speller)
        self.heard.on_copy = self.watcher.forget_copy
        self.heard.setMinimumHeight(90)
        layout.addWidget(self.heard)

        buttons = QHBoxLayout()
        self.copy_button = QPushButton("Copy")
        self.copy_button.setMinimumHeight(46)
        self.copy_button.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.copy_button.clicked.connect(self._on_copy_talk)
        buttons.addWidget(self.copy_button, 1)

        self.clear_button = QPushButton("Clear")
        self.clear_button.setMinimumHeight(46)
        self.clear_button.clicked.connect(self._on_clear_talk)
        buttons.addWidget(self.clear_button)
        layout.addLayout(buttons)

        self.talk_status = QLabel("")
        self.talk_status.setWordWrap(True)
        self.talk_status.setStyleSheet("color: #777; font-size: 11px;")
        layout.addWidget(self.talk_status)
        layout.addStretch(1)
        return page

    def _on_talk(self, on):
        if on:
            try:
                self.ears.start()
            except Exception as e:
                self.talk.setChecked(False)
                self.talk_status.setText("The microphone would not open: %s" % e)
                return
            self.heard.clear()
            self._live_words = ""
            self._heard_until = 0
            self.talk.setText("Stop")
            self.talk_status.setText("Listening. Words appear as I hear them.")
            self._listen_timer.start(60)
            self._live_timer.start(1200)
            return

        self._listen_timer.stop()
        self._live_timer.stop()
        self.talk.setText("Talk")
        self.talk_status.setText("Hearing you out...")
        samples = self.ears.stop()
        threading.Thread(target=self._listen, args=(samples,), daemon=True).start()

    def _listen(self, samples):
        try:
            if not ears.loaded():
                self.talk_state.emit(
                    "First time: fetching the listening model, about 75 MB. "
                    "It stays on this computer."
                )
            text = ears.transcribe(samples)
        except Exception as e:
            self.talk_state.emit("I could not make words of that: %s" % e)
            return
        self.heard_text.emit(text)

    def _live_tick(self):
        """Peek at what has been said so far, so words appear while talking.

        Only the sound that has arrived since the last peek is handed over.
        The whole recording every time made a long speech crawl.
        """
        if self._live_busy:
            return
        samples = self.ears.snapshot()
        piece, self._heard_until = ears.fresh(samples, self._heard_until)
        if piece is None or len(piece) < 16000 * 0.6:
            return
        self._live_busy = True
        threading.Thread(target=self._live_listen, args=(piece,), daemon=True).start()

    def _live_listen(self, samples):
        try:
            text = ears.transcribe(samples)
        except Exception:
            text = ""
        self._live_busy = False
        if text:
            self.live_text.emit(text)

    def _apply_language(self):
        self.speller.use_language(ears.last_language())
        self.heard.marks.rehighlight()

    def _show_live(self, text):
        if self.talk.isChecked():
            self._apply_language()
            self._live_words = (self._live_words + " " + text).strip()
            self.heard.setPlainText(self._live_words)
            self.heard.moveCursor(QTextCursor.End)

    def _show_heard(self, text):
        self._live_words = text
        if text:
            self._apply_language()
            self.heard.setPlainText(text)
            self.talk_status.setText("Done. Press Copy.")
        elif not self.heard.toPlainText().strip():
            self.talk_status.setText("I heard nothing. Press Talk and try again.")
        else:
            self.talk_status.setText("Done. Press Copy.")

    def _show_talk_state(self, line):
        self.talk_status.setText(line)

    def _on_clear_talk(self):
        self.heard.clear()
        self._live_words = ""
        self.talk_status.setText("")

    def _on_copy_talk(self):
        text = self.heard.toPlainText().strip()
        if not text:
            self.talk_status.setText("Nothing to copy yet.")
            return
        # Otherwise the app hears its own copy and starts talking back.
        self.watcher.forget_copy(text)
        QApplication.clipboard().setText(text)
        self.talk_status.setText("Copied. Paste it wherever you want it.")

    # ----- voice list ----------------------------------------------------
    def _fill_voices(self):
        names = self.voice.names()
        if not names:
            names = ["af_bella"]
        for name in names:
            self.voice_box.addItem(nice_name(name), name)
        wanted = self.settings["voice"]
        index = self.voice_box.findData(wanted)
        self.voice_box.setCurrentIndex(max(0, index))

    # ----- settings ------------------------------------------------------
    def _on_power(self, on):
        self.settings["on"] = bool(on)
        self._last_touch = time.time()
        if not on:
            self.last.clear()
            self.watcher.hush("turned off")
        self._show_state("idle" if on else "off")

    def _on_voice(self, _):
        self.settings["voice"] = self.voice_box.currentData()

    def _on_speed(self, value):
        self.settings["speed"] = float(value)

    def _on_volume(self, value):
        self.settings["volume"] = float(value) / 100.0

    def _on_wait(self, value):
        self.settings["wait"] = float(value)

    def _on_highlight(self, on):
        self.settings["read_highlight"] = bool(on)

    def _on_copy(self, on):
        self.settings["read_copy"] = bool(on)

    def _on_click_stops(self, on):
        self.settings["click_stops"] = bool(on)

    def _on_greet(self, on):
        self.settings["greet"] = bool(on)

    def _on_multiple(self, on):
        self.settings["queue"] = bool(on)

    def _on_left_out(self, key, on):
        self.settings[key] = bool(on)

    def _on_test(self):
        self.watcher.speech_now(
            "MouseReader. This is how I sound when you ask me to read something."
        )

    # ----- reporting -----------------------------------------------------
    def _show_state(self, state):
        self.state.setText(state)
        self.test.setEnabled(state != "speaking")

    def _show_text(self, text):
        self.last.setText(text[:200] + ("..." if len(text) > 200 else ""))

    def report_state(self, state):
        self.state_changed.emit(state)

    def report_text(self, text):
        self.text_changed.emit(text)

    # ----- tray and closing ----------------------------------------------
    def _make_tray(self):
        self.tray = QSystemTrayIcon(_icon(), self)
        self.tray.setToolTip("MouseReader")
        menu = QMenu()
        show = QAction("Show", self)
        show.triggered.connect(self._show_window)
        menu.addAction(show)
        stop = QAction("Stop reading", self)
        stop.triggered.connect(lambda: self.watcher.hush("tray"))
        menu.addAction(stop)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(QApplication.quit)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self._show_window() if reason == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def _show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        """Closing the window hides it; the app keeps reading in the tray.

        On a desktop with no tray there would be no way back to it, so there
        closing the window closes the app, which is what it looks like.
        """
        if QSystemTrayIcon.isSystemTrayAvailable() and self.tray.isVisible():
            event.ignore()
            self.hide()
        else:
            event.accept()
            QApplication.quit()
