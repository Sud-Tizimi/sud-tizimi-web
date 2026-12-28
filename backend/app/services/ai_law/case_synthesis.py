"""Deterministic factual synthesis used by the local case-analysis mode.

This module deliberately reasons about evidence and event relationships only.
It does not select statutes and never creates legal citations.  Remote mode may
produce a richer synthesis through the provider, but both modes share the same
strict DTO and case pipeline.
"""
from __future__ import annotations

from collections import defaultdict
import re
from typing import TYPE_CHECKING, Iterable, Sequence

from app.api.schemas.ai_analysis import (
    AICandidateLegalDomain,
    AICaseDocumentInput,
    AICaseEntity,
    AICaseEvidenceLink,
    AICaseFact,
    AICaseFactualSynthesis,
    AICaseQuestion,
    AICaseReasoningOutput,
    AICaseTimelineEvent,
    AICaseTypedAmount,
    AILegalFinding,
    AIRecommendation,
)

from app.services.ai_law import statements as reading
from app.services.ai_law.disputes import QUESTIONS, Point, points_of, sums_of, sums_where
from app.services.ai_law.issues import issues_of
from app.services.ai_law.money import money_in, spell
from app.services.ai_law.signs import speaks_of
from app.services.ai_law.statements import Record, Statement
from app.services.ai_law.uzbek import normalize

if TYPE_CHECKING:
    from app.services.ai_law.providers import LegalContextSource


_SERIAL_PATTERN = re.compile(
    r"(?:seriya(?:viy)?\s*(?:raqami)?|serial(?:\s*(?:number|no|raqami))?|"
    r"серийн(?:ый|ого)?\s*(?:номер)?)\s*[:№#-]?\s*"
    r"([A-ZА-Я0-9][A-ZА-Я0-9-]{4,})",
    re.IGNORECASE,
)

_EVENT_MARKERS: dict[str, tuple[str, ...]] = {
    "ownership": (
        "tashkilotga tegishli",
        "korxonaga tegishli",
        "mulk hisoblanadi",
        "balans qiymati",
        "принадлежит организации",
        "собственность организации",
        "балансовая стоимость",
    ),
    "access": (
        "ish vaqtidan keyin",
        "ish vaqti tugagach",
        "kirish kartasi",
        "xonaga kir",
        "после рабочего времени",
        "карта доступа",
        "вошел в помещение",
        "вошёл в помещение",
    ),
    "video": (
        "kamera",
        "videoyozuv",
        "video yozuv",
        "видеозапись",
        "камера",
    ),
    "taking": (
        "ruxsatsiz olib chiq",
        "ruxsatsiz olib ket",
        "qurilma bilan chiq",
        "noutbuk bilan chiq",
        "без разрешения вынес",
        "вынес устройство",
        "вышел с устройством",
        "вышел с ноутбуком",
    ),
    "sale": (
        "sotgan",
        "sotdi",
        "sotilgan",
        "xaridorga",
        "продал",
        "продано",
        "покупателю",
    ),
    "payment": (
        "bank kartasiga",
        "kartasiga tush",
        "pul o'tkaz",
        "to'lov",
        "банковскую карту",
        "поступили на карту",
        "банковский перевод",
        "оплата поступила",
    ),
    "serial": (
        "seriya raqami",
        "serial number",
        "серийный номер",
        "серийного номера",
    ),
    "admission": (
        "tan oldi",
        "tan olgan",
        "tasdiqladi",
        "o'zi tasdiq",
        "признал",
        "подтвердил, что вынес",
        "подтверждает, что вынес",
    ),
}

# Sentences carrying the substance of civil, family, labour and tax disputes.
_DISPUTE_FACT_MARKERS = (
    "qarz", "qaytar", "undir", "majburiyat", "muddat", "to'lanma",
    "aliment", "nikoh", "farzand", "ish haqi", "ishdan bo'shat", "ishga tikla", "soliq",
    "долг", "задолж", "займ", "взыск", "обязательств", "срок",
    "алимент", "брак", "ребен", "зарплат", "уволен", "восстанов", "налог",
)
_FACT_MARKERS = (
    *(marker for values in _EVENT_MARKERS.values() for marker in values),
    *_DISPUTE_FACT_MARKERS,
)
_STOP_SENTENCE_PREFIXES = ("ilova:", "ilovalar:", "приложение:")


