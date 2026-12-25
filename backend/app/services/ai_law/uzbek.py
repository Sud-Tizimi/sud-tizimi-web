"""Uzbek text for searching: one alphabet, one spelling, no endings."""
from __future__ import annotations

import re
from functools import lru_cache

_APOSTROPHES = str.maketrans(dict.fromkeys("ʻʼ‘’`´ʹ", "'"))
_CYRILLIC = {
    "ш": "sh", "ч": "ch", "ю": "yu", "я": "ya", "ё": "yo", "ц": "ts", "щ": "sh", "ў": "o'", "ғ": "g'",
    "қ": "q", "ҳ": "h", "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "j", "з": "z",
    "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s",
    "т": "t", "у": "u", "ф": "f", "х": "x", "э": "e", "ъ": "'", "ь": "", "ы": "i",
}
_WORD = re.compile(r"[a-z']+")

# Longest first. Uzbek stacks endings: qarz-dor-lar-ning, to'la-ma-gan-lig-i.
_ENDINGS = sorted(
    """ning ni ga ka qa dan da lar si i im ing imiz ingiz miz ngiz sidan siga sini larni lari
    lik lig ligi dor siz li dagi gacha cha gan kan qan magan maydi maganlik ganlik ish ishi ishda ilishi inishi
    di dilar adi aydi yapti moqda sa ib b shi shni sh uvchi vchi ayotgan yotgan""".split(),
    key=len,
    reverse=True,
)
_SHORTEST_STEM = 4

_COMMON = frozenset(
    """va yoki bilan uchun hamda esa ham bo'lgan bo'yicha qilgan mavjud tegishli kerak shart agar ushbu
    shu bu u ular uning unga uni o'z o'zi qanday har bir barcha boshqa quyidagi mazkur asosan asosida
    holda hollarda taqdirda to'g'risida to'g'risidagi haqida haqidagi muvofiq nazarda tutilgan kodeks
    kodeksning modda moddasi moddaning qismi qism bandi yil yilda sana kun so'm ta o'zbekiston respublikasi
    respublikasining men sen biz siz edi ekan emas yo'q bor deb degan keyin oldin""".split()
)


def normalize(text: str) -> str:
    """Latin script, lower case, one kind of apostrophe."""
    text = text.translate(_APOSTROPHES).lower()
    if re.search("[а-яёўқғҳ]", text):
        text = re.sub(r"(?<![а-яёўқғҳ])е|(?<=[аоуиэўыъь])е", "ye", text)
        text = "".join(_CYRILLIC.get(letter, letter) for letter in text)
    return text


@lru_cache(maxsize=50_000)
def stem(word: str) -> str:
    word = word.strip("'")
    while True:
        ending = next(
            (e for e in _ENDINGS if word.endswith(e) and len(word) - len(e) >= _SHORTEST_STEM), None
        )
        if ending is None:
            return word.replace("'", "")
        word = word[: -len(ending)]


def stems(text: str) -> list[str]:
    """Meaningful words of ``text`` without endings, in order."""
    return [
        stem(word)
        for word in _WORD.findall(normalize(text))
        if len(word.strip("'")) >= 3 and word.strip("'") not in _COMMON
    ]
