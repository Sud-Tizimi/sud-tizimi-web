"""Who said what, what is admitted, what is disputed, and what is missing."""
from __future__ import annotations

import unittest

from app.api.schemas.ai_analysis import AICaseDocumentInput, AICaseFactualSynthesis
from app.services.ai_law.case_synthesis import reason_case_locally, synthesize_case_locally
from app.services.ai_law.money import money_in
from app.services.ai_law.statements import read

CLAIM = (
    "DA'VO ARIZASI\nJavobgar 2025-yil 10-martda da'vogardan 45 000 000 so'm qarz oldi. "
    "Belgilangan muddatda qarz qaytarilmadi. Suddan qarzni undirishni so'rayman."
)
TURNS = [
    ("Sudya", "Da'vogar, talabingizni ayting."),
    ("Da'vogar", "Men unga 45 000 000 so'm qarz berdim, tilxat yozib berdi."),
    ("Sudya", "Javobgar, pulni qaytarganmisiz?"),
    ("Javobgar", "Pulni olganman, lekin 15 000 000 so'mni iyulda naqd qaytarganman."),
    ("Da'vogar", "Yo'q, menga hech qanday pul qaytarilmagan."),
    ("Javobgar", "Akam guvoh bo'lgan, o'sha yerda edi."),
]


def paper(name: str, text: str) -> AICaseDocumentInput:
    return AICaseDocumentInput(document_id=name, filename=f"{name}.docx", text=text)


def hearing(turns, name: str = "hearing") -> AICaseDocumentInput:
    lines = [f"{who}   00:{i:02d}\n{words}" for i, (who, words) in enumerate(turns)]
    return paper(name, "Majlis bayonnomasi loyihasi\n" + "\n".join(lines))


def question(synthesis: AICaseFactualSynthesis, name: str):
    return next(q for q in synthesis.questions if q.name == name)


class StatementTests(unittest.TestCase):
    def test_a_hearing_is_read_turn_by_turn_with_roles(self) -> None:
        record = read(hearing(TURNS))
        self.assertTrue(record.is_hearing)
        self.assertEqual([s.role for s in record.statements[:3]], ["judge", "claimant", "judge"])
        self.assertEqual((record.statements[1].speaker, record.statements[1].time), ("Da'vogar", "00:01"))

    def test_unnamed_voices_get_roles_from_how_the_judge_addresses_them(self) -> None:
        alias = {"Sudya": "1-soʻzlovchi", "Da'vogar": "2-soʻzlovchi", "Javobgar": "3-soʻzlovchi"}
        record = read(hearing([(alias[who], words) for who, words in TURNS]))
        roles = {s.speaker: s.role for s in record.statements}
        self.assertEqual(roles, {"1-soʻzlovchi": "judge", "2-soʻzlovchi": "claimant", "3-soʻzlovchi": "respondent"})
        self.assertTrue(record.guessed)

    def test_the_title_tells_whose_word_a_paper_is(self) -> None:
        self.assertEqual(read(paper("a", CLAIM)).statements[-1].role, "claimant")
        self.assertEqual(read(paper("b", "TILXAT\nMen 5 000 000 so'm qarz oldim.")).statements[-1].role, "document")