# Facts shown per document: what answers a question comes first, then what raises an article.
_MOST_FACTS = {"hearing": 12, "paper": 5}


def synthesize_case_locally(documents: Sequence[AICaseDocumentInput]) -> AICaseFactualSynthesis:
    """Build conservative cross-document facts without legal-source input."""
    if not documents:
        raise ValueError("case_synthesis_requires_documents")

    records = {document.document_id: reading.read(document) for document in documents}
    spoken = [statement for record in records.values() for statement in record.statements]
    grouped_events: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for document_id, record in records.items():
        for event_type, markers in _EVENT_MARKERS.items():
            matching = next(
                (s.text for s in record.statements if s.role != "judge" and _contains_marker(s.text, markers)),
                None,
            )
            if matching:
                grouped_events[event_type].append((document_id, matching))

    candidates = _candidate_domains(spoken, grouped_events)
    domains = [candidate.domain for candidate in candidates]
    points = points_of(spoken, domains)
    facts, fact_ids = _facts(records, points, domains)
    amounts = _amounts(spoken, points)
    primary_domain = domains[0]

    return AICaseFactualSynthesis(
        document_ids=[document.document_id for document in documents],
        facts=facts,
        questions=[_question(point, fact_ids, amounts) for point in points],
        timeline=_build_timeline(grouped_events),
        evidence_links=_build_evidence_links(documents, grouped_events),
        entities=_build_entities(documents),
        amounts=amounts,
        candidate_legal_domains=candidates,
        legal_issues=_legal_issues(primary_domain, grouped_events),
        retrieval_terms=_retrieval_terms(primary_domain, grouped_events),
        uncertainties=_uncertainties(primary_domain, documents, grouped_events, points, list(records.values())),
    )


def _facts(
    records: dict[str, Record], points: Sequence[Point], domains: list[str]
) -> tuple[list[AICaseFact], dict[Statement, str]]:
    """The statements worth the judge's time, word for word and in their order."""
    answering = {statement for point in points for statement in point.said}
    facts: list[AICaseFact] = []
    ids: dict[Statement, str] = {}
    for document_id, record in records.items():
        weights: dict[Statement, int] = {}
        for statement in record.statements:
            text = statement.text
            if statement.role == "judge" or text.endswith("?") or _is_furniture(text) or statement in weights:
                continue
            weight = (
                (4 if statement in answering else 0)
                + (2 if issues_of(text, domains) else 0)
                + (1 if money_in(text) or _contains_marker(text, _FACT_MARKERS) else 0)
            )
            if weight:
                weights[statement] = weight
        most = _MOST_FACTS["hearing" if record.is_hearing else "paper"]
        chosen = set(sorted(weights, key=lambda s: -weights[s])[:most])
        # Every document has to be represented, even one that says nothing we know.
        kept = [s for s in record.statements if s in chosen] or record.statements[:1]
        for statement in dict.fromkeys(kept):
            ids[statement] = f"fact:{document_id}:{sum(s.document_id == document_id for s in ids) + 1}"
            facts.append(
                AICaseFact(
                    fact_id=ids[statement],
                    statement=statement.text,
                    document_ids=[document_id],
                    role=statement.role,
                    speaker=statement.speaker,
                    time=statement.time,
                    answers=statement.answers,
                )
            )
    return facts, ids


def _question(point: Point, ids: dict[Statement, str], amounts: Sequence[AICaseTypedAmount]) -> AICaseQuestion:
    def known(side: Sequence[Statement]) -> list[str]:
        return [ids[statement] for statement in dict.fromkeys(side) if statement in ids]

    return AICaseQuestion(
        name=point.question.name,
        status=point.status,
        yes=known(point.yes),
        no=known(point.no),
        witnesses=known(point.witnesses),
        articles=list(point.question.articles),
        amount=spell(point.sum) if point.sum else None,
        missing=point.missing,
        note=_rest_of_debt(point, amounts),
    )


