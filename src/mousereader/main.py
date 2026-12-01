"""MouseReader: highlight or copy words, and they are read out loud."""

import argparse
import sys

from .paths import model_path, voices_path
from .settings import Settings
from .voice import Voice

# One name the copies of the app use to find each other. Two copies fighting
# over the same highlight is worse than one.
ONE_AT_A_TIME = "MouseReader-reading-seat"


def _already_open() -> bool:
    """True if another copy is running; asks it to come to the front."""
    from PySide6.QtNetwork import QLocalSocket

    sock = QLocalSocket()
    sock.connectToServer(ONE_AT_A_TIME)
    if not sock.waitForConnected(400):
        return False
    if sock.state() != QLocalSocket.ConnectedState:
        return False
    sock.write(b"show\n")
    sock.flush()
    sock.disconnectFromServer()
    return True


def speak_once(text: str, settings) -> int:
    from .audio import Player

    voice = Voice()
    print("voice files: %s" % voice.model)
    if not model_path().exists() or not voices_path().exists():
        print("the voice files are missing from %s" % model_path().parent)
        return 2
    if not voice.names():
        print("the voice would not load")
        return 3
    audio, rate = voice.say(text, settings["voice"], settings["speed"])
    print("made %.1fs of sound at %d Hz" % (len(audio) / rate, rate))
    player = Player()
    player.play(audio, rate, settings["volume"])
    import time

    while player.playing():
        time.sleep(0.05)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="mousereader")
    parser.add_argument("--say", help="speak this once and exit")
    parser.add_argument("--voices", action="store_true", help="list the voices and exit")
    parser.add_argument("--headless", action="store_true", help="watch and speak, no window")
    args = parser.parse_args(argv)

    settings = Settings()

    if args.voices:
        voice = Voice()
        for name in voice.names():
            print(name)
        return 0

    if args.say:
        return speak_once(args.say, settings)

    if args.headless:
        import time

        from .watcher import Watcher

        watcher = Watcher(settings, on_state=lambda s: print("state:", s, flush=True))
        watcher.start()
        print("watching, no window. Ctrl+C to stop.", flush=True)
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            watcher.stop()
            return 0

    from PySide6.QtWidgets import QApplication

    from .dialogs import ask_for_missing_voice
    from .watcher import Watcher
    from .window import Window

    app = QApplication(sys.argv[:1])
    app.setApplicationName("MouseReader")
    app.setQuitOnLastWindowClosed(False)

    if _already_open():
        return 0

    # Run from source, the voice is fetched once instead of travelling with the
    # source code. The installers carry it inside, so this never runs there.
    if not getattr(sys, "frozen", False):
        from .fetch_voice import ensure, voice_present

        if not voice_present():
            ensure()

    if not ask_for_missing_voice(None):
        return 4

    voice = Voice()
    holder = {}

    def state(state):
        if "window" in holder:
            holder["window"].report_state(state)

    def text(words):
        if "window" in holder:
            holder["window"].report_text(words)

    watcher = Watcher(settings, voice=voice, on_state=state, on_text=text)
    window = Window(settings, watcher, voice)
    holder["window"] = window

    from PySide6.QtNetwork import QLocalServer

    QLocalServer.removeServer(ONE_AT_A_TIME)
    seat = QLocalServer()
    seat.listen(ONE_AT_A_TIME)

    def come_to_the_front():
        while seat.hasPendingConnections():
            conn = seat.nextPendingConnection()
            conn.disconnected.connect(conn.deleteLater)
            conn.disconnectFromServer()
        window._show_window()

    seat.newConnection.connect(come_to_the_front)

    watcher.start()
    window.show()

    from PySide6.QtCore import QTimer

    def hello():
        if settings["greet"]:
            watcher.speech_now("Hi, I'm MouseReader.")

    QTimer.singleShot(0, hello)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
