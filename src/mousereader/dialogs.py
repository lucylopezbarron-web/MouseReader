"""The one thing that can stop the app: its voice file is not there."""

from .paths import model_path, voices_path


def voice_present() -> bool:
    return model_path().exists() and voices_path().exists()


def ask_for_missing_voice(parent=None) -> bool:
    if voice_present():
        return True
    from PySide6.QtWidgets import QMessageBox

    box = QMessageBox(parent)
    box.setWindowTitle("MouseReader")
    box.setIcon(QMessageBox.Warning)
    box.setText("The voice is missing.")
    box.setInformativeText(
        "MouseReader keeps its voice in this folder:\n\n%s\n\n"
        "Download it once and put it there, then open MouseReader again.\n"
        "The app cannot speak without it." % model_path().parent
    )
    box.exec()
    return False