def _rest_of_debt(point: Point, amounts: Sequence[AICaseTypedAmount]) -> str | None:
    """What is left to pay if the claimed part-payment turns out to be true."""
    debts = {value for amount in amounts if amount.amount_type == "debt" for value in money_in(amount.amount)}
    if point.question.topic != "qaytarilgani" or not point.sum or len(debts) != 1:
        return None
    if not any(sums_of(s, point.question.yes) for s in point.yes):
        return None  # "I gave it all back" leaves nothing
    left = debts.pop() - point.sum
    if left <= 0:
        return None
    return f"Qolgan qarz {spell(left)}." if point.status == "agreed" else f"To'lov tasdiqlansa, qolgan qarz {spell(left)}."


def _amounts(statements: Sequence[Statement], points: Sequence[Point]) -> list[AICaseTypedAmount]:
    """Sums with what they are, the same sum counted once however it is written."""
    # "Gave back 20, still owes 30": only the 20 was paid.
    paid, lent = set(), set()
    for point in points:
        signs = point.question.yes
        if point.question.topic == "qaytarilgani":
            paid |= {(s, value) for s in point.yes for value in sums_of(s, signs)}
            paid |= {(s, value) for s in point.no for value in sums_where(s, signs)}
        elif point.question.topic == "qarz berilgani":
            lent |= {(s, value) for s in point.yes for value in sums_where(s, signs)}
    kinds = {
        (s, value): "payment" if (s, value) in paid
        else "debt_rest" if (paid or lent) and value in sums_where(s, _LEFT)
        else _amount_type(s.text)
        for s in statements for value in money_in(s.text)
    }
    # What is left of a debt is not another debt: 45 lent, 15 returned, 30 claimed.
    whole = max((value for (_, value), kind in kinds.items() if kind in ("debt", "debt_rest")), default=0)
    returned = {value for _, value in paid}
    left = {whole - part for part in (*returned, sum(returned)) if part}
    for (statement, value), kind in kinds.items():
        if kind == "debt_rest" and value == whole:
            kinds[statement, value] = "debt"  # nobody names a bigger debt it could be left of
        elif kind == "debt" and value in left and (statement, value) not in lent:
            kinds[statement, value] = "debt_rest"
    found: dict[tuple[int, str], AICaseTypedAmount] = {}
    for statement in statements:
        for value in money_in(statement.text):
            amount_type = kinds[statement, value]
            known = found.get((value, amount_type))
            if known is None:
                found[value, amount_type] = AICaseTypedAmount(
                    amount=spell(value),
                    currency="UZS",
                    amount_type=amount_type,
                    context=statement.text[:1000],
                    document_ids=[statement.document_id],
                )
            elif statement.document_id not in known.document_ids:
                known.document_ids.append(statement.document_id)
    # The same sum repeated without context adds nothing to the explained one.
    explained = {value for value, amount_type in found if amount_type != "unknown"}
    return [item for (value, kind), item in found.items() if kind != "unknown" or value not in explained]


# The narrower subjects come out of the loan count: "soliq qarzi" is a tax matter.
_SUBJECTS = {
    "family": ("aliment", "nikoh", "ajrash", "farzand", "алимент", "развод", "супруг",
               # "брак" alone is also a defect of a product.
               "расторг брак", "расторж брак", "вступил брак", "заключил брак", "зарегистрирован брак"),
    "labor": ("ish haqi", "oylig", "ishdan bo'shat", "ishga tikla", "mehnat shartnoma", "ish beruvchi", "зарплат", "уволи", "уволен", "трудов"),
    "tax": ("soliq", "налог"),
    "civil_debt": tuple(
        f"{word} !soliq !soliqni !aliment"
        for word in (
            "qarz", "qarzga", "tilxat", "kredit", "задолж", "займ", "расписк",
            "долг$", "долга$", "долгу$", "долгом$", "долге$", "долги$", "долгов$",  # not "долгое время"
        )
    ),
}
_DAMAGE = ("zarar", "ziyon", "shikast", "ущерб", "поврежд", "затоп", "залил")
# Words of a real loan; "I borrowed to repair the car" has none of them.
_LOAN = ("qarz undir", "qarz qaytar", "qarz shartnoma", "tilxat", "взыскать долг", "вернуть долг", "расписк", "займ")
# "Qolgan 30 000 000 so'm", "остаток долга".
_LEFT = ("qolgan", "qoldi$", "qoldiq", "qoldig'", "остал", "остат", "оставш")
_RETURN = r"(?:qaytar|to'la|vern|vozvra|pogas|viplat)"
_MONTH = (
    r"(?:yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|sentyabr|oktabr|oktyabr|noyabr|dekabr)"
)
_DAY = rf"(?:\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{2,4}}|\d{{1,2}}\s*-?\s*{_MONTH}|\d{{1,2}}\s*-?\s*(?:kun|oy|yil|hafta|dn|mesyats|god))"
_DISPUTES = {
    "civil_debt": "qarzni undirish",
    "family": "oilaviy munosabatlar",
    "labor": "mehnat munosabatlari",
    "tax": "soliq majburiyati",
    "criminal_property": "o'zganing mulkini olib chiqish",
}
_STATUS_WORDS = {
    "agreed": "tan olingan",
    "consented": "bo'yicha taraflar rozi",
    "partly": "qisman tan olingan",
    "documented": "hujjatlarda qayd etilgan",
    "disputed": "bahsli",
    "claimed": "hozircha isbotlanmagan",
    "unproven": "haqida dalil yo'q",
}
_SIDES = {
    "claimant": "da'vogar", "respondent": "javobgar", "witness": "guvoh", "document": "hujjat", "other": "so'zlovchi",
}


