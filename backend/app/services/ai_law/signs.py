"""Signs: how the tables in issues.py and disputes.py recognise a sentence.

A sign is a few beginnings of words. "qarz qaytarma" fits any sentence with a
word starting "qarz" and a word starting "qaytarma", in any order and in either
alphabet. The marks:

* ``долг$`` is the whole word: "долг", not "долгое".
* ``!emas`` must not be in the sentence, ``!вынужденн*`` nor any word starting so.
* ``не`` belongs to the word after it: "не вернул" is not "не согласен, вернул";
  "вернул !не" is a "вернул" without "не" before it.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache

from app.services.ai_law.uzbek import normalize

_WORD = re.compile(r"[a-z0-9]+(?:['-][a-z0-9]+)*'?")
# "olganim yo'q" and "olgan emasman" say the same as "olmaganman".
_NEGATED = re.compile(r"\b([a-z']+?)(?:gan|kan|qan)([a-z']*)\s+(?:yo'q|emas)[a-z']*")
# "не был возвращён"
_BETWEEN = frozenset(normalize("был была было были").split())
# "Pulni qaytardi, lekin tilxat bermadi": two separate statements.
_CLAUSE = re.compile(r"[,;]\s+|\s+(?:lekin|ammo|biroq|va|лекин|аммо|бироқ|ва|но|однако|и)\s+", re.IGNORECASE)


def words_of(sentence: str) -> list[str]:
    return _WORD.findall(_NEGATED.sub(r"\1magan\2", normalize(sentence)))


def clauses(sentence: str) -> list[str]:
    return [part for part in _CLAUSE.split(sentence) if part.strip()]


@lru_cache(maxsize=None)
def _parts(sign: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    words = sign.split()
    return (
        tuple(normalize(word) for word in words if word[0] != "!"),
        tuple(normalize(word[1:]) for word in words if word[0] == "!"),
    )


def _fits(word: str, wanted: str, whole: bool = False) -> bool:
    if wanted.endswith("$"):
        return word == wanted[:-1]
    return word == wanted if whole else word.startswith(wanted.rstrip("*"))


def _after_ne(words: list[str], i: int) -> bool:
    if i and words[i - 1] in _BETWEEN:
        i -= 1
    return i > 0 and words[i - 1] == "ne"


def _speaks(words: list[str], needed: tuple[str, ...], banned: tuple[str, ...]) -> bool:
    if any(_fits(word, ban, whole=not ban.endswith("*")) for ban in banned if ban != "ne" for word in words):
        return False
    for k, wanted in enumerate(needed):
        if wanted == "ne":
            if "ne" not in words:
                return False
            continue
        found = [i for i, word in enumerate(words) if _fits(word, wanted)]
        if k and needed[k - 1] == "ne":
            found = [i for i in found if _after_ne(words, i)]
        elif "ne" in banned:
            found = [i for i in found if not _after_ne(words, i)]
        if not found:
            return False
    return True


def speaks_of(sentence: str, signs: Iterable[str]) -> bool:
    words = words_of(sentence)
    return any(_speaks(words, *_parts(sign)) for sign in signs)
