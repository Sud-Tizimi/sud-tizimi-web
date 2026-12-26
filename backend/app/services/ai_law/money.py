"""Sums of money in Uzbek and Russian sentences, in digits or in words."""
from __future__ import annotations

import re

from app.services.ai_law.uzbek import normalize

# "summa" is a word about money, not the currency.
_CURRENCY = r"(?:so'?m|sum(?!m)|uzs)[a-z']*"
_FOREIGN = re.compile(r"\s*(?:aqsh\s+|ssha\s+)?(?:dollar|yevro|evro|rubl|usd|eur|\$|€)")
# "45 000 000 so'm", "45 mln so'm"; millions need no currency in speech.
_DIGITS = re.compile(
    rf"(?<![\d.,])(\d{{1,3}}(?:[ .,]\d{{3}})+(?:[.,]\d{{2}}(?!\d))?|\d+(?:[.,]\d+)?)\s*"
    rf"(?:(mln|million|milliard|mlrd)[a-z']*|(?:(ming|tisyach)[a-z']*\s*)?{_CURRENCY})"
)
_SCALE = {"ming": 10**3, "tisyach": 10**3, "mln": 10**6, "million": 10**6, "milliard": 10**9, "mlrd": 10**9}
_NUMBERS = """1 bir один одна|2 ikki два две|3 uch три|4 to'rt четыре|5 besh пять|6 olti шесть|7 yetti семь|8 sakkiz восемь
|9 to'qqiz девять|10 o'n десять|11 одиннадцать|12 двенадцать|13 тринадцать|14 четырнадцать|15 пятнадцать|16 шестнадцать
|17 семнадцать|18 восемнадцать|19 девятнадцать|20 yigirma двадцать|30 o'ttiz тридцать|40 qirq сорок|50 ellik пятьдесят
|60 oltmish шестьдесят|70 yetmish семьдесят|80 sakson восемьдесят|90 to'qson девяносто|100 сто|200 двести|300 триста
|400 четыреста|500 пятьсот|600 шестьсот|700 семьсот|800 восемьсот|900 девятьсот"""
_UNITS = {normalize(word): int(row.split()[0]) for row in _NUMBERS.split("|") for word in row.split()[1:]}


def _any(words) -> str:
    return "|".join(sorted(words, key=len, reverse=True))


# "yetti yuz ming so'm", "двадцать миллионов"
_SCALE_WORD = r"(?:million|milliard|mln|mlrd|ming|tisyach)[a-z']*"
_WORDS = re.compile(
    rf"(?<![a-z'])((?:{_any([*_UNITS, 'yuz'])})(?:\s+(?:{_any([*_UNITS, 'yuz'])}|{_SCALE_WORD}))*)(\s+{_CURRENCY})?(?![a-z'])"
)


def money_in(sentence: str) -> list[int]:
    """Every sum in the sentence, in so'm, in order."""
    text = " ".join(normalize(sentence).split())
    ours = lambda m: not _FOREIGN.match(text, m.end())  # noqa: E731
    found = [(m.start(), _from_digits(m[1], m[2] or m[3])) for m in _DIGITS.finditer(text) if ours(m)]
    found += [
        (m.start(), _from_words(m[1].split()))
        for m in _WORDS.finditer(text) if (m[2] or re.search("mil|mln|mlrd", m[1])) and ours(m)
    ]
    return [value for _, value in sorted(found) if value > 0]


def spell(value: int) -> str:
    """45000000 -> "45 000 000 so'm"."""
    return f"{value:,}".replace(",", " ") + " so'm"


def _from_digits(number: str, scale: str | None) -> int:
    grouped = re.fullmatch(r"(\d{1,3}(?:[ .,]\d{3})+)(?:[.,]\d{2})?", number)
    if not scale:
        return int(re.sub(r"\D", "", grouped[1] if grouped else number)) if grouped or number.isdigit() else 0
    # "45.000 ming" counts in thousands, "1.500 mln" is one and a half.
    if grouped and (_SCALE[scale] == 1000 or len(re.findall(r"[.,]\d{3}", grouped[1])) > 1):
        return int(re.sub(r"\D", "", grouped[1])) * _SCALE[scale]
    return round(float(number.replace(" ", "").replace(",", ".")) * _SCALE[scale])


def _from_words(words: list[str]) -> int:
    total = part = 0
    for word in words:
        if word == "yuz":
            part = (part or 1) * 100
        elif word in _UNITS:
            part += _UNITS[word]
        else:
            total += (part or 1) * next(size for scale, size in _SCALE.items() if word.startswith(scale))
            part = 0
    return total + part