def _summary(synthesis: AICaseFactualSynthesis) -> tuple[str, str]:
    """One line for the judge, and the same with who says what."""
    domain = synthesis.candidate_legal_domains[0].domain
    subject = _DISPUTES.get(domain)
    if subject is None:
        text = "Hujjatlardagi faktlar yig'ildi, lekin nizo turini aniqlab bo'lmadi."
        return text, text
    opening = f"Nizo {subject} haqida."
    debts = [amount.amount for amount in synthesis.amounts if amount.amount_type == "debt"]
    roles = {fact.fact_id: fact.role for fact in synthesis.facts}
    lines, details = {}, [opening]
    if domain == "civil_debt" and len(debts) > 1:
        lines["sum"] = f"Hujjatlarda qarz summasi turlicha: {', '.join(debts[:3])}."
        details.append(lines["sum"])
    table = {question.name: question for question in QUESTIONS}
    for question in synthesis.questions:
        entry = table[question.name]
        amount = f"{question.amount} " if question.amount else ""
        line = f"{amount}{entry.topic} {_STATUS_WORDS[question.status]}"
        line = line[0].upper() + line[1:]
        lines[question.status, entry.topic] = f"{line}."
        sides = [
            f"{answer} — {', '.join(dict.fromkeys(_SIDES[roles[i]] for i in ids if roles.get(i) in _SIDES))}"
            for answer, ids in (("ha", question.yes), ("yo'q", question.no))
            if ids
        ]
        if question.witnesses:
            sides.append("guvoh ko'rsatuvi bor")
        details.append(f"{line} ({'; '.join(sides)})." if sides else f"{line}.")
        details += [question.note] if question.note else []
    # What everything rests on, then what is in dispute; a headline has room for two.
    base = [line for key, line in lines.items() if key == "sum" or key[0] in ("agreed", "consented", "documented") and key[1] != "da'vo"]
    open_ = [line for key, line in lines.items() if key != "sum" and key[0] in ("disputed", "claimed", "unproven") and key[1] != "da'vo"]
    headline = " ".join([*base[:1], *open_[:1]] if base and open_ else (base or open_)[:2])
    return headline or opening, " ".join(details)


