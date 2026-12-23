"""Document-type classifier for uploads.

Looks at the document's own heading first ("DA'VO ARIZASI", "ИСКОВОЕ
ЗАЯВЛЕНИЕ", "SHARTNOMA"), then at the file name, then at the opening text.
Rules cover Uzbek (Latin and Cyrillic), Russian and English. Deterministic and
offline: nothing leaves the server. Scans are classified by file name only,
because OCR is too slow to run inside the upload request.
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from ..core.enums import DocumentCategory as Cat
from ..core.enums import DocumentFileType, DocumentType

_log = logging.getLogger(__name__)

_MAX_PDF_PAGES = 2
_OPENING_CHARS = 1500
_MAX_HEADING_CHARS = 90

CONFIDENCE_HEADING_AND_NAME = 97
CONFIDENCE_HEADING = 93
CONFIDENCE_NAME = 88
CONFIDENCE_OPENING = 72
CONFIDENCE_UNKNOWN = 40


@dataclass(frozen=True)
class ClassifyResult:
    category: Cat
    detected_type: DocumentType
    detected_type_label: str
    ai_confidence: int  # 0..100


# Specific types come before the general ones they contain
# (counterclaim before claim, cassation before appeal, anything before statement).
_RULES: list[tuple[DocumentType, Cat, str, re.Pattern[str]]] = [
    (dtype, category, label, re.compile(pattern))
    for dtype, category, label, pattern in (
        (DocumentType.COUNTERCLAIM, Cat.PROCEDURAL, "Counterclaim",
         r"counter ?claim|qarshi da'?vo|қарши даъво|встречн\w* иск"),
        (DocumentType.CASSATION_APPEAL, Cat.PROCEDURAL, "Cassation Appeal",
         r"cassation|kassatsi|кассаци"),
        (DocumentType.ADDITIONAL_STATEMENT, Cat.PARTICIPANT, "Additional Statement",
         r"\badditional\b|qo'?shimcha (?:ariza|tushuntirish|ma'?lumot)|қўшимча (?:ариза|тушунтириш)"
         r"|дополнительн\w* (?:заявлен|объяснен|поясн)"),
        (DocumentType.APPEAL, Cat.PROCEDURAL, "Appeal",
         r"\bappeal\b|apell?[iy]atsi|апелляци|shikoyat|шикоят|\bжалоб"),
        (DocumentType.COURT_DECISION, Cat.COURT, "Court Decision",
         r"\bdecision\b|hal qiluv qaror|ҳал қилув қарор|sud qarori|суд қарори|решени\w* суда|^решение$|приговор"
         r"|^(?:sud )?hukmi?$"),
        (DocumentType.COURT_RESOLUTION, Cat.COURT, "Court Resolution",
         r"\bresolution\b|\bcourt order\b|\border\b|\bajrim|\bажрим|определени\w* суда|^определение$|постановлени"),
        (DocumentType.CLAIM, Cat.PROCEDURAL, "Claim",
         r"\bclaim\b|da'?vo ?ariza|даъво ?ариза|исков\w* заявлен|\bиск\b"),
        (DocumentType.OBJECTION, Cat.PARTICIPANT, "Objection",
         r"\bobjection|e'?tiroz|эътироз|возражени|отзыв на"),
        (DocumentType.EXPLANATION, Cat.PARTICIPANT, "Explanation",
         r"\bexplanation|tushuntirish|тушунтириш|объяснени|объяснительн"),
        (DocumentType.HEARING_TRANSCRIPT, Cat.COURT, "Hearing Transcript",
         r"\btranscript|\bhearing\b|\bprotocol\b|bayonnoma|баённома|протокол"),
        (DocumentType.CONTRACT, Cat.EVIDENCE, "Contract",
         r"\bcontract\b|\bagreement\b|shartnoma|шартнома|\bдоговор|\bконтракт"),
        (DocumentType.FINANCIAL_DOCUMENT, Cat.EVIDENCE, "Financial Document",
         r"\bfinancial\b|\binvoice\b|\breceipt\b|\bbank\b|tilxat|тилхат|расписк|kvitansiya|квитанци"
         r"|hisob-?faktura|ҳисоб-?фактура|счет-?фактура|to'?lov topshiriq|платежн\w* поручен|выписк"),
        (DocumentType.PERSONAL_DOCUMENT, Cat.EVIDENCE, "Personal Document",
         r"\bid\b|\bpassport\b|\blicen[sc]e\b|\bpasport|паспорт|guvohnoma|гувоҳнома|свидетельств"),
        (DocumentType.STATEMENT, Cat.PROCEDURAL, "Statement",
         r"\bstatement\b|\w*ariza(?:si)?\b|\w*ариза(?:си)?\b|заявлени|iltimosnoma|илтимоснома|ходатайств|murojaat"),
    )
]
_LABELS = {dtype: (category, label) for dtype, category, label, _ in _RULES}


def _normalize(text: str) -> str:
    return re.sub(r"[’‘ʻʼ`´]", "'", text).lower().replace("ё", "е")


def _match(text: str) -> DocumentType | None:
    return next((dtype for dtype, _, _, pattern in _RULES if pattern.search(text)), None)


def _match_name(file_name: str) -> DocumentType | None:
    stem = file_name.rsplit(".", 1)[0]
    stem = re.sub(r"(?<=[a-zа-я])(?=[A-ZА-Я])", " ", stem)  # CourtDecision
    return _match(_normalize(re.sub(r"[_\-.\s()]+", " ", stem)).strip())


def _match_heading(text: str) -> DocumentType | None:
    """Type named by the earliest title-like line near the top."""
    for line in re.split(r"[\n.]+", text[:_OPENING_CHARS]):
        line = _normalize(" ".join(line.split()))
        # "Da'vogar: ..." is a labelled field, not a title.
        if 3 <= len(line) <= _MAX_HEADING_CHARS and ":" not in line:
            dtype = _match(line)
            if dtype is not None:
                return dtype
    return None


def _result(dtype: DocumentType, confidence: int) -> ClassifyResult:
    category, label = _LABELS[dtype]
    return ClassifyResult(category, dtype, label, confidence)


def classify(file_name: str, file_type: DocumentFileType, text: str = "") -> ClassifyResult:
    """Classify by heading, then file name, then opening text.

    An unrecognised document falls back to a low-confidence guess so the UI
    shows that a person has to check it.
    """
    by_name = _match_name(file_name or "")
    by_heading = _match_heading(text)
    if by_heading is not None:
        agree = by_heading == by_name
        return _result(by_heading, CONFIDENCE_HEADING_AND_NAME if agree else CONFIDENCE_HEADING)
    if by_name is not None:
        return _result(by_name, CONFIDENCE_NAME)
    by_opening = _match(_normalize(text[:_OPENING_CHARS]))
    if by_opening is not None:
        return _result(by_opening, CONFIDENCE_OPENING)
    if file_type in (DocumentFileType.JPG, DocumentFileType.PNG):
        return _result(DocumentType.PERSONAL_DOCUMENT, CONFIDENCE_UNKNOWN)
    return _result(DocumentType.STATEMENT, CONFIDENCE_UNKNOWN)


async def classify_file(
    file_name: str, file_type: DocumentFileType, path: Path
) -> ClassifyResult:
    """Classify a stored upload, reading its embedded text when it has any."""
    text = await asyncio.to_thread(_opening_text, path, file_type)
    return classify(file_name, file_type, text)


def _opening_text(path: Path, file_type: DocumentFileType) -> str:
    try:
        if file_type == DocumentFileType.PDF:
            from pypdf import PdfReader

            reader = PdfReader(path)
            return "\n".join(
                reader.pages[i].extract_text() or ""
                for i in range(min(len(reader.pages), _MAX_PDF_PAGES))
            )
        if file_type == DocumentFileType.DOCX:
            from docx import Document

            return "\n".join(p.text for p in Document(str(path)).paragraphs)[:_OPENING_CHARS]
    except Exception as exc:  # noqa: BLE001 — a damaged file is still stored
        _log.warning("classification_text_unavailable type=%s error=%s", file_type.value, type(exc).__name__)
    return ""
