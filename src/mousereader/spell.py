"""A red line under a word, and a few right answers to click.

The word list travels inside the app, so this works with no internet and no
other program installed.
"""

import re

from spellchecker import SpellChecker

WORD = re.compile(r"[^\W\d_][^\W\d_'’-]{0,}")

# The word lists that travel inside the app.
LANGUAGES = {"ar", "de", "en", "es", "eu", "fa", "fr", "it", "lv", "nl", "pt", "ru"}


class Speller:
    def __init__(self, language="en"):
        self._language = None
        self._check = None
        self._known = {}
        self.use_language(language)

    def language(self) -> str:
        return self._language

    def use_language(self, code: str):
        """Follow the language of the words. No list for it means no red lines."""
        short = (code or "en").replace("_", "-").split("-")[0].lower()
        if short == self._language:
            return
        self._known.clear()
        self._language = short
        self._check = SpellChecker(language=short) if short in LANGUAGES else None

    def known(self, word: str) -> bool:
        if self._check is None:
            return True
        key = word.lower().strip("'’- ")
        if not key:
            return True
        hit = self._known.get(key)
        if hit is None:
            hit = key in self._check
            if len(self._known) > 8000:
                self._known.clear()
            self._known[key] = hit
        return hit

    def suggestions(self, word: str, limit: int = 5):
        if self._check is None:
            return []
        key = word.lower()
        found = set(self._check.candidates(key) or [])
        if not found:
            return []
        near = self._check.edit_distance_1(key) or set()

        def rank(w):
            # One letter away beats two, then the word people see most often.
            return (0 if w in near else 1, -self._check.word_frequency[w])

        return sorted(found, key=rank)[:limit]