def reason_case_locally(
    synthesis: AICaseFactualSynthesis,
    legal_context: Sequence[LegalContextSource],
) -> AICaseReasoningOutput:
    """Produce a conservative local result and disclose missing legal context."""
    primary = synthesis.candidate_legal_domains[0]
    evidence_summary = [fact.statement for fact in synthesis.facts[:8]]
    factual_conclusion, details = _summary(synthesis)

    findings = [
        AILegalFinding(kind="document_fact", statement=fact.statement, source_ids=[])
        for fact in synthesis.facts[:8]
    ]
    context_sufficient = bool(legal_context)
    if context_sufficient:
        for source in legal_context:
            findings.append(
                AILegalFinding(
                    kind="legal_assessment",
                    statement=source.excerpt,
                    source_ids=[source.source_id],
                )
            )
        explanation = (
            f"{details} Huquqiy baholash faqat yuqorida ko'rsatilgan "
            "qonun moddalariga asoslangan."
        )
        recommendation = AIRecommendation(
            status="xodim tasdiqlashi kerak",
            recommendation="Faktlar va ko'rsatilgan huquqiy manbalarni sud xodimi tasdiqlashi kerak.",
            risk="Yakuniy kvalifikatsiya va dalillarning maqbulligi inson tomonidan tekshiriladi.",
        )
        confidence = min(round(primary.confidence * 100), 85)
    else:
        findings.append(
            AILegalFinding(
                kind="insufficient_context",
                statement=(
                    "Ushbu nizo turi bo'yicha ishonchli huquqiy manba topilmadi; "
                    "huquqiy kvalifikatsiya avtomatik berilmadi."
                ),
                source_ids=[],
            )
        )
        explanation = (
            f"{details} Biroq bu nizo turi bo'yicha bazada ishonchli huquqiy "
            "manba yo'q, shu sababli tizim huquqiy xulosa bermadi."
        )
        recommendation = AIRecommendation(
            status="qo'lda tekshirish kerak",
            recommendation="Tegishli ishonchli huquqiy manbalarni topib, kvalifikatsiyani qo'lda tekshirish kerak.",
            risk="Huquqiy manbasiz avtomatik yakuniy kvalifikatsiya ishonchsiz bo'ladi.",
        )
        confidence = min(round(primary.confidence * 100), 65)

    return AICaseReasoningOutput(
        primary_conclusion=factual_conclusion,
        explanation=explanation,
        evidence_summary=evidence_summary,
        confidence_percent=confidence,
        human_review=recommendation,
        findings=findings,
        context_sufficient=context_sufficient,
    )


def _is_furniture(sentence: str) -> bool:
    return _normalize(sentence).startswith(_STOP_SENTENCE_PREFIXES) or _is_title(sentence)


def _is_title(sentence: str) -> bool:
    """"QARZ SHARTNOMASI № 12" names the document but states no fact."""
    letters = [char for char in sentence if char.isalpha()]
    return bool(letters) and sum(char.isupper() for char in letters) > 0.7 * len(letters)


def _normalize(value: str) -> str:
    return (
        value.lower()
        .replace("’", "'")
        .replace("ʻ", "'")
        .replace("`", "'")
        .replace("ё", "е")
    )


def _contains_marker(text: str, markers: Iterable[str]) -> bool:
    normalized = _normalize(text)
    return any(_normalize(marker) in normalized for marker in markers)


def _build_timeline(
    grouped_events: dict[str, list[tuple[str, str]]],
) -> list[AICaseTimelineEvent]:
    order = ("ownership", "access", "video", "taking", "sale", "payment", "admission")
    result = []
    for event_type in order:
        events = grouped_events.get(event_type, [])
        if not events:
            continue
        document_ids = list(dict.fromkeys(document_id for document_id, _ in events))
        result.append(
            AICaseTimelineEvent(
                sequence=len(result) + 1,
                event=events[0][1],
                document_ids=document_ids,
            )
        )
    return result


def _amount_type(context: str) -> str:
    normalized = _normalize(context)
    contextual_markers = (
        ("asset_value", ("balans qiym", "mulk qiym", "qurilma qiym", "стоимост", "балансов")),
        ("sale_price", ("sotgan", "sotdi", "sotilgan", "xaridor", "продал", "продаж", "покупател")),
        ("payment", ("bank karta", "kartasiga tush", "pul o'tkaz", "to'lov", "поступ", "перевод", "оплат")),
        ("damage", ("zarar", "ziyon", "ущерб")),
        ("salary", ("ish haqi", "maosh", "зарплат")),
        ("debt", ("qarz", "qarzdor", "kredit", "долг", "задолж", "займ")),
    )
    for amount_type, markers in contextual_markers:
        if any(marker in normalized for marker in markers):
            return amount_type
    return "unknown"


