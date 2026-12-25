"""Signs: how the tables in issues.py and disputes.py recognise a sentence.

A sign is a few beginnings of words. "qarz qaytarma" fits any sentence with a
word starting "qarz" and a word starting "qaytarma", in any order and in either
alphabet. A word with "!" must not be there: "вернул !не".
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache

from app.services.ai_law.uzbek import normalize

_WORD = re.compile(r"[a-z0-9]+(?:['-][a-z0-9]+)*'?")


def words_of(sentence: str) -> list[str]:
    return _WORD.findall(normalize(sentence))


@lru_cache(maxsize=None)
def _parts(sign: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    words = sign.split()
    return (
        tuple(normalize(word) for word in words if word[0] != "!"),
        tuple(normalize(word[1:]) for word in words if word[0] == "!"),
    )


def speaks_of(sentence: str, signs: Iterable[str]) -> bool:
    words = words_of(sentence)
    for sign in signs:
        needed, banned = _parts(sign)
        if all(any(w.startswith(n) for w in words) for n in needed) and not any(w in banned for w in words):
            return True
    return False
