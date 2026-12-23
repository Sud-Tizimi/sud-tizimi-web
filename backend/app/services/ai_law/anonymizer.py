"""PII/PHI redaction for analysed legal documents.

Covers Uzbek formats (phone, passport, JSHSHIR/PINFL, STIR, addresses, full
names) in both Latin and Cyrillic script. Order matters: long numeric
identifiers are matched before shorter ones so an ID is never split into a
"phone number" plus leaked trailing digits.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import List, Tuple

from app.api.schemas.ai_analysis import AIAnonymizationEntity
from app.core.enums import AnonymizationLabel

_APOS = "'’‘ʻʼ`"
# One capitalised word in either script.
_LAT = rf"[A-Z][A-Za-z{_APOS}-]+"
_CYR = r"[А-ЯЁЎҚҒҲ][А-Яа-яЁёЎўҚқҒғҲҳ-]+"
# Patronymics, with optional case endings (Aliyevichning, Алиевича).
_LAT_PATR = rf"[A-Z][A-Za-z{_APOS}-]*(?:(?i:ovich|evich|ovna|evna)\w*)"
_CYR_PATR = r"[А-ЯЁЎҚҒҲ][А-Яа-яЁёЎўҚқҒғҲҳ-]*(?:(?i:ович|евич|овн|евн|ичн)\w*)"
_LAT_CHILD = rf"(?i:qizi|kizi|o[{_APOS}]?g[{_APOS}]?li|ugli)\w*"
_CYR_CHILD = r"(?i:қизи|кизи|кызы|ўғли|угли|оглы)\w*"
_LAT_SURNAME = rf"[A-Z][A-Za-z{_APOS}-]*(?i:ov|ova|ev|eva)"
_CYR_SURNAME = r"[А-ЯЁЎҚҒҲ][А-Яа-яЁёЎўҚқҒғҲҳ-]*(?i:ов|ова|ев|ева|ёв|ёва)"
# "150000000 so'm" is money, not an identifier.
_NOT_MONEY = rf"(?!\s*(?i:so[{_APOS}]?m|sum|uzs|сум|сўм))"

_REGIONS = (
    r"Toshkent|Andijon|Farg[" + _APOS + r"]?ona|Namangan|Samarqand|Buxoro|Navoiy|Xorazm|"
    r"Qashqadaryo|Surxondaryo|Jizzax|Sirdaryo|Qoraqalpog[" + _APOS + r"]?iston"
)
_HOUSE_LAT = r"(?:,?\s*\d+[\w/-]*(?:\s*-?\s*(?:uy|xonadon))?)*"
_HOUSE_CYR = r"(?:,?\s*(?:д\.|дом|кв\.|квартира|уй)?\s*\d+[\w/-]*(?:\s*-?\s*(?:уй|хонадон))?)*"

PATTERNS: List[Tuple[AnonymizationLabel, re.Pattern[str]]] = [
    (AnonymizationLabel.JSHSHIR, re.compile(rf"(?<!\d)\d{{14}}(?!\d){_NOT_MONEY}")),
    (AnonymizationLabel.PASSPORT, re.compile(r"\b[A-ZА-Я]{2}\s?№?\s?\d{7}(?!\d)")),
    (
        AnonymizationLabel.PHONE,
        re.compile(
            r"(?<![\d+])(?:"
            r"\+?998[\s-]?\(?\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}"
            r"|\(?\d{2}\)?[\s-]\d{3}[\s-]\d{2}[\s-]\d{2}"
            rf")(?!\d){_NOT_MONEY}"
        ),
    ),
    (AnonymizationLabel.STIR, re.compile(rf"(?<!\d)\d{{9}}(?!\d){_NOT_MONEY}")),
    (
        AnonymizationLabel.ADDRESS,
        re.compile(
            # "Toshkent shahar sudi" names a court, not somebody's address.
            rf"\b(?i:{_REGIONS})[^.\n]{{0,80}}(?i:ko[{_APOS}]?chasi|tumani|shahar|shahri|viloyati|mahallasi)\b"
            rf"(?!\s+(?:\w+\s+){{0,3}}(?i:sud)){_HOUSE_LAT}"
        ),
    ),
    (
        AnonymizationLabel.ADDRESS,
        re.compile(rf"\b{_LAT}(?:\s+{_LAT})?\s+(?i:ko[{_APOS}]?chasi|mahallasi)\b{_HOUSE_LAT}"),
    ),
    (
        AnonymizationLabel.ADDRESS,
        re.compile(
            rf"(?:\bг\.\s*{_CYR},?\s*)?(?i:\bул\.|\bулиц[аеуы]\b|\bпроспект\w*|\bмкр\.?|\bмахалл\w+)"
            rf"\s*[«\"]?{_CYR}[»\"]?(?:\s+{_CYR}){{0,2}}{_HOUSE_CYR}"
        ),
    ),
    (
        AnonymizationLabel.ADDRESS,
        re.compile(rf"\b{_CYR}(?:\s+{_CYR})?\s+(?i:кўчаси|маҳалласи)\b{_HOUSE_CYR}"),
    ),
]
for _word, _patr, _child, _surname, _initial in (
    (_LAT, _LAT_PATR, _LAT_CHILD, _LAT_SURNAME, "[A-Z]"),
    (_CYR, _CYR_PATR, _CYR_CHILD, _CYR_SURNAME, "[А-ЯЁЎҚҒҲ]"),
):
    PATTERNS += [
        (AnonymizationLabel.FISH, re.compile(pattern))
        for pattern in (
            rf"\b{_word}\s+{_word}\s+{_patr}",  # Karimov Rustam Aliyevich
            rf"\b{_word}\s+{_word}\s+{_word}\s+{_child}",  # Karimova Nilufar Anvar qizi
            rf"\b{_word}\s+{_patr}\s+{_surname}\w*",  # Rustam Aliyevich Karimov
            rf"\b{_surname}\w{{0,4}}\s+{_initial}\.(?:\s?{_initial}\.)?",  # Karimov R.A.
            rf"\b{_initial}\.\s?(?:{_initial}\.\s?)?{_surname}\w{{0,4}}\b",  # R.A. Karimov
        )
    ]


class Anonymizer:
    """Redacts texts with placeholders that stay stable across calls.

    Reuse one instance for all documents of a case, so the same person keeps
    the same placeholder and different people never share one.
    """

    def __init__(self) -> None:
        self._counters: defaultdict[AnonymizationLabel, int] = defaultdict(int)
        self._seen: dict[tuple[AnonymizationLabel, str], str] = {}

    def anonymize(self, text: str) -> Tuple[str, List[AIAnonymizationEntity]]:
        """Return the redacted text and the entities first seen in it."""
        entities: list[AIAnonymizationEntity] = []

        for label, pattern in PATTERNS:
            def replace(match: re.Match[str], _label: AnonymizationLabel = label) -> str:
                original = match.group(0)
                key = (_label, " ".join(original.split()))
                if key not in self._seen:
                    self._counters[_label] += 1
                    placeholder = f"[{_label.value.upper()}_{self._counters[_label]}]"
                    self._seen[key] = placeholder
                    entities.append(
                        AIAnonymizationEntity(
                            label=_label, original=original, placeholder=placeholder
                        )
                    )
                return self._seen[key]

            text = pattern.sub(replace, text)

        return text, entities


def anonymize(text: str) -> Tuple[str, List[AIAnonymizationEntity]]:
    """Redact a single text; see :class:`Anonymizer` for multi-document use."""
    return Anonymizer().anonymize(text)