def _build_evidence_links(
    documents: Sequence[AICaseDocumentInput],
    grouped_events: dict[str, list[tuple[str, str]]],
) -> list[AICaseEvidenceLink]:
    links: list[AICaseEvidenceLink] = []
    serial_documents: dict[str, list[str]] = defaultdict(list)
    for document in documents:
        for match in _SERIAL_PATTERN.finditer(document.text):
            serial = match.group(1).upper()
            if document.document_id not in serial_documents[serial]:
                serial_documents[serial].append(document.document_id)
    for serial, document_ids in serial_documents.items():
        if len(document_ids) >= 2:
            links.append(
                AICaseEvidenceLink(
                    relationship="Bir xil ashyoviy identifikator turli hujjatlarda mos keladi.",
                    document_ids=document_ids,
                    identifiers=[serial],
                )
            )

    chain_types = ("access", "video", "taking", "sale", "payment", "admission")
    present = [event_type for event_type in chain_types if grouped_events.get(event_type)]
    chain_document_ids = list(
        dict.fromkeys(
            document_id
            for event_type in present
            for document_id, _ in grouped_events[event_type]
        )
    )
    if len(present) >= 4 and len(chain_document_ids) >= 2:
        links.append(
            AICaseEvidenceLink(
                relationship=(
                    "Kirish/video, mulkni olib chiqish, sotish, to'lov va tan olishga "
                    "oid dalillar yagona hodisalar zanjirini tashkil etadi."
                ),
                document_ids=chain_document_ids,
                identifiers=present,
            )
        )
    return links


def _build_entities(documents: Sequence[AICaseDocumentInput]) -> list[AICaseEntity]:
    roles = {
        "organization": ("tashkilot", "korxona", "организац"),
        "employee": ("xodim", "сотрудник", "работник"),
        "buyer": ("xaridor", "покупател", "третьему лицу"),
    }
    result = []
    for role, markers in roles.items():
        document_ids = [
            document.document_id
            for document in documents
            if any(marker in _normalize(document.text) for marker in markers)
        ]
        if document_ids:
            result.append(
                AICaseEntity(
                    label=role,
                    entity_type="case_role",
                    document_ids=document_ids,
                )
            )
    return result


def _candidate_domains(
    statements: Sequence[Statement],
    grouped_events: dict[str, list[tuple[str, str]]],
) -> list[AICandidateLegalDomain]:
    event_count = sum(bool(grouped_events.get(name)) for name in _EVENT_MARKERS)
    candidates: list[AICandidateLegalDomain] = []
    crime = False
    if grouped_events.get("ownership") and event_count >= 4 and any(
        grouped_events.get(name) for name in ("taking", "sale", "admission")
    ):
        crime = True
        confidence = min(0.64 + event_count * 0.04, 0.94)
        candidates.append(
            AICandidateLegalDomain(
                domain="criminal_property",
                confidence=round(confidence, 2),
                rationale=(
                    "Mulkka egalik va uni ruxsatsiz olib chiqish/sotish bilan bog'liq "
                    "bir nechta mustaqil dalil turlari o'zaro bog'langan."
                ),
            )
        )

    # Every sentence that names the subject of a dispute votes for it. "Did not pay"
    # alone does not: wages, tax and loans can all be unpaid.
    votes = {domain: sum(speaks_of(s.text, words) for s in statements) for domain, words in _SUBJECTS.items()}
    damage = sum(speaks_of(s.text, _DAMAGE) for s in statements)
    if damage >= votes["civil_debt"] and not any(speaks_of(s.text, _LOAN) for s in statements):
        votes["civil_debt"] = 0  # better no answer than the law of loans for a flooded flat
    most = max(votes.values())
    for domain, count in votes.items():
        # One passing mention next to a clear dispute is not a second dispute.
        if count and not crime and count >= max(most / 2, 1):
            candidates.append(
                AICandidateLegalDomain(
                    domain=domain,
                    confidence=round(min(0.55 + 0.05 * count, 0.9) * (1 if count == most else 0.8), 2),
                    rationale=f"{count} ta gap shu turdagi nizo haqida.",
                )
            )
    if not candidates:
        candidates.append(
            AICandidateLegalDomain(
                domain="unknown",
                confidence=0.45,
                rationale="Faktlar mavjud, ammo domainni ishonchli ajratish uchun signal yetarli emas.",
            )
        )
    return sorted(candidates, key=lambda item: item.confidence, reverse=True)


