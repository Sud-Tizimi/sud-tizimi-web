"""Which articles a typical situation in a case calls for.

A lawyer can read and correct this table: a situation, the words it is
recognised by, the articles. The texts come from laws.db, never from here.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.services.ai_law.signs import speaks_of

DEBT, FAMILY, LABOR, TAX, CRIME = "civil_debt", "family", "labor", "tax", "criminal_property"
_CIVIL = (DEBT, FAMILY, LABOR)


@dataclass(frozen=True)
class Issue:
    domains: tuple[str, ...]
    name: str  # shown to the judge as the reason an article is here
    # See signs.py; one is enough.
    signs: tuple[str, ...]
    articles: tuple[str, ...]


# Shared with disputes.py: the money was given back, or was not.
PAID = ("qaytargan !emas", "qaytardi", "qaytarib berdi", "qaytarib bergan !emas", "to'lagan !emas", "to'ladi", "to'lab bo'ldi",
    "to'lab berdi", "berib bo'ldi", "hammasini ber", "uzgan !emas", "uzdim", "qutulgan",
    "вернул !не", "возвратил !не", "выплатил !не", "погасил !не", "отдал !не", "рассчитал !не")
UNPAID = ("qaytarilma", "qaytarma", "qaytarmay", "qaytarib berma", "haligacha berma", "hech narsa berma", "to'lanma", "to'lama",
    "pul berma", "pulni berma", "не вернул", "не возвра", "не выплат", "не погас", "не отда", "ничего не платил")

ISSUES = (
    # --- Loan ---------------------------------------------------------------
    Issue((DEBT,), "Qarz berilgan",
          ("qarz oldi", "qarz olgan", "qarz berdi", "qarz bergan", "qarzga ol", "qarzga ber", "pulimni ol", "qarz shartnoma", "qarz summa", "pulni oldi", "pulni olgan",
           "договор займ", "взял долг", "дал долг", "получил займ", "сумма долг"),
          ("FK:732",)),
    Issue((DEBT,), "Qarz yozma hujjat bilan tasdiqlangan",
          ("tilxat", "yozma shartnoma", "расписк"),
          ("FK:733",)),
    Issue((DEBT,), "Qarzni qaytarish muddati va majburiyati",
          ("gacha qaytar", "muddat qaytar", "qaytaraman", "ichida qaytar", "qarz undir", "обязал вернуть", "обязует вернуть", "взыскать долг", "взыскать задолж"),
          ("FK:735",)),
    Issue((DEBT,), "Qarz muddatida qaytarilmagan",
          (*UNPAID, "не оплат", "просроч"),
          ("FK:736", "FK:327")),
    Issue((DEBT,), "Qarz qaytarilgani haqida bahs",
          PAID,
          ("FK:257", "FPK:72")),
    Issue((DEBT,), "Pul olinmagani yoki kam olingani haqida bahs",
          ("pul olmagan", "pulni olmagan", "qarz olmagan", "pul olmadi", "pulni olmadi", "qarz olmadi", "kam olgan", "не получал", "не занимал", "деньги не получ"),
          ("FK:737",)),
    Issue((DEBT,), "Foiz, neustoyka yoki penya talabi",
          ("foiz", "penya", "neustoyka", "процент", "неустойк", "пеня", "пени"),
          ("FK:734", "FK:260", "FK:327")),
    # --- Family -------------------------------------------------------------
    Issue((FAMILY,), "Voyaga yetmagan bolaga aliment",
          ("aliment", "farzand ta'minot", "yordam berma", "ta'minot berma", "алимент"),
          ("OK:96", "OK:99", "OK:136")),
    Issue((FAMILY,), "Aliment miqdori uchun daromad",
          ("daromad", "oylik maosh", "доход", "заработ"),
          ("OK:99", "OK:104")),
    Issue((FAMILY,), "Aliment to'lanmagan yoki qarzi bor",
          ("aliment to'lama", "aliment to'lanma", "aliment qarz", "алимент не", "алимент задолж"),
          ("OK:139", "OK:142")),
    Issue((FAMILY,), "Nikohdan ajratish",
          ("nikoh ajrat", "ajrashish", "ajrashmoq", "ajrash", "расторг брак", "развод"),
          ("OK:40", "OK:41", "OK:44")),
    Issue((FAMILY,), "Er-xotinning umumiy mol-mulki",
          ("umumiy mulk", "umumiy mol-mulk", "nikoh davrida", "в браке приобр", "mol-mulk bo'li", "раздел имущ", "совместн имущ"),
          ("OK:23", "OK:27", "OK:28")),
    Issue((FAMILY,), "Bola bilan yashash yoki ko'rishish",
          ("farzand yasha", "bola yasha", "farzand ko'rish", "bola ko'rish", "ребен прожив", "ребен видет"),
          ("OK:66", "OK:76")),
    Issue((FAMILY,), "Otalikni belgilash", ("otalik", "отцовств"), ("OK:62",)),
    # --- Labour -------------------------------------------------------------
    Issue((LABOR,), "Ish beruvchi tashabbusi bilan ishdan bo'shatish",
          ("ishdan bo'shat", "bo'shatil", "ogohlantirish xat", "ogohlantirilma", "уволен", "уволил", "увольнен"),
          ("MK:161", "MK:165")),
    Issue((LABOR,), "Bo'shatish qonuniyligi va ishga tiklash",
          ("ishga tikla", "noqonuniy bo'shat", "asossiz bo'shat", "восстанов работ", "незаконн увол"),
          ("MK:174", "MK:561", "MK:564")),
    Issue((LABOR,), "Ish haqi to'lanmagan",
          ("ish haqi to'lanma", "ish haqi berilma", "ish haqi qarz", "oylig to'lanma", "oylig berma", "oylig berilma", "maosh to'lanma", "maosh berilma", "зарплат не", "зарплат задолж"),
          ("MK:253", "MK:333")),
    Issue((LABOR,), "Ishdan bo'shaganda hisob-kitob",
          ("hisob-kitob", "расчет увол", "расчёт увол"),
          ("MK:172", "MK:254")),
    Issue((LABOR,), "Intizomiy jazo",
          ("intizomiy", "hayfsan", "выговор", "дисциплинарн"),
          ("MK:312", "MK:313", "MK:314")),
    Issue((LABOR,), "Sudga murojaat qilish muddati",
          ("murojaat muddat", "срок обращен"),
          ("MK:560",)),
    # --- Tax ----------------------------------------------------------------
    Issue((TAX,), "Soliq qarzi",
          ("soliq qarz", "soliq to'lanma", "soliq to'lama", "налог задолж", "недоимк"),
          ("SK:120", "SK:121", "SK:125")),
    Issue((TAX,), "Penya", ("penya", "пеня", "пени"), ("SK:110",)),
    Issue((TAX,), "Soliq organi qaroriga shikoyat",
          ("soliq shikoyat", "soliq qaror", "обжал налог", "жалоб налог"),
          ("SK:230", "SK:236")),
    # --- Property crimes ----------------------------------------------------
    Issue((CRIME,), "O'zganing mulkini yashirin olish",
          ("ruxsatsiz olib", "yashirin", "o'g'ir", "без разрешения вынес", "краж", "похит"),
          ("JK:169",)),
    Issue((CRIME,), "Ishonib topshirilgan mulk",
          ("ishonib topshir", "o'zlashtir", "rastrata", "вверен", "присво", "растрат"),
          ("JK:167",)),
    Issue((CRIME,), "Mulkni sotish yoki sotib olish",
          ("sotgan", "sotdi", "sotilgan", "sotib ol", "xaridor", "продал", "продан", "покупател"),
          ("JK:171",)),
    Issue((CRIME,), "Aldash", ("aldagan", "aldab", "aldash", "firibgar", "обман", "мошенн"), ("JK:168",)),
    Issue((CRIME,), "Videoyozuv va ashyoviy dalillar",
          ("kamera", "videoyozuv", "seriya raqam", "видеозапис", "камер", "серийн номер"),
          ("JPK:81", "JPK:90")),
    Issue((CRIME,), "Aybni tan olish", ("tan ol", "aybi iqror", "признал !не", "признаёт !не"), ("JPK:95",)),
    # --- Proof and procedure in civil disputes --------------------------------
    Issue(_CIVIL, "Fakt boshqa taraf tomonidan tan olingan",
          ("tan ola", "tan oldi", "tan olgan", "tan olin", "iqror", "призна !не"),
          ("FPK:81",)),
    Issue(_CIVIL, "Guvoh ko'rsatuvi", ("guvoh", "свидетел"), ("FPK:56", "FPK:74")),
    Issue(_CIVIL, "To'lovni kechiktirish yoki bo'lib to'lash so'ralgan",
          ("muddat berish", "bo'lib to'la", "bo'lib-bo'lib", "kechiktirish so'ra", "рассрочк", "отсрочк"),
          ("FPK:255", "FPK:454")),
    Issue(_CIVIL, "Da'vo muddati", ("da'vo muddat", "исков давност"), ("FK:150", "FK:154")),
    Issue(_CIVIL, "Sud xarajatlari", ("davlat boj", "sud xarajat", "госпошлин", "судебн расход"), ("FPK:138",)),
)

def issues_of(sentence: str, domains: list[str]) -> list[Issue]:
    """Situations this sentence speaks about. A question states nothing."""
    if sentence.rstrip().endswith("?"):
        return []
    return [
        issue for issue in ISSUES
        if any(domain in issue.domains for domain in domains) and speaks_of(sentence, issue.signs)
    ]