class DisputeTests(unittest.TestCase):
    def test_admitted_loan_and_disputed_repayment(self) -> None:
        synthesis = synthesize_case_locally([paper("claim", CLAIM), hearing(TURNS)])
        loan, repaid = question(synthesis, "Qarz berilganmi?"), question(synthesis, "Qarz qaytarilganmi?")
        self.assertEqual((loan.status, loan.amount), ("agreed", "45 000 000 so'm"))
        self.assertEqual((repaid.status, repaid.amount), ("disputed", "15 000 000 so'm"))
        roles = {fact.fact_id: fact.role for fact in synthesis.facts}
        self.assertEqual({roles[i] for i in repaid.yes}, {"respondent"})
        self.assertEqual({roles[i] for i in repaid.no}, {"claimant"})
        self.assertIn("30 000 000 so'm", repaid.note)
        self.assertTrue(any("tilxat yoki bank hujjati topilmadi" in gap for gap in repaid.missing))
        self.assertTrue(any("Guvoh tilga olingan" in gap for gap in repaid.missing))
        # The respondent did speak, so nobody may claim he was silent.
        self.assertFalse(any("e'tirozi" in gap for gap in synthesis.uncertainties))
        self.assertEqual(
            reason_case_locally(synthesis, []).primary_conclusion,
            "45 000 000 so'm qarz berilgani tan olingan. 15 000 000 so'm qaytarilgani bahsli.",
        )

    def test_without_a_hearing_nothing_is_called_admitted(self) -> None:
        synthesis = synthesize_case_locally([paper("claim", CLAIM), paper("receipt", "TILXAT\nMen 45 000 000 so'm qarz oldim.")])
        self.assertEqual(question(synthesis, "Qarz berilganmi?").status, "documented")
        self.assertEqual(question(synthesis, "Qarz qaytarilganmi?").status, "unproven")
        self.assertIn("Javobgarning e'tirozi yoki tushuntirishi topilmadi.", synthesis.uncertainties)

    def test_a_bare_no_answers_the_question_before_it(self) -> None:
        synthesis = synthesize_case_locally([
            paper("claim", "DA'VO ARIZASI\nMen ishdan bo'shatildim, ishga tiklashni so'rayman."),
            hearing([("Sudya", "Yozma ogohlantirish berilganmi?"), ("Javobgar", "Yo'q.")]),
        ])
        point = question(synthesis, "Bo'shatish tartibiga rioya qilinganmi?")
        fact = next(f for f in synthesis.facts if f.fact_id in point.no)
        self.assertEqual((fact.statement, fact.answers), ("Yo'q.", "Yozma ogohlantirish berilganmi?"))

    def test_the_judges_words_are_never_evidence(self) -> None:
        synthesis = synthesize_case_locally([paper("claim", CLAIM), hearing(TURNS)])
        self.assertNotIn("judge", {fact.role for fact in synthesis.facts})
        self.assertFalse(any(fact.statement.endswith("?") for fact in synthesis.facts))

    def test_russian_and_a_repayment_that_admits_the_loan(self) -> None:
        synthesis = synthesize_case_locally([
            paper("claim", "ИСКОВОЕ ЗАЯВЛЕНИЕ\nОтветчик взял в долг 20 000 000 сум. Долг не возвращён."),
            hearing([("Судья", "Ответчик, вы признаёте иск?"), ("Ответчик", "Нет, не признаю."), ("Ответчик", "Я всё вернул в августе.")]),
        ])
        self.assertEqual(question(synthesis, "Qarz berilganmi?").status, "agreed")
        self.assertEqual(question(synthesis, "Qarz qaytarilganmi?").status, "disputed")
        self.assertEqual(question(synthesis, "Javobgar da'voni tan oladimi?").status, "disputed")

    def test_unpaid_tax_is_not_a_loan(self) -> None:
        synthesis = synthesize_case_locally([paper("claim", "DA'VO ARIZASI\nKorxonaning 12 500 000 so'm soliq qarzdorligi bor. Soliq to'lanmagan.")])
        self.assertEqual(synthesis.candidate_legal_domains[0].domain, "tax")


class MoneyTests(unittest.TestCase):
    def test_reads_digits_and_words(self) -> None:
        for text, value in (
            ("15 000 000 so'mni qaytardi", 15_000_000), ("1,5 million so'm", 1_500_000),
            ("o'ttiz besh million so'm", 35_000_000), ("двадцать миллионов отдал", 20_000_000), ("yetti yuz ming so'm", 700_000),
        ):
            self.assertEqual(money_in(text), [value], text)
        self.assertEqual(money_in("2025-yil 10-martda ikki marta keldi"), [])


if __name__ == "__main__":
    unittest.main()
