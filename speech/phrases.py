"""Turns the model's words into readable phrases."""
from __future__ import annotations

import re

# The model writes the reformed Uzbek alphabet; courts still use this one.
# Plain apostrophes, because the document analysis looks for "so'm", "da'vo".
_LETTERS = {"ş": "sh", "ç": "ch", "ö": "o'", "ğ": "g'", "ʼ": "'"}
_PATTERN = re.compile("[şçöğʼ]", re.IGNORECASE)

SENTENCE_PAUSE = 0.7
ANY_PAUSE = 2.0
LONG = 45  # words


def spelling(text: str) -> str:
    """``Şartnoma`` -> ``Shartnoma``, ``AQŞ`` -> ``AQSH``."""

    def swap(match: re.Match[str]) -> str:
        letter = match.group()
        new = _LETTERS[letter.lower()]
        if letter == letter.lower():
            return new
        around = text[max(match.start() - 1, 0):match.start()] + text[match.end():match.end() + 1]
        return new.upper() if around.isupper() else new.capitalize()

    return _PATTERN.sub(swap, text)


def phrases(words: list[dict]) -> list[dict]:
    """Starts a new phrase when the speaker changes, after a pause, or when the text got long."""
    result: list[dict] = []
    for word in words:
        entry = {"text": word["text"], "start": word["start"], "end": word["end"]}
        speaker = word.get("speaker", 1)
        last = result[-1] if result else None
        if last:
            pause = entry["start"] - last["end"]
            ended = last["words"][-1]["text"].endswith((".", "?", "!", "…"))
            same = last["speaker"] == speaker
            if same and pause < ANY_PAUSE and not (ended and (pause >= SENTENCE_PAUSE or len(last["words"]) >= LONG)):
                last["words"].append(entry)
                last["end"] = entry["end"]
                continue
        result.append({"start": entry["start"], "end": entry["end"], "speaker": speaker, "words": [entry]})
    for phrase in result:
        phrase["speaker"] = f"Speaker {phrase['speaker']}"
        phrase["text"] = " ".join(word["text"] for word in phrase["words"])
    return result
