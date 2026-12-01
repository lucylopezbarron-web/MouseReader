"""Turning what is on the screen into words a voice should say.

Screens are full of things meant for eyes, not ears: stars around a word, a web
address nobody wants read out, a block of code, a smiling face. This drops them
before the voice ever sees them. Each kind can be kept, if someone wants it.
"""

import re

# [words](where) and ![words](where) keep the words, lose the address.
_LINK = re.compile(r"!?\[([^\]\n]*)\]\([^)\s]*\)")
_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.I)
_TAG = re.compile(r"</?[a-zA-Z][^<>]{0,120}>")
_FENCE = re.compile(r"```.*?```", re.S)
_FENCE_OPEN = re.compile(r"^[ \t]*```.*$", re.M)
_CODE = re.compile(r"`([^`\n]*)`")
_EMOJI = re.compile(
    "["
    "\U0001F000-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "\u2190-\u21FF"
    "\u2B00-\u2BFF"
    "\uFE00-\uFE0F"
    "\u200D\u20E3"
    "\u2122\u2139\u3030\u303D\u3297\u3299"
    "]+"
)
_HEADING = re.compile(r"^[ \t]*#{1,6}[ \t]*", re.M)
_QUOTE = re.compile(r"^[ \t]*>[ \t]*", re.M)
_BULLET = re.compile(r"^[ \t]*[-*+\u2022][ \t]+", re.M)


def clean(text: str, links: bool = True, code: bool = True, emoji: bool = True) -> str:
    """Words only. Same words, minus what would be read out loud as rubbish."""
    if code:
        text = _FENCE.sub(" ", text)
        text = _FENCE_OPEN.sub(" ", text)
        text = _CODE.sub(r"\1", text)
    if links:
        text = _LINK.sub(r"\1", text)
        text = _URL.sub(" ", text)
    text = _TAG.sub(" ", text)
    if emoji:
        text = _EMOJI.sub(" ", text)
    text = text.replace("**", "").replace("__", "").replace("~~", "")
    text = text.replace("*", "")
    text = text.replace("|", " ")
    text = _HEADING.sub("", text)
    text = _QUOTE.sub("", text)
    text = _BULLET.sub("", text)
    return " ".join(text.split())