def _legal_issues(
    primary_domain: str,
    grouped_events: dict[str, list[tuple[str, str]]],
) -> list[str]:
    if primary_domain == "criminal_property":
        issues = ["mulkni ruxsatsiz olib chiqish va tasarruf etish"]
        if grouped_events.get("sale"):
            issues.append("mulkni uchinchi shaxsga sotish")
        if grouped_events.get("payment"):
            issues.append("sotuvdan tushgan mablag' harakati")
        if grouped_events.get("serial"):
            issues.append("ashyoviy identifikatorlarning mosligi")
        return issues
    if primary_domain == "civil_debt":
        return ["qarz yoki shartnomaviy majburiyatni qaytarish"]
    if primary_domain in _DOMAIN_TERMS:
        return _DOMAIN_TERMS[primary_domain][:1]
    return ["nizo turini aniqlash"]


def _retrieval_terms(
    primary_domain: str,
    grouped_events: dict[str, list[tuple[str, str]]],
) -> list[str]:
    if primary_domain == "criminal_property":
        terms = ["jinoyat mulkka qarshi", "o'zganing mol-mulki", "mulkni ruxsatsiz egallash"]
        if grouped_events.get("sale"):
            terms.append("mulkni sotish")
        if grouped_events.get("admission"):
            terms.append("aybni tan olish dalili")
        return terms
    if primary_domain == "civil_debt":
        return ["qarz shartnomasi", "qarzdorlikni undirish", "majburiyatni bajarish"]
    return _DOMAIN_TERMS.get(primary_domain, [])


_DOMAIN_TERMS = {
    "family": ["aliment undirish", "farzand ta'minot", "ota-ona majburiyati"],
    "labor": ["mehnat shartnoma", "ishga tiklash", "ishdan bo'shatish"],
    "tax": ["soliq qarzdorlik", "penya", "jarima"],
}


def _names_deadline(sentence: str) -> bool:
    """"5-sentabrgacha qaytarishi kerak", "обязался вернуть до 5 сентября"; not the day it was paid."""
    text = normalize(sentence)
    until = rf"{_DAY}\w*gacha|{_DAY}[^.]{{0,20}}\b(?:gacha|qadar|ichida|muddat)|muddat\w*[^.]{{0,20}}{_DAY}|\b(?:do|ne pozdn\w+|srok\w*|v techeni\w+)\s[^.]{{0,20}}{_DAY}"
    return bool(re.search(_RETURN, text) and re.search(until, text))


def _uncertainties(
    primary_domain: str,
    documents: Sequence[AICaseDocumentInput],
    grouped_events: dict[str, list[tuple[str, str]]],
    points: Sequence[Point],
    records: Sequence[Record],
) -> list[str]:
    """What the reader still has to establish, for the kind of dispute found."""
    text = _normalize("\n".join(document.text for document in documents))
    gaps = [gap for point in points for gap in point.missing]
    if primary_domain == "civil_debt":
        if not re.search(r"shartnoma|tilxat|шартнома|тилхат|договор|расписк", text):
            gaps.append("Qarzni tasdiqlovchi shartnoma yoki tilxat topilmadi.")
        if not any(_names_deadline(statement.text) for record in records for statement in record.statements):
            gaps.append("Qarzni qaytarish muddati aniqlanmadi.")
    if primary_domain == "criminal_property":
        if not grouped_events.get("ownership"):
            gaps.append("Mulk huquqini tasdiqlovchi dalil aniqlanmadi.")
        if not grouped_events.get("serial"):
            gaps.append("Ashyoviy identifikatorlar bo'yicha bog'lanish aniqlanmadi.")
        if not grouped_events.get("admission"):
            gaps.append("Tan olish yoki bevosita tushuntirish aniqlanmadi.")
    elif primary_domain != "unknown" and not any(statement.role == "respondent" for record in records for statement in record.statements):
        gaps.append("Javobgarning e'tirozi yoki tushuntirishi topilmadi.")
    if any(record.guessed for record in records):
        gaps.append("Bayonnomada so'zlovchilar nomi yo'q, kim ekani suhbatdan aniqlandi. Tekshiring.")
    elif any(record.unnamed for record in records):
        gaps.append("Bayonnomada so'zlovchilarning kimligi ko'rsatilmagan.")
    if overlaps := sum(record.overlaps for record in records):
        gaps.append(f"Bayonnomaning {overlaps} joyida bir vaqtda gapirilgan, ayrim so'zlar tushib qolgan bo'lishi mumkin.")
    return list(dict.fromkeys(gaps))
