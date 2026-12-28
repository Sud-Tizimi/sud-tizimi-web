"""The questions a judge has to settle in a case, and who answers them how.

A lawyer can read and correct the table: a question, the words that answer it
yes or no, and the paper that would prove it.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.services.ai_law.issues import CRIME, DEBT, FAMILY, LABOR, PAID, TAX, UNPAID
from app.services.ai_law.money import money_in, spell
from app.services.ai_law.signs import clauses, speaks_of, words_of
from app.services.ai_law.statements import Statement


@dataclass(frozen=True)
class Question:
    domains: tuple[str, ...]
    name: str
    topic: str  # for the conclusion: "15 000 000 so'm qaytarilgani bahsli"
    yes: tuple[str, ...]
    no: tuple[str, ...]
    articles: tuple[str, ...]
    proof: str = ""  # the paper that would settle it
    of_respondent: bool = False  # only the respondent can answer
    of_money: bool = False  # the sum spoken of belongs to the question
    of_consent: bool = False  # both saying yes is an agreement, not an admission
    implied_by: str = ""  # the topic whose "yes" from the respondent admits this too
    by_parts: bool = False  # "gave back 20, still owes 30" is a yes about 20; the claimant's yes settles it
    against_claimant: bool = False  # the claimant says yes only in the first person: "kechikkanman"


_CIVIL = (DEBT, FAMILY, LABOR, TAX)
QUESTIONS = (
    # --- Loan ---------------------------------------------------------------
    Question((DEBT,), "Qarz berilganmi?", "qarz berilgani",
             ("qarz oldi", "qarz olgan", "qarz berdi", "qarz bergan", "qarz summa", "pulni oldi", "pulni olgan",
              "pul oldim", "pul olganman", "pulimni ol", "qarzga ol", "qarzga ber", "взял долг", "занял", "дал долг", "получил займ", "получил деньги !не"),
             ("pul olmagan", "pulni olmagan", "qarz olmagan", "pul olmadi", "pulni olmadi", "qarz olmadi", "не получал", "не брал", "не занимал"),
             ("FK:732", "FK:733"),
             "Qarz berilganini tasdiqlovchi tilxat yoki shartnoma", of_money=True,
             implied_by="qaytarilgani"),
    Question((DEBT,), "Qarz qaytarilganmi?", "qaytarilgani",
             PAID,
             UNPAID,
             ("FK:257", "FPK:72", "FK:736", "FK:327"),
             "Pul qaytarilganini tasdiqlovchi tilxat yoki bank hujjati", of_money=True, by_parts=True),
    Question((DEBT,), "To'lov muddatini uzaytirishga taraflar rozimi?", "to'lovga muddat berilishi",
             ("muddat berish !emas", "bo'lib to'la", "рассрочк !против", "отсрочк !против"),
             ("muddat berish emas", "muddat berish qarshi", "рассрочк против", "отсрочк против"),
             ("FPK:255", "FPK:454"),
             of_consent=True),
    # --- Family -------------------------------------------------------------
    Question((FAMILY,), "Javobgar farzandlarga yordam beryaptimi?", "farzandlarga yordam berilgani",
             ("yordam berib", "yordam berya", "yordam bergan", "pul berib tur", "aliment to'lab", "aliment to'layap", "помога !не"),
             ("yordam berma", "yordam qilma", "ta'minot berma", "aliment to'lama", "не помога", "не плат алимент"),
             ("OK:96", "OK:99", "OK:142"),
             "Yordam berilganini tasdiqlovchi bank o'tkazmasi yoki tilxat", of_money=True),
    Question((FAMILY,), "Mol-mulk er-xotinning umumiy mulkimi?", "mol-mulkning umumiyligi",
             ("nikoh davrida", "birgalikda olgan", "birga olgan", "umumiy mulk", "в браке приобр", "совместн имущ"),
             ("nikohgacha", "nikohdan oldin", "meros qol", "sovg'a qil", "shaxsiy mulk", "до брака", "по наследству"),
             ("OK:23", "OK:25", "OK:27"),
             "Mol-mulk qachon va kimning puliga olinganini ko'rsatuvchi hujjat"),
    # --- Labour -------------------------------------------------------------
    Question((LABOR,), "Bo'shatish tartibiga rioya qilinganmi?", "bo'shatish tartibiga rioya qilingani",
             ("ogohlantirilgan", "ogohlantirgan", "ogohlantirdi", "ogohlantirish berilgan", "ogohlantirish xati berilgan", "yozma xabar ber", "xabar berganmiz", "oldindan aytgan",
              "предупредил !не", "уведомил !не"),
             ("ogohlantirilma", "ogohlantirma", "ogohlantirishma", "ogohlantirish berilma", "ogohlantirish berma", "xabardor qilinma", "xabar berilma", "xabar berishma", "xabar berma", "не предупре", "не уведом"),
             ("MK:165", "MK:174"),
             "Ogohlantirish xati topshirilganini tasdiqlovchi hujjat"),
    Question((LABOR,), "Xodim mehnat intizomini buzganmi?", "mehnat intizomi buzilgani",
             ("kech kel", "kechikkan", "kechikib", "ishga kelma", "intizom buz", "qoida buz", "прогул !majburiy !вынужденн*", "опоздал !не"),
             ("kechikma", "buzma", "intizom buzilma", "не опазд", "не наруш"),
             ("MK:161", "MK:313"),
             "Intizom buzilganini qayd etgan dalolatnoma va xodimning tushuntirish xati", against_claimant=True),
    Question((LABOR,), "Ish haqi to'langanmi?", "ish haqi to'langani",
             ("ish haqi to'langan", "ish haqi to'laganmiz", "ish haqi berilgan", "maosh to'langan", "oylig to'lagan", "oylig to'langan", "зарплат выплачен", "зарплат выплатил !не"),
             ("ish haqi to'lanma", "ish haqi to'lama", "ish haqi berilma", "maosh to'lanma", "oylig to'lanma", "oylig berma", "oylig berilma", "зарплат не"),
             ("MK:253", "MK:333"),
             "Ish haqi to'langanini ko'rsatuvchi qaydnoma yoki bank ko'chirmasi", of_money=True),
    # --- Tax ----------------------------------------------------------------
    Question((TAX,), "Soliq to'langanmi?", "soliq to'langani",
             ("soliq to'langan", "soliq to'lagan", "soliqni to'lagan", "налог уплачен", "налог оплачен"),
             ("soliq to'lanma", "soliq to'lama", "soliq qarz", "налог не", "налог задолж"),
             ("SK:120", "SK:121"),
             "Soliq to'langanini tasdiqlovchi to'lov hujjati"),
    # --- Property crimes ----------------------------------------------------
    Question((CRIME,), "Mulk ruxsatsiz olib chiqilganmi?", "mulk ruxsatsiz olib chiqilgani",
             ("ruxsatsiz olib", "ruxsat berilma", "qurilma bilan chiq", "o'g'irla", "без разрешения вынес", "похитил !не"),
             ("ruxsat bilan ol", "ruxsat berilgan", "ruxsat bergan", "olmaganman", "olib chiqmagan", "с разрешения", "не вынос", "не брал"),
             ("JK:169", "JK:167")),
    Question((CRIME,), "Mulk sotilganmi?", "mulk sotilgani",
             ("sotgan", "sotdi", "sotilgan", "продал !не", "продан !не"),
             ("sotma", "не прода"),
             ("JK:171",)),
    Question((CRIME,), "Shaxs qilmishini tan olganmi?", "qilmish tan olingani",
             ("tan oldi", "tan olgan", "tan ola", "iqror", "признал !не", "признаю !не"),
             ("tan olma", "aybsiz", "aybdor emas", "не призна", "не винов"),
             ("JPK:82", "JPK:95")),
    # --- Any civil dispute --------------------------------------------------
    Question(_CIVIL, "Javobgar da'voni tan oladimi?", "da'vo",
             ("tan ola", "tan oldi", "da'vo roziman", "призна !не"),
             ("tan olma", "da'vo rozi emas", "da'vo qarshi", "e'tiroz bildir", "не призна", "возража"),
             ("FPK:81", "FPK:226"),
             of_respondent=True),
)


@dataclass
class Point:
    """A question of this case with everything said about it."""

    question: Question
    yes: list[Statement] = field(default_factory=list)
    no: list[Statement] = field(default_factory=list)
    witnesses: list[Statement] = field(default_factory=list)
    witness_named: bool = False
    status: str = "unproven"

    @property
    def said(self) -> list[Statement]:
        return [*self.yes, *self.no, *self.witnesses]

    @property
    def sum(self) -> int | None:
        """The sum in question, by the words of whoever says yes, else of whoever says no."""
        if not self.question.of_money:
            return None
        sums = (sums_of(s, signs) for side, signs in ((self.yes, self.question.yes), (self.no, self.question.no)) for s in side)
        return next((value for found in sums for value in found), None)

    @property
    def missing(self) -> list[str]:
        """What would settle it and is not in the case."""
        gaps = []
        if self.question.proof and self.status in ("disputed", "claimed"):
            of_sum = f" ({spell(self.sum)})" if self.sum else ""
            gaps.append(f"{self.question.proof} topilmadi{of_sum}.")
        if self.witness_named and not self.witnesses:
            gaps.append("Guvoh tilga olingan, lekin uning ko'rsatuvi hujjatlarda yo'q.")
        return gaps


def points_of(statements: Sequence[Statement], domains: Sequence[str]) -> list[Point]:
    heard = [s for s in statements if s.role != "judge" and not s.text.endswith("?")]
    points: list[Point] = []
    for question in QUESTIONS:
        if not any(domain in question.domains for domain in domains[:1]):
            continue
        point = Point(question)
        for statement in heard:
            if question.of_respondent and statement.role != "respondent":
                continue
            answer = _answer(statement, question)
            if answer is not None and not (statement.role == "witness" and answer):
                (point.yes if answer else point.no).append(statement)
        if question.by_parts:
            _settle_parts(point)
        if point.yes or point.no:
            points.append(point)
    for point in points:
        # Whoever says "I gave it all back" says he had taken it.
        admits = next((p for p in points if p.question.topic == point.question.implied_by), None)
        if admits and not any(s.role == "respondent" for s in point.said):
            point.yes += [s for s in admits.yes if s.role == "respondent"][:1]
        point.status = _status(point)
        if point.status in ("disputed", "claimed") and not point.question.of_respondent:
            _add_witnesses(point, heard)
    return points


# "He says he paid" is not the speaker's own word that he did.
_RETOLD = frozenset(words_of("deydi dedi deyapti deyishdi aytadi aytdi aytgan aytyapti yolg'on go'yo говорит утверждает заявляет якобы ложь"))
_FIRST_PERSON = re.compile(r"(?:[gkq]anman|dim|^ya)$")


def sums_of(statement: Statement, signs: tuple[str, ...]) -> list[int]:
    """The sums in the part of the sentence that answers, else in all of it."""
    return next(
        (found for part in clauses(statement.text) if speaks_of(part, signs) and (found := money_in(part))),
        [],
    ) or money_in(statement.text)


def sums_where(statement: Statement, signs: tuple[str, ...]) -> set[int]:
    """Only the sums standing in the same part of the sentence as a sign."""
    return {value for part in clauses(statement.text) if speaks_of(part, signs) for value in money_in(part)}


def _says(text: str, question: Question) -> bool | None:
    """What a sentence answers, clause by clause: "paid it, but he gave no receipt" is a yes."""
    own = [part for part in clauses(text) if _RETOLD.isdisjoint(words_of(part))]
    if not own:
        return None
    no = any(speaks_of(part, question.no) for part in own)
    yes = any(speaks_of(part, question.yes) and not speaks_of(part, question.no) for part in own)
    if yes and no:
        return question.by_parts
    if yes or no:
        return yes
    whole = " ".join(own)  # the words of a sign may stand in different clauses
    return False if speaks_of(whole, question.no) else True if speaks_of(whole, question.yes) else None


def _settle_parts(point: Point) -> None:
    """The claimant confirms a part. If the respondent claims more, the rest is what they dispute."""
    confirmed = [s for s in point.yes if s.role == "claimant"]
    paid = {value for s in confirmed for value in sums_of(s, point.question.yes)}
    said = [s for s in point.yes if s.role == "respondent"]
    if not confirmed or not said:
        return
    if any(not (sums := set(sums_of(s, point.question.yes))) or not sums <= paid for s in said):
        point.yes = [s for s in point.yes if s not in confirmed]
        still = [s for s in confirmed if any(speaks_of(part, point.question.no) for part in clauses(s.text))]
        point.no = [*still, *point.no]


def _answer(statement: Statement, question: Question) -> bool | None:
    said = _says(statement.text, question)
    if said and question.against_claimant and statement.role == "claimant":
        said = True if any(_FIRST_PERSON.search(word) for word in words_of(statement.text)) else None
    if said is not None:
        return said
    if statement.answers:  # "Did you return it?" "No."
        asked = statement.answers.rstrip("? ")
        if speaks_of(asked, question.no):
            return not statement.agrees
        if speaks_of(asked, question.yes):
            return statement.agrees
    return None


def _add_witnesses(point: Point, heard: Sequence[Statement]) -> None:
    """A witness speaks to the question whose side named them within a few phrases."""
    for claim in point.yes:
        at = heard.index(claim)
        near = [s for s in heard[at : at + 4] if s.speaker == claim.speaker and s.document_id == claim.document_id]
        if claim.speaker and any(speaks_of(s.text, ("guvoh", "свидетел")) for s in near):
            point.witness_named = True
    if point.witness_named:
        point.witnesses = [s for s in heard if s.role == "witness" and len(s.text.split()) >= 4]


def _status(point: Point) -> str:
    yes, no = ({s.role if s.role != "other" else s.speaker for s in side} for side in (point.yes, point.no))
    if point.question.of_respondent:
        if any(speaks_of(s.text, ("qisman", "частично")) for s in point.yes):
            return "partly"
        return "disputed" if no else "agreed"
    if point.question.by_parts and "claimant" in yes:
        return "agreed"  # against the claimant's own interest
    if yes and no:
        return "disputed"
    if {"claimant", "respondent"} <= yes:
        return "consented" if point.question.of_consent else "agreed"
    if "document" in yes:
        return "documented"
    return "claimed" if yes else "unproven"
